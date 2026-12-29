import { useCallback, useEffect, useState } from "react";
import { Alert, Linking, Modal, Pressable, Share, Text, View } from "react-native";
import QRCode from "react-native-qrcode-svg";
import { sharpen, preciseFix, type FoundPlace, type PlaceHint, BottomSheet, Button, CITY_CENTER, Card, Empty, Field, H1, Icon, Note, P, PointPicker, Screen, color, font, searchPlaces, tap, tr, type, uuid, type IconName, type QrPoint } from "@goan/mobile";
import { api } from "@/api";

type Hit = { lat: number; lng: number; name: string; address: string };
type Kind = QrPoint["type"];

export default function QrPoints() {
  const [list, setList] = useState<QrPoint[] | null>(null);
  const [big, setBig] = useState<QrPoint | null>(null);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => { api.get<QrPoint[]>("/drivers/me/qr-points").then(setList).catch((e: Error) => { setError(e.message); setList((l) => l ?? []); }); }, []);
  useEffect(load, [load]);
  const bonus = Number(list?.[0]?.bonus_percent ?? 0);

  const share = (p: QrPoint) => Share.share({ message: tr("Mã QR GoAn của {0}. Mở để in và dán cho khách quét:\n{1}", p.name, p.print_url) }).catch(() => undefined);
  const remove = (p: QrPoint) => Alert.alert(tr("Ngừng mã của {0}?", p.name), tr("Tờ đã in sẽ hết dùng được. Các chuyến đã chạy vẫn còn trong lịch sử."), [
    { text: tr("Giữ lại"), style: "cancel" },
    { text: tr("Ngừng mã"), style: "destructive", onPress: async () => {
      try { await api.del(`/drivers/me/qr-points/${p.id}`); setBig(null); load(); } catch (e) { setBig(null); setError((e as Error).message); }
    } },
  ]);

  if (adding) return <AddPoint onBack={() => setAdding(false)} onDone={(p) => { setAdding(false); setBig(p); load(); }} />;
  return (
    <Screen back footer={<Button title={tr("Tạo mã cho quán, gara")} onPress={() => { tap(); setAdding(true); }} />}>
      <H1>{tr("Mã QR cho quán, gara")}</H1>
      <P>{tr("Đưa mã cho quán quen, gara quen. Khách quét là đặt được xe ngay tại đó. Bạn đang bật nhận chuyến và ở gần thì được mời trước người khác 20 giây.")}</P>
      {bonus > 0 ? <Note>{tr("Mỗi chuyến xong qua mã của bạn, bạn được thưởng {0}% cước, kể cả khi người khác chạy.", String(bonus).replace(".", ","))}</Note> : null}
      <P muted>{tr("Khách và quán đã dùng mã thì đặt tiếp trong app: khách quen bấm Gọi lại là bạn được mời trước. Rủ họ đi riêng là vi phạm, xác nhận rồi thì mất quyền mời trước 90 ngày.")}</P>
      {error ? <Note tone="danger">{error}</Note> : null}
      {list?.map((p) => (
        <Pressable key={p.id} accessibilityRole="button" accessibilityLabel={tr("Mở mã của {0}", p.name)} onPress={() => { tap(); setBig(p); }}>
          <Card style={{ flexDirection: "row", gap: 14, alignItems: "center" }}>
            <View style={{ padding: 6, borderRadius: 12, backgroundColor: "#FFFFFF" }}><QRCode value={p.url} size={66} /></View>
            <View style={{ flex: 1, gap: 2 }}>
              <Text numberOfLines={1} style={type.title}>{p.name}</Text>
              <Text numberOfLines={1} style={type.caption}>{p.address}</Text>
              <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.primaryDeep }}>{tr("{0} lượt quét, {1} chuyến", p.scans, p.trips)}</Text>
            </View>
            <Icon name="chevron-right" size={18} color={color.muted} />
          </Card>
        </Pressable>
      ))}
      {list && !list.length && !error ? <Empty illo="shield" title={tr("Chưa có mã nào. Bắt đầu với quán bạn hay đứng chờ khách.")} /> : null}
      <BottomSheet open={!!big} onClose={() => setBig(null)} title={big?.name ?? ""} note={big?.address ?? undefined}>
        {big ? (
          <>
            <View style={{ alignSelf: "center", padding: 14, borderRadius: 20, backgroundColor: "#FFFFFF" }}><QRCode value={big.url} size={216} ecl="Q" /></View>
            <P muted>{tr("Cho khách quét trực tiếp, hoặc mở tờ in khổ A6 để dán ở quầy.")}</P>
            <Button title={tr("Mở tờ in")} onPress={() => Linking.openURL(big.print_url).catch(() => undefined)} />
            <Button variant="secondary" title={tr("Gửi cho chủ quán")} onPress={() => share(big)} />
            <Button variant="danger" title={tr("Ngừng mã này")} onPress={() => remove(big)} />
          </>
        ) : null}
      </BottomSheet>
    </Screen>
  );
}

function AddPoint({ onBack, onDone }: { onBack: () => void; onDone: (p: QrPoint) => void }) {
  const [kind, setKind] = useState<Kind>("restaurant");
  const [name, setName] = useState("");
  const [place, setPlace] = useState<Hit | null>(null);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<PlaceHint[]>([]);
  const [mapOpen, setMapOpen] = useState(false);
  const [finding, setFinding] = useState(false);
  const [spot, setSpot] = useState<{ at: { lat: number; lng: number }; known: FoundPlace | null } | null>(null);
  const openMap = (s: typeof spot) => { setSpot(s); setMapOpen(true); };
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [idem] = useState(uuid);
  useEffect(() => {
    if (q.trim().length < 2) return setHits([]);
    let stale = false;
    const t = setTimeout(() => searchPlaces(api, q.trim(), CITY_CENTER).then((r) => { if (!stale) setHits(r); }).catch(() => { if (!stale) setHits([]); }), 250);
    return () => { stale = true; clearTimeout(t); };
  }, [q]);

  const choose = (h: Hit) => { tap(); setPlace(h); setQ(""); setHits([]); setError(null); if (!name.trim() && h.name !== h.address) setName(h.name.slice(0, 80)); };
  async function here() {
    setError(null);
    setFinding(true);
    const fix = await preciseFix().catch(() => null);
    setFinding(false);
    if (!fix) return setError(tr("Chưa lấy được vị trí. Thử lại hoặc chọn trên bản đồ."));
    openMap({ at: fix, known: null });
  }
  async function create() {
    if (name.trim().length < 2) return setError(tr("Nhập tên quán hoặc gara."));
    if (!place) return setError(tr("Chọn vị trí của quán."));
    setBusy(true);
    setError(null);
    try {
      const p = await api.post<QrPoint>("/drivers/me/qr-points", { type: kind, name: name.trim().slice(0, 80), address: (place.address || place.name).slice(0, 255), lat: place.lat, lng: place.lng }, { idempotent: idem });
      tap("success");
      onDone(p);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const way = (icon: IconName, label: string, onPress: () => void) => (
    <Pressable accessibilityRole="button" onPress={onPress} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 10, minHeight: 44, opacity: pressed ? 0.6 : 1 })}>
      <Icon name={icon} size={22} /><Text style={{ fontFamily: font.semibold, fontSize: 15.5, color: color.primaryDeep }}>{label}</Text>
    </Pressable>
  );
  async function open(h: PlaceHint) {
    setError(null);
    try {
      const p = await sharpen(api, h);
      if (!name.trim() && p.level === "exact" && !/^K?\d/.test(p.name)) setName(p.name.slice(0, 80));
      openMap({ at: p, known: p });
    } catch (e) { setError((e as Error).message); }
  }

  return (
    <Screen footer={<><Button title={tr("Tạo mã QR")} loading={busy} onPress={create} /><Button variant="secondary" title={tr("Quay lại")} onPress={onBack} /></>}>
      <H1>{tr("Mã mới")}</H1>
      <View accessibilityRole="radiogroup" style={{ flexDirection: "row", gap: 10 }}>
        {([["restaurant", tr("Quán ăn, quán nhậu"), "home"], ["garage", tr("Gara, đăng kiểm"), "car"]] as [Kind, string, IconName][]).map(([k, label, icon]) => (
          <Pressable key={k} accessibilityRole="radio" accessibilityState={{ checked: kind === k }} onPress={() => { tap(); setKind(k); }}
            style={{ flex: 1, borderRadius: 18, borderWidth: 2, borderColor: kind === k ? color.primaryDeep : color.border, backgroundColor: color.paper, padding: 14, gap: 8 }}>
            <Icon name={icon} size={30} /><Text style={type.bodyStrong}>{label}</Text>
          </Pressable>
        ))}
      </View>
      <P muted>{kind === "garage" ? tr("Khách quét ở gara để nhờ tài xế đưa xe tới làm rồi trả về nhà.") : tr("Khách quét ở quán để gọi tài xế tới lái xe đưa về nhà.")}</P>
      <Field label={kind === "garage" ? tr("Tên gara") : tr("Tên quán")} value={name} onChangeText={setName} maxLength={80} />
      {place ? (
        <Card style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
          <Icon name="map-pin" size={24} />
          <Text style={[type.bodyStrong, { flex: 1 }]}>{place.address || place.name}</Text>
          <Pressable accessibilityRole="button" hitSlop={8} onPress={() => setPlace(null)}><Text style={{ fontFamily: font.semibold, color: color.primaryDeep }}>{tr("Đổi")}</Text></Pressable>
        </Card>
      ) : (
        <View style={{ gap: 6 }}>
          <Field label={tr("Địa chỉ")} value={q} onChangeText={setQ} placeholder={tr("Tên quán, số nhà, tên đường")} />
          {hits.slice(0, 4).map((h) => (
            <Pressable key={h.place_id ?? `${h.lat},${h.lng}`} accessibilityRole="button" onPress={() => open(h)} style={{ paddingVertical: 8 }}>
              <Text style={type.bodyStrong}>{h.name}</Text><Text style={type.caption}>{h.address}</Text>
            </Pressable>
          ))}
          {way("crosshair", finding ? tr("Đang định vị…") : tr("Tôi đang đứng tại đây"), here)}
          {way("map-pin", tr("Chọn trên bản đồ"), () => openMap(null))}
        </View>
      )}
      {error ? <Note tone="danger">{error}</Note> : null}
      <Modal visible={mapOpen} animationType="slide" onRequestClose={() => setMapOpen(false)}>
        <PointPicker api={api} known={spot?.known} kind="pickup" title={kind === "garage" ? tr("Gara ở đâu?") : tr("Quán ở đâu?")} confirm={tr("Chọn chỗ này")} start={spot ? { lat: spot.at.lat, lng: spot.at.lng } : CITY_CENTER} onBack={() => setMapOpen(false)}
          onPick={async (p) => { choose({ lat: p.lat, lng: p.lng, name: "", address: [p.name, p.address].filter((x, i, l) => x && l.indexOf(x) === i).join(", ") }); setMapOpen(false); }} />
      </Modal>
    </Screen>
  );
}
