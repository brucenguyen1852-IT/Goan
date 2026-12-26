import { ApiError, DEMO, tr } from "@goan/mobile";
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

const waiting: Ping[] = [];
let draining: Promise<void> | null = null;

/** Lỗi thử lại được: mất sóng, máy chủ bận, phiên đang làm mới. Còn lại là máy chủ không nhận điểm này nữa. */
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
      // Chuyến đã xong hoặc không còn là của mình: bỏ hẳn, giữ lại là gửi đi gửi lại mãi.
    }
    queue.shift();
  }
  queue.push(...waiting.splice(0));
  await AsyncStorage.setItem(QUEUE, JSON.stringify(queue.slice(-2000)));
}

/** Mỗi lúc chỉ một lượt gửi: hai lượt song song cùng đọc rồi ghi đè hàng đợi là mất điểm. */
function flush(extra: Ping[] = []): Promise<void> {
  waiting.push(...extra);
  draining ??= drain().finally(() => { draining = null; });
  return draining;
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
/** Chuyến đang ghi. Màn chuyến gọi `startTripGps` nhiều lần; chỉ lần đầu của mỗi chuyến mới làm việc. */
let recording: string | null = null;
/** Chỉ hỏi quyền "Luôn luôn" một lần mỗi lần mở app: trên Android mỗi lần hỏi là bật trang Cài đặt lên. */
let askedAlways = false;

async function startForeground(): Promise<void> {
  if (fg) return;
  const p = await Location.requestForegroundPermissionsAsync();
  if (p.status !== "granted") {
    recording = null; // cho phép thử lại khi tài xế bật quyền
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

/**
 * Vị trí ngay lúc bấm nút, đồng thời gửi thẳng cho máy chủ. Tài xế dẫn đường bằng Google Maps thì
 * điểm GPS cuối trên máy chủ có thể cũ vài phút; bấm "Đã đến" hay "Kết thúc" lúc đó từng bị từ chối
 * vì máy chủ tưởng xe còn ở xa.
 */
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
