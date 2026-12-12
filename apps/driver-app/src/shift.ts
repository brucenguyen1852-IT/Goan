/** Trạng thái ca làm: mã QR của phiên online hiện tại và lời mời chuyến đang chờ trả lời. */
import { create } from "zustand";

export interface Offer {
  trip_id: string;
  pickup: { lat: number; lng: number; address: string | null };
  dropoff: { lat: number; lng: number; address: string | null };
  estimated_fare?: string;
  driver_payout?: string;
  pickup_surcharge?: string;
  distance_km?: string;
  received_at: number;
}

interface Shift {
  qrToken: string | null;
  offer: Offer | null;
  setQr: (t: string | null) => void;
  setOffer: (o: Offer | null) => void;
}

export const useShift = create<Shift>((set) => ({
  qrToken: null,
  offer: null,
  setQr: (qrToken) => set({ qrToken }),
  setOffer: (offer) => set({ offer }),
}));

export const OFFER_TTL_MS = 20_000;
