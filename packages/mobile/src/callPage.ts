/**
 * Trang web tí hon lo phần âm thanh của cuộc gọi: micro, WebRTC, tiếng chuông.
 *
 * Vì sao đặt trong WebView chứ không dùng react-native-webrtc: thư viện đó không có trong Expo Go,
 * mà iPhone đang thử bằng Expo Go. Trang này không tải gì từ mạng; lời chào nối (SDP) đi qua app.
 *
 * Nhận lệnh qua `goan({...})`, trả lời bằng `out({...})`. Gom đủ đường mạng rồi mới gửi SDP một
 * lần, nên mỗi chiều chỉ cần đúng một lời nhắn.
 */
export type EngineCommand =
  | { t: "start"; role: "caller" | "callee"; ice: { urls: string[]; username?: string | null; credential?: string | null }[] }
  | { t: "remote"; sdp: string }
  | { t: "mute"; on: boolean }
  | { t: "tone"; kind: "ring" | "back" | "end" | null };
export type EngineEvent =
  | { t: "ready" }
  | { t: "sdp"; sdp: string }
  | { t: "state"; state: "connected" | "disconnected" | "failed" }
  | { t: "error"; code: "mic" | "rtc" };

export const CALL_PAGE = `<!doctype html><meta charset="utf-8"><audio id="a" autoplay playsinline></audio><script>
(function () {
  var pc, stream, ctx, timer, remote = null, applied = false, role = null;
  function out(m) {
    if (window.ReactNativeWebView) window.ReactNativeWebView.postMessage(JSON.stringify(m));
    else parent.postMessage({ goanCall: m }, "*");
  }
  function beep(freq, at, len, vol) {
    var o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + at;
    o.frequency.value = freq;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol, t + 0.03);
    g.gain.setValueAtTime(vol, t + len - 0.05);
    g.gain.exponentialRampToValueAtTime(0.0001, t + len);
    o.connect(g); g.connect(ctx.destination); o.start(t); o.stop(t + len + 0.02);
  }
  function tone(kind) {
    clearInterval(timer); timer = null;
    if (!kind) return;
    try {
      ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
      ctx.resume();
      var play = kind === "ring"
        ? function () { beep(659, 0, 0.2, 0.3); beep(880, 0.22, 0.2, 0.3); beep(659, 0.6, 0.2, 0.3); beep(880, 0.82, 0.2, 0.3); }
        : kind === "back" ? function () { beep(425, 0, 1, 0.08); } : function () { beep(425, 0, 0.18, 0.08); beep(425, 0.3, 0.18, 0.08); };
      play();
      if (kind !== "end") timer = setInterval(play, kind === "ring" ? 2200 : 4000);
    } catch (e) {}
  }
  function gathered() {
    return new Promise(function (done) {
      if (pc.iceGatheringState === "complete") return done();
      // Mạng có một đường dò không trả lời là "complete" tới rất muộn: có gì dùng nấy.
      var t = setTimeout(done, 2500);
      pc.addEventListener("icegatheringstatechange", function () {
        if (pc.iceGatheringState === "complete") { clearTimeout(t); done(); }
      });
    });
  }
  function send(desc) {
    return pc.setLocalDescription(desc).then(gathered).then(function () { out({ t: "sdp", sdp: pc.localDescription.sdp }); });
  }
  function rtcFail() { out({ t: "error", code: "rtc" }); }
  function apply() {
    if (!pc || !remote || applied) return;
    applied = true;
    pc.setRemoteDescription({ type: role === "caller" ? "answer" : "offer", sdp: remote }).then(function () {
      if (role === "callee") return pc.createAnswer().then(send);
    }).catch(rtcFail);
  }
  function start(m) {
    if (role) return;
    role = m.role;
    if (!navigator.mediaDevices || !window.RTCPeerConnection) return rtcFail();
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }).then(function (s) {
      stream = s;
      pc = new RTCPeerConnection({ iceServers: m.ice.map(function (i) { return i.username ? i : { urls: i.urls }; }) });
      s.getTracks().forEach(function (t) { pc.addTrack(t, s); });
      pc.ontrack = function (e) { var a = document.getElementById("a"); a.srcObject = e.streams[0]; var p = a.play(); if (p) p.catch(function () {}); };
      pc.onconnectionstatechange = function () {
        var st = pc.connectionState;
        if (st === "connected" || st === "disconnected" || st === "failed") out({ t: "state", state: st });
      };
      if (role === "caller") return pc.createOffer().then(send).then(apply).catch(rtcFail);
      apply();
    }, function () { out({ t: "error", code: "mic" }); });
  }
  window.goan = function (m) {
    if (m.t === "start") start(m);
    if (m.t === "remote") { remote = m.sdp; if (role !== "caller" || (pc && pc.localDescription)) apply(); }
    if (m.t === "mute" && stream) stream.getAudioTracks().forEach(function (t) { t.enabled = !m.on; });
    if (m.t === "tone") tone(m.kind);
  };
  window.addEventListener("message", function (e) { if (e.source === parent && e.data && e.data.goanCmd) window.goan(e.data.goanCmd); });
  out({ t: "ready" });
})();
</script>`;
