import { useState, type ReactNode } from "react";
import { Pressable, Text, View, useWindowDimensions } from "react-native";
import { Avatar } from "./Avatar";
import { Icon, type IconName } from "./Icon";
import { Illo, type IlloName } from "./Illo";
import { tr } from "./i18n";
import { color, elevation, font, type } from "./theme";
import { formatVnd } from "./format";
import type { DriverProfile, Rank } from "./types";
import { Button, Pressy, s as ui, tap } from "./ui";

export const maskPhone = (p?: string | null) => {
  const d = (p ?? "").replace(/\D/g, "").replace(/^84/, "0");
  return d.length >= 9 ? `${d.slice(0, 4)} ••• ${d.slice(-3)}` : d;
};

export function MenuRow({ icon, title, subtitle, value, onPress, last, danger }: { icon: IconName; title: string; subtitle?: string; value?: ReactNode; onPress: () => void; last?: boolean; danger?: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={title} onPress={() => { tap(); onPress(); }}
      style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 14, paddingVertical: 12, minHeight: 60 }, pressed && { opacity: 0.6 }]}>
      <Icon name={icon} size={25} color={danger ? color.danger : undefined} />
      <View style={{ flex: 1, minWidth: 0, borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line, alignSelf: "stretch", justifyContent: "center", paddingVertical: 4, marginVertical: -12, flexDirection: "row", alignItems: "center", gap: 8 }}>
        <View style={{ flex: 1, minWidth: 0, paddingVertical: 12 }}>
          <Text style={[type.bodyStrong, danger && { color: color.danger }]}>{title}</Text>
          {subtitle ? <Text numberOfLines={1} style={type.caption}>{subtitle}</Text> : null}
        </View>
        {value}
        {danger ? null : <Icon name="chevron-right" size={18} color={color.muted} />}
      </View>
    </Pressable>
  );
}

export const tierName = (r: Rank | null, key?: string | null) => tr(r?.tiers.find((t) => t.key === (key ?? r.tier))?.name ?? "Thành viên");

export const tierMedal = (key?: string | null): IconName => (key === "member" || key === "silver" || key === "diamond" ? `medal-${key}` : "medal");

export function AccountHeader({ name, photo, phone, tier, tierIcon = "medal", onPress, onTier }: { name: string; photo?: string | null; phone?: string | null; tier: string; tierIcon?: IconName; onPress: () => void; onTier: () => void }) {
  return (
    <View style={{ gap: 14 }}>
      <Pressable accessibilityRole="button" accessibilityLabel={tr("Sửa hồ sơ")} onPress={() => { tap(); onPress(); }} style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 14 }, pressed && { opacity: 0.6 }]}>
        {photo === undefined ? <View style={{ width: 62, height: 62, borderRadius: 31, backgroundColor: color.paper, borderWidth: 2, borderColor: color.border, alignItems: "center", justifyContent: "center" }}><Icon name="user" size={38} /></View> : <Avatar name={name} photo={photo} size={62} />}
        <View style={{ flex: 1, minWidth: 0, gap: 2 }}>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
            <Text accessibilityRole="header" numberOfLines={1} style={[type.display, { fontSize: 23, lineHeight: 29, flexShrink: 1 }]}>{name}</Text>
            <Icon name="chevron-right" size={18} color={color.muted} />
          </View>
          <Text style={[type.body, { color: color.muted }]}>{maskPhone(phone)}</Text>
        </View>
      </Pressable>
      <Pressable accessibilityRole="button" accessibilityLabel={tierIcon.startsWith("medal") ? tr("Hạng {0}", tier) : tier} hitSlop={6} onPress={() => { tap(); onTier(); }}
        style={({ pressed }) => [{ alignSelf: "flex-start", flexDirection: "row", alignItems: "center", gap: 7, height: 38, borderRadius: 19, paddingLeft: 10, paddingRight: 14, backgroundColor: color.paper }, elevation(), pressed && { opacity: 0.7 }]}>
        <Icon name={tierIcon} size={22} /><Text style={{ fontFamily: font.semibold, fontSize: 14.5, color: color.text }}>{tier}</Text>
      </Pressable>
    </View>
  );
}

export function RankCard({ rank, km, onPress }: { rank: Rank | null; km: number; onPress: () => void }) {
  const now = rank?.tiers.find((t) => t.key === rank.tier);
  const next = rank?.tiers.find((t) => t.key === rank.next_tier);
  const part = !rank || !now ? 0 : next ? (rank.trips - now.min_trips) / (next.min_trips - now.min_trips) : 1;
  return (
    <View style={[ui.card, { padding: 18, gap: 14 }]}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
        <View style={{ flex: 1, gap: 1 }}>
          <Text style={type.caption}>{tr("GoAn đã đưa bạn về nhà")}</Text>
          <Text style={{ fontFamily: font.bold, fontSize: 40, lineHeight: 48, letterSpacing: -1, color: color.primaryDeep }}>{rank?.trips ?? 0}<Text style={{ fontSize: 18, letterSpacing: 0 }}> {tr("chuyến")}</Text></Text>
          <Text style={type.body}>{km > 0 ? tr("{0} km trong 12 tháng qua", km.toLocaleString("vi-VN")) : tr("trong 12 tháng qua")}</Text>
        </View>
        <View style={{ alignItems: "center" }}>
          <Icon name={tierMedal(rank?.tier ?? "member")} size={92} />
          <View style={{ marginTop: -8, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 3, backgroundColor: color.sun }}><Text style={{ fontFamily: font.bold, fontSize: 13.5, color: "#1D2F28" }}>{tierName(rank)}</Text></View>
        </View>
      </View>
      <View style={{ gap: 7 }}>
        <View style={{ height: 8, borderRadius: 4, backgroundColor: color.field, overflow: "hidden" }}><View style={{ width: `${Math.round(Math.max(0, Math.min(1, part)) * 100)}%`, height: 8, borderRadius: 4, backgroundColor: color.accent }} /></View>
        <Text style={type.caption}>{rank && next ? tr("Còn {0} chuyến nữa lên hạng {1}", rank.trips_to_next, tr(next.name)) : rank ? tr("Bạn đang ở hạng cao nhất") : " "}</Text>
      </View>
      <Button title={tr("Xem quyền lợi hạng")} onPress={onPress} />
    </View>
  );
}

export function DriverCard({ profile, onPress }: { profile: DriverProfile | null; onPress: () => void }) {
  const have = Number(profile?.escrow_balance ?? 0), goal = Number(profile?.escrow_target ?? 0);
  const part = goal > 0 ? Math.min(1, have / goal) : 0;
  return (
    <View style={[ui.card, { padding: 18, gap: 14 }]}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
        <View style={{ flex: 1, gap: 1 }}>
          <Text style={type.caption}>{tr("Bạn đã đưa khách về nhà")}</Text>
          <Text style={{ fontFamily: font.bold, fontSize: 40, lineHeight: 48, letterSpacing: -1, color: color.primaryDeep }}>{profile?.total_trips ?? 0}<Text style={{ fontSize: 18, letterSpacing: 0 }}> {tr("chuyến")}</Text></Text>
          <Text style={type.body}>{profile?.fraud_strikes ? tr("{0}/3 lần vi phạm", profile.fraud_strikes) : tr("Chưa có vi phạm nào")}</Text>
        </View>
        <View style={{ alignItems: "center" }}>
          <Icon name="steering" size={92} />
          <View style={{ marginTop: -8, borderRadius: 12, paddingHorizontal: 12, paddingVertical: 3, backgroundColor: color.sun }}><Text style={{ fontFamily: font.bold, fontSize: 13.5, color: "#1D2F28" }}>{Number(profile?.rating_avg ?? 5).toFixed(1).replace(".", ",")} ★</Text></View>
        </View>
      </View>
      <View style={{ gap: 7 }}>
        <View style={{ height: 8, borderRadius: 4, backgroundColor: color.field, overflow: "hidden" }}><View style={{ width: `${Math.round(part * 100)}%`, height: 8, borderRadius: 4, backgroundColor: color.accent }} /></View>
        <Text style={type.caption}>{profile ? (part >= 1 ? tr("Đã đủ ký quỹ {0}", formatVnd(goal)) : tr("Ký quỹ {0} trên {1}", formatVnd(have), formatVnd(goal))) : " "}</Text>
      </View>
      <Button title={tr("Xem thu nhập")} onPress={onPress} />
    </View>
  );
}

export function ArtTile({ title, value, illo, onPress }: { title: string; value: string; illo: IlloName; onPress: () => void }) {
  return (
    <View style={{ flex: 1 }}>
      <Pressy accessibilityLabel={`${title}. ${value}`} onPress={onPress} style={[ui.raised, { height: 124, padding: 14, overflow: "hidden" }]}>
        <Text numberOfLines={1} style={type.bodyStrong}>{title}</Text>
        <Text numberOfLines={2} style={[type.caption, { maxWidth: "88%" }]}>{value}</Text>
        <View style={{ position: "absolute", right: 6, bottom: 2 }}><Illo name={illo} size={66} /></View>
      </Pressy>
    </View>
  );
}

export function ActionGrid({ title, items }: { title: string; items: { icon: IconName; label: string; onPress: () => void }[] }) {
  return (
    <View style={{ gap: 10 }}>
      <Text accessibilityRole="header" style={type.title}>{title}</Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
        {items.map((it) => (
          <View key={it.label} style={{ flexBasis: "46%", flexGrow: 1 }}>
            <Pressy accessibilityLabel={it.label} onPress={it.onPress} style={[ui.raised, { borderRadius: 18, height: 70, paddingHorizontal: 12, flexDirection: "row", alignItems: "center", gap: 10 }]}>
              <Icon name={it.icon} size={34} />
              <Text numberOfLines={2} style={[type.bodyStrong, { flex: 1 }]}>{it.label}</Text>
            </Pressy>
          </View>
        ))}
      </View>
    </View>
  );
}

export function MenuGroup({ title, children }: { title: string; children: ReactNode }) {
  return <View><Text accessibilityRole="header" style={[type.title, { marginBottom: 6 }]}>{title}</Text>{children}</View>;
}
