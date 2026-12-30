import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
import { Head } from "@/components/Head";
import { Icon } from "@/components/Icon";
import { DEPARTMENT, FormEnd, Pick, day, daysLeft, orNull, useData, useSend } from "./company";

interface Task {
  id: string;
  department: string;
  title: string;
  detail: string | null;
  assignee: string | null;
  due_on: string | null;
  done_at: string | null;
}
interface Board { departments: string[]; items: Task[]; starter_left: number }

const body = (t: Task, change: object) => ({ department: t.department, title: t.title, detail: t.detail, assignee: t.assignee, due_on: t.due_on, done: Boolean(t.done_at), ...change });

export function TasksPage() {
  const { data, error, reload } = useData<Board>("/ops/company/tasks");
  const { busy, error: failed, send } = useSend(reload);
  const [team, setTeam] = useState("");
  const [done, setDone] = useState(false);
  const [editing, setEditing] = useState<Task | "new" | null>(null);

  const open = data?.items.filter((t) => !t.done_at) ?? [];
  const rows = (data?.items ?? []).filter((t) => Boolean(t.done_at) === done && (!team || t.department === team));
  const teams = data?.departments ?? [];
  const picked = teams.includes(team) ? team : teams[0] ?? "";

  const late = open.filter((t) => t.due_on && daysLeft(t.due_on) < 0).length;
  const starter = data?.starter_left ? <Button disabled={busy} onClick={() => void send(() => api.post("/ops/company/tasks/starter"))}>Thêm {data.starter_left} việc mẫu</Button> : null;

  return (
    <>
      <Head note={data ? `Còn ${open.length} việc${late ? `, ${late} việc quá hạn` : ""}` : undefined}>
        {rows.length ? starter : null}
        {teams.length ? <Button kind="primary" onClick={() => setEditing("new")}><Icon name="plus" />Thêm việc</Button> : null}
      </Head>
      <ErrorText>{error || failed}</ErrorText>
      <Card>
        <div className="tools">
          <div className="segmented" role="group" aria-label="Lọc việc">
            <button type="button" aria-pressed={!done} onClick={() => setDone(false)}>Đang làm</button>
            <button type="button" aria-pressed={done} onClick={() => setDone(true)}>Đã xong</button>
          </div>
          {teams.length > 1 ? (
            <select aria-label="Phòng ban" value={team} onChange={(e) => setTeam(e.target.value)}>
              <option value="">Mọi phòng ({open.length})</option>
              {teams.map((d) => <option key={d} value={d}>{DEPARTMENT[d]} ({open.filter((t) => t.department === d).length})</option>)}
            </select>
          ) : null}
        </div>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !rows.length ? <Empty>{done ? "Chưa có việc nào xong." : starter ? `Chưa có việc nào. GoAn có sẵn ${data.starter_left} việc mẫu, từ đăng ký doanh nghiệp tới lúc nhận khách lạ, thêm vào rồi sửa hoặc xoá tuỳ ý.` : "Không còn việc nào."}{done ? null : starter}</Empty> : (
          <Table head={["Việc", "Phòng ban", "Người làm", "Hạn", ""]}>
            {rows.map((t) => (
              <tr key={t.id}>
                <td><b>{t.title}</b>{t.detail ? <div className="small muted">{t.detail}</div> : null}</td>
                <td>{DEPARTMENT[t.department]}</td>
                <td>{t.assignee ?? <span className="muted nowrap">Chưa giao</span>}</td>
                <td className="nowrap">{t.due_on ? <>{day(t.due_on)}{!done && daysLeft(t.due_on) < 0 ? <div><Badge kind="bad">Quá hạn</Badge></div> : null}</> : <span className="muted">Chưa đặt</span>}</td>
                <td><div className="actions one-line">
                  <Button disabled={busy} onClick={() => void send(() => api.put(`/ops/company/tasks/${t.id}`, body(t, { done: !done })))}>{done ? "Mở lại" : "Đã xong"}</Button>
                  <Button disabled={busy} onClick={() => setEditing(t)}>Sửa</Button>
                </div></td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {editing ? <TaskForm task={editing === "new" ? null : editing} teams={teams} start={picked} onClose={() => setEditing(null)} onDone={() => { setEditing(null); void reload(); }} /> : null}
    </>
  );
}

function TaskForm({ task, teams, start, onClose, onDone }: { task: Task | null; teams: string[]; start: string; onClose: () => void; onDone: () => void }) {
  const ask = useAsk();
  const { busy, error, send } = useSend(onDone);
  const [f, setF] = useState({ title: task?.title ?? "", detail: task?.detail ?? "", department: task?.department ?? start, assignee: task?.assignee ?? "", due_on: task?.due_on ?? "" });
  const save = () => {
    const data = { ...f, detail: orNull(f.detail), assignee: orNull(f.assignee), due_on: orNull(f.due_on), done: Boolean(task?.done_at) };
    return task ? api.put(`/ops/company/tasks/${task.id}`, data) : api.post("/ops/company/tasks", data);
  };
  async function remove() {
    if (task && (await ask({ title: "Xoá việc này?", body: task.title, confirm: "Xoá", danger: true })) !== null) await send(() => api.delete(`/ops/company/tasks/${task.id}`));
  }
  return (
    <Modal title={task ? "Sửa việc" : "Thêm việc"} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void send(save); }}>
        <label>Việc cần làm<input autoFocus required minLength={3} maxLength={200} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
        <label>Ghi chú<textarea rows={3} maxLength={1000} value={f.detail} onChange={(e) => setF({ ...f, detail: e.target.value })} /></label>
        <Pick label="Phòng ban" value={f.department} options={Object.fromEntries(teams.map((d) => [d, DEPARTMENT[d] ?? d]))} onChange={(department) => setF({ ...f, department })} />
        <div className="form-2">
          <label>Người làm<input maxLength={120} value={f.assignee} onChange={(e) => setF({ ...f, assignee: e.target.value })} /></label>
          <label>Hạn<input type="date" value={f.due_on} onChange={(e) => setF({ ...f, due_on: e.target.value })} /></label>
        </div>
        <FormEnd busy={busy} error={error} onClose={onClose} extra={task ? <Button kind="danger" disabled={busy} onClick={() => void remove()}>Xoá</Button> : null} />
      </form>
    </Modal>
  );
}
