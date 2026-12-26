/** Hình lớn ở ô dịch vụ, thẻ và màn trống: cùng bộ tranh với `Icon.tsx`, chỉ khác cỡ. */
import { View } from "react-native";
import { Icon, type IconName } from "./Icon";

const ART = {
  car: "car", steering: "steering", calendar: "calendar", people: "users", ticket: "ticket",
  gift: "gift", chat: "message-circle", doc: "file-text", coins: "wallet", list: "list", shield: "shield", medal: "medal", search: "search", home: "home", briefcase: "briefcase", phone: "phone", card: "credit-card",
} satisfies Record<string, IconName>;
export type IlloName = keyof typeof ART;

export function Illo({ name, size = 48 }: { name: IlloName; size?: number }) {
  return (
    <View style={{ width: size, height: size, alignItems: "center", justifyContent: "center" }}>
      <Icon name={ART[name]} size={Math.round(size * 0.74)} />
    </View>
  );
}
