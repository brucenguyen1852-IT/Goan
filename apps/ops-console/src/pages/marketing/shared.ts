export const CHANNEL: Record<string, string> = { facebook: "Facebook", zalo: "Zalo", tiktok: "TikTok", google: "Google", print: "Tờ rơi, biển in", partner: "Đối tác", other: "Khác" };
export const PAGES: Record<string, string> = {
  "/gioi-thieu": "Trang chủ",
  "/bang-gia": "Bảng giá",
  "/dich-vu/lai-ho": "Lái hộ về nhà",
  "/dich-vu/hen-gio": "Hẹn giờ",
  "/dich-vu/dat-ho": "Đặt hộ người thân",
  "/dich-vu/dua-xe-di-viec": "Đưa xe đi việc",
  "/an-toan": "An toàn",
  "/tai-xe": "Tuyển tài xế",
  "/doi-tac": "Quán, gara hợp tác",
};

export const BASE = "/ops/company/marketing";

export interface ChannelRow { channel: string | null; visits: number; downloads: number; heard: number; first_trips: number; spend: string; cost_per_customer: string | null }
export const channelName = (key: string | null) => (key === null ? "Chưa rõ kênh" : key === "friend" ? "Bạn bè giới thiệu" : (CHANNEL[key] ?? key));
