import { tr } from "@goan/mobile";
/**
 * Ghi GPS nền khi đang chở khách. Cước cuối và đối soát "chạy vòng >1,5 lần" dựa trên các điểm
 * này, nên KHÔNG được mất điểm khi tài xế khoá màn hình (tài liệu §2.2: GPS nền, tần suất thích
 * ứng 3 giây khi in_progress). Điểm gửi lỗi được xếp hàng và gửi bù khi có mạng.
 */
import AsyncStorage from "@react-native-async-storage/async-storage";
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

export async function startTripGps(tripId: string): Promise<void> {
  if (Platform.OS === "web") return;
  await AsyncStorage.setItem(ACTIVE, tripId);
  const bg = await Location.requestBackgroundPermissionsAsync();
  if (bg.status !== "granted") throw new Error(tr("Cần cho phép vị trí “Luôn luôn” để ghi quãng đường khi khoá màn hình."));
  await Location.startLocationUpdatesAsync(GPS_TASK, {
    accuracy: Location.Accuracy.High,
    timeInterval: 3000,
    distanceInterval: 10,
    foregroundService: { notificationTitle: tr("GoAn đang ghi hành trình"), notificationBody: tr("Vị trí dùng để tính cước theo quãng đường thực tế.") },
    pausesUpdatesAutomatically: false,
    showsBackgroundLocationIndicator: true,
  });
}

export async function stopTripGps(): Promise<void> {
  if (Platform.OS === "web") return flush();
  await AsyncStorage.removeItem(ACTIVE);
  if (await Location.hasStartedLocationUpdatesAsync(GPS_TASK)) await Location.stopLocationUpdatesAsync(GPS_TASK);
  await flush();
}
