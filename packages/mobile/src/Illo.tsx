import { View } from "react-native";
import { Icon, type IconName } from "./Icon";

const ART = {
  car: "car", steering: "steering", calendar: "calendar", people: "pickup", ticket: "ticket",
  gift: "gift", chat: "message-circle", doc: "file-text", coins: "wallet", shield: "shield", medal: "medal", search: "search", home: "home", card: "credit-card", qr: "qr",
} satisfies Record<string, IconName>;
export type IlloName = keyof typeof ART;

export function Illo({ name, size = 48 }: { name: IlloName; size?: number }) {
  return (
    <View style={{ width: size, height: size, alignItems: "center", justifyContent: "center" }}>
      <Icon name={ART[name]} size={Math.round(size * 0.98)} />
    </View>
  );
}
