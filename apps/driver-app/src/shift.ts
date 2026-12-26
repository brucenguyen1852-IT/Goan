/** Trạng thái ca làm: mã QR của phiên online hiện tại và lời mời chuyến đang chờ trả lời. */
import type { ErrandType } from "@goan/mobile";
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
  service?: "ride" | "errand";
  errand_type?: ErrandType | null;
  errand_note?: string | null;
  stop?: { lat: number; lng: number; address: string | null } | null;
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
  setQr: (qrToken) => {
    set({ qrToken });
    // Giữ mã QR qua lần mở lại app: mã chỉ trả về lúc bật nhận chuyến, mất là khách không quét được.
    (qrToken ? AsyncStorage.setItem(QR_KEY, qrToken) : AsyncStorage.removeItem(QR_KEY)).catch(() => undefined);
  },
  setOffer: (offer) => set({ offer }),
}));

export const OFFER_TTL_MS = 20_000;

/** Lời mời đã bấm "Bỏ qua": không hiện lại khi lấy lời mời qua HTTP. */
export const declinedOffers = new Set<string>();

AsyncStorage.getItem(QR_KEY)
  .then((t) => { if (t && !useShift.getState().qrToken) useShift.setState({ qrToken: t }); })
  .catch(() => undefined);
