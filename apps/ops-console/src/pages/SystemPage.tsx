import { useCallback, useEffect, useState } from "react";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";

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
    <tr>
      <td><b>{title}</b><div className="small muted">{note}</div></td>
      <td><div className="actions one-line">
        <Button
          onClick={() => {
            void navigator.clipboard?.writeText(url);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          }}
        >
          {copied ? "Đã chép" : "Chép link"}
        </Button>
        <a className="btn" href={url} target="_blank" rel="noreferrer">Tải về</a>
      </div></td>
    </tr>
  );
}

function EditLinks({ s, onSaved }: { s: Status; onSaved: (n: Status) => void }) {
  const [open, setOpen] = useState(false);
  const [rider, setRider] = useState(s.rider_android_url);
  const [driver, setDriver] = useState(s.driver_android_url);
  const [err, setErr] = useState<string | null>(null);
  if (!open) return <Button onClick={() => setOpen(true)}>Đổi link bản mới</Button>;
  return (
    <Modal title="Đổi link tải app" onClose={() => setOpen(false)}>
      <label>Link APK app khách<input value={rider} onChange={(e) => setRider(e.target.value.trim())} /></label>
      <label>Link APK app tài xế<input value={driver} onChange={(e) => setDriver(e.target.value.trim())} /></label>
      <ErrorText>{err}</ErrorText>
      <footer>
        <Button onClick={() => setOpen(false)}>Quay lại</Button>
        <Button kind="primary" onClick={async () => {
          try {
            onSaved(await api.put<Status>("/ops/system/app-links", { rider_android_url: rider, driver_android_url: driver }));
            setOpen(false);
          } catch (e) {
            setErr((e as Error).message);
          }
        }}>Lưu</Button>
      </footer>
    </Modal>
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
  const test = s?.sms_mode.startsWith("Chạy thử");
  return (
    <>
      <Head note={!s ? (error ? "Chưa kiểm tra được" : "Đang kiểm tra…") : `${allOk ? "Mọi thứ hoạt động bình thường" : "Có bộ phận đang lỗi"}, kiểm tra lúc ${new Date(s.checked_at).toLocaleTimeString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" })}`}>
        <Button onClick={() => void load()} disabled={busy}>{busy ? "Đang kiểm tra…" : "Kiểm tra lại"}</Button>
      </Head>
      <ErrorText>{error}</ErrorText>
      <div className="grid-2">
        <Card title="Máy chủ">
          {s ? (
            <Table head={["Bộ phận", "Chi tiết", "Tình trạng"]}>
              {s.checks.map((c) => (
                <tr key={c.name}><td><b>{c.name}</b></td><td className="muted">{c.detail}</td><td><Badge kind={c.ok ? "ok" : "bad"}>{c.ok ? "Tốt" : "Lỗi"}</Badge></td></tr>
              ))}
              <tr><td><b>Tin nhắn mã đăng nhập</b></td><td className="muted">{s.sms_mode}</td><td><Badge kind={test ? "warn" : "ok"}>{test ? "Chạy thử" : "Gửi thật"}</Badge></td></tr>
            </Table>
          ) : error ? null : <Empty>Đang kiểm tra…</Empty>}
        </Card>
        <Card title="App Android" action={s && can("iam:staff:write") ? <EditLinks s={s} onSaved={setS} /> : null}>
          {s ? (
            <div className="table-wrap"><table><tbody>
              <AppLink title="GoAn" note="Gửi khách muốn đặt tài xế" url={s.rider_android_url} />
              <AppLink title="GoAn Driver" note="Gửi tài xế đã duyệt hồ sơ" url={s.driver_android_url} />
            </tbody></table></div>
          ) : null}
          <p className="foot">Mở link trên điện thoại Android rồi mở tệp để cài. Máy hỏi nguồn không xác định thì chọn Cho phép. iPhone tạm thời dùng Expo Go.</p>
        </Card>
      </div>
    </>
  );
}
