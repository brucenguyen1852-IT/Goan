import { useEffect, useMemo, useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";
import { BottomSheet, Button, Field, H1, Icon, P, StopDot, color, font, formatDate, formatTime, tap, tr, type, type IconName } from "@goan/mobile";
import { aheadDays, askedTime, dayOffset } from "@/store";

export const OVERNIGHT = { open: 20, close: 2 };
export const isNight = (hour: number) => hour >= OVERNIGHT.open || hour < OVERNIGHT.close;

export interface Other { name: string; phone: string }

export function fullAddress(p: { name?: string; address?: string }): string {
  const name = (p.name ?? "").trim();
  const addr = (p.address ?? "").trim();
  if (!name || name === tr("Vị trí hiện tại") || addr.startsWith(name)) return addr || name;
  return addr ? `${name}, ${addr}` : name;
}

function slotsFor(day: number, asked: Date | null): Date[] {
  const base = new Date();
  base.setDate(base.getDate() + day);
  const out: Date[] = [];
  const earliest = Date.now() + 40 * 60000;
  for (let m = 6 * 60; m <= 23 * 60 + 30; m += 30) {
    const d = new Date(base);
    d.setHours(Math.floor(m / 60), m % 60, 0, 0);
    if (d.getTime() >= earliest) out.push(d);
  }
  if (asked && dayOffset(asked) === day && !out.some((d) => d.getTime() === asked.getTime())) out.push(asked);
  return out.sort((a, b) => a.getTime() - b.getTime());
}

export function usePickTime(scheduledAt?: string | null) {
  const [asked] = useState(() => askedTime(scheduledAt));
  const [later, setLater] = useState(!!scheduledAt);
  const [day, setDay] = useState(() => (asked ? dayOffset(asked) : slotsFor(0, null).length ? 0 : 1));
  const slots = useMemo(() => slotsFor(day, asked), [day, asked]);
  const [slot, setSlot] = useState(asked);
  const when = later ? slot ?? slots[0] ?? null : null;
  const label = when ? `${day === 0 ? tr("Hôm nay") : day === 1 ? tr("Ngày mai") : formatDate(when.toISOString())}, ${formatTime(when.toISOString())}` : tr("Đi ngay");
  const pickDay = (d: number) => { setLater(true); setDay(d); setSlot(null); };
  return { ahead: aheadDays(scheduledAt), asked, later, setLater, day, pickDay, slots, setSlot, when, label };
}

export function TimeSheet({ open, onClose, title, ahead, asked, later, setLater, day, pickDay, slots, setSlot, when }: ReturnType<typeof usePickTime> & { open: boolean; onClose: () => void; title: string }) {
  const askedDay = asked ? dayOffset(asked) : 0;
  return (
    <BottomSheet open={open} onClose={onClose} title={title} note={ahead ? tr("Chỉ hẹn trước được {0} ngày.", ahead) : undefined}>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        {[{ on: !later, t: tr("Đi ngay"), run: () => setLater(false), show: true }, { on: later && day === 0, t: tr("Hôm nay"), run: () => pickDay(0), show: slotsFor(0, asked).length > 0 }, { on: later && day === 1, t: tr("Ngày mai"), run: () => pickDay(1), show: true }, { on: later && day > 1, t: asked ? formatDate(asked.toISOString()) : "", run: () => pickDay(askedDay), show: askedDay > 1 }].filter((o) => o.show).map((o) => (
          <Pressable key={o.t} accessibilityRole="button" accessibilityState={{ selected: o.on }} onPress={() => { tap(); o.run(); }} style={{ flex: 1, minWidth: 84, height: 46, borderRadius: 14, alignItems: "center", justifyContent: "center", backgroundColor: o.on ? color.ink : color.field }}>
            <Text style={{ fontFamily: font.semibold, fontSize: 15, color: o.on ? color.onInk : color.text }}>{o.t}</Text>
          </Pressable>
        ))}
      </View>
      {later ? (
        <ScrollView style={{ maxHeight: 216 }}>
          <View style={{ flexDirection: "row", flexWrap: "wrap", marginHorizontal: -4 }}>
            {slots.map((d) => {
              const on = when?.getTime() === d.getTime();
              return (
                <View key={d.getTime()} style={{ width: "25%", padding: 4 }}>
                  <Pressable accessibilityRole="button" accessibilityState={{ selected: on }} onPress={() => { tap(); setSlot(d); }} style={{ height: 46, borderRadius: 14, alignItems: "center", justifyContent: "center", borderWidth: on ? 2 : 1, borderColor: on ? color.primary : color.border, backgroundColor: on ? color.primarySoft : color.paper }}>
                    <Text style={{ fontFamily: font.semibold, fontSize: 15, color: on ? color.primaryDeep : color.text }}>{formatTime(d.toISOString())}</Text>
                  </Pressable>
                </View>
              );
            })}
          </View>
        </ScrollView>
      ) : null}
      <Button title={tr("Xong")} onPress={onClose} />
    </BottomSheet>
  );
}

export function OtherSheet({ open, onClose, value, onChange }: { open: boolean; onClose: () => void; value: Other | null; onChange: (o: Other | null) => void }) {
  const [draftName, setDraftName] = useState("");
  const [draftPhone, setDraftPhone] = useState("");
  useEffect(() => {
    if (!open) return;
    setDraftName(value?.name ?? "");
    setDraftPhone(value?.phone ?? "");
  }, [open]);
  return (
    <Modal visible={open} transparent animationType="slide" onRequestClose={() => onClose()}>
      <Pressable style={{ flex: 1, backgroundColor: color.scrim }} onPress={() => onClose()} accessibilityLabel={tr("Đóng")} />
      <View style={{ backgroundColor: color.paper, borderTopLeftRadius: 26, borderTopRightRadius: 26, padding: 20, paddingBottom: 32, gap: 12 }}>
        <H1>{tr("Đặt cho người khác")}</H1>
        <P muted>{tr("Người đi nhận tin nhắn có mã 4 số để đọc cho tài xế.")}</P>
        <Field label={tr("Tên người đi")} value={draftName} onChangeText={setDraftName} placeholder={tr("Ví dụ: anh Minh")} />
        <Field label={tr("Số điện thoại người đi")} value={draftPhone} onChangeText={setDraftPhone} keyboardType="phone-pad" placeholder="09xx xxx xxx" />
        <Button title={tr("Lưu")} disabled={draftPhone.replace(/\D/g, "").length < 10} onPress={() => { onChange({ name: draftName.trim(), phone: draftPhone.trim() }); onClose(); }} />
        {value ? <Button variant="secondary" title={tr("Tôi là người đi")} onPress={() => { onChange(null); onClose(); }} /> : null}
      </View>
    </Modal>
  );
}

export function Choice({ icon, title, sub, value, bad, onPress, onClear, last }: { icon: IconName; title: string; sub?: string; value: string; bad?: boolean; onPress: () => void; onClear?: () => void; last?: boolean }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line }}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${title}: ${sub ?? value}`} onPress={() => { tap(); onPress(); }} style={({ pressed }) => ({ flex: 1, flexDirection: "row", alignItems: "center", gap: 12, minHeight: 54, opacity: pressed ? 0.6 : 1 })}>
        <Icon name={icon} size={22} />
        <View style={{ flex: 1, minWidth: 0, paddingVertical: sub ? 8 : 0 }}>
          <Text numberOfLines={1} style={sub ? type.bodyStrong : type.body}>{title}</Text>
          {sub ? <Text style={type.caption}>{sub}</Text> : null}
        </View>
        <Text numberOfLines={1} style={[type.bodyStrong, { flexShrink: 0, maxWidth: "56%" }, bad && { color: color.danger }]}>{value}</Text>
        {onClear ? null : <Icon name="chevron-right" size={18} color={color.muted} />}
      </Pressable>
      {onClear ? <Pressable accessibilityRole="button" accessibilityLabel={tr("Bỏ mã")} onPress={onClear} style={{ width: 44, height: 54, alignItems: "flex-end", justifyContent: "center" }}><Icon name="x" size={18} color={color.muted} /></Pressable> : null}
    </View>
  );
}

export function PlaceLine({ kind, label, value, empty, onPress, onClear, last }: { kind: "pickup" | "dropoff"; label: string; value: string | null; empty: string; onPress: () => void; onClear?: { label: string; run: () => void }; last?: boolean }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "center", borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line }}>
      <Pressable accessibilityRole="button" accessibilityLabel={`${label}: ${value ?? empty}`} onPress={onPress} style={({ pressed }) => ({ flex: 1, flexDirection: "row", alignItems: "center", gap: 12, minHeight: 62, paddingVertical: 10, opacity: pressed ? 0.6 : 1 })}>
        <StopDot kind={kind} />
        <View style={{ flex: 1 }}>
          <Text style={type.caption}>{label}</Text>
          <Text numberOfLines={1} style={[type.bodyStrong, !value && { color: color.primaryDeep }]}>{value ?? empty}</Text>
        </View>
        {onClear ? null : <Icon name="chevron-right" size={18} color={color.muted} />}
      </Pressable>
      {onClear ? <Pressable accessibilityRole="button" accessibilityLabel={onClear.label} onPress={() => { tap(); onClear.run(); }} style={{ width: 44, height: 62, alignItems: "flex-end", justifyContent: "center" }}><Icon name="x" size={18} color={color.muted} /></Pressable> : null}
    </View>
  );
}
