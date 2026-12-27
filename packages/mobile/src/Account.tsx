/**
 * Khối dùng chung cho trang Tài khoản của hai app: thẻ thành viên (kiểu thẻ ngân hàng) và
 * dòng mục có biểu tượng. Thẻ chỉ có một hình trang trí là con đường trong logo — không
 * quầng sáng, không đốm màu.
 */
import { useState, type ReactNode } from "react";
import { Pressable, Text, View, useWindowDimensions } from "react-native";
import { Icon, type IconName } from "./Icon";
import { Illo, type IlloName } from "./Illo";
import { tr } from "./i18n";
import { Hills } from "./Scenery";
import { color, elevation, font, type } from "./theme";
import { formatVnd } from "./format";
import type { DriverProfile, Rank } from "./types";
import { Button, Pressy, s as ui, tap } from "./ui";

/** "0901000111" → "0901 ••• 111": đủ để nhận ra số của mình, không lộ hết khi người khác nhìn. */
export const maskPhone = (p?: string | null) => {
  const d = (p ?? "").replace(/\D/g, "").replace(/^84/, "0");
  return d.length >= 9 ? `${d.slice(0, 4)} ••• ${d.slice(-3)}` : d;
};

export function MemberCard({ name, phone, tier, stats, onPress }: { name: string; phone?: string | null; tier: string; stats: [string, string][]; onPress?: () => void }) {
  // Lấy bề rộng thật của khung chứa: lề trang mỗi app một khác, trừ cứng 32 là thẻ tràn mép phải.
  const [w, setW] = useState(useWindowDimensions().width - 40);
  const h = Math.round(w / 1.62);
  return (
    <View onLayout={(e) => setW(e.nativeEvent.layout.width)}>
    <Pressable accessibilityRole={onPress ? "button" : undefined} disabled={!onPress} onPress={() => { tap(); onPress?.(); }}
      style={({ pressed }) => [{ width: w, height: h, borderRadius: 22, overflow: "hidden", backgroundColor: color.brand }, elevation(), pressed && { opacity: 0.92 }]}>
      <View pointerEvents="none" style={{ position: "absolute", right: 0, bottom: 0 }}><Hills width={h * 0.74} height={h * 0.61} /></View>
      <View style={{ flex: 1, padding: 20, justifyContent: "space-between" }}>
        <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "space-between" }}>
          <Text allowFontScaling={false} style={{ fontFamily: "Montserrat_800ExtraBold", fontSize: 22, letterSpacing: -0.4, color: "#FFFFFF" }}>Go<Text style={{ color: "#FB8A3C" }}>An</Text></Text>
          <View style={{ borderWidth: 1, borderColor: "rgba(255,255,255,0.45)", borderRadius: 12, paddingHorizontal: 10, paddingVertical: 4 }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 12.5, color: "#FFFFFF" }}>{tier}</Text>
          </View>
        </View>
        <View style={{ gap: 2 }}>
          <Text numberOfLines={1} style={{ fontFamily: font.semibold, fontSize: 21, letterSpacing: -0.3, color: "#FFFFFF", maxWidth: w * 0.62 }}>{name}</Text>
          <Text style={{ fontFamily: font.medium, fontSize: 14.5, letterSpacing: 1, color: "rgba(255,255,255,0.72)" }}>{maskPhone(phone)}</Text>
        </View>
        <View style={{ flexDirection: "row", gap: 18 }}>
          {stats.map(([label, value]) => (
            <View key={label}>
              <Text style={{ fontFamily: font.bold, fontSize: 17, color: "#FFFFFF" }}>{value}</Text>
              <Text style={{ fontFamily: font.medium, fontSize: 12, color: "rgba(255,255,255,0.65)" }}>{label}</Text>
            </View>
          ))}
        </View>
      </View>
    </Pressable>
    </View>
  );
}

/** Một dòng mục: biểu tượng, tên, mô tả ngắn hoặc giá trị bên phải, mũi tên. */
export function MenuRow({ icon, title, subtitle, value, onPress, last, danger }: { icon: IconName; title: string; subtitle?: string; value?: ReactNode; onPress: () => void; last?: boolean; danger?: boolean }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={title} onPress={() => { tap(); onPress(); }}
      style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 14, paddingVertical: 12, minHeight: 60 }, pressed && { opacity: 0.6 }]}>
      <Icon name={icon} size={25} color={danger ? color.danger : color.text} />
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

/** Tên hạng theo mã máy chủ trả về. */
export const tierName = (r: Rank | null, key?: string | null) => tr(r?.tiers.find((t) => t.key === (key ?? r.tier))?.name ?? "Thành viên");

/** Huy chương riêng của từng hạng; mã lạ thì dùng huy chương vàng. */
export const tierMedal = (key?: string | null): IconName => (key === "member" || key === "silver" || key === "diamond" ? `medal-${key}` : "medal");

/** Đầu trang Tài khoản: ảnh đại diện, tên (bấm vào sửa hồ sơ), số điện thoại, hạng. */
export function AccountHeader({ name, phone, tier, tierIcon = "medal", onPress, onTier }: { name: string; phone?: string | null; tier: string; tierIcon?: IconName; onPress: () => void; onTier: () => void }) {
  return (
    <View style={{ gap: 14 }}>
      <Pressable accessibilityRole="button" accessibilityLabel={tr("Sửa hồ sơ")} onPress={() => { tap(); onPress(); }} style={({ pressed }) => [{ flexDirection: "row", alignItems: "center", gap: 14 }, pressed && { opacity: 0.6 }]}>
        <View style={{ width: 62, height: 62, borderRadius: 31, backgroundColor: color.paper, borderWidth: 2, borderColor: color.border, alignItems: "center", justifyContent: "center" }}><Icon name="user" size={38} /></View>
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

/** Tiến trình lên hạng: số chuyến lớn, thanh tiến độ, nút xem quyền lợi. */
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

/** Bản của RankCard cho tài xế: số chuyến đã chạy, điểm đánh giá, tiến độ ký quỹ. */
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

/** Ô lớn nửa hàng có hình ở góc (Xe của tôi, Liên hệ khẩn cấp). */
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

/** Lưới hai cột: hình bên trái, tên bên phải. */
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

/** Nhóm dòng cài đặt nằm thẳng trên nền trang, không bọc thẻ. */
export function MenuGroup({ title, children }: { title: string; children: ReactNode }) {
  return <View><Text accessibilityRole="header" style={[type.title, { marginBottom: 6 }]}>{title}</Text>{children}</View>;
}
