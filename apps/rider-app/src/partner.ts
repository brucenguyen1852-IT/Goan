import { tr, type PartnerQrInfo } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

/**
 * Mở mã QR của quán hoặc gara: quán thành điểm đón, gara thành nơi làm việc của chuyến đưa xe đi việc.
 * Trả về màn cần tới. `scan`: khách quét ngay trong app (quét bằng camera của máy thì trang web đã đếm).
 */
export async function openPartner(token: string, scan: boolean): Promise<"/search" | "/errand"> {
  const info = await api.get<PartnerQrInfo>(`/partners/qr/${encodeURIComponent(token)}${scan ? "?scan=true" : ""}`);
  if (!info.pickup) throw new Error(tr("Nơi này chưa có toạ độ. Hãy nhập địa chỉ bằng tay."));
  // Vào thẳng từ mã QR thì trang chủ chưa kịp tải xe đã lưu, màn đặt sẽ đòi khách thêm xe lần nữa.
  if (!useRider.getState().vehicle) await useRider.getState().syncProfile().catch(() => undefined);
  const place = { ...info.pickup, name: info.name, address: info.address ?? info.name };
  if (info.type === "garage") {
    useRider.getState().setDraft({ errandStop: place, errandType: "maintenance", garageToken: token, again: null });
    return "/errand";
  }
  useRider.getState().setDraft({ pickup: place, partnerToken: token, again: null });
  return "/search";
}
