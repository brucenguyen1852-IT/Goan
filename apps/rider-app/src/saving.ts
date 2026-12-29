import { useRouter } from "expo-router";
import { useRider, type Place, type PlaceKind } from "@/store";

export function useSavePlace() {
  const router = useRouter();
  const { savePlace, setDraft } = useRider();
  return async (kind: PlaceKind, p: Place, { id, go }: { id?: string; go?: string }) => {
    const address = p.address.includes(p.name) ? p.address : `${p.name}, ${p.address}`;
    const saved = await savePlace(kind, { lat: p.lat, lng: p.lng, name: p.name, address, id });
    if (go) {
      setDraft({ dropoff: p, scheduledAt: null, forOther: false, again: null });
      return router.replace("/quote");
    }
    if (kind === "other" && !id) return router.replace({ pathname: "/place", params: { k: kind, id: saved.id } });
    router.canGoBack() ? router.back() : router.replace("/places");
  };
}
