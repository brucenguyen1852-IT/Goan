import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Button, Note, P, Screen, VoucherCard, tr, type VoucherLookup } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

export default function PartyCode() {
  const { code } = useLocalSearchParams<{ code: string }>();
  const router = useRouter();
  const [found, setFound] = useState<VoucherLookup | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!code) return setError(tr("Mã tiệc này không còn dùng được"));
    api.get<VoucherLookup>(`/vouchers/${encodeURIComponent(code)}`).then((v) => {
      setFound(v);
      if (v.promotion.kind !== "party" || !(v.usable || v.status === "upcoming")) return;
      const { save, setDraft } = useRider.getState();
      setDraft({ promoCode: v.promotion.code });
      save({ partyCode: v.promotion.code }).catch(() => undefined);
    }).catch((e: Error) => setError(e.message));
  }, [code]);

  const go = () => { useRider.getState().newTrip(); router.replace("/search"); };
  return (
    <Screen back title={tr("Mã tiệc")} footer={found || error ? <Button title={found?.usable ? tr("Chọn điểm đến") : tr("Về trang chủ")} onPress={found?.usable ? go : () => router.replace("/(tabs)")} /> : undefined}>
      {error ? <Note tone="danger">{error}</Note> : null}
      {found ? <VoucherCard p={found.promotion} note={found.usable ? null : found.reason} /> : error ? null : <P muted>{tr("Đang mở…")}</P>}
    </Screen>
  );
}
