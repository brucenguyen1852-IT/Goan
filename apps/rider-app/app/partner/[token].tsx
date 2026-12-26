import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Note, P, Screen, tr } from "@goan/mobile";
import { openPartner } from "@/partner";

/** Deep link goan://partner/<token> từ QR của quán, gara (camera hệ thống mở thẳng app). */
export default function PartnerLink() {
  const { token } = useLocalSearchParams<{ token: string }>();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    openPartner(token, false).then((next) => router.replace(next)).catch((e: Error) => setError(e.message));
  }, [token, router]);
  return <Screen back>{error ? <Note tone="danger">{error}</Note> : <P muted>{tr("Đang mở…")}</P>}</Screen>;
}
