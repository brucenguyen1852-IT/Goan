/**
 * Tải ảnh hồ sơ (chân dung, CCCD, GPLX) lên kho lưu trữ, trả về URL để gửi cho /drivers/me/ekyc.
 * Selfie trong ca không đi đường này: ảnh gửi thẳng tới nơi chấm, máy không được tự chỉ ảnh nào để so.
 *
 * Backend hiện chỉ có presign cho ảnh chat (POST /chat/attachments, cần conversation_id). Ảnh
 * hồ sơ tài xế cần một endpoint presign riêng — đề xuất: POST /driver/uploads
 * {content_type, size_bytes, purpose: "ekyc" | "selfie"} → {upload_url, public_url}.
 * Cho tới khi có, đặt EXPO_PUBLIC_UPLOAD_PRESIGN_URL trỏ tới dịch vụ presign tương đương.
 */
import { Platform } from "react-native";
import { API_BASE, freshToken, useSession, tr, type SelfieCheckResult } from "@goan/mobile";

/**
 * Gửi multipart bằng XMLHttpRequest. Bản Expo mới thay `fetch` toàn cục bằng bản không nhận phần
 * file dạng {uri, name, type}: lời gọi hỏng ngay trên máy, không request nào tới máy chủ. XHR của
 * React Native vẫn tự đọc file từ uri nên dùng được trên cả iOS lẫn Android.
 */
async function postForm(url: string, form: FormData, token: string | null): Promise<{ ok: boolean; status: number; body: unknown }> {
  const r = await xhrPost(url, form, token);
  if (r.status !== 401) return r;
  const t = await freshToken();
  return t ? xhrPost(url, form, t) : r;
}

function xhrPost(url: string, form: FormData, token: string | null): Promise<{ ok: boolean; status: number; body: unknown }> {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", url);
    if (token) x.setRequestHeader("Authorization", `Bearer ${token}`);
    x.timeout = 60000;
    x.onload = () => {
      let body: unknown = {};
      try { body = JSON.parse(x.responseText || "{}"); } catch { /* máy chủ trả không phải JSON */ }
      resolve({ ok: x.status >= 200 && x.status < 300, status: x.status, body });
    };
    x.onerror = () => reject(new Error(tr("Tải ảnh thất bại. Kiểm tra mạng rồi thử lại.")));
    x.ontimeout = () => reject(new Error(tr("Tải ảnh thất bại. Kiểm tra mạng rồi thử lại.")));
    x.send(form);
  });
}

const errMsg = (body: unknown) => (body as { error?: { message?: string } }).error?.message ?? tr("Tải ảnh thất bại. Thử lại.");

const PRESIGN = process.env.EXPO_PUBLIC_UPLOAD_PRESIGN_URL;

export type DocKind = "id_front" | "id_back" | "license" | "selfie";

/**
 * Chưa có kho S3: gửi thẳng ảnh lên backend (POST /driver/drivers/me/documents), backend cất vào
 * thư mục riêng không công khai và trả mã tham chiếu.
 */
async function uploadToApi(uri: string, kind: DocKind): Promise<string> {
  const token = useSession.getState().accessToken;
  const form = new FormData();
  form.append("kind", kind);
  if (Platform.OS === "web") {
    const blob = await (await fetch(uri)).blob();
    const type = blob.type || "image/jpeg";
    form.append("file", new File([blob], `${kind}.${type.split("/")[1] ?? "jpg"}`, { type }));
  } else {
    // React Native: FormData nhận {uri, name, type} và tự đọc file.
    form.append("file", { uri, name: `${kind}.jpg`, type: "image/jpeg" } as unknown as Blob);
  }
  const r = await postForm(`${API_BASE}/api/v1/driver/drivers/me/documents`, form, token);
  if (!r.ok) throw new Error(errMsg(r.body));
  return (r.body as { reference: string }).reference;
}

/** Chân dung chụp khi đang ở văn phòng GoAn. Trả về hồ sơ mới nhất. */
export const uploadOfficePortrait = <T,>(uri: string) => postPhoto<T>("/drivers/me/office-portrait", uri, "chan-dung.jpg");

/** Selfie xác minh trong ca: máy chủ tự so mặt rồi trả kết quả. */
export const uploadSelfie = (uri: string) => postPhoto<SelfieCheckResult>("/drivers/me/selfie-check", uri, "selfie.jpg");

async function postPhoto<T>(path: string, uri: string, name: string): Promise<T> {
  const token = useSession.getState().accessToken;
  const form = new FormData();
  if (Platform.OS === "web") {
    const blob = await (await fetch(uri)).blob();
    form.append("file", new File([blob], name, { type: blob.type || "image/jpeg" }));
  } else {
    form.append("file", { uri, name, type: "image/jpeg" } as unknown as Blob);
  }
  const r = await postForm(`${API_BASE}/api/v1/driver${path}`, form, token);
  if (!r.ok) throw new Error(errMsg(r.body));
  return r.body as T;
}

export async function uploadImage(uri: string, purpose: "ekyc" | "selfie" | "document", kind: DocKind = purpose === "document" ? "id_front" : "selfie"): Promise<string> {
  if (!PRESIGN) return uploadToApi(uri, kind);
  const file = await fetch(uri);
  const blob = await file.blob();
  const token = useSession.getState().accessToken;
  const pre = await fetch(PRESIGN, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ content_type: blob.type || "image/jpeg", size_bytes: blob.size, purpose }),
  });
  if (!pre.ok) throw new Error(tr("Không lấy được đường dẫn tải ảnh. Thử lại sau."));
  const { upload_url, public_url } = (await pre.json()) as { upload_url: string; public_url: string };
  const put = await fetch(upload_url, { method: "PUT", headers: { "Content-Type": blob.type || "image/jpeg" }, body: blob });
  if (!put.ok) throw new Error(tr("Tải ảnh thất bại. Kiểm tra mạng rồi thử lại."));
  return public_url;
}

/** Ảnh biên bản giao/nhận xe: gửi thẳng lên máy chủ, trả mã ảnh để đưa vào biên bản. */
export async function uploadHandoverPhoto(tripId: string, uri: string): Promise<{ key: string; url: string }> {
  const token = useSession.getState().accessToken;
  const form = new FormData();
  if (Platform.OS === "web") {
    const blob = await (await fetch(uri)).blob();
    const type = blob.type || "image/jpeg";
    form.append("file", new File([blob], `xe.${type.split("/")[1] ?? "jpg"}`, { type }));
  } else {
    form.append("file", { uri, name: "xe.jpg", type: "image/jpeg" } as unknown as Blob);
  }
  const r = await postForm(`${API_BASE}/api/v1/driver/trips/${tripId}/handover/photos`, form, token);
  if (!r.ok) throw new Error(errMsg(r.body));
  return r.body as { key: string; url: string };
}
