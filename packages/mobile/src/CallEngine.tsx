/** Chạy `callPage` trên điện thoại, trong một WebView ẩn. Bản trình duyệt: CallEngine.web.tsx. */
import { forwardRef, useImperativeHandle, useRef } from "react";
import { TurboModuleRegistry, View } from "react-native";
import { CALL_PAGE, type EngineCommand, type EngineEvent } from "./callPage";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
// APK build trước khi có tính năng gọi không mang sẵn WebView, mà vẫn nhận bản cập nhật qua mạng:
// nạp thẳng thư viện là app sập ngay lúc mở. Hỏi trước, thiếu thì nút gọi quay số như cũ.
const HAS_WEBVIEW = !!TurboModuleRegistry.get("RNCWebViewModule");
const WebView: Any = HAS_WEBVIEW ? require("react-native-webview").WebView : null;

export const callSupported = (): boolean => HAS_WEBVIEW;
export interface EngineHandle { send: (c: EngineCommand) => void }

export const CallEngine = forwardRef<EngineHandle, { onEvent: (e: EngineEvent) => void }>(function CallEngine({ onEvent }, ref) {
  const web = useRef<Any>(null);
  useImperativeHandle(ref, () => ({
    send: (c) => web.current?.injectJavaScript(`window.goan(${JSON.stringify(c)});true;`),
  }), []);
  if (!WebView) return null;
  return (
    <View pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{ position: "absolute", width: 1, height: 1, opacity: 0.01, left: 0, top: 0 }}>
      <WebView
        ref={web}
        // Micro chỉ mở cho trang "an toàn" (https). Trang nằm sẵn trong app, địa chỉ này không được gọi tới.
        source={{ html: CALL_PAGE, baseUrl: "https://localhost/" }}
        originWhitelist={["*"]}
        javaScriptEnabled
        mediaPlaybackRequiresUserAction={false}
        allowsInlineMediaPlayback
        mediaCapturePermissionGrantType="grant"
        onMessage={(e: { nativeEvent: { data: string } }) => { try { onEvent(JSON.parse(e.nativeEvent.data) as EngineEvent); } catch { /* tin lạ: bỏ qua */ } }}
      />
    </View>
  );
});
