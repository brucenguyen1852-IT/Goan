import { tr, lz } from "./i18n";
export type Audience = "rider" | "driver";
export type TripStatus =
  | "requested" | "matching" | "matched" | "driver_arriving" | "qr_verified" | "in_progress"
  | "completed" | "rated" | "cancelled_by_rider" | "cancelled_by_driver" | "no_driver_found";

export interface Coordinate { lat: number; lng: number }

export interface TokenPair { access_token: string; refresh_token: string; token_type?: string }
export interface OtpRequestResponse { phone: string; expires_in_sec: number; debug_otp?: string | null; channel?: "zalo" | "sms" | "console" }

export interface FareBreakdown {
  base_fee: string; distance_fee: string; time_fee: string; pickup_surcharge: string;
  subtotal: string; final_fare: string; driver_payout: string; platform_commission: string;
  insurance_fee: string; payment_gateway_fee: string; waiting_fee?: string; rounding?: string;
}
export interface FareEstimate {
  time_band: "normal" | "night" | "peak"; distance_km: string; duration_minutes: number;
  breakdown: FareBreakdown;
  route_polyline?: string | null;
  fare_kind?: "promo" | "standard" | null;
}

export interface Trip {
  id: string; rider_id: string; driver_id: string | null; status: TripStatus;
  time_band: string; pickup_lat: number; pickup_lng: number; pickup_address: string | null;
  dropoff_lat: number | null; dropoff_lng: number | null; dropoff_address: string | null;
  estimated_fare: string | null; final_fare: string | null; distance_km: string | null; route_polyline?: string | null; promo_code?: string | null; discount_amount?: string;
  duration_minutes: number | null; pickup_surcharge: string; driver_payout: string | null;
  cancellation_fee: string; qr_verified_at: string | null; driver_arrived_at: string | null;
  rated_at: string | null; requested_at: string | null; matched_at: string | null;
  started_at: string | null; completed_at: string | null; cancelled_at: string | null;
  cancellation_reason: string | null;
  passenger_name?: string | null; passenger_phone?: string | null;
  vehicle_model?: string | null; vehicle_plate?: string | null; vehicle_gearbox?: string | null;
  waiting_minutes?: number; waiting_fee?: string; scheduled_at?: string | null;
  service?: "ride" | "errand" | "hourly"; errand_type?: ErrandType | null; errand_note?: string | null;
  stop_lat?: number | null; stop_lng?: number | null; stop_address?: string | null;
  errand_arrived_at?: string | null; errand_left_at?: string | null; errand_wait_minutes?: number; errand_wait_fee?: string;
  errand_tariff?: { free_minutes: number; fee_per_minute: string; max_minutes: number } | null;
  amount_due?: string | null; due_discount?: string | null; pay_with?: PayWith; queued?: boolean;
  hire?: Hire | null; errand_overnight?: boolean; key_spot?: string | null; prepaid_at?: string | null;
}
export type PayWith = "cash" | "transfer";
export const PAY_LABEL: Record<PayWith, string> = lz(() => ({ cash: tr("Tiền mặt"), transfer: tr("Chuyển khoản") }));
export type ErrandType = "inspection" | "maintenance" | "wash" | "charging";
export interface ErrandEstimate {
  distance_km: string; duration_minutes: number; breakdown: FareBreakdown; route_polyline?: string | null;
  included_km: string; price_per_km: string; free_wait_minutes: number; wait_fee_per_minute: string; max_wait_minutes: number;
  open_hour: number; close_hour: number; available: boolean;
}
export interface TripContact {
  name: string | null; phone: string | null; rating_avg: string | null; rating_count: number;
  total_trips: number; years_experience: number | null; photo_url?: string | null;
  can_call_in_app?: boolean;
}
export interface CallState {
  id: string; trip_id: string | null; video?: boolean; status: "ringing" | "active" | "ended"; role: "caller" | "callee"; peer_name: string | null;
  offer: string | null; answer: string | null; end_reason: string | null; ring_seconds: number;
  ice_servers: { urls: string[]; username: string | null; credential: string | null }[];
}
export interface HotVenue { id: string; name: string; address: string; lat: number; lng: number; dishes: string | null; sponsored: boolean; photo_url: string | null; google: boolean; google_photo: number }
export interface HomeBanner {
  id: string; title: string; line: string | null; theme: "sea" | "night" | "sunset" | "mint";
  art: "car" | "party" | "clock" | "calendar" | "home" | "gift" | "ticket" | "steering" | "charger" | "shield";
  show_button: boolean; button: string | null; screen: InboxScreen; link: string | null; photo_url: string | null;
}
export interface VenuePhoto { url: string; credit: string }
export interface DriversAround { radius_km: number; count: number; spots: { lat: number; lng: number }[] }

export interface WeatherNow {
  condition: "clear" | "partly" | "cloudy" | "fog" | "drizzle" | "rain" | "storm" | null;
  temp_c: number | null; sunrise: number | null; sunset: number | null;
  wind_kmh?: number | null; rain_soon?: boolean;
}
export interface PickupRange { radius_km: number; default_km: number; radii_km: number[] }
export type HandoverPhase = "pickup" | "dropoff";
export interface Handover {
  phase: HandoverPhase; photo_urls: string[]; odometer_km: number | null; fuel_level: string | null;
  belongings: string | null; note: string | null; submitted_at: string;
  rider_status: "pending" | "confirmed" | "disputed"; rider_note: string | null; rider_responded_at: string | null;
}
export const FUEL_LABEL: Record<string, string> = lz(() => ({ empty: tr("Gần hết"), "1/4": "1/4", "1/2": "1/2", "3/4": "3/4", full: tr("Đầy") }));
export const WAIT_FREE_MINUTES = 10;
export const WAIT_FEE_PER_MINUTE = 2000;
export const WAIT_MAX_BILLABLE_MINUTES = 60;
export const billableWait = (waited: number) => Math.min(WAIT_MAX_BILLABLE_MINUTES, Math.max(0, waited - WAIT_FREE_MINUTES));
export interface SosResult { alert_id: string; status: string; share_url: string | null; emergency_notified: boolean }
export interface TripCreateResponse { trip: Trip; estimate: FareBreakdown }
export interface TripEvent { id: string; event_type: string; actor_type: string; created_at: string; payload?: Record<string, unknown> | null }
export interface CompleteTripResponse {
  trip: Trip; fare: FareBreakdown; driver_actual_payout: string; escrow_deducted: string;
  route_deviation_detected: boolean;
}

export interface User {
  login_email?: string | null; phone_verified?: boolean;
  email?: string | null; terms_accepted?: boolean; inspection_due?: string | null;
  id: string; phone: string; full_name: string; role: "rider" | "driver" | "admin";
  status: "active" | "suspended" | "banned"; national_id_verified: boolean;
  national_id_masked?: string | null; avatar_url?: string | null;
}
export interface DriverProfile {
  id: string; user_id: string; license_number: string; license_years_experience: number | null;
  online_status: "offline" | "online" | "on_trip"; escrow_balance: string; escrow_target: string;
  escrow_status: "accumulating" | "fulfilled"; rating_avg: string; total_trips: number; fraud_strikes: number; approval_status?: string; selfie_required?: boolean;
}
export interface GoOnlineResponse { online_status: string; qr_token: string }
export interface SelfieChallenge { turn: "left" | "right" }
export interface SelfieCheckResult { status: "passed" | "retry" | "review" | "manual"; reason: string | null; attempts_left: number | null }
export interface Wallet { driver_id: string; available_balance: string; pending_balance: string; updated_at: string }
export interface WalletTransaction {
  id: string; trip_id: string | null; type: "trip_payout" | "escrow_hold" | "payout_withdrawal" | "incentive" | "cash_collected" | "debt_settlement";
  amount: string; available_at: string | null; released: boolean; created_at: string;
}
export interface EscrowSummary {
  escrow_balance: string; escrow_target: string; escrow_status: string;
  refund_requested_at: string | null; refund_scheduled_at: string | null;
  transactions: { id: string; type: string; amount: string; created_at: string; trip_id?: string | null }[];
}
export interface HeatmapZone { id: string; name: string; lat: number; lng: number; radius_m: number; is_new_zone: boolean }

export interface Conversation {
  id: string; kind: "trip" | "support"; status: string; subject: string | null;
  trip_id: string | null; last_message_at: string | null; unread_count: number;
  peer_name?: string | null; peer_read_at?: string | null;
}
export interface Message {
  id: string; conversation_id: string; kind: "text" | "image" | "system"; body: string;
  sender_user_id: string | null; sender_staff_id: string | null; created_at: string;
  client_msg_id?: string | null; attachment_id?: string | null;
}
export interface AttachmentInfo { id: string; content_type: string; download_url: string | null }
export type TicketCategory = "payment" | "fraud" | "safety" | "app_issue" | "driver_conduct" | "rider_conduct" | "other";
export interface Ticket {
  id: string; code: string; subject: string; category: TicketCategory; priority: string;
  status: string; trip_id: string | null; conversation_id: string | null; created_at: string;
}
export interface BankAccount {
  bank_bin: string | null; bank_name: string | null; account_no: string | null; account_name: string | null;
  name_matches: boolean; banks: { bin: string; name: string }[];
}
export interface TripTransfer {
  available: boolean; amount: string | null; bank_name: string | null; account_no: string | null;
  account_name: string | null; note: string | null; qr_image: string | null;
}
export interface QrPoint {
  id: string; type: "restaurant" | "garage"; name: string; address: string | null;
  url: string; print_url: string; scans: number; trips: number; bonus_percent?: string;
}
export interface PartnerQrInfo { partner_id: string; name: string; address: string | null; pickup: Coordinate | null; type: string }

export interface Contract {
  version: string; title: string; sections: { heading: string; body: string }[];
  content_sha256: string; signed: boolean; signed_at: string | null; signer_name: string | null;
}
export interface IncentiveProgram {
  code: string; title: string; description: string; period: "day" | "week"; period_key: string; ends_at: string;
  target_trips: number; trips: number; min_rating: number | null; rating: number | null; reward: string;
  achieved: boolean; awarded: boolean;
}
export interface Incentives {
  programs: IncentiveProgram[];
  history: { program_code: string; title: string; period_key: string; amount: string; created_at: string }[];
}
export interface Violation {
  id: string; trip_id: string | null; type: string; title: string; severity: string; severity_label: string;
  penalty_amount: string; created_at: string; appeal_status: string | null; appeal_ticket_code: string | null;
}
export interface Violations { strikes: number; lock_threshold: number; items: Violation[] }

export interface Promotion {
  code: string; kind: "public" | "referral" | "reward" | "member" | "party"; title: string; description: string | null;
  percent_off: number | null; amount_off: string | null; max_discount: string | null; min_fare: string;
  ends_at: string | null; first_trip_only: boolean; usable: boolean; reason: string | null;
  starts_at?: string | null; featured?: boolean; remaining?: number | null;
  level?: number; purpose?: string | null; conditions_note?: string | null;
  a_price?: string | null; b_price_per_km?: string | null; min_distance_km?: string | null;
}
export interface VoucherLookup {
  promotion: Promotion; status: "active" | "pending" | "expired" | "upcoming" | "inactive";
  personal: boolean; owned: boolean | null; usable: boolean; reason: string | null; transferable: boolean;
}
export interface MemberTier { key: string; name: string; min_trips: number; scheduled_trips: number; priority_support: boolean }
export interface Rank { tier: string; trips: number; window_days: number; next_tier: string | null; trips_to_next: number; tiers: MemberTier[] }
export interface RiderStore {
  open: boolean; gift_amounts: string[]; gift_valid_days: number;
  plan: { price: string; days: number; percent: number; max_discount: string; trips: number };
  membership: { code: string; starts_at: string | null; ends_at: string | null; trips_left: number } | null;
}
export interface RiderOrder {
  id: string; kind: "gift_card" | "membership"; amount: string; status: "pending" | "paid"; transfer_note: string;
  bank_bin: string; account_no: string; account_name: string; qr_image_url: string; voucher_code: string | null; created_at: string;
}
export interface PaymentMethods { zalopay: { available: boolean; status: "none" | "pending" | "linked"; masked_phone: string | null } }
export interface LegalDoc { title: string; updated: string; sections: { title: string; body: string }[] }
export interface Company { name: string; tax_code: string; address: string; email: string; hotline: string; driver_app_android_url: string }
export type OfferVia = "push" | "email";
export type HeardFrom = "facebook" | "zalo" | "tiktok" | "google" | "print" | "partner" | "other" | "friend";
export interface Offers {
  push: boolean; email: boolean; email_ready: boolean; wording: Record<OfferVia, string>;
  invite: boolean; ask_source: boolean; review_url: string | null;
}
export interface PromotionCheck { promotion: Promotion; discount: string; fare_after: string }
export interface Referral { code: string; friend_discount: string; reward: string; reward_valid_days: number; friends_rewarded: number }
export type InboxScreen = "search" | "promotions" | "errand" | "referral" | "membership" | "hourly" | "party";
export interface InboxItem {
  id: string; kind: "offer" | "notice"; title: string; body: string | null; photo_url: string | null;
  promo_code: string | null; code_over: boolean; screen: InboxScreen | null; at: string; unread: boolean;
}
export interface InboxPage { items: InboxItem[]; before: string | null }
export interface Hire {
  minutes: number; price: string; overtime_per_minute: string; overtime_max_minutes: number;
  running: boolean; elapsed_seconds: number; overtime_minutes: number; overtime_fee: string; round_to: string;
}
export interface HourlyPackages {
  time_band: string; packages: { minutes: number; price: string }[];
  overtime_per_minute: string; overtime_max_minutes: number; end_radius_km: string;
  wait_free_minutes: number; wait_fee_per_minute: string; wait_max_minutes: number;
}

export interface SaidPlace { kind: "home" | "work" | "other"; id: string; label: string; address: string; lat: number; lng: number; icon: string | null }
export interface SaidEnd { kind: "here" | "home" | "work" | "saved" | "text"; text: string | null; place: SaidPlace | null }
export interface Said {
  intent: "home" | "work" | "saved" | "place" | "hourly" | "errand" | "unknown";
  pickup: SaidEnd | null;
  dropoff: SaidEnd | null;
  at: string | null;
  at_sure: boolean;
  book_ahead_days: number | null;
  hours: number | null;
  errand: ErrandType | null;
  for_other: boolean;
}
export interface PartyOffer {
  open: boolean; caps: string[]; budget_min: string; budget_max: string; guests_max: number;
  trips_per_guest: number; valid_days: number; hours_before: number;
}
export interface Party {
  id: string; state: "waiting" | "upcoming" | "active" | "spent" | "ended" | "expired" | "void"; event_name: string; event_at: string;
  guests: number | null; cap: string; budget: string; used: string; held: string; left: string; trips: number;
  starts_at: string; ends_at: string; code: string | null; link: string | null; poster: string | null;
  transfer: Pick<RiderOrder, "transfer_note" | "bank_bin" | "account_no" | "account_name" | "qr_image_url"> | null; created_at: string;
}
export interface PartyDetail extends Party { qr: string | null; rides: { at: string | null; amount: string }[] }
