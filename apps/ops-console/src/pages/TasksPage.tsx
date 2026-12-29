import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorText, Table } from "@goan/ui";
import { api } from "@/api/client";
import { Modal, useAsk } from "@/components/Ask";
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

  return (
    <>
      <ErrorText>{error || failed}</ErrorText>
      {data?.starter_left ? (
        <Card title="Danh sách việc mở công ty">
          <p>Có {data.starter_left} việc mẫu cho từng phòng ban, từ đăng ký doanh nghiệp tới lúc nhận khách lạ. Thêm vào rồi sửa, xoá tuỳ ý.</p>
          <Button kind="primary" disabled={busy} onClick={() => void send(() => api.post("/ops/company/tasks/starter"))}>Thêm {data.starter_left} việc</Button>
        </Card>
      ) : null}
      {teams.length > 1 ? (
        <div className="tabs" role="group" aria-label="Phòng ban">
          <button type="button" aria-pressed={!team} onClick={() => setTeam("")}>Tất cả<b>{open.length}</b></button>
          {teams.map((d) => <button key={d} type="button" aria-pressed={team === d} onClick={() => setTeam(d)}>{DEPARTMENT[d]}<b>{open.filter((t) => t.department === d).length}</b></button>)}
        </div>
      ) : null}
      <Card title={done ? "Đã xong" : "Đang làm"} action={
        <div className="actions">
          <label className="inline"><input type="checkbox" checked={done} onChange={(e) => setDone(e.target.checked)} />Xem việc đã xong</label>
          {teams.length ? <Button kind="primary" onClick={() => setEditing("new")}>Thêm việc</Button> : null}
        </div>
      }>
        {!data ? (error ? null : <Empty>Đang tải…</Empty>) : !rows.length ? <Empty>{done ? "Chưa có việc nào xong." : "Không còn việc nào."}</Empty> : (
          <Table head={["Việc", "Phòng ban", "Người làm", "Hạn", ""]}>
            {rows.map((t) => (
              <tr key={t.id}>
                <td><b>{t.title}</b>{t.detail ? <div className="small muted">{t.detail}</div> : null}</td>
                <td>{DEPARTMENT[t.department]}</td>
                <td>{t.assignee ?? <span className="muted">Chưa giao</span>}</td>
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
