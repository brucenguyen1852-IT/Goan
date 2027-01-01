import { useState } from "react";
import { Pressable, Text, View } from "react-native";
import { BottomSheet, Icon, PAY_LABEL, color, tap, tr, type, type IconName, type PayWith } from "@goan/mobile";
import { useRider } from "@/store";

const ICON: Record<PayWith, IconName> = { cash: "wallet", transfer: "credit-card" };
const WAYS: PayWith[] = ["cash", "transfer"];
const hint = (way: PayWith, when?: string) => (way === "cash" ? when ?? tr("Trả tài xế khi tới nơi") : when ? tr("App hiện mã QR đúng số tiền") : tr("Tới nơi, app hiện mã QR đúng số tiền"));

export function PayChoices({ onPick, when }: { onPick?: () => void; when?: string }) {
  const { payWith, save } = useRider();
  return (
    <View accessibilityRole="radiogroup">
      {WAYS.map((way, i) => {
        const on = payWith === way;
        return (
          <Pressable key={way} accessibilityRole="radio" accessibilityState={{ checked: on }} accessibilityLabel={`${PAY_LABEL[way]}. ${hint(way, when)}`} onPress={() => { tap(); save({ payWith: way }).catch(() => undefined); onPick?.(); }}
            style={({ pressed }) => ({ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 64, borderTopWidth: i ? 1 : 0, borderTopColor: color.line, opacity: pressed ? 0.6 : 1 })}>
            <Icon name={ICON[way]} size={36} />
            <View style={{ flex: 1 }}>
              <Text style={type.bodyStrong}>{PAY_LABEL[way]}</Text>
              <Text style={type.caption}>{hint(way, when)}</Text>
            </View>
            <View style={{ width: 22, height: 22, borderRadius: 11, borderWidth: on ? 7 : 1.5, borderColor: on ? color.primary : color.disabled }} />
          </Pressable>
        );
      })}
    </View>
  );
}

export function PayRow({ last, when }: { last?: boolean; when?: string }) {
  const [open, setOpen] = useState(false);
  const payWith = useRider((s) => s.payWith);
  return (
    <>
      <Pressable accessibilityRole="button" accessibilityLabel={tr("Thanh toán: {0}", PAY_LABEL[payWith])} onPress={() => setOpen(true)} style={{ flexDirection: "row", alignItems: "center", gap: 12, minHeight: 54, borderBottomWidth: last ? 0 : 1, borderBottomColor: color.line }}>
        <Icon name={ICON[payWith]} size={22} />
        <Text style={[type.body, { flex: 1 }]}>{tr("Thanh toán")}</Text>
        <Text style={type.bodyStrong}>{PAY_LABEL[payWith]}</Text>
        <Icon name="chevron-right" size={18} color={color.muted} />
      </Pressable>
      <BottomSheet open={open} onClose={() => setOpen(false)} title={tr("Trả tiền bằng cách nào?")}>
        <PayChoices when={when} onPick={() => setOpen(false)} />
      </BottomSheet>
    </>
  );
}
