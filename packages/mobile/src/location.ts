import * as Location from "expo-location";
import { Platform } from "react-native";

export type Fix = { lat: number; lng: number; accuracy: number | null };

export async function preciseFix(opts: { goodM?: number; timeoutMs?: number; onUpdate?: (f: Fix) => void } = {}): Promise<Fix | null> {
  const goodM = opts.goodM ?? 12;
  const timeoutMs = opts.timeoutMs ?? 8000;
  const perm = await Location.requestForegroundPermissionsAsync();
  if (perm.status !== "granted") return null;
  if (Platform.OS === "web") {
    const p = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Highest });
    return { lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy };
  }
  let best: Fix | null = null;
  let fresh = false;
  const last = await Location.getLastKnownPositionAsync({ maxAge: 60_000, requiredAccuracy: 50 }).catch(() => null);
  if (last) {
    best = { lat: last.coords.latitude, lng: last.coords.longitude, accuracy: last.coords.accuracy };
    opts.onUpdate?.(best);
  }
  return new Promise((resolve) => {
    let sub: Location.LocationSubscription | null = null;
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      sub?.remove();
      resolve(best);
    };
    const timer = setTimeout(finish, timeoutMs);
    Location.watchPositionAsync({ accuracy: Location.Accuracy.BestForNavigation, timeInterval: 500, distanceInterval: 0 }, (p) => {
      const f = { lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy };
      if (!best || !fresh || (f.accuracy ?? 999) <= (best.accuracy ?? 999)) {
        best = f;
        fresh = true;
        opts.onUpdate?.(f);
      }
      if ((f.accuracy ?? 999) <= goodM) {
        clearTimeout(timer);
        finish();
      }
    }).then((s) => {
      sub = s;
      if (done) s.remove();
    }).catch(() => { clearTimeout(timer); finish(); });
  });
}
