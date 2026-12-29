import { forwardRef, useImperativeHandle, useRef } from "react";
import { TurboModuleRegistry, View } from "react-native";
import { CALL_PAGE, type EngineCommand, type EngineEvent } from "./callPage";

type Any = any;
const HAS_WEBVIEW = !!TurboModuleRegistry.get("RNCWebViewModule");
const WebView: Any = HAS_WEBVIEW ? require("react-native-webview").WebView : null;

export const callSupported = (): boolean => HAS_WEBVIEW;
export interface EngineHandle { send: (c: EngineCommand) => void }

export const CallEngine = forwardRef<EngineHandle, { onEvent: (e: EngineEvent) => void; show?: boolean }>(function CallEngine({ onEvent, show }, ref) {
  const web = useRef<Any>(null);
  useImperativeHandle(ref, () => ({
    send: (c) => web.current?.injectJavaScript(`window.goan(${JSON.stringify(c)});true;`),
  }), []);
  if (!WebView) return null;
  return (
    <View pointerEvents="none" accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={show ? { position: "absolute", left: 0, top: 0, right: 0, bottom: 0, zIndex: 49, elevation: 49 } : { position: "absolute", width: 1, height: 1, opacity: 0.01, left: 0, top: 0 }}>
      <WebView
        ref={web}
        source={{ html: CALL_PAGE, baseUrl: "https://localhost/" }}
        originWhitelist={["*"]}
        javaScriptEnabled
        mediaPlaybackRequiresUserAction={false}
        allowsInlineMediaPlayback
        mediaCapturePermissionGrantType="grant"
        onMessage={(e: { nativeEvent: { data: string } }) => { try { onEvent(JSON.parse(e.nativeEvent.data) as EngineEvent); } catch { } }}
      />
    </View>
  );
});
