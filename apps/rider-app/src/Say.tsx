import { requireOptionalNativeModule } from "expo";
import { useRouter, type Href } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { AccessibilityInfo, Animated, AppState, Platform, Pressable, ScrollView, Text, TextInput, View } from "react-native";
import { BottomSheet, Button, Icon, Note, addressAt, color, font, getLang, haversineKm, preciseFix, tap, tr, type, useInCall, type Said, type SaidEnd } from "@goan/mobile";
import { api } from "@/api";
import { isNight } from "@/booking";
import { toPlace, useRider, type Place, type ServerPlace } from "@/store";

type Speech = typeof import("expo-speech-recognition").ExpoSpeechRecognitionModule;
type Phase = "starting" | "listening" | "thinking" | "typing" | "stopped";

const MAX_LISTEN_MS = 20_000;
const MIN_LEAD_MS = 33 * 60_000;
const NOW_MS = 25 * 60_000;
const STEP_MS = 5 * 60_000;
const MIC = 76;

let speech: Speech | null | undefined;
function recognizer(): Speech | null {
  if (speech === undefined) {
    speech = Platform.OS === "web" || requireOptionalNativeModule("ExpoSpeechRecognition")
      ? (require("expo-speech-recognition") as typeof import("expo-speech-recognition")).ExpoSpeechRecognitionModule : null;
  }
  try {
    return speech?.isRecognitionAvailable() ? speech : null;
  } catch {
    return null;
  }
}

function freeAudio(s: Speech): void {
  if (Platform.OS !== "ios") return;
  try { s.setAudioSessionActiveIOS(false, { notifyOthersOnDeactivation: true }); } catch { }
}

const link = (path: string, params: Record<string, string | number | null | undefined>): string => {
  const query = Object.entries(params).filter(([, v]) => v != null && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
  return query ? `${path}?${query}` : path;
};

function pickTime({ at, at_sure, book_ahead_days }: Said): string | null {
  if (book_ahead_days) return `pick far${book_ahead_days}`;
  if (!at) return at_sure ? null : "pick";
  const ms = new Date(at).getTime();
  if (ms - Date.now() < NOW_MS) return at_sure ? null : "pick";
  const iso = new Date(Math.max(ms, Math.ceil((Date.now() + MIN_LEAD_MS) / STEP_MS) * STEP_MS)).toISOString();
  return at_sure ? iso : `pick ${iso}`;
}

const known = (e: SaidEnd): Place | null => (e.place ? toPlace(e.place as ServerPlace) : null);

async function useMySpot(): Promise<boolean> {
  const { pickup, setDraft } = useRider.getState();
  if (pickup?.name === tr("Vị trí hiện tại")) return true;
  const fix = await preciseFix({ timeoutMs: 4000 }).catch(() => null);
  if (!fix) return false;
  const found = await addressAt(api, fix.lat, fix.lng).catch(() => null);
  setDraft({ pickup: { lat: fix.lat, lng: fix.lng, name: tr("Vị trí hiện tại"), address: found ? [found.name, found.address].filter(Boolean).join(", ") : tr("Vị trí của bạn") }, partnerToken: null });
  return true;
}

async function routeFor(said: Said): Promise<string> {
  const { pickup, partnerToken, newTrip, setDraft } = useRider.getState();
  newTrip();
  if (said.pickup && said.pickup.kind !== "here") setDraft({ before: { pickup, partnerToken } });
  const time = pickTime(said);
  const end = said.dropoff;
  const spot = end && known(end);
  let target: string;
  if (said.intent === "errand") {
    const starts = new Date(said.at ?? Date.now());
    setDraft({ errandType: said.errand ?? "inspection", errandOvernight: said.errand === "charging" && isNight(starts.getHours()), errandStop: spot, garageToken: null, again: null });
    target = link("/errand", { at: time });
    if (end?.text && !spot) target = link("/search", { k: "errand", q: end.text, next: target });
  } else if (said.intent === "hourly") {
    setDraft({ again: null, forOther: said.for_other });
    target = link("/hourly", { hours: said.hours, at: time });
  } else {
    setDraft({ dropoff: spot, scheduledAt: time, forOther: said.for_other, again: null });
    if (spot) target = "/quote";
    else if (end?.kind === "home" || end?.kind === "work") target = link("/search", { k: end.kind, go: "1", next: "/quote" });
    else target = link("/search", { q: end?.text });
  }
  const from = said.pickup;
  if (!from) return target;
  if (from.kind === "here") return (await useMySpot()) ? target : link("/pick-point", { k: "pickup", next: target });
  if (from.place) {
    setDraft({ pickup: known(from), partnerToken: null });
    return target;
  }
  return from.text ? link("/search", { k: "pickup", q: from.text, next: target }) : link("/search", { k: from.kind, go: "pickup", next: target });
}

function useExamples(): string[] {
  const { pickup, home, work, favorites } = useRider();
  const away = home && !(pickup && haversineKm(pickup, home) < 0.3);
  return [
    away ? tr("Đưa tôi về nhà") : null,
    work ? tr("Sáng mai tám giờ đưa tôi tới công ty") : favorites[0] ? tr("Đưa tôi tới {0}", favorites[0].name) : null,
    tr("Thuê tài xế bốn tiếng"),
    tr("Đưa tôi ra sân bay"),
    tr("Đưa xe đi đăng kiểm chín giờ sáng thứ hai"),
    tr("Nửa tiếng nữa đón tôi ở đây"),
  ].filter((x): x is string => !!x).slice(0, 3);
}

export function SayButton() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Pressable accessibilityRole="button" accessibilityLabel={tr("Nói nơi muốn đến")} hitSlop={4} onPress={() => { tap(); setOpen(true); }}
        style={({ pressed }) => ({ width: 46, height: 46, borderRadius: 23, alignItems: "center", justifyContent: "center", backgroundColor: color.primarySoft, opacity: pressed ? 0.7 : 1 })}>
        <Icon name="mic" size={22} color={color.primaryDeep} />
      </Pressable>
      {open ? <SaySheet onClose={() => setOpen(false)} /> : null}
    </>
  );
}

function SaySheet({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const examples = useExamples();
  const inCall = useInCall();
  const [phase, setPhase] = useState<Phase>("starting");
  const [text, setText] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [canSearch, setCanSearch] = useState(false);
  const [canSpeak, setCanSpeak] = useState(true);
  const level = useRef(new Animated.Value(0)).current;
  const calm = useRef(false);
  const release = useRef<(() => void) | null>(null);
  const turn = useRef(0);

  function quiet() {
    turn.current++;
    release.current?.();
    release.current = null;
    level.setValue(0);
  }
  function close() {
    quiet();
    onClose();
  }
  function write(why: string | null = null) {
    quiet();
    setNote(why);
    setPhase("typing");
  }

  async function understand(sentence: string) {
    quiet();
    const mine = turn.current;
    const words = sentence.trim().slice(0, 200);
    setText(words);
    setNote(null);
    setCanSearch(false);
    setPhase("thinking");
    try {
      const said = await api.post<Said>("/geo/say", { text: words, language: getLang(), timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || undefined });
      if (mine !== turn.current) return;
      if (said.intent === "unknown") {
        setNote(tr("GoAn chưa hiểu câu này. Nói một nơi muốn đến, ví dụ như bên dưới."));
        setCanSearch(true);
        return setPhase("stopped");
      }
      const target = await routeFor(said);
      if (mine !== turn.current) return;
      tap("success");
      onClose();
      router.push(target as Href);
    } catch (e) {
      if (mine !== turn.current) return;
      setNote((e as Error).message);
      setPhase("stopped");
    }
  }

  async function listen() {
    quiet();
    const mine = turn.current;
    setText("");
    setNote(null);
    setCanSearch(false);
    const s = inCall ? null : recognizer();
    setCanSpeak(!!s);
    if (!s) return write();
    setPhase("starting");
    try {
      let allowed = await s.getPermissionsAsync();
      if (!allowed.granted && allowed.canAskAgain) allowed = await s.requestPermissionsAsync();
      if (mine !== turn.current) return;
      if (!allowed.granted) {
        setCanSpeak(false);
        return write(tr("GoAn chưa được dùng micro. Bật trong Cài đặt, hoặc gõ vào đây."));
      }
      let heard = "";
      const stop = (why: string) => { quiet(); setNote(why); setPhase("stopped"); };
      const on = <T,>(run: (e: T) => void) => (e: T) => { if (mine === turn.current) run(e); };
      const subs = [
        s.addListener("start", on(() => setPhase("listening"))),
        s.addListener("volumechange", on(({ value }) => {
          if (!calm.current) Animated.timing(level, { toValue: Math.min(1, Math.max(0, value / 8)), duration: 140, useNativeDriver: true }).start();
        })),
        s.addListener("result", on((e) => {
          heard = e.results[0]?.transcript ?? heard;
          setText(heard);
          if (e.isFinal && heard.trim()) void understand(heard);
        })),
        s.addListener("end", on(() => (heard.trim() ? void understand(heard) : stop(tr("GoAn chưa nghe thấy gì."))))),
        s.addListener("error", on(({ error }) => {
          if (error === "no-speech" || error === "speech-timeout") return heard.trim() ? void understand(heard) : stop(tr("GoAn chưa nghe thấy gì."));
          if (error === "network") return stop(tr("Mạng yếu nên chưa nghe được. Nói lại hoặc gõ chữ."));
          if (error === "not-allowed" || error === "service-not-allowed" || error === "language-not-supported") {
            setCanSpeak(false);
            return write(error === "not-allowed" ? tr("GoAn chưa được dùng micro. Bật trong Cài đặt, hoặc gõ vào đây.") : tr("Điện thoại này chưa nghe được câu nói. Gõ vào đây."));
          }
          stop(tr("Lúc này chưa nghe được. Nói lại hoặc gõ chữ."));
        })),
      ];
      const limit = setTimeout(() => s.stop(), MAX_LISTEN_MS);
      release.current = () => {
        clearTimeout(limit);
        subs.forEach((x) => x.remove());
        try { s.abort(); } catch { }
        freeAudio(s);
      };
      const { home, work, favorites } = useRider.getState();
      s.start({
        lang: getLang() === "en" ? "en-US" : "vi-VN", interimResults: true, maxAlternatives: 1, continuous: false, iosTaskHint: "search",
        contextualStrings: [home, work, ...favorites].flatMap((p) => (p ? [p.name] : [])).slice(0, 50),
        volumeChangeEventOptions: { enabled: true, intervalMillis: 120 },
      });
      tap();
    } catch {
      if (mine === turn.current) { setCanSpeak(false); write(tr("Điện thoại này chưa nghe được câu nói. Gõ vào đây.")); }
    }
  }

  useEffect(() => {
    AccessibilityInfo.isReduceMotionEnabled().then((v) => { calm.current = v; }).catch(() => undefined);
    void listen();
    return quiet;
  }, []);
  useEffect(() => { if (note && Platform.OS === "ios") AccessibilityInfo.announceForAccessibility(note); }, [note]);
  const interrupted = useRef(() => undefined as void);
  interrupted.current = () => {
    if (phase !== "starting" && phase !== "listening") return;
    quiet();
    setPhase("stopped");
  };
  useEffect(() => {
    const sub = AppState.addEventListener("change", (s) => { if (s === "background") interrupted.current(); });
    return () => sub.remove();
  }, []);
  const wasInCall = useRef(inCall);
  useEffect(() => {
    if (inCall && !wasInCall.current) close();
    wasInCall.current = inCall;
  }, [inCall]);

  const hearing = phase === "listening" || phase === "starting";
  const size = text.length > 60 ? { fontSize: 20, lineHeight: 27 } : { fontSize: 25, lineHeight: 33 };

  return (
    <BottomSheet open onClose={close} title={tr("Bạn muốn đi đâu?")}>
      <View accessibilityLiveRegion="polite" style={{ gap: 12 }}>
      {phase === "typing" ? (
        <TextInput autoFocus multiline submitBehavior="blurAndSubmit" maxLength={200} value={text} onChangeText={setText} onSubmitEditing={() => { if (text.trim()) void understand(text); }}
          accessibilityLabel={tr("Nói hoặc gõ nơi muốn đến")} placeholder={tr("Đưa tôi về nhà lúc chín giờ tối")} placeholderTextColor={color.hint} returnKeyType="go"
          style={{ minHeight: 84, maxHeight: 160, borderRadius: 16, borderWidth: 1.5, borderColor: color.primary, backgroundColor: color.paper, paddingHorizontal: 14, paddingVertical: 12, textAlignVertical: "top", fontFamily: font.semibold, fontSize: 20, lineHeight: 27, color: color.text }} />
      ) : (
        <ScrollView style={{ maxHeight: 170, flexGrow: 0 }} contentContainerStyle={{ minHeight: 70, justifyContent: "center" }}>
          <Text style={{ fontFamily: font.bold, letterSpacing: -0.4, ...size, color: text ? color.text : color.hint }}>
            {text || (hearing ? tr("Đang nghe…") : tr("Chưa có câu nào"))}
          </Text>
        </ScrollView>
      )}
      {note ? <Note tone="warning">{note}</Note> : null}
      </View>

      {hearing ? (
        <View style={{ height: 132, alignItems: "center", justifyContent: "center" }}>
          <Animated.View pointerEvents="none" style={{ position: "absolute", width: MIC, height: MIC, borderRadius: MIC / 2, backgroundColor: color.primarySoft, transform: [{ scale: level.interpolate({ inputRange: [0, 1], outputRange: [1.2, 1.7] }) }] }} />
          <Pressable accessibilityRole="button" accessibilityLabel={tr("Nói xong")} onPress={() => { tap(); if (text.trim()) void understand(text); else { quiet(); setPhase("stopped"); } }}
            style={({ pressed }) => ({ width: MIC, height: MIC, borderRadius: MIC / 2, alignItems: "center", justifyContent: "center", backgroundColor: color.primary, opacity: pressed ? 0.8 : 1 })}>
            <Icon name="mic" size={32} color={color.onPrimary} mono />
          </Pressable>
        </View>
      ) : null}

      {phase === "listening" && text ? null : phase === "thinking" ? null : (
        <View>
          {examples.map((x, i) => (
            <Pressable key={x} accessibilityRole="button" onPress={() => { tap(); void understand(x); }}
              style={({ pressed }) => ({ minHeight: 48, justifyContent: "center", paddingVertical: 8, borderTopWidth: i ? 1 : 0, borderTopColor: color.line, opacity: pressed ? 0.6 : 1 })}>
              <Text style={type.body}>{tr("“{0}”", x)}</Text>
            </Pressable>
          ))}
        </View>
      )}

      {phase === "thinking" ? <Button title={tr("Đang tìm…")} loading /> : null}
      {phase === "typing" ? <Button title={tr("Tiếp tục")} disabled={!text.trim()} onPress={() => void understand(text)} /> : null}
      {phase === "stopped" && canSpeak ? <Button title={tr("Nói lại")} onPress={() => void listen()} /> : null}
      {phase === "stopped" && canSearch ? <Button variant="secondary" title={tr("Tìm địa chỉ theo câu này")} onPress={() => { const q = text; close(); useRider.getState().newTrip(); router.push(link("/search", { q }) as Href); }} /> : null}
      {hearing || phase === "stopped" ? <Button variant={canSpeak ? "secondary" : "primary"} title={tr("Gõ chữ")} onPress={() => write()} /> : null}
    </BottomSheet>
  );
}
