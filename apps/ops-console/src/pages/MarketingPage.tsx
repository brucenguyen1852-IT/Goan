import { useSearchParams } from "react-router-dom";
import { CampaignsTab } from "./marketing/CampaignsTab";
import { ChannelsTab } from "./marketing/ChannelsTab";
import { LinksTab } from "./marketing/LinksTab";
import { PostsTab } from "./marketing/PostsTab";
import { ReportTab } from "./marketing/ReportTab";

const TABS = [
  { key: "report", label: "Hiệu quả", element: <ReportTab /> },
  { key: "posts", label: "Lịch đăng bài", element: <PostsTab /> },
  { key: "campaigns", label: "Gửi khách", element: <CampaignsTab /> },
  { key: "links", label: "Link, QR và tin", element: <LinksTab /> },
  { key: "channels", label: "Kênh", element: <ChannelsTab /> },
];

export function MarketingPage() {
  const [params, setParams] = useSearchParams();
  const now = TABS.find((t) => t.key === params.get("tab")) ?? TABS[0];
  return (
    <>
      <div className="tabs" role="group" aria-label="Phần marketing">
        {TABS.map((t) => (
          <button key={t.key} type="button" aria-pressed={t === now} onClick={() => setParams({ tab: t.key })}>{t.label}</button>
        ))}
      </div>
      {now?.element}
    </>
  );
}
