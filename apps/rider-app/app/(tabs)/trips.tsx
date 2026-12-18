import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Alert, Pressable, ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Appear, Empty, Note, TRIP_STATUS_LABEL, color, font, formatDate, formatTime, formatVnd, paidAmount, tap, type, type Trip, tr, Icon, parseTs } from "@goan/mobile";
import { api } from "@/api";

const LIVE = ["requested", "matching", "matched", "driver_arriving", "qr_verified", "in_progress"];
const short = (a: string | null) => (a ? a.split(",")[0]!.trim() : tr("Chuyến lái hộ"));
const isScheduled = (t: Trip) => t.status === "requested" && !!t.scheduled_at && parseTs(t.scheduled_at).getTime() - Date.now() > 20 * 60000;

function dayLabel(iso: string): string {
  const d = new Date(iso);
  const today = new Date();
  const tomorrow = new Date(); tomorrow.setDate(today.getDate() + 1);
  if (d.toDateString() === today.toDateString()) return tr("Hôm nay");
  if (d.toDateString() === tomorrow.toDateString()) return tr("Ngày mai");
  return formatDate(iso);
}

export default function Trips() {
  const router = useRouter();
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => { api.get<Trip[]>("/trips").then(setTrips).catch((e: Error) => setError(e.message)); }, []);
  useFocusEffect(load);

  const scheduled = (trips ?? []).filter(isScheduled).sort((a, b) => a.scheduled_at!.localeCompare(b.scheduled_at!));
  const past = (trips ?? []).filter((t) => !isScheduled(t));

  function cancel(t: Trip) {
    Alert.alert(tr("Huỷ chuyến hẹn?"), tr("{0} {1} · {2}. Huỷ lúc này không mất phí.", dayLabel(t.scheduled_at!), formatTime(t.scheduled_at), short(t.dropoff_address)), [
      { text: tr("Giữ lại"), style: "cancel" },
      { text: tr("Huỷ hẹn"), style: "destructive", onPress: () => api.post(`/trips/${t.id}/cancel`, { reason: tr("Khách huỷ chuyến hẹn") }, { idempotent: true }).then(() => { tap(); load(); }).catch((e: Error) => setError(e.message)) },
    ]);
  }

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.canvas }} edges={["top"]}>
      <ScrollView contentContainerStyle={{ padding: 16, gap: 16, paddingBottom: 32 }}>
        <Text accessibilityRole="header" style={type.display}>{tr("Hoạt động")}</Text>
        {error ? <Note tone="danger">{error}</Note> : null}
        {scheduled.length ? (
          <View style={{ gap: 8 }}>
            <Text style={type.title}>{tr("Đã hẹn")}</Text>
            {scheduled.map((t, i) => (
              <Appear key={t.id} delay={i * 60}>
                <View style={{ backgroundColor: color.paper, borderRadius: 14, padding: 14, gap: 12 }}>
                  <View style={{ flexDirection: "row", alignItems: "center", gap: 14 }}>
                    <View style={{ width: 64 }}>
                      <Text style={type.caption}>{dayLabel(t.scheduled_at!)}</Text>
                      <Text style={{ fontFamily: font.bold, fontSize: 24, color: color.ink }}>{formatTime(t.scheduled_at)}</Text>
                    </View>
                    <View style={{ flex: 1, minWidth: 0 }}>
                      <Text numberOfLines={1} style={type.bodyStrong}>{short(t.pickup_address)} → {short(t.dropoff_address)}</Text>
                      <Text style={type.caption}>{tr("Ước tính")} {formatVnd(t.estimated_fare ?? 0)} {tr("· tìm tài xế trước 20 phút")}</Text>
                    </View>
                  </View>
                  <Pressable accessibilityRole="button" onPress={() => cancel(t)} style={{ height: 40, borderRadius: 10, borderWidth: 1, borderColor: color.border, alignItems: "center", justifyContent: "center" }}>
                    <Text style={{ fontFamily: font.semibold, fontSize: 14.5, color: color.danger }}>{tr("Huỷ hẹn")}</Text>
                  </Pressable>
                </View>
              </Appear>
            ))}
          </View>
        ) : null}
        <View style={{ gap: 8 }}>
          {scheduled.length ? <Text style={type.title}>{tr("Đã đi")}</Text> : null}
          <View style={{ backgroundColor: color.paper, borderRadius: 14, paddingHorizontal: 14 }}>
            {past.map((t, i) => {
              const live = LIVE.includes(t.status);
              const amount = t.final_fare ? formatVnd(paidAmount(t)) : Number(t.cancellation_fee) > 0 ? formatVnd(t.cancellation_fee) : "";
              return (
                <Pressable key={t.id} accessibilityRole="button" onPress={() => router.push(live ? `/trip/${t.id}` : `/trip-detail/${t.id}`)}
                  style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 13, borderBottomWidth: i === past.length - 1 ? 0 : 1, borderBottomColor: color.line }, pressed && { opacity: 0.6 }]}>
                  <View style={{ width: 34, height: 34, borderRadius: 17, backgroundColor: live ? color.greenSoft : color.field, alignItems: "center", justifyContent: "center" }}>
                    <Icon name={live ? "navigation" : t.status.startsWith("cancelled") || t.status === "no_driver_found" ? "x" : "check"} size={16} color={live ? color.greenDeep : color.text} />
                  </View>
                  <View style={{ flex: 1, minWidth: 0 }}>
                    <Text numberOfLines={1} style={type.bodyStrong}>{short(t.dropoff_address)}</Text>
                    <Text numberOfLines={1} style={type.caption}>{formatDate(t.requested_at)}, {formatTime(t.requested_at)} · {TRIP_STATUS_LABEL[t.status]}</Text>
                  </View>
                  <Text style={type.bodyStrong}>{amount}</Text>
                </Pressable>
              );
            })}
            {trips && !past.length ? <Empty title={tr("Bạn chưa có chuyến nào. Chuyến đầu tiên sẽ hiện ở đây.")} /> : null}
          </View>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}
