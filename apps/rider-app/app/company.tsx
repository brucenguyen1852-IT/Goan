import { useEffect, useState } from "react";
import { Image, Linking, View } from "react-native";
import { H1, Icon, LOGO, Note, P, Row, Screen, Section, scheme, tr, type Company, type IconName } from "@goan/mobile";
import { api } from "@/api";

export default function CompanyScreen() {
  const [c, setC] = useState<Company | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.get<Company>("/info/company").then(setC).catch((e: Error) => setError(e.message)); }, []);
  const rows = c ? ([
    ["briefcase", tr("Tên công ty"), c.name], ["file-text", tr("Mã số thuế"), c.tax_code], ["map-pin", tr("Địa chỉ"), c.address],
    ["phone", tr("Tổng đài"), c.hotline, `tel:${c.hotline}`], ["send", tr("Email"), c.email, `mailto:${c.email}`],
  ] as [IconName, string, string, string?][]).filter((r) => r[2]) : [];
  return (
    <Screen back>
      <H1>{tr("Thông tin công ty")}</H1>
      <View style={{ alignItems: "center", paddingVertical: 12 }}><Image accessibilityLabel="GoAn" source={scheme() === "dark" ? LOGO.fullDark : LOGO.full} style={{ width: 170, height: 178 }} resizeMode="contain" /></View>
      <P>{tr("GoAn là dịch vụ lái hộ: tài xế đã xác minh tới tận nơi, lái chính xe của bạn đưa bạn về nhà.")}</P>
      {error ? <Note tone="danger">{error}</Note> : null}
      {rows.length ? <Section>{rows.map(([icon, k, v, url], i) => <Row key={k} icon={<Icon name={icon} size={24} />} title={v} subtitle={k} last={i === rows.length - 1} onPress={url ? () => { Linking.openURL(url).catch(() => undefined); } : undefined} />)}</Section>
        : c ? <Note>{tr("Thông tin pháp lý đang được cập nhật. Cần liên hệ, mở mục Hỗ trợ.")}</Note> : null}
    </Screen>
  );
}
