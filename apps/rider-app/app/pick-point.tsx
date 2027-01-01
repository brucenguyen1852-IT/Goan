import { useLocalSearchParams, useRouter } from "expo-router";
import { CITY_CENTER, PointPicker, tr, type FoundPlace } from "@goan/mobile";
import { api } from "@/api";
import { onward, useSavePlace } from "@/saving";
import { findPlace, useRider, type Place } from "@/store";

export default function PickPoint() {
  const router = useRouter();
  const { k = "dropoff", from, go, id, lat, lng, name, address, level, q, next } = useLocalSearchParams<{ k?: string; from?: string; go?: string; id?: string; lat?: string; lng?: string; name?: string; address?: string; level?: string; q?: string; next?: string }>();
  const { pickup, dropoff, errandStop, hireEnd, setDraft, rememberDropoff, ...saved } = useRider();
  const savePlace = useSavePlace();
  const saving = k === "home" || k === "work" || k === "other" ? k : null;
  const current: Place | null | undefined = k === "pickup" ? pickup : saving ? findPlace(saved, saving, id) : k === "errand" ? errandStop : k === "end" ? hireEnd : k === "dropoff" ? dropoff : null;
  const found: FoundPlace | null = lat && lng && name ? { lat: Number(lat), lng: Number(lng), name, address: address ?? "", level: level as FoundPlace["level"] } : null;
  const known = found ?? (current && current.name !== tr("Vị trí hiện tại") && !saving ? current : null);
  const start = found ?? current ?? pickup ?? CITY_CENTER;

  async function pick(p: Place) {
    const then = onward(next);
    if (saving) return savePlace(saving, p, { id, go, next });
    if (k === "pickup") {
      setDraft({ pickup: p, partnerToken: null });
      if (then) return router.replace(then);
      if (go) {
        setDraft({ dropoff: null, scheduledAt: null, forOther: false, again: null });
        return router.replace("/search");
      }
      return router.canGoBack() ? router.back() : router.replace("/(tabs)");
    }
    if (k === "errand") {
      setDraft({ errandStop: p, garageToken: null });
      if (then) return router.replace(then);
      return router.canGoBack() ? router.back() : router.replace("/errand");
    }
    if (k === "end") {
      setDraft({ hireEnd: p });
      return router.canGoBack() ? router.back() : router.replace("/hourly");
    }
    setDraft({ dropoff: p });
    await rememberDropoff(p);
    if (from === "quote" && router.canGoBack()) router.back();
    else router.replace("/quote");
  }

  return (
    <PointPicker api={api} known={known} start={{ lat: start.lat, lng: start.lng }} kind={k === "pickup" ? "pickup" : k === "errand" ? "work" : "dropoff"}
      title={k === "pickup" ? tr("Đón ở đâu?") : k === "home" ? tr("Địa chỉ nhà") : k === "work" ? tr("Địa chỉ công ty") : k === "other" ? (id ? tr("Đổi vị trí") : tr("Thêm địa chỉ quen")) : k === "errand" ? tr("Đưa xe tới đâu?") : k === "end" ? tr("Kết thúc ở đâu?") : tr("Về đâu?")}
      confirm={k === "pickup" ? tr("Đón tại đây") : saving ? tr("Lưu địa chỉ") : k === "errand" ? tr("Đưa xe tới đây") : k === "end" ? tr("Kết thúc ở đây") : tr("Về đây")}
      onPick={pick} onBack={() => (q ? router.replace({ pathname: "/search", params: { ...(k === "dropoff" ? {} : { k }), ...(go ? { go } : {}), ...(id ? { id } : {}), ...(next ? { next } : {}), q } }) : router.canGoBack() ? router.back() : router.replace("/(tabs)"))} />
  );
}
