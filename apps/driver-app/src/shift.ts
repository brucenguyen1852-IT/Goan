import type { ErrandType, PayWith } from "@goan/mobile";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { create } from "@goan/mobile";

const QR_KEY = "goan.driver.qr";

export interface Offer {
  trip_id: string;
  pickup: { lat: number; lng: number; address: string | null };
  dropoff: { lat: number; lng: number; address: string | null };
  estimated_fare?: string;
  vehicle_model?: string | null;
  vehicle_gearbox?: string | null;
  driver_payout?: string | null;
  pay_with?: PayWith;
  service?: "ride" | "errand" | "hourly";
  errand_overnight?: boolean;
  hire_minutes?: number | null;
  scheduled_at?: string | null;
  errand_type?: ErrandType | null;
  errand_note?: string | null;
  stop?: { lat: number; lng: number; address: string | null } | null;
  pickup_surcharge?: string;
  distance_km?: string;
  after_current?: boolean;
  received_at: number;
}

interface Shift {
  qrToken: string | null;
  offer: Offer | null;
  taking: boolean;
  setQr: (t: string | null) => void;
  setOffer: (o: Offer | null) => void;
}

export const useShift = create<Shift>((set) => ({
  qrToken: null,
  offer: null,
  taking: false,
  setQr: (qrToken) => {
    set({ qrToken });
    (qrToken ? AsyncStorage.setItem(QR_KEY, qrToken) : AsyncStorage.removeItem(QR_KEY)).catch(() => undefined);
  },
  setOffer: (offer) => set({ offer }),
}));

export const OFFER_TTL_MS = 20_000;

export const declinedOffers = new Set<string>();

export const missedNext = new Set<string>();

export const seenOffer = (o: Omit<Offer, "received_at">) => declinedOffers.has(o.trip_id) || (!!o.after_current && missedNext.has(o.trip_id));

AsyncStorage.getItem(QR_KEY)
  .then((t) => { if (t && !useShift.getState().qrToken) useShift.setState({ qrToken: t }); })
  .catch(() => undefined);
