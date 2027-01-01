import { useEffect, useState } from "react";
import { ApiError, isHourly, serviceName, tr, type Trip } from "@goan/mobile";
import { startOfferAlert, stopOfferAlert } from "@/alert";
import { api } from "@/api";
import { declinedOffers, missedNext, OFFER_TTL_MS, useShift, type Offer } from "@/shift";

export const offerPlace = (o: Offer) => o.stop ?? (o.dropoff.lat == null || o.dropoff.lng == null || (isHourly(o) && o.dropoff.lat === o.pickup.lat && o.dropoff.lng === o.pickup.lng) ? null : o.dropoff);

export const offerGoal = (o: Offer) => offerPlace(o)?.address ?? (isHourly(o) ? tr("Về lại chỗ đón") : tr("điểm đến"));

export function useOfferClock(offer: Offer | null): number {
  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (!offer) return;
    startOfferAlert(tr("Đón: {0} → {1}", offer.pickup.address ?? tr("điểm đón"), isHourly(offer) ? serviceName(offer) : offerGoal(offer)));
    const tick = () => {
      const ms = OFFER_TTL_MS - (Date.now() - offer.received_at);
      setLeft(Math.max(0, Math.ceil(ms / 1000)));
      if (ms > 0) return;
      if (offer.after_current) missedNext.add(offer.trip_id);
      useShift.getState().setOffer(null);
    };
    tick();
    const t = setInterval(tick, 250);
    return () => { clearInterval(t); stopOfferAlert(); };
  }, [offer?.trip_id]);
  return left;
}

export async function takeOffer(offer: Offer): Promise<Trip> {
  const id = offer.trip_id;
  useShift.setState({ offer: null, taking: true });
  declinedOffers.add(id);
  const take = () => api.post<Trip>(`/matching/trips/${id}/accept`);
  const lostNet = (e: unknown) => e instanceof ApiError && e.status === 0;
  try {
    return await take().catch(async (e) => {
      if (!lostNet(e)) throw e;
      await new Promise((r) => setTimeout(r, 1500));
      return take();
    });
  } catch (e) {
    if (lostNet(e)) declinedOffers.delete(id);
    throw e;
  } finally {
    useShift.setState({ taking: false });
  }
}

export function skipOffer(): void {
  const { offer, setOffer } = useShift.getState();
  if (offer) {
    declinedOffers.add(offer.trip_id);
    api.post(`/matching/trips/${offer.trip_id}/decline`).catch(() => undefined);
  }
  setOffer(null);
}
