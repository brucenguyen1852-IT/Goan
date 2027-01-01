import { useRouter, type Href } from "expo-router";
import { useRider, type Place, type PlaceKind } from "@/store";

export const onward = (next?: string): Href | null => (next && /^\/(?!\/)/.test(next) ? (next as Href) : null);

export function useSavePlace() {
  const router = useRouter();
  const { savePlace, setDraft } = useRider();
  return async (kind: PlaceKind, p: Place, { id, go, next }: { id?: string; go?: string; next?: string }) => {
    const address = p.address.includes(p.name) ? p.address : `${p.name}, ${p.address}`;
    const saved = await savePlace(kind, { lat: p.lat, lng: p.lng, name: p.name, address, id });
    if (go) {
      const then = onward(next);
      setDraft(go === "pickup" ? { pickup: p, partnerToken: null } : then ? { dropoff: p } : { dropoff: p, scheduledAt: null, forOther: false, again: null });
      return router.replace(then ?? "/quote");
    }
    if (kind === "other" && !id) return router.replace({ pathname: "/place", params: { k: kind, id: saved.id } });
    router.canGoBack() ? router.back() : router.replace("/places");
  };
}
