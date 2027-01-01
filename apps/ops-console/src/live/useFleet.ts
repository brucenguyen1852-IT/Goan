import { useEffect, useRef, useState } from "react";
import { RealtimeClient } from "@goan/realtime-client";
import { api } from "@/api/client";
import { getSession } from "@/auth/session";
import { message } from "@/lib";

export interface Hire { minutes: number; overtime_minutes: number; overtime_fee: string; elapsed_seconds: number; running: boolean }
export interface FleetTrip {
  hire: Hire | null; errand_overnight: boolean;
  id: string; status: string; service: string; rider_name_masked: string | null;
  pickup_address: string | null; pickup_lat: number; pickup_lng: number;
  stop_address: string | null; stop_lat: number | null; stop_lng: number | null;
  dropoff_address: string | null; dropoff_lat: number | null; dropoff_lng: number | null;
  distance_km: string | null; matched_at: string | null; driver_arrived_at: string | null; started_at: string | null; parked: boolean;
}
export interface FleetDriver {
  driver_id: string; full_name_masked: string | null; online_status: string; lat: number | null; lng: number | null;
  rating_avg: string; total_trips: number; signal_at: string | null; position_at: string | null; trip: FleetTrip | null;
}
export interface Waiting { id: string; rider_name_masked: string | null; pickup_address: string | null; pickup_lat: number; pickup_lng: number; requested_at: string | null; hire_minutes: number | null }
export interface Snapshot { taken_at: string; drivers: FleetDriver[]; waiting: Waiting[]; signal_lost_after: number }
export interface Move { driver_id: string; lat: number; lng: number; at: string }

const POLL_MS = 5000;
const SILENT_MS = 12_000;

export function useFleet(onMove: (m: Move) => void) {
  const [data, setData] = useState<Snapshot | null>(null);
  const [live, setLive] = useState(false);
  const [error, setError] = useState("");
  const heard = useRef(new Map<string, number>());
  const skew = useRef(0);
  const cb = useRef(onMove);
  cb.current = onMove;

  useEffect(() => {
    let alive = true;
    let open = false;
    let last = 0;
    const take = (s: Snapshot) => {
      if (!alive) return;
      skew.current = Date.parse(s.taken_at) - Date.now();
      setData(s);
      setError("");
    };
    const poll = () => api.get<Snapshot>("/ops/fleet").then(take, (e) => { if (alive) setError(message(e, "Không tải được vị trí tài xế")); });
    const client = new RealtimeClient({
      url: () => `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/ops/fleet?token=${getSession()?.accessToken ?? ""}`,
      onStateChange: (s) => { open = s === "open"; last = Date.now(); if (alive) setLive(open); },
      onEvent: (m) => {
        last = Date.now();
        if (alive) setLive(true);
        if (m.type === "ops.fleet_update") take(m.data as Snapshot);
        if (m.type === "ops.driver_moved") {
          const move = m.data as Move;
          heard.current.set(move.driver_id, Date.parse(move.at));
          cb.current(move);
        }
      },
      maxBackoffMs: 10_000,
    });
    client.connect();
    void poll();
    const t = setInterval(() => {
      if (open && Date.now() - last < SILENT_MS) return;
      setLive(false);
      void poll();
    }, POLL_MS);
    return () => { alive = false; clearInterval(t); client.close(); };
  }, []);

  const now = () => Date.now() + skew.current;
  const signalAt = (d: FleetDriver) => Math.max(heard.current.get(d.driver_id) ?? 0, d.signal_at ? Date.parse(d.signal_at) : 0);
  return { data, live, error, now, signalAt };
}
