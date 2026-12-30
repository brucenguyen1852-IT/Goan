import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { ROLE_LABEL, message, when } from "@/lib";

interface Staff {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: string[];
  last_login_at: string | null;
  locked_until: string | null;
}
interface Role { code: string; name: string; permissions: string[] }
interface Access { staff: Staff; totp_qr: string; password: string }

const JOB: Record<string, string> = {
  super_admin: "Thấy và làm được mọi thứ. Người duy nhất sửa giá, xử lý gian lận, xác nhận trả lương và quản lý tài khoản nhân viên.",
  call_center: "Trực hỗ trợ và SOS, theo dõi chuyến, gán tài xế, huỷ chuyến hộ khách, xem hồ sơ và khoá khách.",
  hr: "Duyệt hồ sơ tài xế, cấp mã kích hoạt, khoá và mở tài khoản tài xế, xử lý phiếu về tài xế. Giữ hồ sơ nhân viên và giấy tờ công ty, không thấy lương.",
  accountant: "Ghi thu chi, xem lãi lỗ, lập phiếu lương, ghi nhận tài xế nộp nợ và tiền đã chuyển cho quán.",
  sales: "Chào mời quán, gara, công ty. Tạo link quảng bá, đăng tin lên website và app. Tạo voucher, Boss duyệt mới chạy.",
  marketing: "Hẹn giờ đăng bài, soạn tin gửi khách, tạo link quảng bá, xem hiệu quả. Boss duyệt tin rồi mới gửi. Không thấy quán, bảng giá, voucher.",
};
const ORDER = ["super_admin", "call_center", "hr", "accountant", "sales", "marketing"];

function newPassword(): string {
  const set = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  const raw = Array.from(crypto.getRandomValues(new Uint32Array(15)), (n) => set[n % set.length]).join("");
  return `${raw.slice(0, 5)}-${raw.slice(5, 10)}-${raw.slice(10)}`;
}

export function StaffPage() {
  const { can, me } = useAuth();
  const ask = useAsk();
  const canWrite = can("iam:staff:write");
  const [rows, setRows] = useState<Staff[] | null>(null);
  const [roles, setRoles] = useState<Role[]>([]);
  const [catalog, setCatalog] = useState<Record<string, string>>({});
  const [gone, setGone] = useState(false);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const [changing, setChanging] = useState<Staff | null>(null);
  const [access, setAccess] = useState<Access | null>(null);

  const load = useCallback(async () => {
    try {
      setRows(await api.get<Staff[]>(`/ops/staff${gone ? "?include_inactive=true" : ""}`));
      setError("");
    } catch (e) {
      setError(message(e, "Không tải được danh sách"));
    }
  }, [gone]);
  useEffect(() => void load(), [load]);
  useEffect(() => {
    if (!can("iam:role:read")) return;
    Promise.all([api.get<Role[]>("/ops/roles"), api.get<{ code: string; description: string }[]>("/ops/permissions")])
      .then(([r, p]) => { setRoles(ORDER.flatMap((c) => r.filter((x) => x.code === c))); setCatalog(Object.fromEntries(p.map((x) => [x.code, x.description]))); })
      .catch((e) => setError(message(e)));
  }, [can]);

  async function act(send: () => Promise<unknown>): Promise<boolean> {
    try {
      await send();
      await load();
      return true;
    } catch (e) {
      setError(message(e));
      return false;
    }
  }

  async function stop(s: Staff) {
    const reason = await ask({ title: `Cho ${s.full_name} nghỉ?`, body: "Người này bị thoát khỏi Console và không đăng nhập lại được. Những việc đã làm vẫn còn trong nhật ký.", confirm: "Cho nghỉ", danger: true, field: { label: "Lý do", min: 5, quick: ["Nghỉ việc", "Chuyển bộ phận"] } });
    if (reason) await act(() => api.post(`/ops/staff/${s.id}/deactivate`, { reason }));
  }

  async function reset(s: Staff) {
    const yes = await ask({ title: `Cấp lại đăng nhập cho ${s.full_name}?`, body: "Dùng khi quên mật khẩu hoặc mất điện thoại. Mật khẩu và mã xác thực cũ hết dùng được.", confirm: "Cấp lại" });
    if (yes === null) return;
    const password = newPassword();
    await act(async () => {
      const r = await api.post<Omit<Access, "password">>(`/ops/staff/${s.id}/reset-access`, { password });
      setAccess({ ...r, password });
    });
  }

  return (
    <>
      <Head note={rows ? `${rows.filter((x) => x.is_active).length} tài khoản đang dùng` : undefined}>
        {canWrite ? <Button kind="primary" onClick={() => setAdding(true)}><Icon name="plus" />Thêm nhân viên</Button> : null}
      </Head>
      <ErrorText>{error}</ErrorText>
      <Card>
        <div className="tools">
          <div className="segmented" role="group" aria-label="Lọc nhân viên">
            <button type="button" aria-pressed={!gone} onClick={() => setGone(false)}>Đang làm</button>
            <button type="button" aria-pressed={gone} onClick={() => setGone(true)}>Cả người đã nghỉ</button>
          </div>
        </div>
        {!rows ? <Empty>Đang tải…</Empty> : !rows.length ? <Empty>Chưa có tài khoản nào.</Empty> : (
          <Table head={["Họ tên", "Vai trò", "Trạng thái", "Vào lần cuối", ""]}>
            {rows.map((s) => (
              <tr key={s.id}>
                <td><b>{s.full_name}</b>{s.id === me?.id ? " (bạn)" : ""}<div className="small muted" style={{ overflowWrap: "anywhere" }}>{s.email}</div></td>
                <td>{s.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") || "Chưa có"}</td>
                <td>{s.is_active ? <Badge kind="ok">Đang làm</Badge> : <Badge kind="muted">Đã nghỉ</Badge>}{s.locked_until && new Date(s.locked_until) > new Date() ? <Badge kind="warn">Khoá vì sai mật khẩu</Badge> : null}</td>
                <td>{s.last_login_at ? when(s.last_login_at) : "Chưa lần nào"}</td>
                <td>
                  {canWrite ? (
                    <div className="actions one-line">
                      {s.is_active ? (
                        <>
                          <Button onClick={() => setChanging(s)}>Đổi vai trò</Button>
                          <Button onClick={() => void reset(s)}>Cấp lại đăng nhập</Button>
                          {s.id !== me?.id ? <Button kind="danger" onClick={() => void stop(s)}>Cho nghỉ</Button> : null}
                        </>
                      ) : <Button onClick={() => void act(() => api.post(`/ops/staff/${s.id}/reactivate`))}>Làm lại</Button>}
                    </div>
                  ) : null}
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {roles.length ? (
        <Card title="Mỗi vai trò làm được gì">
          <Table head={["Vai trò", "Việc chính", "Quyền"]}>
            {roles.map((r) => (
              <tr key={r.code} className="top">
                <td className="nowrap"><b>{r.name}</b></td>
                <td>{JOB[r.code]}</td>
                <td>{r.permissions.includes("*") ? "Tất cả" : (
                  <details>
                    <summary>{r.permissions.length} quyền</summary>
                    <ul>{r.permissions.map((p) => <li key={p}>{catalog[p] ?? p}</li>)}</ul>
                  </details>
                )}</td>
              </tr>
            ))}
          </Table>
          <p className="foot">Ba người là đủ chạy cả công ty: một Boss, một người giữ Tổng đài và Nhân sự, một người giữ Kế toán và Kinh doanh. Một tài khoản nhận được nhiều vai trò.</p>
        </Card>
      ) : null}
      {adding ? <AddStaff onClose={() => setAdding(false)} onDone={(a) => { setAdding(false); setAccess(a); void load(); }} /> : null}
      {changing ? (
        <Modal title={`Vai trò của ${changing.full_name}`} onClose={() => setChanging(null)}>
          <RoleForm start={changing.roles} onClose={() => setChanging(null)} onSave={async (roles) => { if (await act(() => api.put(`/ops/staff/${changing.id}/roles`, { roles }))) setChanging(null); }} />
          <ErrorText>{error}</ErrorText>
        </Modal>
      ) : null}
      {access ? (
        <Modal title={`Đăng nhập của ${access.staff.full_name}`} onClose={() => setAccess(null)}>
          <ol className="look">
            <li>Mở Google Authenticator trên điện thoại của {access.staff.full_name}, quét mã này.</li>
            <li>Đăng nhập bằng email và mật khẩu tạm, nhập mã 6 số trong Authenticator.</li>
            <li>Bấm Đổi mật khẩu ở góc dưới bên trái.</li>
          </ol>
          <img className="qr" src={access.totp_qr} alt="Mã QR để quét bằng Google Authenticator" />
          <dl className="facts"><dt>Email</dt><dd className="mono">{access.staff.email}</dd><dt>Mật khẩu tạm</dt><dd className="mono">{access.password}</dd></dl>
          <p className="hint">Chỉ hiện một lần. Đóng lại là không xem được nữa.</p>
          <footer><Button kind="primary" onClick={() => setAccess(null)}>Đã giao xong</Button></footer>
        </Modal>
      ) : null}
    </>
  );
}

const SETS: [string, string[]][] = [["Vận hành: Tổng đài và Nhân sự", ["call_center", "hr"]], ["Văn phòng: Kế toán và Kinh doanh", ["accountant", "sales"]]];

function RolePick({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  return (
    <fieldset className="role-pick">
      <legend>Vai trò, chọn được nhiều</legend>
      <div className="chips">{SETS.map(([label, set]) => <button key={label} type="button" onClick={() => onChange(set)}>{label}</button>)}</div>
      {ORDER.map((r) => (
        <label key={r}><input type="checkbox" checked={value.includes(r)} onChange={(e) => onChange(e.target.checked ? [...value, r] : value.filter((x) => x !== r))} /><span><b>{ROLE_LABEL[r]}</b>{JOB[r]}</span></label>
      ))}
    </fieldset>
  );
}

function RoleForm({ start, onClose, onSave }: { start: string[]; onClose: () => void; onSave: (roles: string[]) => Promise<void> }) {
  const [roles, setRoles] = useState(start);
  return (
    <form onSubmit={(e) => { e.preventDefault(); void onSave(roles); }}>
      <RolePick value={roles} onChange={setRoles} />
      <footer><Button onClick={onClose}>Quay lại</Button><Button type="submit" kind="primary" disabled={!roles.length}>Lưu vai trò</Button></footer>
    </form>
  );
}

function AddStaff({ onClose, onDone }: { onClose: () => void; onDone: (a: Access) => void }) {
  const [f, setF] = useState({ full_name: "", email: "", roles: ["call_center"] });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    const password = newPassword();
    try {
      onDone({ ...(await api.post<Omit<Access, "password">>("/ops/staff", { full_name: f.full_name, email: f.email, password, roles: f.roles })), password });
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }
  return (
    <Modal title="Thêm nhân viên" onClose={onClose}>
      <form onSubmit={submit}>
        <label>Họ tên<input autoFocus value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} required minLength={2} /></label>
        <label>Email<input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></label>
        <RolePick value={f.roles} onChange={(roles) => setF({ ...f, roles })} />
        <ErrorText>{error}</ErrorText>
        <footer><Button onClick={onClose}>Quay lại</Button><Button type="submit" kind="primary" disabled={busy || !f.roles.length}>Tạo tài khoản</Button></footer>
      </form>
    </Modal>
  );
}
