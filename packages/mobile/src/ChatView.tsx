/**
 * Chat dùng chung cho hai app: khách ↔ tài xế trong chuyến, và khách hoặc tài xế ↔ CSKH GoAn.
 *
 * - Tin hiện ngay khi bấm gửi, kèm trạng thái: đang gửi, đã gửi, đã xem, hoặc chưa gửi được (chạm để
 *   gửi lại). Gửi lại dùng đúng `client_msg_id` cũ nên không bao giờ thành hai tin.
 * - WebSocket chỉ báo "có tin mới"; nội dung luôn lấy qua HTTP từ mốc tin cuối đang có, nên mất sóng
 *   bao lâu thì nối lại cũng đủ tin. Mạng chặn WebSocket thì vẫn hỏi lại mỗi 4 giây.
 * - `id="support"`: chưa có cuộc trò chuyện nào với CSKH. Câu đầu tiên gửi đi mới mở yêu cầu hỗ trợ:
 *   mở sẵn lúc vào màn là tạo ra hàng loạt yêu cầu trống và chạy oan đồng hồ phản hồi của CSKH.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, AppState, FlatList, Image, Keyboard, KeyboardAvoidingView, Linking, Modal, Platform, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import { SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { ApiError, uuid, type Api } from "./api";
import { callSupported, startCall, useIncomingCalls } from "./Call";
import { photoUrl, pickPhoto, uploadPhoto, type Photo } from "./chatPhoto";
import { syncChats } from "./chats";
import { formatDate, formatTime, parseServerDate } from "./format";
import { Icon } from "./Icon";
import { lz, tr } from "./i18n";
import { sendRealtime, useRealtime } from "./realtime";
import { color, font, type } from "./theme";
import type { Conversation, Message, Ticket, TicketCategory, TripContact, User } from "./types";
import { tap } from "./ui";

/** Tên yêu cầu cho các cuộc chat trực tiếp; CSKH đọc trên Console nên không dịch. */
const LIVE_SUBJECT = "Nhắn CSKH";
const PAGE = 50;
const RUN_MS = 5 * 60_000;

type Role = "rider" | "driver";
interface Pending { key: string; body: string; photo?: Photo; attachmentId?: string; at: string; failed?: string }
type Row = { t: "msg"; m: Message } | { t: "out"; o: Pending };

const QUICK: Record<Role, string[]> = lz(() => ({
  rider: [tr("Bạn tới đâu rồi?"), tr("Tôi đang xuống"), tr("Tôi ở sảnh chính"), tr("Chờ tôi 5 phút")],
  driver: [tr("Tôi đang tới"), tr("Tôi tới nơi rồi"), tr("Bạn đang đứng ở đâu?"), tr("Kẹt xe, chờ tôi vài phút")],
}));
const TOPICS: Record<Role, { label: string; category: TicketCategory }[]> = lz(() => ({
  rider: [
    { label: tr("Cước và thanh toán"), category: "payment" },
    { label: tr("Để quên đồ trên xe"), category: "other" },
    { label: tr("Phản ánh tài xế"), category: "driver_conduct" },
    { label: tr("Lỗi ứng dụng"), category: "app_issue" },
  ],
  driver: [
    { label: tr("Thu nhập, ví, rút tiền"), category: "payment" },
    { label: tr("Hồ sơ và tài khoản"), category: "other" },
    { label: tr("Phản ánh khách"), category: "rider_conduct" },
    { label: tr("Lỗi ứng dụng"), category: "app_issue" },
  ],
}));

const dayOf = (iso: string) => formatDate(iso);
const dayLabel = (iso: string) => {
  const d = dayOf(iso);
  if (d === dayOf(new Date().toISOString())) return tr("Hôm nay");
  if (d === dayOf(new Date(Date.now() - 86_400_000).toISOString())) return tr("Hôm qua");
  return d;
};
const at = (iso: string) => parseServerDate(iso).getTime();

export function ChatView({ api, id: given, role, onBack }: { api: Api; id: string; role: Role; onBack: () => void }) {
  const insets = useSafeAreaInsets();
  const [id, setId] = useState<string | null>(given === "support" ? null : given);
  const [conv, setConv] = useState<Conversation | null>(null);
  const [me, setMe] = useState<string | null>(null);
  const [msgs, setMsgs] = useState<Message[]>([]);
  const [out, setOut] = useState<Pending[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [older, setOlder] = useState<"more" | "loading" | "end">("more");
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [topic, setTopic] = useState<TicketCategory | null>(null);
  const [typing, setTyping] = useState(false);
  const [contact, setContact] = useState<TripContact | null>(null);
  // Bàn phím đang mở thì bỏ phần chừa cho vạch vuốt dưới đáy, không là hở một khoảng trống.
  const [keys, setKeys] = useState(false);
  useEffect(() => {
    const ios = Platform.OS === "ios";
    const on = Keyboard.addListener(ios ? "keyboardWillShow" : "keyboardDidShow", () => setKeys(true));
    const off = Keyboard.addListener(ios ? "keyboardWillHide" : "keyboardDidHide", () => setKeys(false));
    return () => { on.remove(); off.remove(); };
  }, []);
  const [zoom, setZoom] = useState<string | null>(null);
  const list = useRef<FlatList<Row>>(null);
  const latest = useRef<Message[]>([]);
  latest.current = msgs;
  const readTo = useRef<string | null>(null);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; syncChats(api); }; }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const support = given === "support" || conv?.kind === "support";
  const closed = conv?.status === "closed";

  const merge = useCallback((rows: Message[]) => {
    if (!rows.length || !alive.current) return;
    setMsgs((cur) => {
      const by = new Map(cur.map((m) => [m.id, m]));
      rows.forEach((m) => by.set(m.id, m));
      return [...by.values()].sort((a, b) => at(a.created_at) - at(b.created_at) || a.id.localeCompare(b.id));
    });
    const got = new Set(rows.map((m) => m.client_msg_id).filter(Boolean));
    setOut((cur) => (cur.some((o) => got.has(o.key)) ? cur.filter((o) => !got.has(o.key)) : cur));
  }, []);

  /** Lấy phần tin còn thiếu, tính từ tin cuối đang có. */
  const sync = useCallback(async () => {
    if (!id) return;
    const last = latest.current[latest.current.length - 1];
    const rows = await api.get<Message[]>(`/chat/conversations/${id}/messages?limit=${PAGE}${last ? `&after=${encodeURIComponent(last.created_at)}` : ""}`);
    if (!alive.current) return;
    if (!last) { setLoaded(true); if (rows.length < PAGE) setOlder("end"); }
    merge(rows);
  }, [api, id, merge]);
  const refreshConv = useCallback(async () => {
    if (!id) return;
    const c = await api.get<Conversation>(`/chat/conversations/${id}`);
    if (alive.current) setConv(c);
  }, [api, id]);

  useEffect(() => {
    api.get<User>("/users/me").then((u) => setMe(u.id)).catch(() => undefined);
    if (given !== "support") return;
    // Đang có cuộc trò chuyện dở với CSKH thì vào tiếp đúng chỗ đó.
    api.get<Ticket[]>("/support/tickets").then((ts) => {
      const t = ts.find((x) => x.subject === LIVE_SUBJECT && x.conversation_id && x.status !== "resolved" && x.status !== "closed");
      if (t) setId(t.conversation_id); else setLoaded(true);
    }).catch((e: Error) => { setError(e.message); setLoaded(true); });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!id) return;
    sync().catch((e: Error) => { setError(e.message); setLoaded(true); });
    refreshConv().catch(() => undefined);
    let n = 0;
    const t = setInterval(() => {
      if (AppState.currentState !== "active") return;
      sync().then(() => setError(null)).catch(() => undefined);
      if (++n % 3 === 0) refreshConv().catch(() => undefined);
    }, 4000);
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") { sync().catch(() => undefined); refreshConv().catch(() => undefined); } });
    return () => { clearInterval(t); sub.remove(); };
  }, [id, sync, refreshConv]);

  const typingOff = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useRealtime((m) => {
    if (m.conversation_id !== id || !id) return;
    if (m.type === "chat.message") { setTyping(false); sync().catch(() => undefined); }
    if (m.type === "chat.read") refreshConv().catch(() => undefined);
    if (m.type === "chat.typing") {
      setTyping(true);
      clearTimeout(typingOff.current);
      typingOff.current = setTimeout(() => setTyping(false), 5000);
    }
  });

  // Chỉ báo "đã đọc" khi màn hình thật sự đang mở trước mắt.
  useEffect(() => {
    const last = [...msgs].reverse().find((m) => m.sender_user_id !== me || m.kind === "system");
    if (!id || !me || !last || readTo.current === last.id || AppState.currentState !== "active") return;
    readTo.current = last.id;
    api.post(`/chat/conversations/${id}/read`, { message_id: last.id }).catch(() => { readTo.current = null; });
  }, [msgs, me, id, api]);

  const tripId = conv?.kind === "trip" ? conv.trip_id : null;
  useEffect(() => {
    if (tripId && !closed) api.get<TripContact>(`/trips/${tripId}/contact`).then(setContact).catch(() => setContact(null));
  }, [tripId, closed, api]);
  const inApp = !!contact?.can_call_in_app && callSupported();
  useIncomingCalls(inApp);
  function call() {
    if (!contact) return;
    if (inApp) startCall({ tripId: tripId!, name: contact.name, phone: contact.phone });
    else if (contact.phone) Linking.openURL(`tel:${contact.phone}`).catch(() => undefined);
  }

  async function deliver(o: Pending) {
    setOut((cur) => (cur.some((x) => x.key === o.key) ? cur.map((x) => (x.key === o.key ? { ...o, failed: undefined } : x)) : [...cur, o]));
    try {
      if (!id) {
        const t = await api.post<Ticket>("/support/tickets", { subject: LIVE_SUBJECT, category: topic ?? "other", priority: "normal", body: o.body }, { idempotent: o.key });
        const first = await api.get<Message[]>(`/chat/conversations/${t.conversation_id}/messages`);
        if (!alive.current) return;
        merge(first);
        setOut((cur) => cur.filter((x) => x.key !== o.key));
        setId(t.conversation_id);
        return;
      }
      if (o.photo && !o.attachmentId) {
        o.attachmentId = await uploadPhoto(api, id, o.photo);
        // Nhớ mã ảnh: gửi lại thì không tải ảnh lên lần nữa.
        setOut((cur) => cur.map((x) => (x.key === o.key ? { ...x, attachmentId: o.attachmentId } : x)));
      }
      const m = await api.post<Message>(`/chat/conversations/${id}/messages`, { body: o.body, client_msg_id: o.key, attachment_id: o.attachmentId ?? null });
      merge([m]);
    } catch (e) {
      if (!alive.current) return;
      const why = (e as Error).message;
      setOut((cur) => cur.map((x) => (x.key === o.key ? { ...x, attachmentId: o.attachmentId, failed: why } : x)));
      if (e instanceof ApiError && e.status === 409) refreshConv().catch(() => undefined);
    }
  }
  function send(body = text) {
    const b = body.trim();
    if (!b) return;
    tap();
    if (body === text) setText("");
    deliver({ key: uuid(), body: b, at: new Date().toISOString() });
    list.current?.scrollToOffset({ offset: 0, animated: true });
  }
  async function attach() {
    try {
      const photo = await pickPhoto();
      if (photo) deliver({ key: uuid(), body: "[Ảnh]", photo, at: new Date().toISOString() });
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const said = useRef(0);
  function onType(v: string) {
    setText(v);
    if (tripId && v && Date.now() - said.current > 3000) {
      said.current = Date.now();
      sendRealtime({ type: "chat.typing", conversation_id: id });
    }
  }

  async function loadOlder() {
    const first = latest.current[0];
    if (!id || !first || older !== "more") return;
    setOlder("loading");
    try {
      const rows = await api.get<Message[]>(`/chat/conversations/${id}/messages?limit=${PAGE}&before=${encodeURIComponent(first.created_at)}`);
      merge(rows);
      setOlder(rows.length < PAGE ? "end" : "more");
    } catch { setOlder("more"); }
  }

  // Danh sách lật ngược: tin mới nằm sát ô nhập và không nhảy khi tải thêm tin cũ.
  const rows = useMemo<Row[]>(() => [...msgs.map((m): Row => ({ t: "msg", m })), ...out.map((o): Row => ({ t: "out", o }))].reverse(), [msgs, out]);
  const lastMine = useMemo(() => [...msgs].reverse().find((m) => m.kind !== "system" && m.sender_user_id === me)?.id, [msgs, me]);
  const seen = (m: Message) => !!conv?.peer_read_at && at(conv.peer_read_at) >= at(m.created_at);

  const title = support ? tr("CSKH GoAn") : conv?.peer_name ?? (role === "rider" ? tr("Tài xế") : tr("Khách"));
  const sub = typing ? tr("Đang nhập…") : support ? tr("Trực 24/7, thường trả lời trong 5 phút") : role === "rider" ? tr("Tài xế của chuyến này") : tr("Khách của chuyến này");

  const who = (r: Row) => (r.t === "out" ? "me" : r.m.kind === "system" ? "sys" : r.m.sender_user_id === me ? "me" : r.m.sender_staff_id ? "staff" : "peer");
  const time = (r: Row) => (r.t === "out" ? r.o.at : r.m.created_at);

  function renderItem({ item, index }: { item: Row; index: number }) {
    const above = rows[index + 1], below = rows[index - 1];
    const day = !above || dayOf(time(above)) !== dayOf(time(item)) ? dayLabel(time(item)) : null;
    const w = who(item);
    const top = day ? <Text style={[type.caption, { textAlign: "center", marginTop: 14, marginBottom: 8 }]}>{day}</Text> : null;
    if (item.t === "msg" && w === "sys") {
      return <View>{top}<Text style={[type.caption, { textAlign: "center", marginVertical: 8, paddingHorizontal: 24 }]}>{item.m.body}, {formatTime(item.m.created_at)}</Text></View>;
    }
    const joins = (o?: Row) => !!o && who(o) === w && Math.abs(at(time(o)) - at(time(item))) < RUN_MS;
    const first = !!day || !joins(above), last = !joins(below);
    const mine = w === "me";
    const photo = item.t === "out" ? item.o.photo : undefined;
    const attachmentId = item.t === "msg" ? item.m.attachment_id : null;
    const failed = item.t === "out" ? item.o.failed : undefined;
    const body = item.t === "out" ? item.o.body : item.m.body;
    const foot = item.t === "out"
      ? failed ? tr("Chưa gửi được. Chạm để gửi lại") : tr("Đang gửi…")
      : item.m.id === lastMine ? `${formatTime(item.m.created_at)}, ${seen(item.m) ? tr("Đã xem") : tr("Đã gửi")}`
      : last ? formatTime(item.m.created_at) : null;
    return (
      <View>
        {top}
        <Pressable disabled={!failed} accessibilityRole={failed ? "button" : undefined} onPress={() => { if (item.t === "out") { tap(); deliver(item.o); } }}
          style={{ alignSelf: mine ? "flex-end" : "flex-start", maxWidth: "80%", marginTop: first ? 10 : 3, alignItems: mine ? "flex-end" : "flex-start", gap: 3 }}>
          {w === "staff" && first ? <Text style={{ fontFamily: font.semibold, fontSize: 12.5, color: color.primaryDeep, marginLeft: 4 }}>{tr("CSKH GoAn")}</Text> : null}
          {photo || attachmentId ? (
            <ChatPhoto api={api} local={photo?.uri} attachmentId={attachmentId} dim={item.t === "out"} onOpen={failed ? undefined : setZoom} />
          ) : (
            <View style={{ backgroundColor: mine ? color.brand : color.paper, opacity: item.t === "out" && !failed ? 0.7 : 1, paddingHorizontal: 14, paddingVertical: 9, borderRadius: 18, borderBottomRightRadius: mine && last ? 5 : 18, borderBottomLeftRadius: !mine && last ? 5 : 18 }}>
              <Text selectable style={{ fontFamily: font.regular, fontSize: 16, lineHeight: 22, color: mine ? "#FFFFFF" : color.text }}>{body}</Text>
            </View>
          )}
          {foot ? <Text accessibilityLiveRegion={failed ? "polite" : undefined} style={{ fontFamily: font.regular, fontSize: 12, color: failed ? color.danger : color.muted, marginHorizontal: 4 }}>{foot}</Text> : null}
        </Pressable>
      </View>
    );
  }

  const fresh = loaded && !rows.length;
  return (
    <KeyboardAvoidingView behavior="padding" style={{ flex: 1, backgroundColor: color.canvas }}>
      <SafeAreaView style={{ flex: 1 }} edges={["top"]}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 10, paddingLeft: 6, paddingRight: 12, height: 62, borderBottomWidth: 1, borderBottomColor: color.line }}>
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Quay lại")} onPress={onBack} style={{ width: 44, height: 44, alignItems: "center", justifyContent: "center" }}>
            <Icon name="arrow-left" size={23} color={color.text} />
          </Pressable>
          <View style={{ width: 40, height: 40, borderRadius: 20, backgroundColor: support ? color.primarySoft : color.brand, alignItems: "center", justifyContent: "center" }}>
            {support ? <Icon name="headset" size={23} /> : <Text allowFontScaling={false} style={{ fontFamily: font.semibold, fontSize: 14.5, color: "#FFFFFF" }}>{title.trim().split(/\s+/).slice(-2).map((x) => x[0]?.toUpperCase() ?? "").join("")}</Text>}
          </View>
          <View style={{ flex: 1 }}>
            <Text accessibilityRole="header" numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 16.5, lineHeight: 22, letterSpacing: -0.2, color: color.text }}>{title}</Text>
            <Text numberOfLines={1} style={[type.caption, { fontSize: 13, lineHeight: 17 }, typing && { color: color.primaryDeep }]}>{sub}</Text>
          </View>
          {contact?.phone || inApp ? (
            <Pressable accessibilityRole="button" accessibilityLabel={tr("Gọi {0}", title)} onPress={() => { tap(); call(); }} style={{ width: 44, height: 44, borderRadius: 22, backgroundColor: color.primary, alignItems: "center", justifyContent: "center" }}>
              <Icon name="phone" size={20} color={color.onPrimary} mono />
            </Pressable>
          ) : null}
        </View>

        {!loaded ? <View style={{ flex: 1, alignItems: "center", justifyContent: "center" }}><ActivityIndicator color={color.ink} /></View> : fresh ? (
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ flexGrow: 1, justifyContent: "flex-end", padding: 16, gap: 12 }}>
            <Text style={type.title}>{support ? tr("GoAn giúp gì được cho bạn?") : tr("Nhắn để hẹn đúng chỗ đón")}</Text>
            <Text style={[type.body, { color: color.muted }]}>{support ? tr("Chọn chủ đề để gặp đúng người, rồi nhắn câu hỏi của bạn.") : tr("Đừng gửi mã OTP hay chuyển khoản ngoài app cho bất kỳ ai.")}</Text>
            {support ? (
              <View accessibilityRole="radiogroup" style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
                {TOPICS[role].map((x) => <Chip key={x.label} label={x.label} on={topic === x.category} onPress={() => setTopic(x.category)} />)}
              </View>
            ) : null}
          </ScrollView>
        ) : (
          <FlatList
            ref={list} inverted data={rows} renderItem={renderItem}
            keyExtractor={(r) => (r.t === "msg" ? r.m.client_msg_id ?? r.m.id : r.o.key)}
            contentContainerStyle={{ paddingHorizontal: 14, paddingVertical: 12 }}
            keyboardShouldPersistTaps="handled" keyboardDismissMode="interactive"
            onEndReached={loadOlder} onEndReachedThreshold={0.4}
            ListFooterComponent={older === "loading" ? <ActivityIndicator style={{ padding: 12 }} color={color.ink} /> : older === "end" && !support ? <Text style={[type.caption, { textAlign: "center", paddingHorizontal: 24, paddingVertical: 8 }]}>{tr("Đừng gửi mã OTP hay chuyển khoản ngoài app cho bất kỳ ai.")}</Text> : null}
          />
        )}

        {error ? <Text accessibilityRole="alert" style={[type.caption, { color: color.danger, paddingHorizontal: 16, paddingBottom: 6 }]}>{error}</Text> : null}
        {closed ? (
          <View style={{ backgroundColor: color.paper, padding: 16, paddingBottom: Math.max(insets.bottom, 16) }}>
            <Text style={[type.caption, { textAlign: "center" }]}>{support ? tr("Cuộc trò chuyện đã đóng. Mở mục Hỗ trợ để nhắn câu hỏi mới.") : tr("Chuyến đã xong nên cuộc trò chuyện đã đóng. Cần giúp thì nhắn CSKH GoAn.")}</Text>
          </View>
        ) : (
          <View style={{ backgroundColor: color.paper, borderTopWidth: 1, borderTopColor: color.line, paddingTop: 10, paddingBottom: keys ? 10 : Math.max(insets.bottom, 10), gap: 10 }}>
            {!support && !text ? (
              <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled" style={{ flexGrow: 0 }} contentContainerStyle={{ gap: 8, paddingHorizontal: 12 }}>
                {QUICK[role].map((q) => <Chip key={q} label={q} onPress={() => send(q)} />)}
              </ScrollView>
            ) : null}
            <View style={{ flexDirection: "row", alignItems: "flex-end", gap: 8, paddingHorizontal: 12 }}>
              {id ? (
                <Pressable accessibilityRole="button" accessibilityLabel={tr("Gửi ảnh")} onPress={attach} style={{ width: 44, height: 46, alignItems: "center", justifyContent: "center" }}>
                  <Icon name="image" size={25} color={color.text} />
                </Pressable>
              ) : null}
              <TextInput accessibilityLabel={tr("Tin nhắn")} placeholder={tr("Nhập tin nhắn")} placeholderTextColor={color.muted} value={text} onChangeText={onType} multiline maxLength={2000} {...(Platform.OS === "web" ? { rows: 1 } : {})}
                style={{ flex: 1, minHeight: 46, maxHeight: 120, borderRadius: 23, backgroundColor: color.field, paddingHorizontal: 16, paddingTop: 12, paddingBottom: 12, fontFamily: font.regular, fontSize: 16, color: color.text }} />
              <Pressable accessibilityRole="button" accessibilityLabel={tr("Gửi")} accessibilityState={{ disabled: !text.trim() }} disabled={!text.trim()} onPress={() => send()}
                style={{ width: 46, height: 46, borderRadius: 23, backgroundColor: text.trim() ? color.primary : color.field, alignItems: "center", justifyContent: "center" }}>
                <Icon name="send" size={21} color={text.trim() ? color.onPrimary : color.disabled} mono />
              </Pressable>
            </View>
          </View>
        )}
      </SafeAreaView>
      <Modal visible={!!zoom} transparent animationType="fade" onRequestClose={() => setZoom(null)}>
        <Pressable accessibilityRole="button" accessibilityLabel={tr("Đóng ảnh")} onPress={() => setZoom(null)} style={{ flex: 1, backgroundColor: "rgba(8,14,22,0.94)", justifyContent: "center" }}>
          {zoom ? <Image source={{ uri: zoom }} resizeMode="contain" style={{ width: "100%", height: "86%" }} /> : null}
        </Pressable>
      </Modal>
    </KeyboardAvoidingView>
  );
}

function Chip({ label, on, onPress }: { label: string; on?: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole={on === undefined ? "button" : "radio"} accessibilityState={on === undefined ? undefined : { checked: on }} onPress={() => { tap(); onPress(); }}
      style={({ pressed }) => ({ height: 40, paddingHorizontal: 15, borderRadius: 20, justifyContent: "center", backgroundColor: on ? color.brand : on === false ? color.paper : color.field, opacity: pressed ? 0.7 : 1 })}>
      <Text style={{ fontFamily: font.medium, fontSize: 14.5, color: on ? "#FFFFFF" : color.text }}>{label}</Text>
    </Pressable>
  );
}

/** Ảnh trong tin. URL chỉ sống 15 phút nên hỏi lại mỗi lần hiện, hỏng thì cho chạm tải lại. */
function ChatPhoto({ api, local, attachmentId, dim, onOpen }: { api: Api; local?: string; attachmentId?: string | null; dim: boolean; onOpen?: (uri: string) => void }) {
  const [uri, setUri] = useState<string | null>(local ?? null);
  const [bad, setBad] = useState(false);
  const [ratio, setRatio] = useState(4 / 3);
  const load = useCallback(() => {
    if (local || !attachmentId) return;
    setBad(false);
    photoUrl(api, attachmentId).then(setUri).catch(() => setBad(true));
  }, [api, local, attachmentId]);
  useEffect(load, [load]);
  const w = ratio >= 1 ? 230 : 180;
  return (
    <Pressable accessibilityRole="imagebutton" accessibilityLabel={bad ? tr("Không tải được ảnh, chạm để thử lại") : tr("Xem ảnh")} disabled={!onOpen} onPress={() => (bad ? load() : uri && onOpen?.(uri))}
      style={{ width: w, height: Math.min(w / ratio, 280), borderRadius: 18, overflow: "hidden", backgroundColor: color.field, alignItems: "center", justifyContent: "center", opacity: dim ? 0.6 : 1 }}>
      {bad ? <Text style={[type.caption, { textAlign: "center", padding: 14 }]}>{tr("Không tải được ảnh. Chạm để thử lại")}</Text>
        : uri ? <Image source={{ uri }} onError={() => { if (!local) setBad(true); }} onLoad={(e) => { const s = (e.nativeEvent as { source?: { width: number; height: number } }).source; if (s?.width && s.height) setRatio(s.width / s.height); }} style={{ width: "100%", height: "100%" }} />
        : <ActivityIndicator color={color.ink} />}
    </Pressable>
  );
}
