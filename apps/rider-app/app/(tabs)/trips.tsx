import { Feather } from "@expo/vector-icons";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Text, View } from "react-native";
import { Empty, H1, Note, Row, Screen, TRIP_STATUS_LABEL, formatDate, formatTime, formatVnd, type, type Trip } from "@goan/mobile";
import { api } from "@/api";

export default function Trips() {
  const router = useRouter();
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useFocusEffect(useCallback(() => {
    api.get<Trip[]>("/trips").then(setTrips).catch((e: Error) => setError(e.message));
  }, []));
  return (
    <Screen>
      <H1>Chuyến đi</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      <View>
        {trips?.map((t, i) => (
          <Row key={t.id} title={t.dropoff_address ?? "Chuyến lái hộ"} subtitle={`${formatDate(t.requested_at)}, ${formatTime(t.requested_at)}. ${TRIP_STATUS_LABEL[t.status]}`}
            icon={<Feather name="truck" size={20} />} right={<Text style={type.bodyStrong}>{t.final_fare ? formatVnd(t.final_fare) : Number(t.cancellation_fee) > 0 ? formatVnd(t.cancellation_fee) : ""}</Text>}
            onPress={() => router.push(`/trip-detail/${t.id}`)} last={i === trips.length - 1} />
        ))}
        {trips && !trips.length ? <Empty title="Bạn chưa có chuyến nào. Chuyến đầu tiên sẽ hiện ở đây." /> : null}
      </View>
    </Screen>
  );
}
