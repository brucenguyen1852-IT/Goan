/**
 * Voucher dùng chung cho hai app: tra một mã, xem voucher cá nhân đang có, chuyển voucher cho
 * người khác bằng số điện thoại. Tài xế không tự dùng voucher cho mình nhưng có thể nhận và
 * chuyển cho khách.
 */
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Alert, Pressable, Text, View } from "react-native";
import type { Api } from "./api";
import { formatDate, formatVnd } from "./format";
import { Icon } from "./Icon";
import { Illo } from "./Illo";
import { tr } from "./i18n";
import { color, elevation, font, radius, type } from "./theme";
import type { Promotion, VoucherLookup } from "./types";
import { Button, Empty, Field, Note, Section, tap } from "./ui";

export function promoHeadline(p: Promotion): string {
  if (p.a_price != null || p.b_price_per_km != null) {
    const parts = [
      p.a_price != null ? tr("km đầu {0}", formatVnd(p.a_price)) : null,
      p.b_price_per_km != null ? tr("km sau {0}/km", formatVnd(p.b_price_per_km)) : null,
    ].filter(Boolean);
    return tr("Giá ưu đãi: {0}", parts.join(", "));
  }
  if (p.percent_off) return tr("Giảm {0}%{1}", p.percent_off, p.max_discount ? tr(", tối đa {0}", formatVnd(p.max_discount)) : "");
  return tr("Giảm {0}", formatVnd(p.amount_off ?? 0));
}

const STATUS: Record<VoucherLookup["status"], string> = {
  active: "Đang áp dụng", upcoming: "Chưa tới ngày áp dụng", expired: "Đã hết hạn", inactive: "Đã ngừng", pending: "Chưa phát hành",
};

export function VoucherCard({ p, children, note }: { p: Promotion; children?: ReactNode; note?: string | null }) {
  return (
    <View style={{ backgroundColor: color.paper, borderRadius: radius.card, padding: 16, gap: 6, ...elevation() }}>
      <View style={{ flexDirection: "row", gap: 12, alignItems: "center" }}>
        <Illo name="ticket" size={44} />
        <View style={{ flex: 1, gap: 2 }}>
          <Text style={{ fontFamily: font.bold, fontSize: 16, color: color.text }}>{promoHeadline(p)}</Text>
          <Text style={type.bodyStrong}>{p.title}</Text>
        </View>
      </View>
      {p.description ? <Text style={type.caption}>{p.description}</Text> : null}
      <Text style={type.caption}>
        {tr("Mã")} <Text style={{ fontFamily: font.semibold, color: color.text }}>{p.code}</Text>
        {Number(p.min_fare) > 0 ? tr(". Chuyến từ {0}", formatVnd(p.min_fare)) : ""}
        {p.min_distance_km ? tr(". Từ {0} km", Number(p.min_distance_km).toLocaleString("vi-VN")) : ""}
        {p.ends_at ? tr(". Hạn {0}", formatDate(p.ends_at)) : ""}
      </Text>
      {p.conditions_note ? <Text style={type.caption}>{p.conditions_note}</Text> : null}
      {note ? <Text style={[type.caption, { fontFamily: font.medium, color: color.warning }]}>{note}</Text> : null}
      {children}
    </View>
  );
}

export function VoucherCenter({ api, onUse }: { api: Api; onUse?: (code: string) => void }) {
  const [mine, setMine] = useState<Promotion[] | null>(null);
  const [code, setCode] = useState("");
  const [found, setFound] = useState<VoucherLookup | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [giving, setGiving] = useState<string | null>(null);
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => { api.get<Promotion[]>("/vouchers").then(setMine).catch((e: Error) => setError(e.message)); }, [api]);
  useEffect(load, [load]);

  async function lookup() {
    setError(null);
    setFound(null);
    try {
      setFound(await api.get<VoucherLookup>(`/vouchers/${encodeURIComponent(code.trim().toUpperCase())}`));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function give(c: string) {
    const to = phone.trim();
    Alert.alert(tr("Chuyển voucher?"), tr("Chuyển mã {0} cho số {1}. Sau khi chuyển, bạn không dùng mã này được nữa.", c, to), [
      { text: tr("Huỷ"), style: "cancel" },
      {
        text: tr("Chuyển"), onPress: async () => {
          setBusy(true);
          try {
            await api.post(`/vouchers/${encodeURIComponent(c)}/transfer`, { phone: to }, { idempotent: true });
            tap();
            setGiving(null);
            setPhone("");
            setFound(null);
            load();
            Alert.alert(tr("Đã chuyển"), tr("Người nhận sẽ thấy voucher trong mục Ưu đãi của họ."));
          } catch (e) {
            setError((e as Error).message);
          } finally {
            setBusy(false);
          }
        },
      },
    ]);
  }

  const giveForm = (c: string) => giving === c ? (
    <View style={{ gap: 8, marginTop: 6 }}>
      <Field label={tr("Số điện thoại người nhận")} value={phone} onChangeText={setPhone} keyboardType="phone-pad" placeholder="09xx xxx xxx" />
      <View style={{ flexDirection: "row", gap: 8 }}>
        <View style={{ flex: 1 }}><Button variant="secondary" title={tr("Huỷ")} onPress={() => setGiving(null)} /></View>
        <View style={{ flex: 1 }}><Button title={tr("Chuyển")} loading={busy} disabled={phone.trim().length < 9} onPress={() => give(c)} /></View>
      </View>
    </View>
  ) : null;

  return (
    <View style={{ gap: 16 }}>
      <View style={{ flexDirection: "row", gap: 8, alignItems: "flex-end" }}>
        <View style={{ flex: 1 }}><Field label={tr("Nhập mã voucher")} value={code} onChangeText={(t: string) => setCode(t.toUpperCase())} autoCapitalize="characters" placeholder={tr("Ví dụ: GOAN50")} onSubmitEditing={lookup} /></View>
        <View style={{ width: 112 }}><Button variant="secondary" title={tr("Kiểm tra")} disabled={code.trim().length < 3} onPress={lookup} /></View>
      </View>
      {error ? <Note tone="danger">{error}</Note> : null}
      {found ? (
        <VoucherCard p={found.promotion} note={found.usable ? null : found.reason}>
          <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 4 }}>
            <Pill text={tr(STATUS[found.status])} ok={found.status === "active"} />
            <Pill text={found.personal ? (found.owned ? tr("Voucher của bạn") : tr("Voucher cá nhân của người khác")) : tr("Mã dùng chung")} ok={!!found.owned || !found.personal} />
            {found.usable ? <Pill text={tr("Bạn dùng được")} ok /> : null}
          </View>
          <View style={{ flexDirection: "row", gap: 8, marginTop: 6 }}>
            {found.usable && onUse ? <View style={{ flex: 1 }}><Button title={tr("Dùng cho chuyến tới")} onPress={() => onUse(found.promotion.code)} /></View> : null}
            {found.transferable && giving !== found.promotion.code ? <View style={{ flex: 1 }}><Button variant="secondary" title={tr("Chuyển cho người khác")} onPress={() => setGiving(found.promotion.code)} /></View> : null}
          </View>
          {giveForm(found.promotion.code)}
        </VoucherCard>
      ) : null}
      <Section title={tr("Voucher cá nhân của bạn")}>
        <View style={{ paddingVertical: 8, gap: 12 }}>
          {mine && !mine.length ? <Empty illo="ticket" title={tr("Bạn chưa có voucher cá nhân nào.")} /> : null}
          {mine?.map((p) => (
            <View key={p.code} style={{ gap: 6 }}>
              <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}>
                <Illo name="gift" size={36} />
                <View style={{ flex: 1 }}>
                  <Text style={type.bodyStrong}>{promoHeadline(p)}</Text>
                  <Text style={type.caption}>{p.code}{p.ends_at ? tr(" · hạn {0}", formatDate(p.ends_at)) : ""}</Text>
                </View>
                {p.kind === "member" ? null : <Pressable accessibilityRole="button" hitSlop={8} onPress={() => setGiving(giving === p.code ? null : p.code)} style={{ flexDirection: "row", alignItems: "center", gap: 4 }}>
                  <Icon name="send" size={16} color={color.primaryDeep} />
                  <Text style={{ fontFamily: font.semibold, fontSize: 14, color: color.primaryDeep }}>{tr("Chuyển")}</Text>
                </Pressable>}
              </View>
              {giveForm(p.code)}
            </View>
          ))}
        </View>
      </Section>
    </View>
  );
}

function Pill({ text, ok }: { text: string; ok?: boolean }) {
  return (
    <View style={{ borderRadius: 10, paddingHorizontal: 10, paddingVertical: 4, backgroundColor: ok ? color.primarySoft : color.field }}>
      <Text style={{ fontFamily: font.semibold, fontSize: 12.5, color: ok ? color.primaryDeep : color.muted }}>{text}</Text>
    </View>
  );
}
