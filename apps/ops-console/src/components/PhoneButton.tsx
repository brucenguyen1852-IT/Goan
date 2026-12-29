import { useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { message } from "@/lib";
import { useAsk } from "./Ask";

export function PhoneButton({ userId, masked, reason }: { userId: string; masked: string | null; reason?: string }) {
  const { can } = useAuth();
  const ask = useAsk();
  const [seen, setSeen] = useState<{ phone: string; national_id_number: string | null } | null>(null);
  const [error, setError] = useState("");

  async function reveal() {
    const why = reason ?? (await ask({ title: "Xem số đầy đủ", body: "Lý do và tên bạn được lưu vào nhật ký.", confirm: "Xem", field: { label: "Vì sao cần xem", min: 10, quick: ["Gọi hẹn lên văn phòng", "Gọi xác minh giấy tờ", "Tài xế nhờ hỗ trợ"] } }));
    if (!why) return;
    try {
      setSeen(await api.post(`/ops/users/${userId}/reveal-pii`, { reason: why }));
      setError("");
    } catch (e) {
      setError(message(e));
    }
  }

  if (seen) {
    return (
      <span className="phone">
        <a className="mono" href={`tel:${seen.phone}`}>{seen.phone}</a>
        {seen.national_id_number ? <span className="small muted">CCCD {seen.national_id_number}</span> : null}
      </span>
    );
  }
  return (
    <span className="phone">
      <span className="mono">{masked ?? "—"}</span>
      {masked && can("pii:phone:read") ? <button type="button" className="link" onClick={() => void reveal()}>Hiện số</button> : null}
      {error ? <span className="small error">{error}</span> : null}
    </span>
  );
}
