import { api } from "@/api/client";
import { getSession, setTokens, syncSession } from "@/auth/session";
import { toast } from "@/components/toast";

const MARK = "#vao=";

export async function moveTo(host: string, path: string, instead: boolean): Promise<void> {
  const held = getSession()?.refreshToken;
  const ask = () => api.post<{ handoff_code: string }>("/ops/auth/handoff", { host: host.split(":")[0], refresh_token: syncSession()?.refreshToken });
  const { handoff_code } = await ask().catch((e) => {
    if (syncSession()?.refreshToken === held) throw e;
    return ask();
  });
  location[instead ? "replace" : "assign"](`${location.protocol}//${host}${path}${MARK}${encodeURIComponent(handoff_code)}`);
}

const parent = (hostname: string) => hostname.split(".").slice(1).join(".");
const fromOtherRoom = () => document.referrer !== "" && parent(new URL(document.referrer).hostname) === parent(location.hostname);

export async function arrive(): Promise<void> {
  if (!location.hash.startsWith(MARK)) return;
  const raw = location.hash.slice(MARK.length);
  history.replaceState(null, "", location.pathname + location.search);
  if (getSession() && !fromOtherRoom()) return;
  try {
    const handoff_code = decodeURIComponent(raw);
    const t = await api.post<{ access_token: string; refresh_token: string }>("/ops/auth/redeem", { handoff_code });
    setTokens(t.access_token, t.refresh_token);
  } catch {
    if (!getSession()) toast("Chưa vào thẳng được phòng này. Đăng nhập lại giúp");
  }
}
