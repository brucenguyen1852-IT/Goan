import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useRef, useState } from "react";
import { Modal, Pressable, Text, View } from "react-native";
import { Button, Card, Empty, Field, H1, Note, P, Row, Screen, Section, Illo, color, font, formatDate, formatTime, formatVnd, parseServerDate, type, type DriverProfile, type EscrowSummary, type Wallet, type WalletTransaction, tr, lz, uuid, Icon } from "@goan/mobile";
import { api } from "@/api";

const TX: Record<WalletTransaction["type"], string> = lz(() => ({ trip_payout: tr("Thu nhập chuyến"), escrow_hold: tr("Trích ký quỹ"), payout_withdrawal: tr("Rút tiền"), incentive: tr("Thưởng chương trình"), cash_collected: tr("Tiền khách trả bạn"), debt_settlement: tr("Nộp tiền cho GoAn") }));
const OUT: WalletTransaction["type"][] = ["payout_withdrawal", "escrow_hold", "cash_collected"];

const DAY = 86_400_000;
const VN = 7 * 3_600_000;
const WEEKDAY = ["CN", "T2", "T3", "T4", "T5", "T6", "T7"];

function Week({ txs }: { txs: WalletTransaction[] }) {
  const today = Math.floor((Date.now() + VN) / DAY);
  const days = Array.from({ length: 7 }, (_, i) => ({ day: today - 6 + i, sum: 0, trips: 0 }));
  for (const t of txs) {
    if (t.type !== "trip_payout") continue;
    const d = Math.floor((parseServerDate(t.created_at).getTime() + VN) / DAY);
    const slot = days.find((x) => x.day === d);
    if (slot) { slot.sum += Number(t.amount); slot.trips += 1; }
  }
  const max = Math.max(1, ...days.map((d) => d.sum));
  const week = days.reduce((a, d) => a + d.sum, 0);
  const trips = days.reduce((a, d) => a + d.trips, 0);
  const last = days[6]!;
  return (
    <View style={{ gap: 14 }}>
      <View style={{ flexDirection: "row", gap: 8 }}>
        <View style={{ flex: 1, backgroundColor: color.canvas, borderRadius: 16, padding: 12 }}>
          <Text style={type.caption}>{tr("Hôm nay")}</Text>
          <Text style={{ fontFamily: font.bold, fontSize: 19, color: color.ink }}>{formatVnd(last.sum)}</Text>
          <Text style={type.caption}>{last.trips} {tr("chuyến")}</Text>
        </View>
        <View style={{ flex: 1, backgroundColor: color.canvas, borderRadius: 16, padding: 12 }}>
          <Text style={type.caption}>{tr("7 ngày")}</Text>
          <Text style={{ fontFamily: font.bold, fontSize: 19, color: color.ink }}>{formatVnd(week)}</Text>
          <Text style={type.caption}>{trips} {tr("chuyến")}</Text>
        </View>
      </View>
      <View accessibilityLabel={tr("Thu nhập 7 ngày: {0}", formatVnd(week))} style={{ flexDirection: "row", alignItems: "flex-end", gap: 8, height: 120 }}>
        {days.map((d) => {
          const wd = WEEKDAY[new Date(d.day * DAY).getUTCDay()];
          const isToday = d.day === today;
          return (
            <View key={d.day} style={{ flex: 1, alignItems: "center", gap: 6 }}>
              <View style={{ width: "100%", height: 90, justifyContent: "flex-end" }}>
                <View style={{ height: Math.max(3, (d.sum / max) * 90), borderRadius: 6, backgroundColor: isToday ? color.accent : d.sum ? color.ink : color.line }} />
              </View>
              <Text style={[type.caption, { fontSize: 12.5, color: isToday ? color.primaryDeep : color.muted }]}>{isToday ? "Nay" : wd}</Text>
            </View>
          );
        })}
      </View>
    </View>
  );
}

export default function Earnings() {
  const router = useRouter();
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [txs, setTxs] = useState<WalletTransaction[]>([]);
  const [escrow, setEscrow] = useState<EscrowSummary | null>(null);
  const [me, setMe] = useState<DriverProfile | null>(null);
  const [open, setOpen] = useState(false);
  const [amount, setAmount] = useState("");
  const [sending, setSending] = useState(false);
  const attempt = useRef<{ n: number; key: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([api.get<Wallet>("/drivers/me/wallet"), api.get<WalletTransaction[]>("/drivers/me/wallet/transactions"), api.get<EscrowSummary>("/drivers/me/escrow"), api.get<DriverProfile>("/drivers/me")])
      .then(([w, t, e, p]) => { setWallet(w); setTxs(t); setEscrow(e); setMe(p); })
      .catch((e: Error) => setError(e.message));
  }, []);
  useFocusEffect(load);

  async function withdraw() {
    const n = Number(amount.replace(/\D/g, ""));
    if (!me || sending) return;
    if (!(n >= 50000)) return setError(tr("Số tiền rút tối thiểu 50.000đ."));
    if (attempt.current?.n !== n) attempt.current = { n, key: uuid() };
    setSending(true);
    try {
      await api.post(`/drivers/${me.user_id}/wallet/withdraw`, { amount: n }, { idempotent: attempt.current.key });
      attempt.current = null;
      setOpen(false);
      setNotice(tr("Đã gửi lệnh rút. Kế toán chuyển khoản trong ngày làm việc, theo dõi ở mục Hỗ trợ."));
      load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  }

  async function refund() {
    if (!me) return;
    try {
      await api.post(`/drivers/${me.user_id}/escrow/request-refund`, {}, { idempotent: true });
      setNotice(tr("Đã ghi nhận yêu cầu hoàn ký quỹ. Hoàn sau 45 ngày kể từ khi ngưng hợp tác."));
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const balance = Number(wallet?.available_balance ?? 0) + Number(wallet?.pending_balance ?? 0);
  const debt = balance < 0 ? -balance : 0;
  const pct = escrow ? Math.min(1, Number(escrow.escrow_balance) / Number(escrow.escrow_target)) : 0;
  return (
    <Screen tabs>
      <H1>{tr("Thu nhập")}</H1>
      <View style={{ backgroundColor: color.brand, borderRadius: 26, padding: 20, gap: 6, overflow: "hidden" }}>
        <View style={{ position: "absolute", right: 18, top: 16 }}><Illo name="coins" size={80} /></View>
        {debt > 0 ? (
          <>
            <Text style={{ color: "rgba(255,255,255,0.88)", fontFamily: font.regular, fontSize: 14, lineHeight: 20, paddingRight: 84 }}>{tr("Phần cần nộp lại GoAn từ các chuyến thu tiền mặt")}</Text>
            <Text style={{ color: "#FFFFFF", fontFamily: font.bold, fontSize: 38, letterSpacing: -1 }}>{formatVnd(debt)}</Text>
            <Text style={{ color: "rgba(255,255,255,0.88)", fontFamily: font.regular, fontSize: 14, lineHeight: 20, paddingRight: 84 }}>{tr("Vượt 500.000đ sẽ tạm ngưng nhận chuyến.")}</Text>
            <Pressable accessibilityRole="button" onPress={() => router.push("/debt")} style={{ marginTop: 8, minHeight: 52, borderRadius: 16, backgroundColor: "#FFFFFF", alignItems: "center", justifyContent: "center" }}>
              <Text style={{ fontFamily: font.bold, fontSize: 16.5, color: "#0B3A63" }}>{tr("Nộp bằng mã QR ngân hàng")}</Text>
            </Pressable>
          </>
        ) : (
          <>
            <Text style={{ color: "rgba(255,255,255,0.88)", fontFamily: font.regular, fontSize: 14, lineHeight: 20, paddingRight: 84 }}>{tr("Số dư khả dụng")}</Text>
            <Text style={{ color: color.onColor, fontFamily: font.bold, fontSize: 40, letterSpacing: -1 }}>{formatVnd(wallet?.available_balance)}</Text>
            <Text style={{ color: "rgba(255,255,255,0.88)", fontFamily: font.regular, fontSize: 14, lineHeight: 20 }}>{tr("Đang chờ 24 giờ:")} {formatVnd(wallet?.pending_balance)}</Text>
            <Pressable accessibilityRole="button" disabled={Number(wallet?.available_balance ?? 0) <= 0} onPress={() => { setAmount(String(Math.floor(Number(wallet?.available_balance ?? 0)))); setOpen(true); }} style={{ marginTop: 8, minHeight: 52, borderRadius: 16, backgroundColor: color.paper, alignItems: "center", justifyContent: "center", opacity: Number(wallet?.available_balance ?? 0) > 0 ? 1 : 0.5 }}>
              <Text style={{ fontFamily: font.semibold, fontSize: 17, color: color.text }}>{tr("Rút tiền")}</Text>
            </Pressable>
          </>
        )}
      </View>
      <Card><Week txs={txs} /></Card>
      {escrow ? (
        <Card>
          <View style={{ flexDirection: "row", justifyContent: "space-between" }}><Text style={type.bodyStrong}>{tr("Ký quỹ")}</Text><Text style={type.bodyStrong}>{formatVnd(escrow.escrow_balance)} / {formatVnd(escrow.escrow_target)}</Text></View>
          <View style={{ height: 6, borderRadius: 3, backgroundColor: color.field }}><View style={{ height: 6, borderRadius: 3, width: `${pct * 100}%`, backgroundColor: color.ink }} /></View>
          <P muted>{tr("Mỗi chuyến trích 15% phần bạn nhận cho tới khi đủ. Hoàn lại sau 45 ngày kể từ khi ngưng hợp tác.")}</P>
          {escrow.refund_scheduled_at ? <P muted>{tr("Dự kiến hoàn ngày")} {formatDate(escrow.refund_scheduled_at)}.</P> : <Button variant="secondary" title={tr("Yêu cầu hoàn ký quỹ")} onPress={refund} />}
        </Card>
      ) : null}
      {notice ? <Note>{notice}</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section><Row title={tr("Chuyến đã chạy")} subtitle={tr("Đối soát cước và thu nhập từng chuyến")} icon={<Icon name="list" size={20} />} onPress={() => router.push("/history")} /><Row title={tr("Tài khoản nhận tiền")} subtitle={tr("Khách chuyển khoản và tiền rút về đây")} icon={<Icon name="credit-card" size={20} />} onPress={() => router.push("/bank")} last /></Section>
      <Section title={tr("Giao dịch")}>
        {txs.map((t, i) => (
          <Row key={t.id} title={TX[t.type]} subtitle={`${formatDate(t.created_at)}, ${formatTime(t.created_at)}${t.released ? "" : t.type === "trip_payout" || t.type === "incentive" ? tr(". Đang chờ 24 giờ") : ""}`}
            right={<Text style={[type.bodyStrong, { color: OUT.includes(t.type) ? color.ink : color.positive }]}>{OUT.includes(t.type) ? "−" : "+"}{formatVnd(Math.abs(Number(t.amount)))}</Text>} last={i === txs.length - 1} />
        ))}
        {!txs.length ? <Empty illo="coins" title={tr("Chưa có giao dịch. Thu nhập chuyến đầu tiên sẽ hiện ở đây.")} /> : null}
      </Section>
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: color.scrim }} onPress={() => setOpen(false)} accessibilityLabel={tr("Đóng")} />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 28, borderTopRightRadius: 28, padding: 20, paddingBottom: 34, gap: 12 }}>
          <H1>{tr("Rút tiền")}</H1>
          <P muted>{tr("Về tài khoản ngân hàng đã đăng ký. Tối thiểu 50.000đ.")}</P>
          <Field label={tr("Số tiền")} keyboardType="number-pad" value={amount} onChangeText={setAmount} />
          {error ? <Note tone="danger">{error}</Note> : null}
          <Button title={tr("Xác nhận rút")} loading={sending} onPress={withdraw} />
        </View>
      </Modal>
    </Screen>
  );
}
