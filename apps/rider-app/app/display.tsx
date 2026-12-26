import { useLocalSearchParams } from "expo-router";
import { H1, LangPicker, P, Screen, Section, ThemePicker, tr } from "@goan/mobile";

/** Đổi ngôn ngữ (`?k=lang`) hoặc chế độ sáng, tối (`?k=theme`). */
export default function Display() {
  const theme = useLocalSearchParams<{ k?: string }>().k === "theme";
  return (
    <Screen back>
      <H1>{theme ? tr("Chế độ sáng, tối") : tr("Ngôn ngữ")}</H1>
      <Section>{theme ? <ThemePicker /> : <LangPicker />}</Section>
      <P muted>{tr("Chọn Theo máy để app tự đổi theo cài đặt của điện thoại.")}</P>
    </Screen>
  );
}
