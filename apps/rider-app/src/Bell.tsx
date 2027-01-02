import { useFocusEffect, useRouter } from "expo-router";
import { useCallback } from "react";
import { AppState, Pressable, View } from "react-native";
import { Badge, Icon, tap, tr } from "@goan/mobile";
import { askUnread, useInbox } from "@/inbox";

export function Bell({ color }: { color: string }) {
  const router = useRouter();
  const unread = useInbox((s) => s.unread);
  useFocusEffect(useCallback(() => {
    void askUnread();
    const sub = AppState.addEventListener("change", (s) => { if (s === "active") void askUnread(); });
    return () => sub.remove();
  }, []));
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={unread ? tr("Thông báo, {0} chưa đọc", unread) : tr("Thông báo")} onPress={() => { tap(); router.push("/inbox"); }}
      style={({ pressed }) => ({ width: 44, height: 44, alignItems: "center", justifyContent: "center", opacity: pressed ? 0.6 : 1 })}>
      <Icon name="bell" size={24} color={color} />
      <View pointerEvents="none" style={{ position: "absolute", left: 10, top: 10, width: 24, height: 24 }}><Badge n={unread} /></View>
    </Pressable>
  );
}
