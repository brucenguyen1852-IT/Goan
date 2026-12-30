import { useEffect } from "react";
import { Link } from "react-router-dom";
import { Card, Empty, ErrorText } from "@goan/ui";
import { useAuth } from "@/auth/useAuth";
import { useCounts } from "@/counts";
import { OverviewPage } from "./OverviewPage";
import { useData } from "./company";

interface Item { code: string; label: string; count: number; to: string }

export function TodayPage() {
  const counts = useCounts();
  const { me, can } = useAuth();
  const { data, error, reload } = useData<Item[]>("/ops/company/today");
  useEffect(() => {
    const t = setInterval(() => void reload(), 60_000);
    return () => clearInterval(t);
  }, [reload]);
  const live: Item[] = [
    { code: "sos", label: "Cảnh báo SOS chưa có người nhận", to: "/safety" },
    { code: "support", label: "Phiếu hỗ trợ chờ trả lời", to: "/support" },
    { code: "registrations", label: "Hồ sơ tài xế chờ duyệt", to: "/registrations" },
    { code: "risk", label: "Nghi gian lận chờ xem", to: "/risk" },
  ].map((x) => ({ ...x, count: counts[x.to] ?? 0 }));
  const items = [...live, ...(data ?? [])].filter((x) => x.count > 0);
  return (
    <>
      <Card title={`Chào ${me?.full_name ?? "bạn"}, ${items.length ? `có ${items.length} loại việc đang chờ` : "chưa có việc nào chờ"}`}>
        <ErrorText>{error}</ErrorText>
        {items.length ? (
          <div className="wait">
            {items.map((x) => (
              <Link key={x.code} to={x.to} className={x.code === "sos" ? "hot" : ""}>
                <b>{x.count.toLocaleString("vi-VN")}</b><span>{x.label}</span>
              </Link>
            ))}
          </div>
        ) : data ? <Empty>Mọi hàng chờ của bạn đều trống.</Empty> : error ? null : <Empty>Đang tải…</Empty>}
      </Card>
      {can("analytics:report:read") ? <OverviewPage /> : null}
    </>
  );
}
