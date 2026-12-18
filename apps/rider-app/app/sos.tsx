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
  const { trip, contact } = useLocalSearchParams<{ trip: string; contact?: string }>();
  const router = useRouter();
  return <SosView api={api} role="rider" tripId={trip!} contact={contact} locate={locate} onSafe={() => router.back()} />;
}
