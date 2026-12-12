import { Feather } from "@expo/vector-icons";
import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useState } from "react";
import { Modal, Pressable, Text, View } from "react-native";
import { Button, Empty, Field, H1, Note, P, Row, Screen, color, font, formatDate, formatTime, formatVnd, type, type DriverProfile, type EscrowSummary, type Wallet, type WalletTransaction } from "@goan/mobile";
import { api } from "@/api";

const TX: Record<WalletTransaction["type"], string> = { trip_payout: "Thu nhập chuyến", escrow_hold: "Trích ký quỹ", payout_withdrawal: "Rút tiền" };

export default function Earnings() {
  const router = useRouter();
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [txs, setTxs] = useState<WalletTransaction[]>([]);
  const [escrow, setEscrow] = useState<EscrowSummary | null>(null);
  const [me, setMe] = useState<DriverProfile | null>(null);
  const [open, setOpen] = useState(false);
  const [amount, setAmount] = useState("");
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
    if (!me) return;
    if (!(n >= 50000)) return setError("Số tiền rút tối thiểu 50.000đ.");
    try {
      await api.post(`/drivers/${me.user_id}/wallet/withdraw`, { amount: n }, { idempotent: true });
      setOpen(false);
      setNotice("Đã tạo lệnh rút. Bộ phận tài chính duyệt trong ngày làm việc.");
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function refund() {
    if (!me) return;
    try {
      await api.post(`/drivers/${me.user_id}/escrow/request-refund`, {}, { idempotent: true });
      setNotice("Đã ghi nhận yêu cầu hoàn ký quỹ. Hoàn sau 45 ngày kể từ khi ngưng hợp tác.");
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const pct = escrow ? Math.min(1, Number(escrow.escrow_balance) / Number(escrow.escrow_target)) : 0;
  return (
    <Screen>
      <H1>Thu nhập</H1>
      <View style={{ backgroundColor: color.ink, borderRadius: 14, padding: 18, gap: 6 }}>
        <Text style={{ color: "#BDBDBD", fontFamily: font.regular, fontSize: 14.5 }}>Số dư khả dụng</Text>
        <Text style={{ color: color.paper, fontFamily: font.bold, fontSize: 40, letterSpacing: -1 }}>{formatVnd(wallet?.available_balance)}</Text>
        <Text style={{ color: "#BDBDBD", fontFamily: font.regular, fontSize: 14.5 }}>Đang chờ 24 giờ: {formatVnd(wallet?.pending_balance)}</Text>
        <Pressable accessibilityRole="button" onPress={() => { setAmount(String(Math.floor(Number(wallet?.available_balance ?? 0)))); setOpen(true); }} style={{ marginTop: 8, minHeight: 52, borderRadius: 8, backgroundColor: color.paper, alignItems: "center", justifyContent: "center" }}>
          <Text style={{ fontFamily: font.semibold, fontSize: 17 }}>Rút tiền</Text>
        </Pressable>
      </View>
      {escrow ? (
        <View style={{ gap: 8 }}>
          <View style={{ flexDirection: "row", justifyContent: "space-between" }}><Text style={type.bodyStrong}>Ký quỹ</Text><Text style={type.bodyStrong}>{formatVnd(escrow.escrow_balance)} / {formatVnd(escrow.escrow_target)}</Text></View>
          <View style={{ height: 6, borderRadius: 3, backgroundColor: color.field }}><View style={{ height: 6, borderRadius: 3, width: `${pct * 100}%`, backgroundColor: color.ink }} /></View>
          <P muted>Không phải nộp trước. Mỗi chuyến tự trích 15% phần bạn nhận cho tới khi đủ định mức; ký quỹ không rút được khi đang hoạt động và được hoàn sau 45 ngày kể từ khi ngưng hợp tác.</P>
          {escrow.refund_scheduled_at ? <P muted>Dự kiến hoàn ngày {formatDate(escrow.refund_scheduled_at)}.</P> : <Button variant="secondary" title="Yêu cầu hoàn ký quỹ" onPress={refund} />}
        </View>
      ) : null}
      {notice ? <Note>{notice}</Note> : null}
      {error ? <Note tone="danger">{error}</Note> : null}
      <Row title="Chuyến đã chạy" subtitle="Đối soát cước và thu nhập từng chuyến" icon={<Feather name="list" size={20} />} onPress={() => router.push("/history")} />
      <Text style={type.title}>Giao dịch</Text>
      <View>
        {txs.map((t, i) => (
          <Row key={t.id} title={TX[t.type]} subtitle={`${formatDate(t.created_at)}, ${formatTime(t.created_at)}${t.released ? "" : t.type === "trip_payout" ? ". Đang chờ 24 giờ" : ""}`}
            right={<Text style={[type.bodyStrong, { color: Number(t.amount) > 0 ? color.positive : color.ink }]}>{Number(t.amount) > 0 ? "+" : "−"}{formatVnd(Math.abs(Number(t.amount)))}</Text>} last={i === txs.length - 1} />
        ))}
        {!txs.length ? <Empty title="Chưa có giao dịch. Thu nhập chuyến đầu tiên sẽ hiện ở đây." /> : null}
      </View>
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <Pressable style={{ flex: 1, backgroundColor: "rgba(0,0,0,.45)" }} onPress={() => setOpen(false)} accessibilityLabel="Đóng" />
        <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 20, gap: 12 }}>
          <H1>Rút tiền</H1>
          <P muted>Về tài khoản ngân hàng đã đăng ký. Tối thiểu 50.000đ.</P>
          <Field label="Số tiền" keyboardType="number-pad" value={amount} onChangeText={setAmount} />
          <Button title="Xác nhận rút" onPress={withdraw} />
        </View>
      </Modal>
    </Screen>
  );
}
