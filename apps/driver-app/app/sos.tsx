import * as Location from "expo-location";
import { useLocalSearchParams, useRouter } from "expo-router";
import { SosView } from "@goan/mobile";
import { api } from "@/api";

async function locate() {
  const perm = await Location.getForegroundPermissionsAsync();
  if (!perm.granted) return null;
  const p = await Location.getLastKnownPositionAsync() ?? await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
  return p ? { lat: p.coords.latitude, lng: p.coords.longitude } : null;
}

export default function Sos() {
  const { trip } = useLocalSearchParams<{ trip: string }>();
  const router = useRouter();
  return <SosView api={api} role="driver" tripId={trip!} locate={locate} onSafe={() => router.back()} />;
}
