import { ApiError, DEMO, tr } from "@goan/mobile";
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
      await api.post(`/trips/${p.trip}/gps-ping`, { lat: p.lat, lng: p.lng, recorded_at: p.recorded_at });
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

if (Platform.OS !== "web") TaskManager.defineTask(GPS_TASK, async ({ data, error }) => {
  if (error) return;
  const trip = await AsyncStorage.getItem(ACTIVE);
  const { locations } = data as { locations: Location.LocationObject[] };
  if (!trip || !locations?.length) return;
  await flush(locations.map((l) => ({ trip, lat: l.coords.latitude, lng: l.coords.longitude, recorded_at: new Date(l.timestamp).toISOString() })));
});

const IN_EXPO_GO = Constants.executionEnvironment === ExecutionEnvironment.StoreClient;
let fg: Location.LocationSubscription | null = null;
let recording: string | null = null;
let askedAlways = false;

async function startForeground(): Promise<void> {
  if (fg) return;
  const p = await Location.requestForegroundPermissionsAsync();
  if (p.status !== "granted") {
    recording = null;
    return;
  }
  const sub = await Location.watchPositionAsync({ accuracy: Location.Accuracy.BestForNavigation, timeInterval: 3000, distanceInterval: 10 }, (l) => {
    if (recording) flush([{ trip: recording, lat: l.coords.latitude, lng: l.coords.longitude, recorded_at: new Date(l.timestamp).toISOString() }]).catch(() => undefined);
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

export async function startTripGps(tripId: string): Promise<void> {
  if (Platform.OS === "web" || recording === tripId) return;
  recording = tripId;
  await AsyncStorage.setItem(ACTIVE, tripId);
  if (IN_EXPO_GO) return startForeground();
  try {
    await Location.requestForegroundPermissionsAsync();
    if (!(await mayTrackAlways())) return await startForeground();
    if (await Location.hasStartedLocationUpdatesAsync(GPS_TASK)) return;
    await Location.startLocationUpdatesAsync(GPS_TASK, {
      accuracy: Location.Accuracy.BestForNavigation,
      timeInterval: 3000,
      distanceInterval: 10,
      foregroundService: { notificationTitle: tr("GoAn đang ghi hành trình"), notificationBody: tr("Vị trí dùng để tính cước theo quãng đường thực tế.") },
      pausesUpdatesAutomatically: false,
      showsBackgroundLocationIndicator: true,
      activityType: Location.ActivityType.AutomotiveNavigation,
    });
  } catch {
    await startForeground();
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
  if (spot) await api.post(`/trips/${tripId}/gps-ping`, spot).catch(() => undefined);
  return spot;
}
