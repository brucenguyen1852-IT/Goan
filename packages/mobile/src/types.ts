/**
 * Kiểu dữ liệu theo đúng schema trong packages/api-client/openapi.json.
 * Tiền và quãng đường là chuỗi Decimal — giữ nguyên kiểu string.
 */
export type Audience = "rider" | "driver";
export type TripStatus =
  | "requested" | "matching" | "matched" | "driver_arriving" | "qr_verified" | "in_progress"
  | "completed" | "rated" | "cancelled_by_rider" | "cancelled_by_driver" | "no_driver_found";

export interface Coordinate { lat: number; lng: number }

export interface TokenPair { access_token: string; refresh_token: string; token_type?: string }
export interface OtpRequestResponse { phone: string; expires_in_sec: number; debug_otp?: string | null }

export interface FareBreakdown {
  base_fee: string; distance_fee: string; time_fee: string; pickup_surcharge: string;
  subtotal: string; final_fare: string; driver_payout: string; platform_commission: string;
  insurance_fee: string; payment_gateway_fee: string;
}
export interface FareEstimate {
  time_band: "normal" | "night" | "peak"; distance_km: string; duration_minutes: number;
  breakdown: FareBreakdown;
}

export interface Trip {
  id: string; rider_id: string; driver_id: string | null; status: TripStatus;
  time_band: string; pickup_lat: number; pickup_lng: number; pickup_address: string | null;
  dropoff_lat: number | null; dropoff_lng: number | null; dropoff_address: string | null;
  estimated_fare: string | null; final_fare: string | null; distance_km: string | null;
  duration_minutes: number | null; pickup_surcharge: string; driver_payout: string | null;
  cancellation_fee: string; qr_verified_at: string | null; driver_arrived_at: string | null;
  rated_at: string | null; requested_at: string | null; matched_at: string | null;
  started_at: string | null; completed_at: string | null; cancelled_at: string | null;
  cancellation_reason: string | null;
}
export interface TripCreateResponse { trip: Trip; estimate: FareBreakdown }
export interface TripEvent { id: string; event_type: string; actor_type: string; created_at: string; payload?: Record<string, unknown> | null }
export interface CompleteTripResponse {
  trip: Trip; fare: FareBreakdown; driver_actual_payout: string; escrow_deducted: string;
  route_deviation_detected: boolean;
}

export interface User {
  id: string; phone: string; full_name: string; role: "rider" | "driver" | "admin";
  status: "active" | "suspended" | "banned"; national_id_verified: boolean;
  national_id_masked?: string | null; avatar_url?: string | null;
}
export interface DriverProfile {
  id: string; user_id: string; license_number: string; license_years_experience: number | null;
  online_status: "offline" | "online" | "on_trip"; escrow_balance: string; escrow_target: string;
  escrow_status: "accumulating" | "fulfilled"; rating_avg: string; total_trips: number; fraud_strikes: number;
}
export interface GoOnlineResponse { online_status: string; qr_token: string }
export interface SelfieCheckResult { passed: boolean; match_score: number; account_status: string }
export interface Wallet { driver_id: string; available_balance: string; pending_balance: string; updated_at: string }
export interface WalletTransaction {
  id: string; trip_id: string | null; type: "trip_payout" | "escrow_hold" | "payout_withdrawal";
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
}
export interface Message {
  id: string; conversation_id: string; kind: "text" | "image" | "system"; body: string;
  sender_user_id: string | null; sender_staff_id: string | null; created_at: string;
  client_msg_id?: string | null;
}
export type TicketCategory = "payment" | "fraud" | "safety" | "app_issue" | "driver_conduct" | "rider_conduct" | "other";
export interface Ticket {
  id: string; code: string; subject: string; category: TicketCategory; priority: string;
  status: string; trip_id: string | null; conversation_id: string | null; created_at: string;
}
export interface PartnerQrInfo { partner_id: string; name: string; address: string | null; pickup: Coordinate | null; type: string }
