import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, Text, TextInput, View } from "react-native";
import { api } from "@/api";
import { sharpen, type PlaceHint, CITY_CENTER, DEMO, DEMO_START, Empty, Note, Screen, color, font, formatKm, haversineKm, searchPlaces, type, tr, Icon } from "@goan/mobile";
import { onward, useSavePlace } from "@/saving";
import { useRider, type Place } from "@/store";

export default function Search() {
  const router = useRouter();
  const { k, go, id, q: typed, next } = useLocalSearchParams<{ k?: string; id?: string; go?: string; q?: string; next?: string }>();
  const carry = { ...(go ? { go } : {}), ...(id ? { id } : {}), ...(next ? { next } : {}) };
  const forPickup = k === "pickup";
  const forErrand = k === "errand";
  const forEnd = k === "end";
  const saving = k === "home" || k === "work" || k === "other" ? k : null;
  const { pickup, recent, home, work, favorites, setDraft, rememberDropoff } = useRider();
  const savePlace = useSavePlace();
  const origin = pickup ?? (DEMO ? DEMO_START : CITY_CENTER);
  const [q, setQ] = useState(typed ?? "");
  const [results, setResults] = useState<PlaceHint[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [opening, setOpening] = useState(false);

  useEffect(() => {
    if (q.trim().length < 2) {
      setResults([]);
      setBusy(false);
      return;
    }
    let stale = false;
    setBusy(true);
    const t = setTimeout(async () => {
      setError(null);
      try {
        const found = await searchPlaces(api, q.trim(), origin);
        if (!stale) setResults(found);
      } catch (e) {
        if (!stale) setError((e as Error).message);
      } finally {
        if (!stale) setBusy(false);
      }
    }, 250);
    return () => { stale = true; clearTimeout(t); };
  }, [q, origin.lat, origin.lng]);

  const searching = q.trim().length >= 2;
  const list: PlaceHint[] = searching ? results : (saving ? recent : [home, work, ...favorites, ...recent]).filter((p): p is Place => !!p);

  async function pick(h: PlaceHint) {
    if (opening) return;
    setOpening(true);
    setError(null);
    try {
      const p = await sharpen(api, h);
      if (p.level && (forPickup || saving || p.level !== "exact")) {
        const { lat, lng, name, address, level } = p;
        return router.replace({ pathname: "/pick-point", params: { k: k ?? "dropoff", ...carry, lat: String(lat), lng: String(lng), name, address, level, q } });
      }
      await take(p);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setOpening(false);
    }
  }

  async function take({ lat, lng, name, address }: Place) {
    const p: Place = { lat, lng, name, address };
    const then = onward(next);
    if (saving) return savePlace(saving, p, { id, go, next });
    if (forPickup) {
      setDraft({ pickup: p, partnerToken: null });
      return then ? router.replace(then) : router.back();
    }
    if (forErrand) {
      setDraft({ errandStop: p, garageToken: null });
      return then ? router.replace(then) : router.back();
    }
    if (forEnd) {
      setDraft({ hireEnd: p });
      router.back();
      return;
    }
    setDraft({ dropoff: p });
    await rememberDropoff(p);
    router.replace("/quote");
  }

  const km = (h: PlaceHint) => (h.lat !== null && h.lng !== null ? formatKm(haversineKm(origin, { lat: h.lat, lng: h.lng })) : h.distance_m ? formatKm(h.distance_m / 1000) : "");

  return (
    <Screen back title={saving === "home" ? tr("Địa chỉ nhà") : saving === "work" ? tr("Địa chỉ công ty") : saving === "other" ? (id ? tr("Đổi vị trí") : tr("Thêm địa chỉ quen")) : forPickup ? tr("Đón ở đâu?") : forErrand ? tr("Đưa xe tới đâu?") : forEnd ? tr("Kết thúc ở đâu?") : tr("Về đâu?")}>
      <View style={{ height: 54, borderRadius: 16, backgroundColor: color.paper, borderWidth: 1.5, borderColor: color.primary, flexDirection: "row", alignItems: "center", gap: 10, paddingLeft: 14 }}>
        <Icon name="search" size={20} />
        <TextInput accessibilityLabel={tr("Tìm địa chỉ")} placeholderTextColor={color.hint} style={{ flex: 1, height: 51, fontFamily: font.regular, fontSize: 17, color: color.text }} placeholder={forErrand ? tr("Tên gara, trạm đăng kiểm, trạm sạc") : tr("Số nhà, tên đường, quán, toà nhà")} value={q} onChangeText={setQ} autoFocus returnKeyType="search" />
        {q ? <Pressable accessibilityRole="button" accessibilityLabel={tr("Xoá chữ đã gõ")} onPress={() => setQ("")} style={{ width: 44, height: 51, alignItems: "center", justifyContent: "center" }}><Icon name="x" size={18} color={color.muted} /></Pressable> : null}
      </View>
      <Pressable accessibilityRole="button" onPress={() => router.replace({ pathname: "/pick-point", params: { k: k ?? "dropoff", ...carry } })} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 44, paddingHorizontal: 14, opacity: pressed ? 0.6 : 1 })}>
        <Icon name="map-pin" size={20} />
        <Text style={[type.bodyStrong, { flex: 1, color: color.primaryDeep }]}>{tr("Chọn trên bản đồ")}</Text>
      </Pressable>
      {error ? <Note tone="danger">{error}</Note> : null}
      {list.length ? (
        <View>
          {list.map((p, i) => (
            <Pressable key={`${p.place_id ?? `${p.lat},${p.lng}`},${i}`} accessibilityRole="button" onPress={() => pick(p)} style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 62, paddingHorizontal: 14, borderTopWidth: i ? 1 : 0, borderTopColor: color.line, opacity: pressed ? 0.6 : 1 })}>
              <Icon name={searching ? "map-pin" : (p as Place).icon ?? (p === home ? "home" : p === work ? "briefcase" : favorites.includes(p as Place) ? "map-pin" : "clock")} size={20} />
              <View style={{ flex: 1, paddingVertical: 8 }}>
                <Text numberOfLines={1} style={type.bodyStrong}>{p.name}</Text>
                <Text numberOfLines={1} style={type.caption}>{p.address}</Text>
              </View>
              {!forPickup && !saving && km(p) ? <Text style={type.caption}>{km(p)}</Text> : null}
            </Pressable>
          ))}
          {searching && list.some((p) => p.place_id) ? <Text style={[type.caption, { fontSize: 12, textAlign: "right", paddingTop: 8 }]}>Google Maps</Text> : null}
        </View>
      ) : searching ? <Empty title={busy ? tr("Đang tìm…") : tr("Không tìm thấy. Thử thêm tên quận hoặc thành phố.")} /> : null}
    </Screen>
  );
}
