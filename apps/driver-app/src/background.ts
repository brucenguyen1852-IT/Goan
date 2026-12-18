import { tr } from "@goan/mobile";
/**
 * Ghi GPS nền khi đang chở khách. Cước cuối và đối soát "chạy vòng >1,5 lần" dựa trên các điểm
 * này, nên KHÔNG được mất điểm khi tài xế khoá màn hình (tài liệu §2.2: GPS nền, tần suất thích
 * ứng 3 giây khi in_progress). Điểm gửi lỗi được xếp hàng và gửi bù khi có mạng.
 */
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

async function flush(extra: Ping[] = []): Promise<void> {
  const raw = await AsyncStorage.getItem(QUEUE);
  const queue: Ping[] = [...(raw ? (JSON.parse(raw) as Ping[]) : []), ...extra];
  const left: Ping[] = [];
  for (const p of queue) {
    try {
      await api.post(`/trips/${p.trip}/gps-ping`, { lat: p.lat, lng: p.lng, recorded_at: p.recorded_at });
    } catch {
      left.push(p);
    }
  }
  await AsyncStorage.setItem(QUEUE, JSON.stringify(left.slice(-2000)));
}

// Trình duyệt không có GPS nền: bỏ qua đăng ký task (bản web chỉ dùng để demo).
if (Platform.OS !== "web") TaskManager.defineTask(GPS_TASK, async ({ data, error }) => {
  if (error) return;
  const trip = await AsyncStorage.getItem(ACTIVE);
  const { locations } = data as { locations: Location.LocationObject[] };
  if (!trip || !locations?.length) return;
  await flush(locations.map((l) => ({ trip, lat: l.coords.latitude, lng: l.coords.longitude, recorded_at: new Date(l.timestamp).toISOString() })));
});

/**
 * Expo Go không cấp quyền vị trí "Luôn luôn" (thiếu khai báo trong Info.plist của chính Expo Go) —
 * gọi xin quyền nền ở đó là ném lỗi tiếng Anh ra màn hình. Khi chạy trong Expo Go, hoặc tài xế
 * không cho phép "Luôn luôn", vẫn ghi GPS khi app đang mở để chuyến không thiếu điểm.
 */
const IN_EXPO_GO = Constants.executionEnvironment === ExecutionEnvironment.StoreClient;
let fg: Location.LocationSubscription | null = null;

async function startForeground(tripId: string): Promise<void> {
  if (fg) return;
  const p = await Location.requestForegroundPermissionsAsync();
  if (p.status !== "granted") return;
  fg = await Location.watchPositionAsync({ accuracy: Location.Accuracy.BestForNavigation, timeInterval: 3000, distanceInterval: 10 }, (l) => {
    flush([{ trip: tripId, lat: l.coords.latitude, lng: l.coords.longitude, recorded_at: new Date(l.timestamp).toISOString() }]).catch(() => undefined);
  });
}

export async function startTripGps(tripId: string): Promise<void> {
  if (Platform.OS === "web") return;
  await AsyncStorage.setItem(ACTIVE, tripId);
  if (IN_EXPO_GO) return startForeground(tripId);
  try {
    const bg = await Location.requestBackgroundPermissionsAsync();
    if (bg.status !== "granted") return startForeground(tripId);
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
    await startForeground(tripId);
  }
}

export async function stopTripGps(): Promise<void> {
  if (Platform.OS === "web") return flush();
  await AsyncStorage.removeItem(ACTIVE);
  fg?.remove();
  fg = null;
  if (!IN_EXPO_GO && await Location.hasStartedLocationUpdatesAsync(GPS_TASK).catch(() => false)) await Location.stopLocationUpdatesAsync(GPS_TASK);
  await flush();
}
