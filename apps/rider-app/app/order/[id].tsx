import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Button, Empty, Note, Screen, formatVnd, tr, type RiderOrder } from "@goan/mobile";
import { api } from "@/api";
import { BankTransfer } from "@/transfer";

export default function OrderScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [o, setO] = useState<RiderOrder | null>(null);
  const [error, setError] = useState<string | null>(null);
  const paid = o?.status === "paid";
  useEffect(() => {
    if (paid) return;
    const load = () => api.get<RiderOrder>(`/membership/orders/${id}`).then((r) => { setO(r); setError(null); }).catch((e: Error) => setError(e.message));
    void load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [id, paid]);

  const gift = o?.kind === "gift_card";
  if (paid) {
    return (
      <Screen back footer={<Button title={gift ? tr("Dùng hoặc gửi tặng") : tr("Xem gói của bạn")} onPress={() => router.replace(gift ? "/promotions" : "/membership")} />}>
        <Empty illo={gift ? "gift" : "medal"} title={gift ? tr("Đã nhận tiền. Thẻ {0} đã sẵn sàng.", formatVnd(o.amount)) : tr("Đã nhận tiền. Bạn là hội viên GoAn từ bây giờ.")} />
      </Screen>
    );
  }
  return (
    <Screen back title={tr("Chuyển khoản để hoàn tất")}>
      {error ? <Note tone="danger">{error}</Note> : null}
      {o ? <BankTransfer o={o} /> : null}
    </Screen>
  );
}
