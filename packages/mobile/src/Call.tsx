import { requireOptionalNativeModule } from "expo";
import { useCallback, useEffect, useRef, useState, type ComponentType, type ReactNode } from "react";
import { AppState, BackHandler, Linking, Platform, Pressable, Text, Vibration, View, useWindowDimensions, type ViewStyle } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import type { Api } from "./api";
import { CallEngine, callSupported, type EngineHandle } from "./CallEngine";
import type { EngineEvent } from "./callPage";
import { Icon, type IconName } from "./Icon";
import { tr } from "./i18n";
import { pollDue, useRealtime } from "./realtime";
import { RoadScene } from "./RoadScene";
import { useSession } from "./session";
import { useSky } from "./sky";
import { create } from "./store";
import { font } from "./theme";
import type { CallState } from "./types";
import { tap } from "./ui";

export { callSupported };

const BLUE = "#1465A6", DEEP = "#0B3A63", GREEN = "#1C7547", RED = "#C93B33", SHADE = "rgba(7,19,31,0.72)";
const KEEP = "goan-call";
const CONNECT_MS = 25_000;

interface Target { tripId: string | null; name: string | null; phone: string | null }
interface CallStore {
  call: CallState | null;
  target: Target | null;
  over: string | null;
  small: boolean;
  n: number;
}
const useCall = create<CallStore>(() => ({ call: null, target: null, over: null, small: false, n: 0 }));

export const useInCall = (): boolean => useCall((s) => !!s.target);

let api: Api | null = null;
const reset = () => useCall.setState({ call: null, target: null, over: null, small: false });

export async function startCall(target: Target): Promise<void> {
  const cur = useCall.getState();
  if (cur.target && !cur.over) return useCall.setState({ small: false });
  useCall.setState({ target, call: null, over: null, small: false, n: cur.n + 1 });
  try {
    let call = await api!.post<CallState>(`/calls/trips/${target.tripId}`);
    if (call.role === "callee") call = await api!.post<CallState>(`/calls/${call.id}/answer`);
    if (useCall.getState().target === target) useCall.setState({ call });
    else api!.post(`/calls/${call.id}/end`, {}).catch(() => undefined);
  } catch (e) {
    if (useCall.getState().target === target) useCall.setState({ over: (e as Error).message });
  }
}

let askedAt = 0;
export async function checkIncoming(): Promise<void> {
  const cur = useCall.getState();
  if (!api || !callSupported() || (cur.target && !cur.over)) return;
  const began = Date.now();
  const call = await api.get<CallState | null>("/calls/incoming?video=true").catch(() => undefined);
  askedAt = call === undefined ? 0 : began;
  const now = useCall.getState();
  if (!call || (now.target && !now.over)) return;
  useCall.setState({ call, target: { tripId: call.trip_id, name: call.peer_name, phone: null }, over: null, small: false, n: now.n + 1 });
}

export function useIncomingCalls(on: boolean): void {
  useEffect(() => {
    if (!on) return;
    const t = setInterval(() => { if (pollDue(askedAt, 15_000)) checkIncoming(); }, 5000);
    return () => clearInterval(t);
  }, [on]);
}

const why = (c: CallState): string => {
  const mine = c.role === "caller";
  if (c.end_reason === "missed") return mine ? tr("Không có người nghe máy") : tr("Cuộc gọi nhỡ");
  if (c.end_reason === "declined") return mine ? tr("Người nghe đang bận") : tr("Đã từ chối");
  if (c.end_reason === "failed") return tr("Không nối được cuộc gọi");
  return tr("Cuộc gọi đã kết thúc");
};
const clock = (sec: number) => `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(sec % 60).padStart(2, "0")}`;

export function CallHost({ api: a }: { api: Api }) {
  api = a;
  const signedIn = useSession((s) => !!s.accessToken);
  useRealtime((m) => {
    if (m.type === "call.incoming") checkIncoming();
  });
  useEffect(() => {
    if (!signedIn) return reset();
    checkIncoming();
    const sub = AppState.addEventListener("change", (st) => { if (st === "active") checkIncoming(); });
    return () => sub.remove();
  }, [signedIn]);
  const target = useCall((s) => s.target);
  const n = useCall((s) => s.n);
  return target ? <Session key={n} target={target} api={a} /> : null;
}

function Session({ target, api: a }: { target: Target; api: Api }) {
  const call = useCall((s) => s.call);
  const over = useCall((s) => s.over);
  const small = useCall((s) => s.small);
  const engine = useRef<EngineHandle>(null);
  const [ready, setReady] = useState(false);
  const [linked, setLinked] = useState<"no" | "yes" | "lost">("no");
  const [muted, setMuted] = useState(false);
  const [sec, setSec] = useState(0);
  const id = call?.id;
  const status = call?.status;
  const incoming = call?.role === "callee" && status === "ringing";
  const video = !!call?.video;

  const sync = useCallback(async () => {
    if (!id) return;
    const next = await a.get<CallState>(`/calls/${id}`).catch(() => null);
    if (!next || useCall.getState().call?.id !== id || useCall.getState().over) return;
    useCall.setState({ call: next, ...(next.status === "ended" ? { over: why(next) } : null) });
  }, [a, id]);
  useRealtime((m) => { if (m.type === "call.update" && m.call_id === id) sync(); });
  useEffect(() => {
    if (!id || over) return;
    const t = setInterval(sync, linked === "yes" ? 10_000 : 2000);
    return () => clearInterval(t);
  }, [id, over, linked, sync]);

  const finish = useCallback((text: string, failed = false) => {
    if (useCall.getState().over) return;
    useCall.setState({ over: text, small: false });
    if (id) a.post(`/calls/${id}/end`, { failed }).catch(() => undefined);
  }, [a, id]);

  function onEvent(e: EngineEvent) {
    if (e.t === "ready") setReady(true);
    if (e.t === "sdp" && id) a.post(`/calls/${id}/sdp`, { sdp: e.sdp }).catch((err: Error) => finish(err.message, true));
    if (e.t === "state") {
      if (e.state === "failed") finish(tr("Mất kết nối cuộc gọi"), true);
      else setLinked(e.state === "connected" ? "yes" : "lost");
    }
    if (e.t === "error") finish(e.code === "cam" ? tr("GoAn chưa được dùng camera và micro. Bật cả hai cho app trong Cài đặt, rồi nhắn GoAn gọi lại.") : e.code === "mic" ? tr("GoAn chưa được dùng micro. Bật micro cho app trong Cài đặt rồi gọi lại.") : tr("Không nối được cuộc gọi"), true);
  }

  const go = ready && !!call && !over && (call.role === "caller" || status === "active");
  useEffect(() => { if (go) engine.current?.send({ t: "start", role: call!.role, video, ice: call!.ice_servers }); }, [go]);
  const remote = call?.role === "caller" ? call.answer : call?.offer;
  useEffect(() => { if (go && remote) engine.current?.send({ t: "remote", sdp: remote }); }, [go, remote]);
  useEffect(() => { engine.current?.send({ t: "mute", on: muted }); }, [muted, linked]);

  const sound = over ? "end" : incoming ? "ring" : status === "ringing" ? "back" : null;
  useEffect(() => { if (ready) engine.current?.send({ t: "tone", kind: sound }); }, [ready, sound]);
  useEffect(() => {
    if (!incoming || Platform.OS === "web" || over) return;
    Vibration.vibrate([0, 700, 900], true);
    return () => Vibration.cancel();
  }, [incoming, over]);

  useEffect(() => {
    if (status !== "active" || linked !== "no" || over) return;
    const t = setTimeout(() => finish(tr("Không nối được cuộc gọi"), true), CONNECT_MS);
    return () => clearTimeout(t);
  }, [status, linked, over, finish]);
  useEffect(() => {
    if (linked === "no" || over) return;
    const t = setInterval(() => setSec((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, [linked === "no", over]);

  useEffect(() => {
    if (over || (Platform.OS !== "web" && !requireOptionalNativeModule("ExpoKeepAwake"))) return;
    const awake = require("expo-keep-awake") as typeof import("expo-keep-awake");
    awake.activateKeepAwakeAsync(KEEP).catch(() => undefined);
    return () => { awake.deactivateKeepAwake(KEEP).catch(() => undefined); };
  }, [over]);

  const retry = !!over && !!target.phone && sec === 0 && call?.end_reason !== "cancelled";
  useEffect(() => {
    if (!over || retry) return;
    const t = setTimeout(reset, 2200);
    return () => clearTimeout(t);
  }, [over, retry]);

  async function accept() {
    if (!id) return;
    try {
      const next = await a.post<CallState>(`/calls/${id}/answer`);
      if (!useCall.getState().over) useCall.setState({ call: next });
    } catch (e) {
      finish((e as Error).message);
    }
  }
  function hangUp() {
    if (retry || !call) return reset();
    finish(incoming ? tr("Đã từ chối") : tr("Cuộc gọi đã kết thúc"));
    if (sec === 0) reset();
  }

  const line = over ?? (linked === "lost" ? tr("Mạng yếu, đang nối lại…")
    : linked === "yes" ? clock(sec)
    : status === "active" ? tr("Đang nối máy…")
    : incoming ? (video ? tr("Đang gọi video cho bạn. Chuẩn bị sẵn CCCD và bằng lái bản gốc.") : tr("Đang gọi cho bạn"))
    : call ? tr("Đang đổ chuông…") : tr("Đang gọi…"));

  return (
    <>
      <CallEngine ref={engine} onEvent={onEvent} show={video && status === "active" && !over} />
      <Overlay small={small && !over}>
        {small && !over
          ? <SmallBar name={target.name} line={line} onPress={() => useCall.setState({ small: false })} />
          : (
            <CallScreen name={target.name ?? call?.peer_name ?? null} line={line} clear={video && status === "active" && !over} canShrink={!incoming && !over && !video} onShrink={() => useCall.setState({ small: true })}>
              {retry ? (
                <>
                  <Round icon="x" label={tr("Đóng")} bg="rgba(255,255,255,0.16)" onPress={reset} />
                  <Round icon="phone" label={tr("Gọi số điện thoại")} bg="rgba(255,255,255,0.16)" onPress={() => { const p = target.phone; reset(); Linking.openURL(`tel:${p}`).catch(() => undefined); }} />
                  <Round icon="rotate-ccw" label={tr("Gọi lại")} bg={GREEN} onPress={() => { reset(); startCall({ ...target }); }} />
                </>
              ) : over ? null : incoming ? (
                <>
                  <Round icon="phone-down" label={tr("Từ chối")} bg={RED} onPress={hangUp} />
                  <Round icon="phone" label={tr("Nghe máy")} bg={GREEN} onPress={accept} />
                </>
              ) : (
                <>
                  <Round icon={muted ? "mic-off" : "mic"} label={muted ? tr("Bật tiếng") : tr("Tắt tiếng")} bg={muted ? "#FFFFFF" : "rgba(255,255,255,0.16)"} fg={muted ? BLUE : "#FFFFFF"} onPress={() => setMuted((v) => !v)} />
                  {video ? <Round icon="camera" label={tr("Đổi camera")} bg="rgba(255,255,255,0.16)" onPress={() => engine.current?.send({ t: "flip" })} /> : null}
                  <Round icon="phone-down" label={tr("Gác máy")} bg={RED} onPress={hangUp} />
                </>
              )}
            </CallScreen>
          )}
      </Overlay>
    </>
  );
}

const FullWindow: ComponentType<{ children: ReactNode }> | null =
  Platform.OS === "ios" ? (require("react-native-screens") as { FullWindowOverlay: ComponentType<{ children: ReactNode }> }).FullWindowOverlay : null;
function Overlay({ small, children }: { small: boolean; children: ReactNode }) {
  const area: ViewStyle = { position: "absolute", top: 0, left: 0, right: 0, ...(small ? null : { bottom: 0 }), zIndex: 50, elevation: 50 };
  const body = <View pointerEvents="box-none" style={area}>{children}</View>;
  return FullWindow ? <FullWindow>{body}</FullWindow> : body;
}

function CallScreen({ name, line, clear, canShrink, onShrink, children }: { name: string | null; line: string; clear: boolean; canShrink: boolean; onShrink: () => void; children: ReactNode }) {
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();
  const who = name ?? "GoAn";
  const sky = useSky();
  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => { if (canShrink) onShrink(); return true; });
    return () => sub.remove();
  }, [canShrink, onShrink]);
  if (clear) return (
    <View accessibilityViewIsModal style={{ flex: 1, paddingTop: insets.top, justifyContent: "space-between" }}>
      <View style={{ alignSelf: "flex-start", margin: 16, paddingHorizontal: 14, paddingVertical: 8, borderRadius: 18, backgroundColor: SHADE, flexDirection: "row", gap: 10 }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 15, color: "#FFFFFF" }}>{who}</Text>
        <Text accessibilityLiveRegion="polite" style={{ fontFamily: font.regular, fontSize: 15, color: "#FFFFFF", fontVariant: ["tabular-nums"] }}>{line}</Text>
      </View>
      <View style={{ backgroundColor: SHADE, paddingTop: 20, paddingBottom: 16 + insets.bottom, paddingHorizontal: 16, flexDirection: "row", justifyContent: "space-evenly" }}>{children}</View>
    </View>
  );
  return (
    <View accessibilityViewIsModal style={{ flex: 1, backgroundColor: sky.bg, paddingTop: insets.top }}>
      <View style={{ height: 52, justifyContent: "center", paddingHorizontal: 12 }}>
        {canShrink ? (
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Thu nhỏ cuộc gọi")} onPress={() => { tap(); onShrink(); }} style={{ width: 44, height: 44, alignItems: "center", justifyContent: "center" }}>
            <Icon name="chevron-down" size={26} color={sky.ink} />
          </Pressable>
        ) : null}
      </View>
      <View style={{ flex: 1, alignItems: "center", justifyContent: "center", gap: 10, paddingHorizontal: 28, zIndex: 1 }}>
        <View style={{ width: 104, height: 104, borderRadius: 52, backgroundColor: "#FFFFFF", alignItems: "center", justifyContent: "center", marginBottom: 8 }}>
          <Text allowFontScaling={false} style={{ fontFamily: font.bold, fontSize: 40, letterSpacing: -1, color: BLUE }}>
            {who.trim().split(/\s+/).slice(-2).map((w) => w[0]?.toUpperCase() ?? "").join("")}
          </Text>
        </View>
        <Text numberOfLines={2} style={{ fontFamily: font.bold, fontSize: 25, lineHeight: 33, letterSpacing: -0.6, textAlign: "center", color: sky.ink }}>{who}</Text>
        <Text accessibilityLiveRegion="polite" style={{ fontFamily: font.regular, fontSize: 17, lineHeight: 23, textAlign: "center", color: sky.ink, opacity: 0.85, fontVariant: ["tabular-nums"] }}>{line}</Text>
      </View>
      <RoadScene width={width} sky={sky} />
      <View style={{ backgroundColor: DEEP, minHeight: 158 + insets.bottom, paddingTop: 26, paddingBottom: 20 + insets.bottom, paddingHorizontal: 16, flexDirection: "row", justifyContent: "space-evenly" }}>{children}</View>
    </View>
  );
}

function Round({ icon, label, bg, fg = "#FFFFFF", onPress }: { icon: IconName; label: string; bg: string; fg?: string; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={() => { tap(); onPress(); }} style={({ pressed }) => ({ alignItems: "center", gap: 9, width: 104, opacity: pressed ? 0.75 : 1 })}>
      <View style={{ width: 68, height: 68, borderRadius: 34, backgroundColor: bg, alignItems: "center", justifyContent: "center" }}><Icon name={icon} size={29} color={fg} mono /></View>
      <Text numberOfLines={2} style={{ fontFamily: font.medium, fontSize: 14, lineHeight: 18, textAlign: "center", color: "#FFFFFF" }}>{label}</Text>
    </Pressable>
  );
}

function SmallBar({ name, line, onPress }: { name: string | null; line: string; onPress: () => void }) {
  const insets = useSafeAreaInsets();
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={tr("Mở lại cuộc gọi")} onPress={() => { tap(); onPress(); }}
      style={{ backgroundColor: GREEN, paddingTop: insets.top + 6, paddingBottom: 10, paddingHorizontal: 18, flexDirection: "row", alignItems: "center", gap: 10 }}>
      <Icon name="phone" size={18} color="#FFFFFF" mono />
      <Text numberOfLines={1} style={{ flex: 1, fontFamily: font.semibold, fontSize: 15, color: "#FFFFFF" }}>{name ?? tr("Đang trong cuộc gọi")}</Text>
      <Text style={{ fontFamily: font.semibold, fontSize: 15, color: "#FFFFFF", fontVariant: ["tabular-nums"] }}>{line}</Text>
    </Pressable>
  );
}
