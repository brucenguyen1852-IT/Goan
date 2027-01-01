import { Pressable, Text, View } from "react-native";
import { Icon, color, isErrand, isHourly, tap, tr, type, type Trip } from "@goan/mobile";
import { useRider } from "@/store";

export function bookAgain(trip: Trip, name: string, later = false): "/errand" | "/hourly" | "/search" {
  const again = { tripId: trip.id, name };
  const place = (lat: number, lng: number, address: string | null) => ({ lat, lng, name: (address ?? "").split(",")[0]!, address: address ?? "" });
  const from = place(trip.pickup_lat, trip.pickup_lng, trip.pickup_address);
  if (isErrand(trip)) {
    useRider.getState().setDraft({
      again, garageToken: null, errandType: trip.errand_type ?? "inspection", errandOvernight: !!trip.errand_overnight,
      pickup: from,
      errandStop: place(trip.stop_lat!, trip.stop_lng!, trip.stop_address ?? null),
    });
    return "/errand";
  }
  if (isHourly(trip)) {
    const back = trip.dropoff_lat === trip.pickup_lat && trip.dropoff_lng === trip.pickup_lng;
    useRider.getState().setDraft({ again, pickup: from, hireMinutes: trip.hire?.minutes ?? 240, hireEnd: back ? null : place(trip.dropoff_lat!, trip.dropoff_lng!, trip.dropoff_address) });
    return "/hourly";
  }
  useRider.getState().setDraft({ again, pickup: useRider.getState().pickup ?? from, scheduledAt: later ? "pick" : null, forOther: false });
  return "/search";
}

export function chargeTonight(trip: Trip, name: string | null): void {
  const address = trip.dropoff_address ?? "";
  useRider.getState().setDraft({
    again: name ? { tripId: trip.id, name } : null, garageToken: null, errandType: "charging", errandOvernight: true, errandStop: null,
    pickup: { lat: trip.dropoff_lat!, lng: trip.dropoff_lng!, name: address.split(",")[0]!, address },
  });
}

export function AgainLine() {
  const { again, setDraft } = useRider();
  if (!again) return null;
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 12, backgroundColor: color.paper, borderRadius: 20, padding: 14 }}>
      <Icon name="user" size={22} color={color.primaryDeep} />
      <View style={{ flex: 1 }}>
        <Text style={type.bodyStrong}>{tr("Mời {0} trước", again.name)}</Text>
      </View>
      <Pressable accessibilityRole="button" accessibilityLabel={tr("Không cần đúng người này")} hitSlop={12} onPress={() => { tap(); setDraft({ again: null }); }}>
        <Icon name="x" size={18} color={color.muted} />
      </Pressable>
    </View>
  );
}
