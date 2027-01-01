import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, Image, Pressable, Text, View } from "react-native";
import { Button, Note, Screen, color, font, formatDate, formatTime, tap, tr, type, type InboxItem } from "@goan/mobile";
import { api } from "@/api";
import { actionOf, askUnread, copyText, useInbox } from "@/inbox";
import { useRider } from "@/store";

export default function InboxDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const [item, setItem] = useState<InboxItem | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<boolean | null>(null);
  useEffect(() => {
    let gone = false;
    setItem(null);
    setError(null);
    setCopied(null);
    api.post<InboxItem>(`/inbox/${encodeURIComponent(id)}/open`).then((x) => {
      useInbox.setState((s) => ({ opened: [...s.opened, x.id] }));
      void askUnread(true);
      if (!gone) setItem(x);
    }).catch((e: Error) => { if (!gone) setError(e.message); });
    return () => { gone = true; };
  }, [id]);

  const action = item ? actionOf(item) : null;
  const code = item?.promo_code;
  const live = code && !item.code_over ? code : null;
  function go() {
    if (!action) return;
    if (["/search", "/hourly", "/errand"].includes(String(action.to))) useRider.getState().newTrip();
    if (live) useRider.getState().setDraft({ promoCode: live });
    router.push(action.to);
  }

  return (
    <Screen back title={tr("Thông báo")} onBack={() => (router.canGoBack() ? router.back() : router.replace("/inbox"))} footer={action ? <Button title={action.label} onPress={go} /> : undefined}>
      {error ? <><Note tone="danger">{error}</Note><Button variant="secondary" title={tr("Xem thông báo khác")} onPress={() => router.replace("/inbox")} /></> : null}
      {!item && !error ? <ActivityIndicator color={color.primary} style={{ marginTop: 32 }} /> : null}
      {item ? (
        <>
          {item.photo_url ? <Image source={{ uri: item.photo_url }} resizeMode="cover" style={{ width: "100%", aspectRatio: 16 / 9, borderRadius: 16, backgroundColor: color.field }} /> : null}
          <View style={{ gap: 4 }}>
            <Text accessibilityRole="header" style={type.display}>{item.title}</Text>
            <Text style={type.caption}>{formatTime(item.at)}, {formatDate(item.at)}</Text>
          </View>
          {item.body ? <Text selectable style={type.body}>{item.body}</Text> : null}
          {code ? (
            <View style={{ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 60, paddingLeft: 16, paddingRight: 8, borderRadius: 16, backgroundColor: color.paper }}>
              <View style={{ flex: 1, paddingVertical: 8 }}>
                <Text selectable style={{ fontFamily: font.bold, fontSize: 17, color: live ? color.text : color.muted }}>{code}</Text>
                {live ? null : <Text style={type.caption}>{tr("Mã này không còn dùng được")}</Text>}
              </View>
              {live ? (
                <Pressable accessibilityRole="button" accessibilityLabel={tr("Chép mã {0}", live)} onPress={() => { tap(); void copyText(live).then(setCopied); }} style={({ pressed }) => ({ minHeight: 44, minWidth: 44, paddingHorizontal: 8, alignItems: "center", justifyContent: "center", opacity: pressed ? 0.6 : 1 })}>
                  <Text accessibilityLiveRegion="polite" style={{ fontFamily: font.semibold, fontSize: 14, color: color.primaryDeep }}>{copied === null ? tr("Chép mã") : copied ? tr("Đã chép mã") : tr("Chưa chép được")}</Text>
                </Pressable>
              ) : null}
            </View>
          ) : null}
        </>
      ) : null}
    </Screen>
  );
}
