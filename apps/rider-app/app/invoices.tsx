import AsyncStorage from "@react-native-async-storage/async-storage";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { Button, Card, Empty, Field, H1, Note, P, Screen, color, font, formatDate, formatVnd, paidAmount, tr, type, type Ticket, type Trip } from "@goan/mobile";
import { api } from "@/api";

interface Buyer { company: string; tax: string; address: string; email: string }
const KEY = "goan.rider.invoice.v1";
const EMPTY: Buyer = { company: "", tax: "", address: "", email: "" };
const buyerError = (b: Buyer) =>
  !b.company.trim() ? tr("Nhập tên công ty.") : !/^\d{10}(-?\d{3})?$/.test(b.tax.trim()) ? tr("Mã số thuế có 10 hoặc 13 số.") : !b.address.trim() ? tr("Nhập địa chỉ công ty.") : !/^\S+@\S+\.\S+$/.test(b.email.trim()) ? tr("Email chưa đúng dạng.") : null;

/** Biên nhận từng chuyến và yêu cầu hoá đơn VAT. Hoá đơn do nhân viên xuất, app gửi yêu cầu kèm chuyến. */
export default function Invoices() {
  const router = useRouter();
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const [asked, setAsked] = useState<Record<string, string>>({});
  const [buyer, setBuyer] = useState<Buyer>(EMPTY);
  const [editing, setEditing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { AsyncStorage.getItem(KEY).then((v) => { if (v) setBuyer(JSON.parse(v) as Buyer); }).catch(() => undefined); }, []);
  useFocusEffect(useCallback(() => {
    api.get<Trip[]>("/trips").then((l) => setTrips(l.filter((t) => t.final_fare && (t.status === "completed" || t.status === "rated")))).catch((e: Error) => setError(e.message));
    api.get<Ticket[]>("/support/tickets").then((l) => setAsked(Object.fromEntries(l.filter((t) => t.trip_id && t.subject.startsWith("Hoá đơn VAT")).map((t) => [t.trip_id as string, t.code])))).catch(() => undefined);
  }, []));

  async function request(t: Trip) {
    const bad = buyerError(buyer);
    if (bad) return setError(bad);
    setBusy(true);
    setError(null);
    try {
      await AsyncStorage.setItem(KEY, JSON.stringify(buyer));
      const r = await api.post<Ticket>("/support/tickets", {
        subject: `Hoá đơn VAT chuyến ${t.id.slice(0, 8).toUpperCase()}`, category: "payment", priority: "normal", trip_id: t.id,
        body: `Công ty: ${buyer.company.trim()}\nMã số thuế: ${buyer.tax.trim()}\nĐịa chỉ: ${buyer.address.trim()}\nEmail nhận: ${buyer.email.trim()}\nSố tiền: ${formatVnd(paidAmount(t))}`,
      }, { idempotent: true });
      setAsked((a) => ({ ...a, [t.id]: r.code }));
      setEditing(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const set = (k: keyof Buyer) => (v: string) => setBuyer((b) => ({ ...b, [k]: v }));
  return (
    <Screen back>
      <H1>{tr("Hoá đơn")}</H1>
      <P muted>{tr("Chạm vào chuyến để xem biên nhận. Cần hoá đơn VAT thì gửi yêu cầu, CSKH xuất và gửi qua email.")}</P>
      {error && !editing ? <Note tone="danger">{error}</Note> : null}
      {trips && !trips.length ? <Card><Empty illo="doc" title={tr("Đi xong chuyến đầu tiên là có biên nhận ở đây.")} /></Card> : null}
      {trips?.map((t) => (
        <Card key={t.id}>
          <Pressable accessibilityRole="button" onPress={() => router.push(`/trip-detail/${t.id}`)} style={({ pressed }) => [{ flexDirection: "row", gap: 12 }, pressed && { opacity: 0.6 }]}>
            <View style={{ flex: 1, gap: 2 }}><Text numberOfLines={1} style={type.bodyStrong}>{t.dropoff_address ?? tr("Chuyến lái hộ")}</Text><Text style={type.caption}>{formatDate(t.requested_at)}</Text></View>
            <Text style={type.title}>{formatVnd(paidAmount(t))}</Text>
          </Pressable>
          {asked[t.id] ? <Text style={type.caption}>{tr("Đã yêu cầu hoá đơn VAT, mã {0}", asked[t.id]!)}</Text> : editing === t.id ? (
            <View style={{ gap: 10, marginTop: 6 }}>
              <Field label={tr("Tên công ty")} value={buyer.company} onChangeText={set("company")} />
              <Field label={tr("Mã số thuế")} value={buyer.tax} onChangeText={set("tax")} keyboardType="numbers-and-punctuation" />
              <Field label={tr("Địa chỉ công ty")} value={buyer.address} onChangeText={set("address")} />
              <Field label={tr("Email nhận hoá đơn")} value={buyer.email} onChangeText={set("email")} keyboardType="email-address" autoCapitalize="none" />
              {error ? <Note tone="danger">{error}</Note> : null}
              <Button title={tr("Gửi yêu cầu")} loading={busy} onPress={() => request(t)} />
              <Button variant="secondary" title={tr("Huỷ")} onPress={() => { setEditing(null); setError(null); }} />
            </View>
          ) : <Pressable accessibilityRole="button" hitSlop={10} onPress={() => { setEditing(t.id); setError(null); }}><Text style={{ fontFamily: font.semibold, fontSize: 14.5, color: color.primaryDeep }}>{tr("Yêu cầu hoá đơn VAT")}</Text></Pressable>}
        </Card>
      ))}
    </Screen>
  );
}
