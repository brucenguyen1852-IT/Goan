import { useSearchParams } from "react-router-dom";
import { CampaignsTab } from "./marketing/CampaignsTab";
import { BannersTab } from "./marketing/BannersTab";
import { ChannelsTab } from "./marketing/ChannelsTab";
import { LinksTab } from "./marketing/LinksTab";
import { PostsTab } from "./marketing/PostsTab";
import { ReportTab } from "./marketing/ReportTab";

const TABS: Record<string, () => JSX.Element> = { posts: PostsTab, campaigns: CampaignsTab, banners: BannersTab, report: ReportTab, links: LinksTab, channels: ChannelsTab };

export function MarketingPage() {
  const [params] = useSearchParams();
  const Now = TABS[params.get("tab") ?? ""] ?? PostsTab;
  return <Now />;
}
