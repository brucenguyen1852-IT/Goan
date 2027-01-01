import { today } from "../company";
import { utc } from "@/lib";
import { api } from "@/api/client";
import { BASE, CHANNEL } from "./shared";

export type Profile = "facebook" | "tiktok" | "google";
export type State = "draft" | "scheduled" | "publishing" | "posted" | "failed" | "unsure";
export interface Post {
  id: string;
  channel: Profile;
  title: string;
  body: string;
  note: string | null;
  photo: string | null;
  publish_at: string | null;
  state: State;
  posted_at: string | null;
  external_id: string | null;
  external_url: string | null;
  views: number | null;
  likes: number | null;
  error: string | null;
  text: string;
  page: string;
  promo_code: string | null;
  link: string;
  visits: number;
  downloads: number;
}
export interface ChannelInfo { key: Profile; url: string | null; connected: boolean; page_name: string | null; error: string | null }
export interface Template { key: string; channel: Profile; title: string; body: string; note: string; headline: string; page: string; voucher: boolean }
export interface TemplateList { slots: { slot: string; label: string; value: string | null }[]; items: Template[] }

export const PROFILES: Record<Profile, string> = { facebook: CHANNEL.facebook!, tiktok: CHANNEL.tiktok!, google: CHANNEL.google! };
export const STATE: Record<State, { label: string; kind: "ok" | "warn" | "bad" | "muted" }> = {
  draft: { label: "Nháp", kind: "muted" },
  scheduled: { label: "Đã hẹn", kind: "warn" },
  publishing: { label: "Đang đăng", kind: "warn" },
  posted: { label: "Đã đăng", kind: "ok" },
  failed: { label: "Lỗi", kind: "bad" },
  unsure: { label: "Cần xem lại", kind: "bad" },
};
export const WEEKDAYS = ["Thứ hai", "Thứ ba", "Thứ tư", "Thứ năm", "Thứ sáu", "Thứ bảy", "Chủ nhật"];
const POST_AT: Record<Profile, string> = { facebook: "https://www.facebook.com/", tiktok: "https://www.tiktok.com/upload", google: "https://business.google.com/" };
const DAY = 86_400_000;

export const wall = (iso: string) => new Date(utc(iso).getTime() + 7 * 3_600_000).toISOString().slice(0, 16);
export const addDays = (date: string, n: number) => new Date(Date.parse(date) + n * DAY).toISOString().slice(0, 10);
export const monday = (date = today()) => addDays(date, -((new Date(date).getUTCDay() + 6) % 7));
export const moment = (p: Post) => p.posted_at ?? p.publish_at;
export const photoUrl = (name: string) => `/api/v1/public/site/marketing-photo/${name}`;
export const postAt = (p: Post, channels: ChannelInfo[]) => channels.find((c) => c.key === p.channel)?.url ?? POST_AT[p.channel];
export const selfPosting = (channel: Profile, channels: ChannelInfo[]) => channel === "facebook" && channels.some((c) => c.key === "facebook" && c.connected);

export function reason(p: Post, channels: ChannelInfo[]): string | null {
  if (p.state === "unsure") return "Chưa rõ bài đã lên Facebook hay chưa. GoAn không tự đăng lại vì có thể thành hai bài giống nhau. Mở trang Facebook xem trước: thấy bài rồi thì dán link bài, chưa thấy thì hẹn giờ khác.";
  if (p.state === "failed") return `${p.error ?? "Facebook không nhận bài này"}. Bài chưa lên trang.`.replace(/\.\./g, ".");
  if (p.state !== "scheduled" || !p.publish_at) return null;
  const late = Date.now() - utc(p.publish_at).getTime();
  if (late < 0) return null;
  if (p.channel !== "facebook") return `Đã tới giờ đăng. GoAn không tự đăng lên ${PROFILES[p.channel]}, bạn đăng tay rồi dán link bài vào đây.`;
  if (!selfPosting("facebook", channels)) return "Đã tới giờ đăng nhưng Facebook chưa nối, nên GoAn không đăng được. Đăng tay rồi dán link bài vào đây.";
  return late > 600_000 ? "Quá giờ hẹn mà GoAn chưa đăng xong. Đợi thêm vài phút; quá 2 tiếng bài sẽ chuyển sang Lỗi để bạn hẹn lại." : null;
}

export async function sendPhoto(file: Blob) {
  const form = new FormData();
  form.append("file", file, "anh.jpg");
  return (await api.upload<{ photo: string }>(`${BASE}/posts/photo`, form)).photo;
}
