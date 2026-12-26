import { useEffect, useState } from "react";
import { Linking, Platform, Text, View } from "react-native";
import { BrandBanner, Button, H1, Icon, Note, P, Screen, Section, color, font, tr, type, type Company, type IconName } from "@goan/mobile";
import { api } from "@/api";

/** Mời khách làm tài xế. Tài khoản khách và tài xế tách riêng nên đăng ký trong app tài xế. */
export default function BecomeDriver() {
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.get<Company>("/info/company").then((c) => setUrl(c.driver_app_android_url)).catch((e: Error) => setError(e.message)); }, []);
  const canInstall = Platform.OS !== "ios" && !!url;
  const steps: [IconName, string][] = [
    ["device", tr("Cài app GoAn Tài xế và đăng nhập bằng số điện thoại.")],
    ["camera", tr("Gửi ảnh CCCD, giấy phép lái xe và ảnh chân dung.")],
    ["user-check", tr("Tới văn phòng GoAn đối chiếu giấy tờ, ký hợp đồng và nhận mã kích hoạt.")],
    ["steering", tr("Bật nhận chuyến và bắt đầu chạy.")],
  ];
  return (
    <Screen back footer={canInstall ? <Button title={tr("Tải app GoAn Tài xế")} onPress={() => { Linking.openURL(url).catch(() => setError(tr("Không mở được đường dẫn tải."))); }} /> : undefined}>
      <H1>{tr("Trở thành người lái hộ")}</H1>
      <BrandBanner>
        <Text style={{ fontFamily: font.bold, fontSize: 20, lineHeight: 26, color: color.onColor }}>{tr("Bạn chỉ cần tay lái, không cần xe")}</Text>
        <Text style={{ fontFamily: font.medium, fontSize: 14, color: "rgba(255,255,255,0.8)" }}>{tr("Tự chọn giờ và phạm vi nhận chuyến.")}</Text>
      </BrandBanner>
      {error ? <Note tone="danger">{error}</Note> : null}
      <Section title={tr("Bốn bước để bắt đầu")}>
        <View style={{ paddingVertical: 12, gap: 14 }}>
          {steps.map(([icon, t], i) => <View key={t} style={{ flexDirection: "row", gap: 12, alignItems: "center" }}><Icon name={icon} size={30} /><Text style={[type.body, { flex: 1 }]}>{i + 1}. {t}</Text></View>)}
        </View>
      </Section>
      <P muted>{tr("Cần giấy phép lái xe ô tô còn hạn. Tài khoản tài xế tách riêng với tài khoản khách này, dùng một số điện thoại khác.")}</P>
      {Platform.OS === "ios" ? <Note>{tr("App tài xế cho iPhone chưa có trên App Store. Dùng máy Android hoặc nhắn CSKH để được hướng dẫn.")}</Note> : null}
    </Screen>
  );
}
