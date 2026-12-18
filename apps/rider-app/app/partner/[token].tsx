import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Note, P, Screen, type PartnerQrInfo, tr } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

/** Deep link goan://partner/<token> từ QR trên bàn quán đối tác (camera hệ thống mở thẳng app). */
export default function PartnerLink() {
  const { token } = useLocalSearchParams<{ token: string }>();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.get<PartnerQrInfo>(`/partners/qr/${encodeURIComponent(token)}`).then((info) => {
      if (!info.pickup) throw new Error(tr("Quán này chưa có toạ độ điểm đón."));
      useRider.getState().setDraft({ pickup: { ...info.pickup, name: info.name, address: info.address ?? info.name }, partnerToken: token });
      router.replace("/search");
    }).catch((e: Error) => setError(e.message));
  }, [token, router]);
  return <Screen back>{error ? <Note tone="danger">{error}</Note> : <P muted>{tr("Đang mở quán đối tác…")}</P>}</Screen>;
}
