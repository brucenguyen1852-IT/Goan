import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Text } from "react-native";
import { isErrand, serviceName, tripPlace, Empty, H1, Note, Row, Screen, Section, TRIP_STATUS_LABEL, formatDate, formatTime, formatVnd, type, type Trip, tr, Icon } from "@goan/mobile";
import { api } from "@/api";

export default function History() {
  const router = useRouter();
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.get<Trip[]>("/trips?limit=50").then(setTrips).catch((e: Error) => setError(e.message)); }, []);
  return (
    <Screen back>
      <H1>{tr("Chuyến đã chạy")}</H1>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section>
        {trips?.map((t, i) => (
          <Row key={t.id} title={isErrand(t) ? `${serviceName(t)}, ${tripPlace(t) ?? ""}` : t.dropoff_address ?? tr("Chuyến lái hộ")} subtitle={`${formatDate(t.requested_at)}, ${formatTime(t.requested_at)}. ${TRIP_STATUS_LABEL[t.status]}`} icon={<Icon name="steering" size={20} />}
            right={<Text style={type.bodyStrong}>{t.driver_payout ? formatVnd(t.driver_payout) : ""}</Text>} last={i === trips.length - 1} onPress={() => router.push(`/trip/${t.id}`)} />
        ))}
        {trips && !trips.length ? <Empty illo="steering" title={tr("Chưa có chuyến nào. Bật nhận chuyến ở tab Ca làm.")} /> : null}
      </Section>
    </Screen>
  );
}
