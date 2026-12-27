import { tr, type PartnerQrInfo } from "@goan/mobile";
import { api } from "@/api";
import { useRider } from "@/store";

export async function openPartner(token: string, scan: boolean): Promise<"/search" | "/errand"> {
  const info = await api.get<PartnerQrInfo>(`/partners/qr/${encodeURIComponent(token)}${scan ? "?scan=true" : ""}`);
  if (!info.pickup) throw new Error(tr("Nơi này chưa có toạ độ. Hãy nhập địa chỉ bằng tay."));
  if (!useRider.getState().vehicle) await useRider.getState().syncProfile().catch(() => undefined);
  const place = { ...info.pickup, name: info.name, address: info.address ?? info.name };
  if (info.type === "garage") {
    useRider.getState().setDraft({ errandStop: place, errandType: "maintenance", garageToken: token, again: null });
    return "/errand";
  }
  useRider.getState().setDraft({ pickup: place, partnerToken: token, again: null });
  return "/search";
}
