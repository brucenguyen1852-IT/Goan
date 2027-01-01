import { useRouter } from "expo-router";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, Image, Pressable, SectionList, Text, View } from "react-native";
import { Button, Empty, Icon, Note, Pressy, Screen, color, font, formatDate, formatTime, tap, tr, type, type InboxItem, type InboxPage } from "@goan/mobile";
import { api } from "@/api";
import { markSeen, useInbox } from "@/inbox";
import { useOffers } from "@/offers";

function dayOf(item: InboxItem): string {
  if (item.kind === "notice") return tr("Tin từ GoAn");
  const day = formatDate(item.at);
  const now = Date.now();
  return day === formatDate(new Date(now).toISOString()) ? tr("Hôm nay") : day === formatDate(new Date(now - 86400_000).toISOString()) ? tr("Hôm qua") : day;
}

function Item({ item, unread, onPress }: { item: InboxItem; unread: boolean; onPress: () => void }) {
  return (
    <Pressy accessibilityLabel={[unread ? tr("Chưa đọc") : null, item.title, item.body].filter(Boolean).join(". ")} onPress={onPress}
      style={{ flexDirection: "row", gap: 12, padding: 14, borderRadius: 16, backgroundColor: color.paper, marginBottom: 8 }}>
      {item.photo_url ? <Image source={{ uri: item.photo_url }} resizeMode="cover" style={{ width: 64, height: 64, borderRadius: 12, backgroundColor: color.field }} /> : null}
      <View style={{ flex: 1, gap: 2 }}>
        <View style={{ flexDirection: "row", alignItems: "flex-start", gap: 8 }}>
          <Text numberOfLines={2} style={[type.bodyStrong, { flex: 1 }, unread ? null : { fontFamily: font.medium }]}>{item.title}</Text>
          {unread ? <View style={{ width: 8, height: 8, borderRadius: 4, marginTop: 7, backgroundColor: color.primary }} /> : null}
        </View>
        {item.body ? <Text numberOfLines={2} style={type.caption}>{item.body}</Text> : null}
        {item.kind === "offer" ? <Text style={[type.caption, { fontSize: 12 }]}>{formatTime(item.at)}</Text> : null}
      </View>
    </Pressy>
  );
}

export default function Inbox() {
  const router = useRouter();
  const opened = useInbox((s) => s.opened);
  const { offers, load: loadOffers } = useOffers();
  const [items, setItems] = useState<InboxItem[] | null>(null);
  const [before, setBefore] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const busy = useRef(false);

  const load = useCallback(async (from: string | null) => {
    if (busy.current) return;
    busy.current = true;
    try {
      const page = await api.get<InboxPage>(from ? `/inbox?before=${encodeURIComponent(from)}` : "/inbox");
      setItems((old) => (from ? [...(old ?? []), ...page.items] : page.items));
      setBefore(page.before);
      setError(null);
      if (!from) markSeen().catch(() => undefined);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      busy.current = false;
    }
  }, []);
  useEffect(() => {
    void load(null);
    loadOffers().catch(() => undefined);
  }, [load, loadOffers]);

  const sections = useMemo(() => {
    const out: { title: string; data: InboxItem[] }[] = [];
    for (const item of items ?? []) {
      const title = dayOf(item);
      const last = out[out.length - 1];
      if (last?.title === title) last.data.push(item);
      else out.push({ title, data: [item] });
    }
    return out;
  }, [items]);

  return (
    <Screen back title={tr("Thông báo")} scroll={false}>
      <SectionList
        sections={sections}
        keyExtractor={(x) => x.id}
        style={{ flex: 1, marginTop: -12 }}
        contentContainerStyle={{ paddingBottom: 24 }}
        stickySectionHeadersEnabled={false}
        showsVerticalScrollIndicator={false}
        refreshing={refreshing}
        onRefresh={() => { setRefreshing(true); void load(null).finally(() => setRefreshing(false)); }}
        onEndReached={() => { if (before) void load(before); }}
        onEndReachedThreshold={0.5}
        ListHeaderComponent={error ? <View style={{ gap: 12, paddingBottom: 8 }}><Note tone="danger">{error}</Note><Button variant="secondary" title={tr("Thử lại")} onPress={() => void load(items ? before : null)} /></View> : undefined}
        ListEmptyComponent={items ? <Empty illo="chat" title={tr("Chưa có thông báo nào.")} action={<Button variant="secondary" title={tr("Xem ưu đãi")} onPress={() => router.push("/promotions")} />} /> : error ? undefined : <ActivityIndicator color={color.primary} style={{ marginTop: 32 }} />}
        renderSectionHeader={({ section }) => <Text accessibilityRole="header" style={[type.title, { paddingTop: 12, paddingBottom: 8 }]}>{section.title}</Text>}
        renderItem={({ item }) => <Item item={item} unread={item.unread && !opened.includes(item.id)} onPress={() => { tap(); router.push(`/inbox/${item.id}`); }} />}
        ListFooterComponent={offers && !offers.push && items ? (
          <Pressable accessibilityRole="link" onPress={() => { tap(); router.push("/offers"); }} style={({ pressed }) => ({ minHeight: 44, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 4, opacity: pressed ? 0.6 : 1 })}>
            <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.primaryDeep }}>{tr("Nhận ưu đãi trên máy")}</Text>
            <Icon name="chevron-right" size={16} color={color.primaryDeep} />
          </Pressable>
        ) : undefined}
      />
    </Screen>
  );
}
