import { CameraView, useCameraPermissions } from "expo-camera";
import { useRouter } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { Linking, Text, View, useWindowDimensions } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, Icon, Note, color, font, tap, tr, type SelfieChallenge, type SelfieCheckResult } from "@goan/mobile";
import { api } from "@/api";
import { uploadSelfie } from "@/upload";

const INK = "#0B2238";
const SOFT = "#4A5F73";
const TURN_SECONDS = 3;

type Step = "ready" | "straight" | "turn" | "sending";

function explain(r: SelfieCheckResult): { tone: "neutral" | "warning" | "danger"; text: string } {
  if (r.status === "passed") return { tone: "neutral", text: tr("Đúng là bạn rồi. Cảm ơn bạn, tiếp tục nhận chuyến nhé.") };
  if (r.status === "manual") return { tone: "neutral", text: tr("Máy chưa so được ảnh, nhân viên GoAn sẽ xem giúp. Bạn vẫn nhận chuyến bình thường.") };
  if (r.status === "review") return { tone: "danger", text: tr("Ảnh chưa khớp với hồ sơ. GoAn tạm dừng nhận chuyến của bạn để nhân viên xem lại, xong sẽ báo ngay. Tài khoản chưa bị phạt.") };
  const left = r.attempts_left ?? 1;
  switch (r.reason) {
    case "many_faces": return { tone: "warning", text: tr("Trong ảnh có hơn một người. Chụp lại chỉ một mình bạn.") };
    case "too_small": return { tone: "warning", text: tr("Mặt ở quá xa. Đưa máy lại gần rồi chụp lại.") };
    case "too_dark": return { tone: "warning", text: tr("Ảnh quá tối. Bật đèn hoặc ra chỗ sáng hơn rồi chụp lại.") };
    case "not_straight": return { tone: "warning", text: tr("Ảnh đầu chưa nhìn thẳng. Nhìn thẳng vào máy rồi mới bấm chụp.") };
    case "not_turned": return { tone: "warning", text: tr("Bạn quay đầu chưa đủ. Quay thêm một chút rồi giữ yên.") };
    case "turned_too_far": return { tone: "warning", text: tr("Bạn quay đầu nhiều quá, máy không thấy mặt. Quay ít hơn một chút nhé.") };
    case "wrong_way": return { tone: "warning", text: tr("Bạn quay ngược hướng rồi. Quay theo hướng app nhắc nhé. Còn {0} lần.", left) };
    case "not_live": return { tone: "warning", text: tr("Ảnh giống chụp lại từ màn hình. Chụp trực tiếp khuôn mặt, tránh đèn chói. Còn {0} lần.", left) };
    case "mismatch": return { tone: "warning", text: tr("Ảnh chưa khớp với hồ sơ. Giữ máy thật yên, nhìn thẳng rồi chụp lại. Còn {0} lần.", left) };
    case "unreadable": return { tone: "warning", text: tr("Không đọc được ảnh. Chụp lại nhé.") };
    default: return { tone: "warning", text: tr("Không thấy rõ khuôn mặt. Nhìn thẳng, bỏ khẩu trang và kính râm rồi chụp lại.") };
  }
}

export default function Selfie() {
  const router = useRouter();
  const { width, height } = useWindowDimensions();
  const [perm, ask] = useCameraPermissions();
  const camera = useRef<CameraView>(null);
  const alive = useRef(true);
  const [live, setLive] = useState(false);
  const [step, setStep] = useState<Step>("ready");
  const [turn, setTurn] = useState<SelfieChallenge["turn"]>("left");
  const [count, setCount] = useState(TURN_SECONDS);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SelfieCheckResult | null>(null);

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  const leave = () => (router.canGoBack() ? router.back() : router.replace("/(tabs)"));

  async function snap(): Promise<string> {
    const shot = await camera.current?.takePictureAsync({ quality: 0.7 });
    if (!shot) throw new Error(tr("Không chụp được ảnh. Đóng màn hình này rồi mở lại."));
    return shot.uri;
  }

  async function shoot() {
    setError(null);
    setResult(null);
    setStep("straight");
    try {
      const { turn: side } = await api.post<SelfieChallenge>("/drivers/me/selfie-challenge");
      const straight = await snap();
      setTurn(side);
      setStep("turn");
      for (let n = TURN_SECONDS; n > 0; n -= 1) {
        setCount(n);
        await new Promise((done) => setTimeout(done, 1000));
        if (!alive.current) return;
      }
      const turned = await snap();
      tap("success");
      setStep("sending");
      const said = await uploadSelfie(straight, turned);
      if (alive.current) setResult(said);
    } catch (e) {
      if (alive.current) setError((e as Error).message);
    } finally {
      if (alive.current) setStep("ready");
    }
  }

  const said = result ? explain(result) : null;
  const done = !!result && result.status !== "retry";
  const oval = Math.min(width - 96, (height - 420) * 0.78, 300);
  const guide = step === "turn"
    ? (turn === "left" ? tr("Quay đầu sang trái của bạn") : tr("Quay đầu sang phải của bạn"))
    : step === "sending" ? tr("Đang so ảnh") : tr("Nhìn thẳng vào máy");
  const hint = step === "turn" ? tr("Chụp sau {0} giây, giữ yên nhé", count)
    : step === "sending" ? tr("Chờ vài giây, đừng đóng app")
    : tr("Bỏ khẩu trang, kính râm và mũ. Trời tối thì đưa máy lại gần, màn hình trắng sẽ rọi sáng mặt.");

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: "#FFFFFF", paddingHorizontal: 24, paddingVertical: 16, justifyContent: "space-between" }}>
      <View style={{ gap: 6 }}>
        <Text accessibilityRole="header" style={{ color: INK, fontFamily: font.bold, fontSize: 25 }}>{tr("Selfie xác minh")}</Text>
        <Text style={{ color: SOFT, fontFamily: font.regular, fontSize: 15, lineHeight: 21 }}>
          {tr("Để khách yên tâm đúng người đã đăng ký đang cầm lái. Ảnh khớp là xoá ngay.")}
        </Text>
      </View>
      {perm && !perm.granted ? (
        <View style={{ gap: 14 }}>
          <Text style={{ color: INK, fontFamily: font.regular, fontSize: 17, lineHeight: 23, textAlign: "center" }}>{tr("Cần quyền camera để chụp selfie.")}</Text>
          <Button title={tr("Cho phép camera")} onPress={() => (perm.canAskAgain ? ask() : Linking.openSettings())} />
        </View>
      ) : done && said ? (
        <View accessibilityLiveRegion="polite" style={{ alignItems: "center", gap: 18 }}>
          <Icon name={result?.status === "passed" ? "check-circle" : "shield"} size={72} />
          <Text style={{ color: INK, fontFamily: font.semibold, fontSize: 17, lineHeight: 26, textAlign: "center" }}>{said.text}</Text>
        </View>
      ) : (
        <View style={{ alignItems: "center", gap: 16 }}>
          <View style={{ width: oval, height: oval / 0.78, borderRadius: oval, overflow: "hidden", backgroundColor: "#E3EAF1", borderWidth: 4, borderColor: step === "turn" ? color.accent : "#1770B6" }}>
            {perm?.granted ? <CameraView ref={camera} style={{ flex: 1 }} facing="front" mirror={false} animateShutter={false} onCameraReady={() => setLive(true)} /> : null}
          </View>
          <View accessibilityLiveRegion="assertive" style={{ gap: 4, minHeight: 92 }}>
            <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 10 }}>
              {step === "turn" && turn === "left" ? <Icon name="arrow-left" size={24} color={INK} /> : null}
              <Text style={{ color: INK, fontFamily: font.bold, fontSize: 20, textAlign: "center" }}>{guide}</Text>
              {step === "turn" && turn === "right" ? <View style={{ transform: [{ scaleX: -1 }] }}><Icon name="arrow-left" size={24} color={INK} /></View> : null}
            </View>
            <Text style={{ color: SOFT, fontFamily: font.regular, fontSize: 15, lineHeight: 21, textAlign: "center" }}>{hint}</Text>
          </View>
        </View>
      )}
      <View style={{ gap: 10 }}>
        {said && !done ? <Note tone={said.tone}>{said.text}</Note> : null}
        {error ? <Note tone="danger">{error}</Note> : null}
        {done ? <Button title={tr("Xong")} onPress={leave} /> : (
          <>
            {perm?.granted ? <Button title={result || error ? tr("Chụp lại") : tr("Chụp selfie")} loading={step !== "ready" || !live} onPress={shoot} /> : null}
            <Text accessibilityRole="button" onPress={step === "ready" ? leave : undefined} style={{ color: SOFT, fontFamily: font.semibold, fontSize: 17, textAlign: "center", paddingVertical: 12 }}>{tr("Để sau")}</Text>
          </>
        )}
      </View>
    </SafeAreaView>
  );
}
