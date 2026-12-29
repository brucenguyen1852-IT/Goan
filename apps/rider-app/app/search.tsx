import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Text } from "react-native";
import { api } from "@/api";
import { sharpen, type PlaceHint, CITY_CENTER, DEMO, DEMO_START, Empty, Field, H1, Note, Row, Screen, Section, color, formatKm, haversineKm, searchPlaces, type, tr, Icon } from "@goan/mobile";
import { useRider, type Place } from "@/store";

export default function Search() {
  const router = useRouter();
  const { k, go, q: typed } = useLocalSearchParams<{ k?: string; go?: string; q?: string }>();
  const forPickup = k === "pickup";
  const forErrand = k === "errand";
  const saving = k === "home" || k === "work" || k === "other" ? k : null;
  const { pickup, recent, home, work, favorites, setDraft, rememberDropoff, savePlace } = useRider();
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

  const list: PlaceHint[] = q.trim().length >= 2 ? results : (saving ? recent : [home, work, ...favorites, ...recent]).filter((p): p is Place => !!p);

  async function pick(h: PlaceHint) {
    if (opening) return;
    setOpening(true);
    setError(null);
    try {
      const p = await sharpen(api, h);
      if (p.level && (forPickup || saving || p.level !== "exact")) {
        const { lat, lng, name, address, level } = p;
        return router.replace({ pathname: "/pick-point", params: { k: k ?? "dropoff", ...(go ? { go } : {}), lat: String(lat), lng: String(lng), name, address, level, q } });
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
    if (saving) {
      await savePlace(saving, p);
      if (go) {
        setDraft({ dropoff: p, scheduledAt: null, forOther: false, again: null });
        return router.replace("/quote");
      }
      router.canGoBack() ? router.back() : router.replace("/account");
      return;
    }
    if (forPickup) {
      setDraft({ pickup: p, partnerToken: null });
      router.back();
      return;
    }
    if (forErrand) {
      setDraft({ errandStop: p, garageToken: null });
      router.back();
      return;
    }
    setDraft({ dropoff: p });
    await rememberDropoff(p);
    router.replace("/quote");
  }

  const km = (h: PlaceHint) => (h.lat !== null && h.lng !== null ? formatKm(haversineKm(origin, { lat: h.lat, lng: h.lng })) : h.distance_m ? formatKm(h.distance_m / 1000) : "");

  return (
    <Screen back>
      <H1>{saving === "home" ? tr("Địa chỉ nhà") : saving === "work" ? tr("Địa chỉ công ty") : saving === "other" ? tr("Thêm địa chỉ quen") : forPickup ? tr("Đón ở đâu?") : forErrand ? tr("Đưa xe tới đâu?") : tr("Về đâu?")}</H1>
      <Field label={tr("Tìm địa chỉ")} placeholder={forErrand ? tr("Tên gara, trạm đăng kiểm, trạm sạc") : tr("Số nhà, tên đường, quán, toà nhà")} value={q} onChangeText={setQ} autoFocus returnKeyType="search" />
      <Section><Row title={tr("Chọn trên bản đồ")} subtitle={forPickup ? tr("Đặt ghim đúng cổng, đúng cửa quán") : tr("Kéo bản đồ tới đúng chỗ")} icon={<Icon name="map-pin" size={20} color={color.primaryDeep} />} right={<Icon name="chevron-right" size={18} color={color.muted} />}
        onPress={() => router.replace({ pathname: "/pick-point", params: { k: k ?? "dropoff", ...(go ? { go } : {}) } })} last /></Section>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section>
        {list.map((p, i) => (
          <Row key={`${p.place_id ?? `${p.lat},${p.lng}`},${i}`} title={p.name} subtitle={p.address} icon={<Icon name="map-pin" size={20} />}
            right={!forPickup && !saving && km(p) ? <Text style={type.caption}>{km(p)}</Text> : null} onPress={() => pick(p)} last={i === list.length - 1} />
        ))}
        {!list.length ? <Empty illo="search" title={busy ? tr("Đang tìm…") : q.trim().length >= 2 ? tr("Không tìm thấy. Thử thêm tên quận hoặc thành phố.") : tr("Gõ ít nhất 2 ký tự, ví dụ: cầu Rồng, chợ Hàn, 45 Lê Lợi.")} /> : null}
      </Section>
      {q.trim().length >= 2 && list.length ? <Text style={[type.caption, { textAlign: "center" }]}>{list.some((p) => p.place_id) ? tr("Địa chỉ từ Google") : tr("Dữ liệu địa chỉ © OpenStreetMap")}</Text> : null}
    </Screen>
  );
}
