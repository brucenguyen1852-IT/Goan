/**
 * Hộp thư điều phối CSKH — mô hình "chief of staff" áp vào Support Desk.
 *
 * Backend (`GET /ops/support/triage`, xem services/api/app/domains/support/triage.py) chia hàng
 * đợi thành 4 mức và soạn sẵn câu trả lời cho việc cần làm. Màn này chỉ hiển thị và gửi:
 *   - Bản tin đầu ca: bao nhiêu việc cần làm, bao nhiêu quá hạn, đã lọc bao nhiêu tin tự động.
 *   - Danh sách theo mức, việc quá hạn lên đầu.
 *   - Bản nháp sửa được; "Gửi" đi qua `/tickets/{id}/reply` — endpoint đó TỰ ghi phản hồi đầu
 *     tiên và nhận việc, nên checklist sau khi gửi không phụ thuộc trí nhớ của agent.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/api/client";
import { Badge, Button, Card, Empty, ErrorText } from "@goan/ui";

interface TriageItem {
  ticket_id: string;
  code: string;
  tier: "info_only" | "trip_context" | "action_required";
  topic: string;
  reasons: string[];
  summary: string;
  subject_type: "rider" | "driver";
  priority: string;
  status: string;
  trip_id: string | null;
  trip_code: string | null;
  draft_reply: string | null;
  stale: boolean;
  overdue: boolean;
  minutes_to_sla: number | null;
  follow_through: string[];
}

interface TriageResponse {
  skipped: number;
  items: TriageItem[];
}

const TIER_LABEL: Record<TriageItem["tier"], string> = {
  action_required: "Cần xử lý",
  trip_context: "Liên quan chuyến",
  info_only: "Để biết",
};

const TOPIC_LABEL: Record<string, string> = {
  safety: "An toàn", money: "Tiền", damage: "Hư hại xe", lost_item: "Quên đồ",
  complaint: "Khiếu nại", question: "Câu hỏi", trip: "Chuyến", thanks: "Xác nhận",
};

function slaText(item: TriageItem): string | null {
  if (item.minutes_to_sla === null || item.tier !== "action_required") return null;
  return item.overdue ? `Quá hạn ${-item.minutes_to_sla} phút` : `Còn ${item.minutes_to_sla} phút`;
}

export function TriagePage() {
  const [data, setData] = useState<TriageResponse | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [sent, setSent] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.get<TriageResponse>("/ops/support/triage");
      setData(res);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 30_000);
    return () => clearInterval(t);
  }, [load]);

  const groups = useMemo(() => {
    const items = data?.items ?? [];
    return (["action_required", "trip_context", "info_only"] as const).map((tier) => ({ tier, items: items.filter((i) => i.tier === tier) }));
  }, [data]);

  const current = data?.items.find((i) => i.ticket_id === selected) ?? groups[0]?.items[0] ?? null;
  const action = groups[0]?.items ?? [];
  const overdue = action.filter((i) => i.overdue).length;
  const waiting = (data?.items ?? []).filter((i) => i.stale).length;

  async function send(item: TriageItem) {
    const body = (drafts[item.ticket_id] ?? item.draft_reply ?? "").trim();
    if (body.length < 5) return setError("Bản nháp đang trống.");
    setSending(true);
    try {
      await api.post(`/ops/support/tickets/${item.ticket_id}/reply`, { body, client_msg_id: crypto.randomUUID() });
      setSent((s) => ({ ...s, [item.ticket_id]: new Date().toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" }) }));
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="triage">
      <Card title="Bản tin ca">
        {data ? (
          <p className="triage-brief">
            {action.length} việc cần xử lý{overdue ? <>, <strong className="bad">{overdue} quá hạn SLA</strong></> : null}.{" "}
            {groups[1]?.items.length ?? 0} tin liên quan chuyến, {groups[2]?.items.length ?? 0} tin để biết.{" "}
            {waiting ? `${waiting} khách đang chờ quá 10 phút. ` : ""}Đã lọc {data.skipped} tin tự động.
          </p>
        ) : (
          <p>Đang tải hộp thư…</p>
        )}
        {error ? <ErrorText>{error}</ErrorText> : null}
      </Card>

      <div className="triage-body">
        <nav className="triage-list" aria-label="Hộp thư">
          {groups.map(({ tier, items }) =>
            items.length ? (
              <section key={tier}>
                <h3>{TIER_LABEL[tier]} <span>{items.length}</span></h3>
                {items.map((i) => (
                  <button key={i.ticket_id} type="button" aria-current={current?.ticket_id === i.ticket_id} onClick={() => setSelected(i.ticket_id)}>
                    <span className="row-head"><b>{i.code}</b><small>{i.subject_type === "driver" ? "Tài xế" : "Khách"}</small></span>
                    <span className="row-body">{i.summary}</span>
                    <span className="row-foot">
                      {TOPIC_LABEL[i.topic] ?? i.topic}
                      {slaText(i) ? <Badge kind={i.overdue ? "bad" : "muted"}>{slaText(i)}</Badge> : null}
                      {i.stale && !i.overdue ? <Badge kind="warn">Khách đang chờ</Badge> : null}
                    </span>
                  </button>
                ))}
              </section>
            ) : null,
          )}
          {data && !data.items.length ? <Empty>Hộp thư trống. Mọi việc đã được xử lý.</Empty> : null}
        </nav>

        <section className="triage-detail">
          {current ? (
            <>
              <h2>{current.code}</h2>
              <blockquote>{current.summary}</blockquote>
              <p className="muted">Vì sao xếp vào đây: {current.reasons.join(", ")}.{current.trip_code ? ` Nhắc tới chuyến ${current.trip_code}.` : ""}</p>
              {sent[current.ticket_id] ? (
                <>
                  <p><strong>Đã gửi lúc {sent[current.ticket_id]}</strong></p>
                  <h3>Việc làm tiếp</h3>
                  <ul className="checklist">
                    {current.follow_through.map((step) => (
                      <li key={step}>{step.includes("tự động") ? "✓ " : "☐ "}{step}</li>
                    ))}
                  </ul>
                </>
              ) : current.tier === "action_required" ? (
                <>
                  <label htmlFor="triage-draft">Bản nháp trả lời, sửa trước khi gửi</label>
                  <textarea id="triage-draft" rows={6} value={drafts[current.ticket_id] ?? current.draft_reply ?? ""} onChange={(e) => setDrafts((d) => ({ ...d, [current.ticket_id]: e.target.value }))} />
                  <div className="actions">
                    <Button kind="primary" onClick={() => send(current)} disabled={sending}>Gửi trả lời</Button>
                  </div>
                  <p className="muted">Sau khi gửi: {current.follow_through.join("; ")}.</p>
                </>
              ) : (
                <p className="muted">Không cần trả lời. Mở ticket ở trang Hỗ trợ nếu muốn xem toàn bộ hội thoại.</p>
              )}
            </>
          ) : (
            <Empty>Chọn một mục để xem.</Empty>
          )}
        </section>
      </div>
    </div>
  );
}
