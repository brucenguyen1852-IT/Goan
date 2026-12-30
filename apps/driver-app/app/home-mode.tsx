import { useCallback, useEffect, useState } from "react";
import { Modal, Pressable, Text, View } from "react-native";
import { sharpen, preciseFix, type FoundPlace, type PlaceHint, CITY_CENTER, PointPicker, Field, Note, Screen, Section, color, font, searchPlaces, tap, type, tr, Icon } from "@goan/mobile";
import { api } from "@/api";

interface HomeMode { home_lat: number | null; home_lng: number | null; home_address: string | null; radius_km: number | null; uses_today: number; uses_left: number; radii_km: number[] }
type Hit = { lat: number; lng: number; name: string; address: string };

export default function HomeModeScreen() {
  const [m, setM] = useState<HomeMode | null>(null);
  const [pick, setPick] = useState(3);
  const [mapOpen, setMapOpen] = useState(false);
  const [finding, setFinding] = useState(false);
  const [spot, setSpot] = useState<{ at: { lat: number; lng: number }; known: FoundPlace | null } | null>(null);
  const openMap = (s: typeof spot) => { setSpot(s); setMapOpen(true); };
  const [editing, setEditing] = useState(false);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<PlaceHint[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => api.get<HomeMode>("/drivers/me/home-mode").then((r) => { setM(r); if (r.radius_km) setPick(r.radius_km); setEditing(r.home_lat == null); }).catch((e: Error) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (q.trim().length < 2) return setHits([]);
    let stale = false;
    const t = setTimeout(() => searchPlaces(api, q.trim(), CITY_CENTER).then((r) => { if (!stale) setHits(r); }).catch(() => { if (!stale) setHits([]); }), 250);
    return () => { stale = true; clearTimeout(t); };
  }, [q]);

  async function saveHome(h: Hit) {
    setError(null);
    try {
      setM(await api.put<HomeMode>("/drivers/me/home", { lat: h.lat, lng: h.lng, address: h.address || h.name }));
      setEditing(false); setQ(""); tap("success");
    } catch (e) { setError((e as Error).message); }
  }
  async function useHere() {
    setFinding(true);
    const fix = await preciseFix().catch(() => null);
    setFinding(false);
    if (!fix) return setError(tr("Cần quyền vị trí."));
    openMap({ at: fix, known: null });
  }
  async function toggle(on: boolean, radius = pick) {
    setBusy(true); setError(null);
    try { setM(await api.post<HomeMode>("/drivers/me/home-mode", { radius_km: on ? radius : null })); tap(on ? "success" : "light"); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  const on = !!m?.radius_km;
  async function open(h: PlaceHint) {
    setError(null);
    try {
      const p = await sharpen(api, h);
      openMap({ at: p, known: p });
    } catch (e) { setError((e as Error).message); }
  }

  return (
    <Screen back canvas>
      <Text accessibilityRole="header" style={type.display}>{tr("Về nhà")}</Text>
      <Text style={type.body}>{tr("Chỉ nhận cuốc có điểm đến gần nhà bạn. Chở khách xong là tới nhà, không phải tự bắt xe về.")}</Text>
      <Section title={tr("Địa chỉ nhà")}>
        {m?.home_address && !editing ? (
          <View style={{ flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12 }}>
            <Icon name="home" size={18} color={color.primaryDeep} />
            <Text style={[type.bodyStrong, { flex: 1 }]}>{m.home_address}</Text>
            <Pressable accessibilityRole="button" hitSlop={8} onPress={() => setEditing(true)}><Text style={{ fontFamily: font.semibold, color: color.primaryDeep }}>{tr("Sửa")}</Text></Pressable>
          </View>
        ) : (
          <View style={{ paddingVertical: 12, gap: 10 }}>
            <Field label={tr("Tìm địa chỉ nhà")} value={q} onChangeText={setQ} placeholder={tr("Số nhà, tên đường")} />
            {hits.slice(0, 4).map((h) => (
              <Pressable key={h.place_id ?? `${h.lat},${h.lng}`} accessibilityRole="button" onPress={() => open(h)} style={{ paddingVertical: 8 }}>
                <Text style={type.bodyStrong}>{h.name}</Text><Text style={type.caption}>{h.address}</Text>
              </Pressable>
            ))}
            <Pressable accessibilityRole="button" onPress={useHere} style={{ flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 6 }}>
              <Icon name="crosshair" size={16} color={color.primaryDeep} /><Text style={{ fontFamily: font.semibold, color: color.primaryDeep }}>{finding ? tr("Đang định vị…") : tr("Dùng vị trí hiện tại làm nhà")}</Text>
            </Pressable>
            <Pressable accessibilityRole="button" onPress={() => openMap(null)} style={{ flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 6 }}>
              <Icon name="map-pin" size={16} color={color.primaryDeep} /><Text style={{ fontFamily: font.semibold, color: color.primaryDeep }}>{tr("Chọn trên bản đồ")}</Text>
            </Pressable>
          </View>
        )}
      </Section>
      <Section title={tr("Điểm đến cách nhà không quá")} style={{ backgroundColor: "transparent", borderWidth: 0, paddingHorizontal: 0, flexDirection: "row", gap: 8 }}>
        {(m?.radii_km ?? [2, 3, 5]).map((r) => (
          <Pressable key={r} accessibilityRole="button" accessibilityState={{ selected: pick === r }} onPress={() => { tap(); setPick(r); if (on) toggle(true, r); }}
            style={{ flex: 1, height: 48, borderRadius: 12, alignItems: "center", justifyContent: "center", backgroundColor: pick === r ? color.ink : color.paper, borderWidth: pick === r ? 0 : 1, borderColor: color.disabled }}>
            <Text style={{ fontFamily: font.bold, fontSize: 17, color: pick === r ? color.paper : color.text }}>{r} km</Text>
          </Pressable>
        ))}
      </Section>
      <Text style={type.caption}>{tr("Dùng tối đa 2 lần mỗi ngày. Nhận được một cuốc về hướng nhà thì chế độ tự tắt.")}</Text>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Pressable accessibilityRole="switch" accessibilityState={{ checked: on, disabled: busy || !m?.home_lat }} disabled={busy || !m?.home_lat} onPress={() => toggle(!on)}
        style={{ backgroundColor: color.paper, borderRadius: 14, padding: 16, flexDirection: "row", alignItems: "center", gap: 14, opacity: m?.home_lat ? 1 : 0.5 }}>
        <View style={{ flex: 1 }}>
          <Text style={type.title}>{on ? tr("Đang bật chế độ về nhà") : tr("Bật chế độ về nhà")}</Text>
          <Text style={type.caption}>{tr("Còn")} {m?.uses_left ?? 0} {tr("lần dùng hôm nay")}</Text>
        </View>
        <View style={{ width: 52, height: 30, borderRadius: 15, backgroundColor: on ? color.primary : color.border, padding: 3, alignItems: on ? "flex-end" : "flex-start" }}>
          <View style={{ width: 24, height: 24, borderRadius: 12, backgroundColor: color.paper }} />
        </View>
      </Pressable>
      <Modal visible={mapOpen} animationType="slide" onRequestClose={() => setMapOpen(false)}>
        <PointPicker api={api} known={spot?.known} kind="dropoff" title={tr("Nhà bạn ở đâu?")} confirm={tr("Lưu địa chỉ nhà")} start={spot ? { lat: spot.at.lat, lng: spot.at.lng } : m?.home_lat != null && m.home_lng != null ? { lat: m.home_lat, lng: m.home_lng } : CITY_CENTER} onBack={() => setMapOpen(false)}
          onPick={async (p) => { await saveHome({ ...p, address: [p.name, p.address].filter((x, i, l) => x && l.indexOf(x) === i).join(", ") }); setMapOpen(false); }} />
      </Modal>
    </Screen>
  );
}
