import { requireOptionalNativeModule } from "expo";
import { Platform } from "react-native";
import { API_BASE, type Api } from "./api";
import { tr } from "./i18n";
import type { AttachmentInfo } from "./types";

export interface Photo { uri: string; type: string; size: number; width: number; height: number }

export async function pickPhoto(): Promise<Photo | null> {
  if (Platform.OS !== "web" && !requireOptionalNativeModule("ExponentImagePicker")) throw new Error(tr("Bản app này chưa gửi được ảnh. Cập nhật app để dùng."));
  const picker = require("expo-image-picker") as typeof import("expo-image-picker");
  const r = await picker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.6 });
  const a = r.canceled ? null : r.assets[0];
  if (!a) return null;
  const blob = await (await fetch(a.uri)).blob();
  return { uri: a.uri, type: a.mimeType ?? (blob.type || "image/jpeg"), size: a.fileSize ?? blob.size, width: a.width, height: a.height };
}

const local = (url: string) => { const i = url.indexOf("/api/v1/public/"); return i < 0 ? url : `${API_BASE}${url.slice(i)}`; };

export async function uploadPhoto(api: Api, conversationId: string, photo: Photo): Promise<string> {
  const { attachment_id, upload_url } = await api.post<{ attachment_id: string; upload_url: string }>("/chat/attachments", {
    conversation_id: conversationId, content_type: photo.type, size_bytes: photo.size,
  });
  const body = Platform.OS === "web" ? await (await fetch(photo.uri)).blob() : { uri: photo.uri, type: photo.type, name: "anh.jpg" };
  await new Promise<void>((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("PUT", local(upload_url));
    x.setRequestHeader("Content-Type", photo.type);
    x.timeout = 60_000;
    const fail = () => reject(new Error(tr("Tải ảnh thất bại. Kiểm tra mạng rồi thử lại.")));
    x.onload = () => (x.status >= 200 && x.status < 300 ? resolve() : fail());
    x.onerror = fail;
    x.ontimeout = fail;
    x.send(body as unknown as Blob);
  });
  return attachment_id;
}

export async function photoUrl(api: Api, attachmentId: string): Promise<string> {
  const a = await api.get<AttachmentInfo>(`/chat/attachments/${attachmentId}`);
  if (!a.download_url) throw new Error();
  return local(a.download_url);
}
