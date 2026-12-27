import { useLocalSearchParams, useRouter } from "expo-router";
import { CITY_CENTER, PointPicker, tr } from "@goan/mobile";
import { useRider, type Place } from "@/store";

/** Đặt ghim trên bản đồ. `k`: pickup | dropoff | home | work | other. `from=quote`: chỉnh xong quay lại trang giá. `go=1`: lưu nhà xong xem giá luôn. */
export default function PickPoint() {
  const router = useRouter();
  const { k = "dropoff", from, go } = useLocalSearchParams<{ k?: string; from?: string; go?: string }>();
  const { pickup, dropoff, errandStop, home, work, setDraft, savePlace, rememberDropoff } = useRider();
  const saving = k === "home" || k === "work" || k === "other" ? k : null;
  const current: Place | null | undefined = k === "pickup" ? pickup : k === "home" ? home : k === "work" ? work : k === "errand" ? errandStop : k === "dropoff" ? dropoff : null;
  const start = current ?? pickup ?? CITY_CENTER;

  async function pick(p: Place) {
    if (saving) {
      await savePlace(saving, p);
      if (go) {
        setDraft({ dropoff: p, scheduledAt: null, forOther: false, again: null });
        return router.replace("/quote");
      }
      return router.canGoBack() ? router.back() : router.replace("/account");
    }
    if (k === "pickup") {
      setDraft({ pickup: p, partnerToken: null });
      return router.canGoBack() ? router.back() : router.replace("/(tabs)");
    }
    if (k === "errand") {
      setDraft({ errandStop: p, garageToken: null });
      return router.canGoBack() ? router.back() : router.replace("/errand");
    }
    setDraft({ dropoff: p });
    await rememberDropoff(p);
    if (from === "quote" && router.canGoBack()) router.back();
    else router.replace("/quote");
  }

  return (
    <PointPicker start={{ lat: start.lat, lng: start.lng }} kind={k === "pickup" ? "pickup" : k === "errand" ? "work" : "dropoff"}
      title={k === "pickup" ? tr("Đón ở đâu?") : k === "home" ? tr("Địa chỉ nhà") : k === "work" ? tr("Địa chỉ công ty") : k === "other" ? tr("Thêm địa chỉ quen") : k === "errand" ? tr("Đưa xe tới đâu?") : tr("Về đâu?")}
      confirm={k === "pickup" ? tr("Đón tại đây") : saving ? tr("Lưu địa chỉ") : k === "errand" ? tr("Đưa xe tới đây") : tr("Về đây")}
      onPick={pick} onBack={() => (router.canGoBack() ? router.back() : router.replace("/(tabs)"))} />
  );
}
