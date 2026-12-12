import { Feather } from "@expo/vector-icons";
import * as Location from "expo-location";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import { Empty, Field, H1, Row, Screen, formatKm, haversineKm, type } from "@goan/mobile";
import { useRider, type Place } from "@/store";

/**
 * Tìm điểm đến bằng geocoder của hệ điều hành (expo-location). Khi có Goong/Mapbox Places
 * thì thay `geocode()` — phần còn lại giữ nguyên.
 */
async function geocode(q: string): Promise<Place[]> {
  const hits = await Location.geocodeAsync(`${q}, Việt Nam`);
  const out: Place[] = [];
  for (const h of hits.slice(0, 5)) {
    const [a] = await Location.reverseGeocodeAsync({ latitude: h.latitude, longitude: h.longitude }).catch(() => []);
    out.push({ lat: h.latitude, lng: h.longitude, name: a?.name || q, address: a ? [a.street, a.district, a.city].filter(Boolean).join(", ") : q });
  }
  return out;
}

export default function Search() {
  const router = useRouter();
  const { pickup, recent, home, setDraft, rememberDropoff } = useRider();
  const [q, setQ] = useState("");
  const [results, setResults] = useState<Place[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (q.trim().length < 3) return setResults([]);
    const t = setTimeout(async () => {
      setBusy(true);
      try {
        setResults(await geocode(q.trim()));
      } catch {
        setResults([]);
      } finally {
        setBusy(false);
      }
    }, 400);
    return () => clearTimeout(t);
  }, [q]);

  const list = q.trim().length >= 3 ? results : [home, ...recent].filter((p): p is Place => !!p);

  async function pick(p: Place) {
    setDraft({ dropoff: p });
    await rememberDropoff(p);
    router.replace("/quote");
  }

  return (
    <Screen>
      <H1>Về đâu?</H1>
      <Field label="Tìm địa chỉ" placeholder="Số nhà, tên đường, toà nhà" value={q} onChangeText={setQ} autoFocus returnKeyType="search" />
      <View>
        {list.map((p, i) => (
          <Row key={`${p.lat},${p.lng}`} title={p.name} subtitle={p.address} icon={<Feather name="map-pin" size={20} />} right={pickup ? <Text style={type.caption}>{formatKm(haversineKm(pickup, p))}</Text> : null} onPress={() => pick(p)} last={i === list.length - 1} />
        ))}
        {!list.length ? <Empty title={busy ? "Đang tìm…" : q.trim().length >= 3 ? "Không tìm thấy địa chỉ này. Thử ghi rõ quận hoặc thành phố." : "Gõ ít nhất 3 ký tự để tìm."} /> : null}
      </View>
    </Screen>
  );
}
