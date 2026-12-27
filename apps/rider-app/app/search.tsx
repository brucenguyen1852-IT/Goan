import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Text } from "react-native";
import { CITY_CENTER, DEMO, DEMO_START, Empty, Field, H1, Note, Row, Screen, Section, color, formatKm, haversineKm, searchPlaces, type, tr, Icon } from "@goan/mobile";
import { useRider, type Place } from "@/store";

/** Tìm địa chỉ thật (OpenStreetMap). `?k=pickup` đổi điểm đón, `?k=home|work` lưu địa chỉ Nhà/Công ty (thêm `go=1`: lưu xong xem giá luôn), mặc định chọn điểm đến. */
export default function Search() {
  const router = useRouter();
  const { k, go } = useLocalSearchParams<{ k?: string; go?: string }>();
  const forPickup = k === "pickup";
  const forErrand = k === "errand";
  const saving = k === "home" || k === "work" || k === "other" ? k : null;
  const { pickup, recent, home, work, favorites, setDraft, rememberDropoff, savePlace } = useRider();
  // Gốc để ưu tiên kết quả gần và tính khoảng cách: điểm đón, hoặc trung tâm vùng phục vụ.
  const origin = pickup ?? (DEMO ? DEMO_START : CITY_CENTER);
  const [q, setQ] = useState("");
  const [results, setResults] = useState<Place[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (q.trim().length < 3) {
      setResults([]);
      return;
    }
    const t = setTimeout(async () => {
      setBusy(true);
      setError(null);
      try {
        setResults(await searchPlaces(q.trim(), origin));
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setBusy(false);
      }
    }, 450);
    return () => clearTimeout(t);
  }, [q, origin.lat, origin.lng]);

  const list = q.trim().length >= 3 ? results : (saving ? recent : [home, work, ...favorites, ...recent]).filter((p): p is Place => !!p);

  async function pick(p: Place) {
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

  return (
    <Screen back>
      <H1>{saving === "home" ? tr("Địa chỉ nhà") : saving === "work" ? tr("Địa chỉ công ty") : saving === "other" ? tr("Thêm địa chỉ quen") : forPickup ? tr("Đón ở đâu?") : forErrand ? tr("Đưa xe tới đâu?") : tr("Về đâu?")}</H1>
      <Field label={tr("Tìm địa chỉ")} placeholder={forErrand ? tr("Tên gara, trạm đăng kiểm, trạm sạc") : tr("Số nhà, tên đường, quán, toà nhà")} value={q} onChangeText={setQ} autoFocus returnKeyType="search" />
      <Section><Row title={tr("Chọn trên bản đồ")} subtitle={forPickup ? tr("Đặt ghim đúng cổng, đúng cửa quán") : tr("Kéo bản đồ tới đúng chỗ")} icon={<Icon name="map-pin" size={20} color={color.primaryDeep} />} right={<Icon name="chevron-right" size={18} color={color.muted} />}
        onPress={() => router.replace({ pathname: "/pick-point", params: { k: k ?? "dropoff", ...(go ? { go } : {}) } })} last /></Section>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section>
        {list.map((p, i) => (
          <Row key={`${p.lat},${p.lng},${i}`} title={p.name} subtitle={p.address} icon={<Icon name="map-pin" size={20} />}
            right={!forPickup && !saving ? <Text style={type.caption}>{formatKm(haversineKm(origin, p))}</Text> : null} onPress={() => pick(p)} last={i === list.length - 1} />
        ))}
        {!list.length ? <Empty illo="search" title={busy ? tr("Đang tìm…") : q.trim().length >= 3 ? tr("Không tìm thấy. Thử thêm tên quận hoặc thành phố.") : tr("Gõ ít nhất 3 ký tự, ví dụ: cầu Rồng, chợ Hàn, 45 Lê Lợi.")} /> : null}
      </Section>
    </Screen>
  );
}
