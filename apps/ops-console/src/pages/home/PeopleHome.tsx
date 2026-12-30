import { useEffect } from "react";
import { Link } from "react-router-dom";
import { Card, ErrorText } from "@goan/ui";
import { Head } from "@/components/Head";
import { utc } from "@/lib";
import { today, useData } from "../company";

interface Row { id: string; status: string; full_name: string; license_class: string; area: string; docs_source: string; appointment_at: string | null; missing: number; updated_at: string }
interface Page { counts: Record<string, number>; items: Row[] }
interface Waiting { code: string; label: string; count: number; to: string }

const CHORES = [
  { code: "attendance", label: "Ngày công chưa chấm", to: "/payroll" },
  { code: "contracts", label: "Hợp đồng nhân viên sắp hết hạn", to: "/payroll" },
  { code: "documents", label: "Giấy tờ công ty sắp hết hạn", to: "/documents" },
  { code: "tasks", label: "Việc của phòng tới hạn", to: "/tasks" },
];
const zone = { timeZone: "Asia/Ho_Chi_Minh" } as const;
const dayOf = (s: string) => utc(s).toLocaleDateString("en-CA", zone);
const hourOf = (s: string) => utc(s).toLocaleTimeString("vi-VN", { ...zone, hour: "2-digit", minute: "2-digit" });
const initials = (name: string) => name.trim().split(/\s+/).slice(-2).map((w) => w[0]).join("").toUpperCase();
const tomorrow = () => new Date(Date.parse(today()) + 86_400_000).toISOString().slice(0, 10);

function visit(at: string) {
  const d = dayOf(at);
  const name = d === today() ? "Hôm nay" : d === tomorrow() ? "Ngày mai" : d.split("-").reverse().slice(0, 2).join("/");
  return `${name} ${hourOf(at)}${utc(at).getTime() < Date.now() - 1_800_000 ? ", quá hẹn" : ""}`;
}

function headline(booked: Row[], fresh: number) {
  const now = booked.filter((r) => r.appointment_at && dayOf(r.appointment_at) === today() && utc(r.appointment_at).getTime() > Date.now());
  if (now.length) return `${now.length} tài xế còn hẹn lên văn phòng hôm nay, sớm nhất lúc ${hourOf(now[0]!.appointment_at!)}.`;
  const late = booked.filter((r) => r.appointment_at && utc(r.appointment_at).getTime() <= Date.now()).length;
  if (late) return `${late} lịch hẹn đã qua giờ mà chưa chốt kết quả.`;
  return fresh ? `${fresh} hồ sơ tài xế đang chờ bạn xem và hẹn lịch.` : "Không có hồ sơ tài xế nào đang chờ.";
}

export function PeopleHome() {
  const base = "/ops/driver-applications?status=";
  const fresh = useData<Page>(`${base}submitted`);
  const called = useData<Page>(`${base}video_verified`);
  const fixing = useData<Page>(`${base}needs_changes`);
  const booked = useData<Page>(`${base}appointment`);
  const active = useData<Page>(`${base}activated`);
  const todo = useData<Waiting[]>("/ops/company/today");
  const all = [fresh, called, fixing, booked, active];
  useEffect(() => {
    const t = setInterval(() => { for (const x of [fresh, called, fixing, booked, active]) void x.reload(); }, 30_000);
    return () => clearInterval(t);
  }, [fresh.reload, called.reload, fixing.reload, booked.reload, active.reload]);

  const count = (key: string) => fresh.data?.counts[key] ?? 0;
  const lanes = [
    { name: "Chờ xem và hẹn", total: count("submitted") + count("video_verified"), rows: [...(fresh.data?.items ?? []), ...(called.data?.items ?? [])], note: (r: Row) => (r.status === "video_verified" ? "Đã gọi video, chờ hẹn" : `${r.license_class}, ${r.docs_source === "vneid" ? "giấy lấy từ VNeID" : "ảnh chụp bản gốc"}`), none: "Không có hồ sơ mới." },
    { name: "Chờ bổ sung", total: count("needs_changes"), rows: fixing.data?.items ?? [], note: (r: Row) => `${r.license_class}, chờ tài xế gửi lại`, none: "Không ai đang bổ sung." },
    { name: "Hẹn lên văn phòng", total: count("appointment"), rows: booked.data?.items ?? [], note: (r: Row) => `${r.appointment_at ? visit(r.appointment_at) : "Chưa có giờ"}${r.missing ? `, còn ${r.missing} bước` : ", đủ bước"}`, none: "Chưa có lịch hẹn." },
    { name: "Mới kích hoạt", total: count("activated"), rows: (active.data?.items ?? []).slice(0, 6), note: (r: Row) => `${r.area}, ${dayOf(r.updated_at).split("-").reverse().slice(0, 2).join("/")}`, none: "Chưa ai được kích hoạt." },
  ];
  const chores = CHORES.map((c) => ({ ...c, count: 0, ...todo.data?.find((x) => x.code === c.code) }));

  return (
    <>
      <Head note={fresh.data && booked.data ? headline(booked.data.items, lanes[0]!.total) : all.some((x) => x.error) ? "Chưa tải được hồ sơ" : "Đang tải hồ sơ…"}>
        <Link className="btn" to="/payroll">Chấm công</Link>
        <Link className="btn btn-primary" to="/registrations">Duyệt tài xế</Link>
      </Head>
      <ErrorText>{all.find((x) => x.error)?.error}</ErrorText>
      <Card title="Tuyển tài xế" action={<Link to="/registrations">Mở danh sách hồ sơ</Link>}>
        <div className="lanes">
          {lanes.map((lane) => (
            <section key={lane.name} className="lane">
              <h3>{lane.name}<b>{fresh.data ? lane.total : "—"}</b></h3>
              <ul>
                {lane.rows.slice(0, 8).map((r) => (
                  <li key={r.id}><Link className="p" to={`/registrations?ho-so=${r.id}`}><span className="av" aria-hidden="true">{initials(r.full_name)}</span><span><b>{r.full_name}</b><small>{lane.note(r)}</small></span></Link></li>
                ))}
              </ul>
              {lane.rows.length ? (lane.total > Math.min(8, lane.rows.length) ? <Link className="hm-more" to="/registrations">Xem cả {lane.total} hồ sơ</Link> : null) : <p className="hint">{lane.none}</p>}
            </section>
          ))}
        </div>
      </Card>
      <Card title="Nhân viên và giấy tờ">
        <ul className="rows">
          {chores.map((x) => <li key={x.code}><Link to={x.to}><i className={x.count || !todo.data ? "tick" : "tick on"} aria-hidden="true" /><span>{x.label}</span><b className={x.count ? "" : "ok"}>{!todo.data ? "" : x.count || "Không có"}</b></Link></li>)}
        </ul>
      </Card>
    </>
  );
}
