/**
 * Tải ảnh (selfie, CCCD, GPLX) lên kho lưu trữ, trả về URL để gửi cho /drivers/me/ekyc và
 * /drivers/me/selfie-check.
 *
 * Backend hiện chỉ có presign cho ảnh chat (POST /chat/attachments, cần conversation_id). Ảnh
 * hồ sơ tài xế cần một endpoint presign riêng — đề xuất: POST /driver/uploads
 * {content_type, size_bytes, purpose: "ekyc" | "selfie"} → {upload_url, public_url}.
 * Cho tới khi có, đặt EXPO_PUBLIC_UPLOAD_PRESIGN_URL trỏ tới dịch vụ presign tương đương.
 */
import { useSession } from "@goan/mobile";

const PRESIGN = process.env.EXPO_PUBLIC_UPLOAD_PRESIGN_URL;

export async function uploadImage(uri: string, purpose: "ekyc" | "selfie" | "document"): Promise<string> {
  if (!PRESIGN) throw new Error("Chưa cấu hình nơi lưu ảnh hồ sơ (EXPO_PUBLIC_UPLOAD_PRESIGN_URL). Liên hệ đội kỹ thuật.");
  const file = await fetch(uri);
  const blob = await file.blob();
  const token = useSession.getState().accessToken;
  const pre = await fetch(PRESIGN, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ content_type: blob.type || "image/jpeg", size_bytes: blob.size, purpose }),
  });
  if (!pre.ok) throw new Error("Không lấy được đường dẫn tải ảnh. Thử lại sau.");
  const { upload_url, public_url } = (await pre.json()) as { upload_url: string; public_url: string };
  const put = await fetch(upload_url, { method: "PUT", headers: { "Content-Type": blob.type || "image/jpeg" }, body: blob });
  if (!put.ok) throw new Error("Tải ảnh thất bại. Kiểm tra mạng rồi thử lại.");
  return public_url;
}
