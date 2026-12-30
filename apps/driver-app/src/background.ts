import { ApiError, DEMO, haversineKm, tr } from "@goan/mobile";
import AsyncStorage from "@react-native-async-storage/async-storage";
import Constants, { ExecutionEnvironment } from "expo-constants";
import * as Location from "expo-location";
import * as TaskManager from "expo-task-manager";
import { Platform } from "react-native";
import { api } from "./api";

export const GPS_TASK = "goan-trip-gps";
const QUEUE = "goan.gps.queue";
const ACTIVE = "goan.gps.trip";

interface Ping { trip: string; lat: number; lng: number; recorded_at: string }

const waiting: Ping[] = [];
let draining: Promise<void> | null = null;

const retryable = (e: unknown) => !(e instanceof ApiError) || e.status === 0 || e.status === 401 || e.status === 408 || e.status === 429 || e.status >= 500;

async function drain(): Promise<void> {
  const raw = await AsyncStorage.getItem(QUEUE);
  const queue: Ping[] = raw ? (JSON.parse(raw) as Ping[]) : [];
  while (queue.length || waiting.length) {
    queue.push(...waiting.splice(0));
    const p = queue[0]!;
    try {
      await api.post(`/trips/${p.trip}/gps-ping`, { lat: p.lat, lng: p.lng, recorded_at: p.recorded_at, sent_at: new Date().toISOString() });
    } catch (e) {
      if (retryable(e)) break;
    }
    queue.shift();
  }
  queue.push(...waiting.splice(0));
  await AsyncStorage.setItem(QUEUE, JSON.stringify(queue.slice(-2000)));
}

function flush(extra: Ping[] = []): Promise<void> {
  waiting.push(...extra);
  draining ??= drain().finally(() => { draining = null; });
  return draining;
}

const STEP_KM = 0.01;
const BEAT_MS = 30_000;
const STALE_MS = 10_000;
const CLOCK_JUMP_MS = 60_000;
let last: Ping | null = null;
let skew = 0;

function record(trip: string, spots: Location.LocationObject[]): Promise<void> {
  const fresh: Ping[] = [];
  const lag = Date.now() - Math.max(...spots.map((l) => l.timestamp));
  if (lag > skew + (last?.trip === trip ? CLOCK_JUMP_MS : STALE_MS)) {
    skew = lag;
    return Promise.resolve();
  }
  skew = Math.min(skew, lag);
  for (const l of spots) {
    const p: Ping = { trip, lat: l.coords.latitude, lng: l.coords.longitude, recorded_at: new Date(l.timestamp + skew).toISOString() };
    if (last?.trip === trip && haversineKm(last, p) < STEP_KM) {
      if (Date.parse(p.recorded_at) - Date.parse(last.recorded_at) < BEAT_MS) continue;
      last = { ...last, recorded_at: p.recorded_at };
    } else last = p;
    fresh.push(last);
  }
  return fresh.length ? flush(fresh) : Promise.resolve();
}

if (Platform.OS !== "web") TaskManager.defineTask(GPS_TASK, async ({ data, error }) => {
  if (error) return;
  const trip = await AsyncStorage.getItem(ACTIVE);
  const { locations } = data as { locations: Location.LocationObject[] };
  if (!trip || !locations?.length) return;
  await record(trip, locations);
});

const IN_EXPO_GO = Constants.executionEnvironment === ExecutionEnvironment.StoreClient;
let fg: Location.LocationSubscription | null = null;
let recording: string | null = null;
let asked = false;
let askedAlways = false;

async function mayTrack(): Promise<boolean> {
  if ((await Location.getForegroundPermissionsAsync()).status === "granted") return true;
  if (asked) return false;
  asked = true;
  return (await Location.requestForegroundPermissionsAsync()).status === "granted";
}

async function startForeground(): Promise<void> {
  if (fg) return;
  if (!(await mayTrack())) {
    recording = null;
    return;
  }
  const sub = await Location.watchPositionAsync({ accuracy: Location.Accuracy.BestForNavigation, timeInterval: 3000, distanceInterval: 0 }, (l) => {
    if (recording) record(recording, [l]).catch(() => undefined);
  });
  if (recording && !fg) fg = sub;
  else sub.remove();
}

async function mayTrackAlways(): Promise<boolean> {
  const now = await Location.getBackgroundPermissionsAsync();
  if (now.status === "granted") return true;
  if (askedAlways) return false;
  askedAlways = true;
  return (await Location.requestBackgroundPermissionsAsync()).status === "granted";
}

export async function startTripGps(tripId: string): Promise<boolean> {
  if (Platform.OS === "web") return true;
  if (recording === tripId && (!fg || IN_EXPO_GO)) return true;
  recording = tripId;
  await AsyncStorage.setItem(ACTIVE, tripId);
  if (IN_EXPO_GO) {
    await startForeground();
    return true;
  }
  try {
    if (!(await mayTrack()) || !(await mayTrackAlways())) {
      await startForeground();
      return false;
    }
    if (!(await Location.hasStartedLocationUpdatesAsync(GPS_TASK))) await Location.startLocationUpdatesAsync(GPS_TASK, {
      accuracy: Location.Accuracy.BestForNavigation,
      timeInterval: 3000,
      distanceInterval: 0,
      foregroundService: { notificationTitle: tr("GoAn đang ghi hành trình"), notificationBody: tr("Vị trí dùng để tính cước theo quãng đường thực tế.") },
      pausesUpdatesAutomatically: false,
      showsBackgroundLocationIndicator: true,
      activityType: Location.ActivityType.AutomotiveNavigation,
    });
    if (recording !== tripId) {
      if (!recording) await Location.stopLocationUpdatesAsync(GPS_TASK);
      return false;
    }
    fg?.remove();
    fg = null;
    return true;
  } catch {
    try {
      await startForeground();
    } catch {
      recording = null;
    }
    return false;
  }
}

export async function stopTripGps(): Promise<void> {
  recording = null;
  if (Platform.OS === "web") return flush();
  await AsyncStorage.removeItem(ACTIVE);
  fg?.remove();
  fg = null;
  if (!IN_EXPO_GO && await Location.hasStartedLocationUpdatesAsync(GPS_TASK).catch(() => false)) await Location.stopLocationUpdatesAsync(GPS_TASK);
  await flush();
}

export async function reportSpot(tripId: string, known: { lat: number; lng: number } | null, simulated = false): Promise<{ lat: number; lng: number } | null> {
  let spot = known;
  if (!DEMO && !simulated) {
    const fix = await Promise.race([
      Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High }).catch(() => null),
      new Promise<null>((r) => setTimeout(() => r(null), 5000)),
    ]);
    if (fix) spot = { lat: fix.coords.latitude, lng: fix.coords.longitude };
  }
  await Promise.race([flush().catch(() => undefined), new Promise((r) => setTimeout(r, 8000))]);
  if (spot) await api.post(`/trips/${tripId}/gps-ping`, spot).catch(() => undefined);
  return spot;
}
