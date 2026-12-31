import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useMemo, useState } from "react";
import { Alert, Pressable, ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { isErrand, serviceName, tripPlace, Appear, Empty, Note, TAB_SPACE, TRIP_STATUS_LABEL, color, font, formatDate, formatTime, formatVnd, paidAmount, parseServerDate, tap, type, type Trip, tr, parseTs, RouteLines, elevation } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

const LIVE = ["requested", "matching", "matched", "driver_arriving", "qr_verified", "in_progress"];
const short = (a: string | null) => (a ? a.split(",")[0]!.trim() : tr("Chuyến lái hộ"));
const isScheduled = (t: Trip) => t.status === "requested" && !!t.scheduled_at && parseTs(t.scheduled_at).getTime() - Date.now() > 20 * 60000;
const isDone = (t: Trip) => t.status === "completed" || t.status === "rated";
const isCancelled = (t: Trip) => t.status.startsWith("cancelled") || t.status === "no_driver_found";

type Filter = "all" | "scheduled" | "done" | "cancelled";

function vnDay(iso: string): string {
  const d = new Date(parseServerDate(iso).getTime() + 7 * 3600_000);
  const now = new Date(Date.now() + 7 * 3600_000);
  const key = (x: Date) => `${x.getUTCFullYear()}-${x.getUTCMonth()}-${x.getUTCDate()}`;
  const y = new Date(now.getTime() - 86_400_000);
  if (key(d) === key(now)) return tr("Hôm nay");
  if (key(d) === key(y)) return tr("Hôm qua");
  if (d.getTime() > now.getTime() && d.getTime() - now.getTime() < 2 * 86_400_000) return tr("Ngày mai");
  return `${String(d.getUTCDate()).padStart(2, "0")}/${String(d.getUTCMonth() + 1).padStart(2, "0")}/${d.getUTCFullYear()}`;
}

function statusOf(t: Trip): { label: string; tone: string } {
  if (isScheduled(t)) return { label: tr("Đã hẹn"), tone: color.primaryDeep };
  if (LIVE.includes(t.status)) return { label: tr("Đang diễn ra"), tone: color.primaryDeep };
  if (isDone(t)) return { label: tr("Hoàn thành"), tone: color.positive };
  return { label: TRIP_STATUS_LABEL[t.status] ?? t.status, tone: color.muted };
}

function TripCard({ t, onOpen, onRebook, onCancel }: { t: Trip; onOpen: () => void; onRebook: () => void; onCancel: () => void }) {
  const sched = isScheduled(t);
  const at = sched ? t.scheduled_at! : t.requested_at;
  const amount = !t.final_fare && Number(t.cancellation_fee) > 0 ? formatVnd(t.cancellation_fee) : t.final_fare || t.estimated_fare ? formatVnd(paidAmount(t)) : "";
  const status = statusOf(t);
  const act = sched ? { label: tr("Huỷ hẹn"), tint: color.danger, run: onCancel } : (isDone(t) || isCancelled(t)) && t.dropoff_lat != null ? { label: tr("Đặt lại"), tint: color.primaryDeep, run: onRebook } : null;
  return (
    <Pressable accessibilityRole="button" onPress={() => { tap(); onOpen(); }}
      style={({ pressed }) => [{ backgroundColor: color.paper, borderRadius: 20, padding: 16, paddingBottom: 6, gap: 12, ...elevation() }, pressed && { opacity: 0.85 }]}>
      <RouteLines from={short(t.pickup_address)} to={isErrand(t) ? `${serviceName(t)}, ${short(tripPlace(t))}` : short(tripPlace(t))} />
      <View style={{ flexDirection: "row", flexWrap: "wrap", alignItems: "center", columnGap: 8, minHeight: 56, borderTopWidth: 1, borderTopColor: color.line }}>
        <View style={{ flexGrow: 1, flexShrink: 1, flexBasis: 104, paddingVertical: 8 }}>
          <Text style={[type.caption, { fontFamily: font.semibold, color: status.tone }]}>{status.label}</Text>
          <Text style={type.caption}>{sched ? `${formatTime(at)}, ${formatDate(at)}` : formatTime(at)}</Text>
        </View>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 8, marginLeft: "auto" }}>
        <Text style={[type.title, isCancelled(t) && !Number(t.cancellation_fee) ? { color: color.muted, textDecorationLine: "line-through" } : null]}>{amount}</Text>
        {act ? <Pressable accessibilityRole="button" hitSlop={8} onPress={() => { tap(); act.run(); }} style={{ minHeight: 44, paddingLeft: 12, justifyContent: "center" }}><Text style={{ fontFamily: font.semibold, fontSize: 15, color: act.tint }}>{act.label}</Text></Pressable> : null}
        </View>
      </View>
    </Pressable>
  );
}

export default function Trips() {
  const router = useRouter();
  const setDraft = useRider((s) => s.setDraft);
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const load = useCallback(() => { api.get<Trip[]>("/trips").then((t) => { setTrips(t); setError(null); }).catch((e: Error) => setError(e.message)); }, []);
  useFocusEffect(load);

  const groups = useMemo(() => {
    const list = (trips ?? []).filter((t) =>
      filter === "all" ? true : filter === "scheduled" ? isScheduled(t) : filter === "done" ? isDone(t) : isCancelled(t));
    const scheduled = list.filter(isScheduled).sort((a, b) => a.scheduled_at!.localeCompare(b.scheduled_at!));
    const rest = list.filter((t) => !isScheduled(t));
    const out: { day: string; items: Trip[] }[] = [];
    if (scheduled.length) out.push({ day: tr("Sắp tới"), items: scheduled });
    for (const t of rest) {
      const d = vnDay(t.requested_at ?? t.scheduled_at ?? new Date().toISOString());
      const g = out.find((x) => x.day === d);
      if (g) g.items.push(t); else out.push({ day: d, items: [t] });
    }
    return out;
  }, [trips, filter]);

  function cancel(t: Trip) {
    Alert.alert(tr("Huỷ chuyến hẹn?"), tr("{0} {1} · {2}. Huỷ lúc này không mất phí.", vnDay(t.scheduled_at!), formatTime(t.scheduled_at), short(tripPlace(t))), [
      { text: tr("Giữ lại"), style: "cancel" },
      { text: tr("Huỷ hẹn"), style: "destructive", onPress: () => api.post(`/trips/${t.id}/cancel`, { reason: tr("Khách huỷ chuyến hẹn") }, { idempotent: true }).then(() => { tap(); load(); }).catch((e: Error) => setError(e.message)) },
    ]);
  }
  function rebook(t: Trip) {
    if (isErrand(t)) {
      setDraft({
        pickup: { lat: t.pickup_lat, lng: t.pickup_lng, name: short(t.pickup_address), address: t.pickup_address ?? "" },
        errandStop: { lat: t.stop_lat!, lng: t.stop_lng!, name: short(t.stop_address ?? null), address: t.stop_address ?? "" },
        errandType: t.errand_type ?? "inspection",
        garageToken: null, again: null,
      });
      return router.push("/errand");
    }
    setDraft({
      pickup: { lat: t.pickup_lat, lng: t.pickup_lng, name: short(t.pickup_address), address: t.pickup_address ?? "" },
      dropoff: { lat: t.dropoff_lat!, lng: t.dropoff_lng!, name: short(t.dropoff_address), address: t.dropoff_address ?? "" },
      scheduledAt: null, forOther: false, again: null,
    });
    router.push("/quote");
  }

  const FILTERS: [Filter, string][] = [["all", tr("Tất cả")], ["scheduled", tr("Đã hẹn")], ["done", tr("Hoàn thành")], ["cancelled", tr("Đã huỷ")]];
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: color.canvas }} edges={["top"]}>
      <ScrollView contentContainerStyle={{ paddingHorizontal: 16, paddingTop: 12, gap: 14, paddingBottom: TAB_SPACE }}>
        <Text accessibilityRole="header" style={type.display}>{tr("Hoạt động")}</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginHorizontal: -16 }} contentContainerStyle={{ paddingHorizontal: 16, gap: 8 }}>
          {FILTERS.map(([k, label]) => {
            const on = filter === k;
            return (
              <Pressable key={k} accessibilityRole="tab" accessibilityState={{ selected: on }} onPress={() => { tap(); setFilter(k); }}
                style={[{ height: 40, paddingHorizontal: 16, borderRadius: 20, justifyContent: "center", backgroundColor: on ? color.ink : color.field }]}>
                <Text style={{ fontFamily: font.semibold, fontSize: 15, color: on ? color.onInk : color.text }}>{label}</Text>
              </Pressable>
            );
          })}
        </ScrollView>
        {error ? <Note tone="danger">{error}</Note> : null}
        {groups.map((g, gi) => (
          <View key={g.day} style={{ gap: 12 }}>
            <Text style={[type.caption, { fontSize: 14, marginTop: 4 }]}>{g.day}</Text>
            {g.items.map((t, i) => (
              <Appear key={t.id} delay={(gi + i) * 40}>
                <TripCard t={t} onOpen={() => router.push(LIVE.includes(t.status) && !isScheduled(t) ? `/trip/${t.id}` : `/trip-detail/${t.id}`)} onRebook={() => rebook(t)} onCancel={() => cancel(t)} />
              </Appear>
            ))}
          </View>
        ))}
        {trips && !groups.length ? (
          <View style={{ paddingTop: 32 }}><Empty illo="steering" title={filter === "all" ? tr("Bạn chưa có chuyến nào.") : tr("Không có chuyến nào trong mục này.")} /></View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}
