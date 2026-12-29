import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { api } from "@/api/client";
import { useAuth } from "@/auth/useAuth";
import { Modal, useAsk } from "@/components/Ask";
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
  super_admin: "Thấy và làm được mọi thứ. Người duy nhất đụng vào giá, tiền, gian lận và tài khoản nhân viên.",
  call_center: "Trực hỗ trợ và SOS, theo dõi chuyến, gán tài xế, huỷ chuyến hộ khách.",
  hr: "Duyệt hồ sơ tài xế, cấp mã kích hoạt, khoá và mở tài khoản tài xế, xử lý phiếu về tài xế.",
};
const ORDER = ["super_admin", "call_center", "hr"];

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
      <div className="roles">
        {roles.map((r) => (
          <section key={r.code}>
            <h2>{r.name}</h2>
            <p>{JOB[r.code]}</p>
            {r.permissions.includes("*") ? null : (
              <details>
                <summary>Xem đủ {r.permissions.length} quyền</summary>
                <ul>{r.permissions.map((p) => <li key={p}>{catalog[p] ?? p}</li>)}</ul>
              </details>
            )}
          </section>
        ))}
      </div>
      <Card title="Nhân viên" action={
        <div className="actions">
          <label className="inline"><input type="checkbox" checked={gone} onChange={(e) => setGone(e.target.checked)} />Hiện cả người đã nghỉ</label>
          {canWrite ? <Button kind="primary" onClick={() => setAdding(true)}>Thêm nhân viên</Button> : null}
        </div>
      }>
        <ErrorText>{error}</ErrorText>
        {!rows ? <Empty>Đang tải…</Empty> : !rows.length ? <Empty>Chưa có tài khoản nào.</Empty> : (
          <Table head={["Họ tên", "Vai trò", "Trạng thái", "Đăng nhập gần nhất", ""]}>
            {rows.map((s) => (
              <tr key={s.id}>
                <td><b>{s.full_name}</b>{s.id === me?.id ? " (bạn)" : ""}<div className="small muted">{s.email}</div></td>
                <td>{s.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") || "Chưa có"}</td>
                <td>{s.is_active ? <Badge kind="ok">Đang làm</Badge> : <Badge kind="muted">Đã nghỉ</Badge>}{s.locked_until && new Date(s.locked_until) > new Date() ? <Badge kind="warn">Khoá vì sai mật khẩu</Badge> : null}</td>
                <td>{s.last_login_at ? when(s.last_login_at) : "Chưa lần nào"}</td>
                <td>
                  {canWrite ? (
                    <div className="actions">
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
      {adding ? <AddStaff onClose={() => setAdding(false)} onDone={(a) => { setAdding(false); setAccess(a); void load(); }} /> : null}
      {changing ? (
        <Modal title={`Vai trò của ${changing.full_name}`} onClose={() => setChanging(null)}>
          {changing.roles.length > 1 ? <p className="hint">Đang có {changing.roles.length} vai trò. Lưu xong chỉ còn vai trò bạn chọn.</p> : null}
          <RoleForm start={changing.roles.length > 1 ? "" : changing.roles[0] ?? ""} onClose={() => setChanging(null)} onSave={async (role) => { if (await act(() => api.put(`/ops/staff/${changing.id}/roles`, { roles: [role] }))) setChanging(null); }} />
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

function RolePick({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <fieldset className="role-pick">
      <legend>Vai trò</legend>
      {ORDER.map((r) => (
        <label key={r}><input type="radio" name="role" checked={value === r} onChange={() => onChange(r)} /><span><b>{ROLE_LABEL[r]}</b>{JOB[r]}</span></label>
      ))}
    </fieldset>
  );
}

function RoleForm({ start, onClose, onSave }: { start: string; onClose: () => void; onSave: (role: string) => Promise<void> }) {
  const [role, setRole] = useState(start);
  return (
    <form onSubmit={(e) => { e.preventDefault(); void onSave(role); }}>
      <RolePick value={role} onChange={setRole} />
      <footer><Button onClick={onClose}>Quay lại</Button><Button type="submit" kind="primary" disabled={!role || role === start}>Lưu vai trò</Button></footer>
    </form>
  );
}

function AddStaff({ onClose, onDone }: { onClose: () => void; onDone: (a: Access) => void }) {
  const [f, setF] = useState({ full_name: "", email: "", role: "call_center" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    const password = newPassword();
    try {
      onDone({ ...(await api.post<Omit<Access, "password">>("/ops/staff", { full_name: f.full_name, email: f.email, password, roles: [f.role] })), password });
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
        <RolePick value={f.role} onChange={(role) => setF({ ...f, role })} />
        <ErrorText>{error}</ErrorText>
        <footer><Button onClick={onClose}>Quay lại</Button><Button type="submit" kind="primary" disabled={busy}>Tạo tài khoản</Button></footer>
      </form>
    </Modal>
  );
}
