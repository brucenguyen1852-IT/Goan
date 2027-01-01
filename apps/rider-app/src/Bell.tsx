import { useFocusEffect, useRouter } from "expo-router";
import { useCallback } from "react";
import { AppState, Pressable, Text, View } from "react-native";
import { Icon, color as colors, font, tap, tr } from "@goan/mobile";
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
      {unread ? (
        <View style={{ position: "absolute", top: 3, left: 23, minWidth: 18, height: 18, paddingHorizontal: 4, borderRadius: 9, backgroundColor: colors.danger, alignItems: "center", justifyContent: "center" }}>
          <Text maxFontSizeMultiplier={1.1} style={{ fontFamily: font.bold, fontSize: 12, lineHeight: 16, color: colors.onColor }}>{unread > 9 ? "9+" : unread}</Text>
        </View>
      ) : null}
    </Pressable>
  );
}
