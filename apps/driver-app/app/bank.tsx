import { useEffect, useMemo, useState } from "react";
import { Alert, Pressable, ScrollView, Text, View } from "react-native";
import { BottomSheet, Button, Field, H1, Icon, Note, P, Screen, color, font, tap, tr, type, type BankAccount, type User } from "@goan/mobile";
import { api } from "@/api";

const plain = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/Đ/g, "D");

/** Tài khoản nhận tiền: khách quét mã chuyển cước vào đây, GoAn chuyển tiền rút vào đây. */
export default function Bank() {
  const [acc, setAcc] = useState<BankAccount | null>(null);
  const [bin, setBin] = useState<string | null>(null);
  const [no, setNo] = useState("");
  const [name, setName] = useState("");
  const [picking, setPicking] = useState(false);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function fill(a: BankAccount) {
    setAcc(a); setBin(a.bank_bin); setNo(a.account_no ?? "");
    if (a.account_name) setName(a.account_name);
  }
  useEffect(() => {
    api.get<BankAccount>("/drivers/me/bank-account").then((a) => {
      fill(a);
      // Chưa có tài khoản: điền sẵn tên tài xế, viết hoa không dấu như ngân hàng.
      if (!a.account_name) api.get<User>("/users/me").then((u) => setName((n) => n || plain(u.full_name).toUpperCase())).catch(() => undefined);
    }).catch((e: Error) => setError(e.message));
  }, []);

  const banks = useMemo(() => {
    const k = plain(q).toLowerCase().replace(/\s/g, "");
    return (acc?.banks ?? []).filter((b) => plain(b.name).toLowerCase().replace(/\s/g, "").includes(k));
  }, [acc, q]);
  const bank = acc?.banks.find((b) => b.bin === bin)?.name;

  async function run(job: () => Promise<BankAccount>, after: () => void) {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      fill(await job());
      after();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const save = () => {
    if (!bin) return setError(tr("Chọn ngân hàng của bạn."));
    if (no.replace(/[\s.-]/g, "").length < 5) return setError(tr("Nhập số tài khoản."));
    if (name.trim().length < 3) return setError(tr("Nhập tên chủ tài khoản."));
    void run(() => api.put<BankAccount>("/drivers/me/bank-account", { bank_bin: bin, account_no: no, account_name: name }), () => { setSaved(true); tap("success"); });
  };
  const remove = () => Alert.alert(tr("Xoá tài khoản nhận tiền?"), tr("Khách sẽ không còn thấy mã chuyển khoản, và bạn chưa rút tiền được."), [
    { text: tr("Giữ lại"), style: "cancel" },
    { text: tr("Xoá"), style: "destructive", onPress: () => run(() => api.del<BankAccount>("/drivers/me/bank-account"), () => { setNo(""); setBin(null); }) },
  ]);

  return (
    <Screen back footer={<Button title={tr("Lưu tài khoản")} disabled={!acc} loading={busy} onPress={save} />}>
      <H1>{tr("Tài khoản nhận tiền")}</H1>
      <P muted>{tr("Xong chuyến, app hiện mã đúng số tiền để khách quét và chuyển thẳng cho bạn. Tiền rút từ ví GoAn cũng về đây.")}</P>
      <View style={{ gap: 6 }}>
        <Text style={{ fontFamily: font.semibold, fontSize: 14.5, color: color.text }}>{tr("Ngân hàng")}</Text>
        <Pressable accessibilityRole="button" accessibilityLabel={tr("Chọn ngân hàng")} onPress={() => { tap(); setQ(""); setPicking(true); }}
          style={({ pressed }) => ({ minHeight: 54, borderRadius: 14, borderWidth: 1, borderColor: color.border, backgroundColor: color.paper, paddingHorizontal: 16, flexDirection: "row", alignItems: "center", gap: 10, opacity: pressed ? 0.7 : 1 })}>
          <Text style={[type.bodyStrong, { flex: 1, color: bank ? color.text : color.muted }]}>{bank ?? tr("Chọn ngân hàng")}</Text>
          <Icon name="chevron-down" size={18} color={color.muted} />
        </Pressable>
      </View>
      <Field label={tr("Số tài khoản")} value={no} onChangeText={setNo} keyboardType="number-pad" autoCorrect={false} />
      <Field label={tr("Tên chủ tài khoản")} value={name} onChangeText={(v) => setName(plain(v).toUpperCase())} autoCapitalize="characters" autoCorrect={false} />
      {error ? <Note tone="danger">{error}</Note> : null}
      {saved ? <Note>{tr("Đã lưu. Mã chuyển khoản hiện ở cuối mỗi chuyến.")}</Note> : null}
      {acc?.account_name && !acc.name_matches ? <Note tone="warning">{tr("Tên tài khoản khác tên bạn trên GoAn. Khách có thể ngại chuyển, nên dùng tài khoản của chính bạn.")}</Note> : null}
      <P muted>{tr("Khách của chuyến vừa xong thấy số tài khoản này trong 12 giờ để trả cước. GoAn không hỏi mật khẩu hay mã OTP ngân hàng.")}</P>
      {acc?.account_no ? <Button variant="danger" title={tr("Xoá tài khoản này")} onPress={remove} /> : null}
      <BottomSheet open={picking} onClose={() => setPicking(false)} title={tr("Chọn ngân hàng")}>
        <Field label={tr("Tìm ngân hàng")} value={q} onChangeText={setQ} autoCorrect={false} />
        <ScrollView keyboardShouldPersistTaps="handled" style={{ height: 320 }}>
          {banks.map((b) => (
            <Pressable key={b.bin} accessibilityRole="radio" accessibilityState={{ checked: b.bin === bin }} onPress={() => { tap(); setBin(b.bin); setPicking(false); }}
              style={{ minHeight: 52, flexDirection: "row", alignItems: "center", borderBottomWidth: 1, borderBottomColor: color.line }}>
              <Text style={[type.bodyStrong, { flex: 1 }]}>{b.name}</Text>
              {b.bin === bin ? <Icon name="check" size={20} color={color.primaryDeep} /> : null}
            </Pressable>
          ))}
          {!banks.length ? <Text style={[type.body, { paddingVertical: 16 }]}>{tr("Không thấy ngân hàng này. Thử gõ tên viết tắt.")}</Text> : null}
        </ScrollView>
      </BottomSheet>
    </Screen>
  );
}
