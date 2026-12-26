/** Ghi nguồn thời tiết. Giấy phép CC BY 4.0 của MET Norway bắt buộc có dòng này: đừng bỏ. */
import { Linking, Text } from "react-native";
import { tr } from "./i18n";
import { type } from "./theme";

export function WeatherCredit() {
  return (
    <Text accessibilityRole="link" onPress={() => Linking.openURL("https://api.met.no/doc/License").catch(() => undefined)} style={[type.caption, { textAlign: "center", paddingVertical: 8 }]}>
      {tr("Thời tiết dựa trên dữ liệu của MET Norway (CC BY 4.0)")}
    </Text>
  );
}
