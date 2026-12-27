import { Pressable, Text, View } from "react-native";
import { Icon, color, isErrand, tap, tr, type, type Trip } from "@goan/mobile";
import { useRider } from "@/store";

export function bookAgain(trip: Trip, name: string, later = false): "/errand" | "/search" {
  const again = { tripId: trip.id, name };
  const place = (lat: number, lng: number, address: string | null) => ({ lat, lng, name: (address ?? "").split(",")[0]!, address: address ?? "" });
  const from = place(trip.pickup_lat, trip.pickup_lng, trip.pickup_address);
  if (isErrand(trip)) {
    useRider.getState().setDraft({
      again, garageToken: null, errandType: trip.errand_type ?? "inspection",
      pickup: from,
      errandStop: place(trip.stop_lat!, trip.stop_lng!, trip.stop_address ?? null),
    });
    return "/errand";
  }
  useRider.getState().setDraft({ again, pickup: useRider.getState().pickup ?? from, scheduledAt: later ? "pick" : null, forOther: false });
  return "/search";
}

export function AgainLine() {
  const { again, setDraft } = useRider();
  if (!again) return null;
  return (
    <View style={{ flexDirection: "row", alignItems: "center", gap: 12, backgroundColor: color.paper, borderRadius: 20, padding: 14 }}>
      <Icon name="user" size={22} color={color.primaryDeep} />
      <View style={{ flex: 1 }}>
        <Text style={type.bodyStrong}>{tr("Mời {0} trước", again.name)}</Text>
        <Text style={type.caption}>{tr("Nếu đang bận hoặc ở xa, GoAn tìm tài xế khác ngay.")}</Text>
      </View>
      <Pressable accessibilityRole="button" accessibilityLabel={tr("Không cần đúng người này")} hitSlop={12} onPress={() => { tap(); setDraft({ again: null }); }}>
        <Icon name="x" size={18} color={color.muted} />
      </Pressable>
    </View>
  );
}
