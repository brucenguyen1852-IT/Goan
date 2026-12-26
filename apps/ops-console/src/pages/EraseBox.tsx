/** Xoá tài khoản theo yêu cầu: chỉ hiện trong ticket xin xoá, chỉ người có quyền mới thấy. */
import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Button, ErrorText } from "@goan/ui";

/** Trùng tiêu đề mà hai app và trang /xoa-tai-khoan gửi lên. */
export const ERASE_SUBJECT = "Yêu cầu xoá tài khoản";

export function EraseBox({ userId }: { userId: string }) {
  const { can } = useAuth();
  const allowed = can("user:account:erase");
  const [state, setState] = useState<{ erased: boolean; blockers: string[] } | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!allowed) return;
    try {
      setState(await api.get(`/ops/users/${userId}/erase`));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [allowed, userId]);
  useEffect(() => { setState(null); setReason(""); void load(); }, [load]);

  async function erase() {
    if (!window.confirm("Xoá hẳn họ tên, số điện thoại, Gmail và giấy tờ của người này? Không khôi phục được.")) return;
    setBusy(true);
    try {
      await api.post(`/ops/users/${userId}/erase`, { reason: reason.trim() });
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!allowed) return <p className="hint">Khách xin xoá tài khoản. Liên hệ xác nhận, rồi chuyển cho quản trị hệ thống thực hiện.</p>;
  return (
    <div className="decide">
      <ErrorText>{error}</ErrorText>
      {!state ? null : state.erased ? <p>Tài khoản này đã được xoá.</p> : state.blockers.length ? (
        <p>Chưa xoá được: {state.blockers.join("; ")}.</p>
      ) : (
        <>
          <label>
            Lý do xoá, lưu trong nhật ký thao tác
            <textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Ví dụ: đã gọi xác nhận với chủ tài khoản lúc 10 giờ" />
          </label>
          <div className="actions">
            <Button kind="danger" disabled={busy || reason.trim().length < 10} onClick={() => void erase()}>Xoá tài khoản</Button>
          </div>
        </>
      )}
    </div>
  );
}
