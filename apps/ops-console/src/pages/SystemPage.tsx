/**
 * Hệ thống: máy chủ có đang khoẻ không, và link tải app để gửi cho tài xế/khách.
 * Thay cho việc mở Terminal trên máy Mac để kiểm tra máy chủ.
 */
import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Badge, Button, Card, ErrorText } from "@goan/ui";

interface Status {
  checked_at: string;
  env: string;
  sms_mode: string;
  checks: { name: string; ok: boolean; detail: string }[];
  rider_android_url: string;
  driver_android_url: string;
}

function AppLink({ title, note, url }: { title: string; note: string; url: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <li>
      <span className="t">
        <b>{title}</b>
        <div className="small muted">{note}</div>
      </span>
      <Button
        onClick={() => {
          void navigator.clipboard?.writeText(url);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        }}
      >
        {copied ? "Đã chép link" : "Chép link"}
      </Button>
      <a className="btn btn-primary" href={url} target="_blank" rel="noreferrer">Tải APK</a>
    </li>
  );
}

function EditLinks({ s, onSaved }: { s: Status; onSaved: (n: Status) => void }) {
  const [open, setOpen] = useState(false);
  const [rider, setRider] = useState(s.rider_android_url);
  const [driver, setDriver] = useState(s.driver_android_url);
  const [err, setErr] = useState<string | null>(null);
  if (!open) return <Button onClick={() => setOpen(true)}>Cập nhật link bản mới</Button>;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <label>Link APK app khách<input value={rider} onChange={(e) => setRider(e.target.value.trim())} /></label>
      <label>Link APK app tài xế<input value={driver} onChange={(e) => setDriver(e.target.value.trim())} /></label>
      <ErrorText>{err}</ErrorText>
      <div className="actions">
        <Button kind="primary" onClick={async () => {
          try {
            onSaved(await api.put<Status>("/ops/system/app-links", { rider_android_url: rider, driver_android_url: driver }));
            setOpen(false);
          } catch (e) {
            setErr((e as Error).message);
          }
        }}>Lưu</Button>
        <Button onClick={() => setOpen(false)}>Huỷ</Button>
      </div>
    </div>
  );
}

export function SystemPage() {
  const { can } = useAuth();
  const [s, setS] = useState<Status | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      setS(await api.get<Status>("/ops/system/status"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    void load();
    const t = setInterval(load, 60_000);
    return () => clearInterval(t);
  }, [load]);

  const allOk = s?.checks.every((c) => c.ok);
  return (
    <>
      <ErrorText>{error}</ErrorText>
      <div className="grid-2">
        <Card
          title="Tình trạng máy chủ"
          action={<Button onClick={() => void load()} disabled={busy}>{busy ? "Đang kiểm tra…" : "Kiểm tra lại"}</Button>}
        >
          {s ? (
            <>
              <p style={{ marginTop: 0 }}>
                {allOk ? <Badge kind="ok">Mọi thứ hoạt động bình thường</Badge> : <Badge kind="bad">Có bộ phận đang lỗi</Badge>}
              </p>
              <ul className="todo">
                {s.checks.map((c) => (
                  <li key={c.name}>
                    <span className="t">
                      {c.name}
                      <div className="small muted">{c.detail}</div>
                    </span>
                    <Badge kind={c.ok ? "ok" : "bad"}>{c.ok ? "Tốt" : "Lỗi"}</Badge>
                  </li>
                ))}
                <li>
                  <span className="t">
                    Tin nhắn mã đăng nhập
                    <div className="small muted">{s.sms_mode}</div>
                  </span>
                  <Badge kind={s.sms_mode.startsWith("Chạy thử") ? "warn" : "ok"}>{s.sms_mode.startsWith("Chạy thử") ? "Chạy thử" : "SMS thật"}</Badge>
                </li>
              </ul>
              <p className="small muted" style={{ marginBottom: 0 }}>
                Kiểm tra lúc {new Date(s.checked_at).toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}, tự làm mới mỗi phút.
              </p>
            </>
          ) : (
            <p className="muted">Đang kiểm tra…</p>
          )}
        </Card>

        <Card title="Tải app Android">
          {s ? (
            <ul className="todo app-links">
              <AppLink title="GoAn — app khách hàng" note="Gửi link này cho khách muốn đặt tài xế" url={s.rider_android_url} />
              <AppLink title="GoAn Driver — app tài xế" note="Gửi cho tài xế đã duyệt hồ sơ" url={s.driver_android_url} />
            </ul>
          ) : null}
          {s && can("iam:staff:write") ? <EditLinks s={s} onSaved={setS} /> : null}
          <p className="hint">
            Mở link trên điện thoại Android, tải file rồi mở để cài. Máy hỏi “cho phép cài từ nguồn không xác định” thì chọn
            Cho phép. iPhone: tạm thời dùng qua Expo Go.
          </p>
        </Card>
      </div>
    </>
  );
}
