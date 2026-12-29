export type EngineCommand =
  | { t: "start"; role: "caller" | "callee"; video?: boolean; ice: { urls: string[]; username?: string | null; credential?: string | null }[] }
  | { t: "remote"; sdp: string }
  | { t: "mute"; on: boolean }
  | { t: "flip" }
  | { t: "tone"; kind: "ring" | "back" | "end" | null };
export type EngineEvent =
  | { t: "ready" }
  | { t: "sdp"; sdp: string }
  | { t: "state"; state: "connected" | "disconnected" | "failed" }
  | { t: "error"; code: "mic" | "cam" | "rtc" };

export const CALL_PAGE = `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>html,body{margin:0;height:100%;background:#07131F;overflow:hidden}video{position:absolute;object-fit:cover;display:none}#v{inset:0;width:100%;height:100%}#me{top:calc(env(safe-area-inset-top) + 76px);right:16px;width:104px;height:148px;border-radius:14px;background:#12273D}#me.front{transform:scaleX(-1)}.video video{display:block}</style><audio id="a" autoplay playsinline></audio><video id="v" autoplay playsinline></video><video id="me" class="front" autoplay playsinline muted></video><script>
(function () {
  var pc, stream, ctx, timer, remote = null, applied = false, role = null, front = true, turning = false;
  function el(id) { return document.getElementById(id); }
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
    if (m.video) document.documentElement.className = "video";
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }, video: m.video ? camera() : false }).then(function (s) {
      stream = s;
      if (m.video) el("me").srcObject = s;
      pc = new RTCPeerConnection({ iceServers: m.ice.map(function (i) { return i.username ? i : { urls: i.urls }; }) });
      s.getTracks().forEach(function (t) { pc.addTrack(t, s); });
      pc.ontrack = function (e) { var a = el(m.video ? "v" : "a"); a.srcObject = e.streams[0]; var p = a.play(); if (p) p.catch(function () {}); };
      pc.onconnectionstatechange = function () {
        var st = pc.connectionState;
        if (st === "connected" || st === "disconnected" || st === "failed") out({ t: "state", state: st });
      };
      if (role === "caller") return pc.createOffer().then(send).then(apply).catch(rtcFail);
      apply();
    }, function () { out({ t: "error", code: m.video ? "cam" : "mic" }); });
  }
  function camera() { return { facingMode: front ? "user" : "environment", width: { ideal: 1280 }, height: { ideal: 720 } }; }
  function flip(back) {
    var old = stream && stream.getVideoTracks()[0], to = pc && pc.getSenders().filter(function (s) { return s.track && s.track.kind === "video"; })[0];
    if (!old || !to || (turning && !back)) return;
    turning = true;
    front = !front;
    old.stop();
    navigator.mediaDevices.getUserMedia({ video: camera() }).then(function (s) {
      var next = s.getVideoTracks()[0];
      if (!front) next.contentHint = "detail";
      stream.removeTrack(old);
      stream.addTrack(next);
      el("me").className = front ? "front" : "";
      el("me").srcObject = stream;
      return to.replaceTrack(next);
    }).then(function () { turning = false; }, function () { if (back) turning = false; else flip(true); });
  }
  window.goan = function (m) {
    if (m.t === "start") start(m);
    if (m.t === "remote") { remote = m.sdp; if (role !== "caller" || (pc && pc.localDescription)) apply(); }
    if (m.t === "mute" && stream) stream.getAudioTracks().forEach(function (t) { t.enabled = !m.on; });
    if (m.t === "tone") tone(m.kind);
    if (m.t === "flip") flip();
  };
  window.addEventListener("message", function (e) { if (e.source === parent && e.data && e.data.goanCmd) window.goan(e.data.goanCmd); });
  out({ t: "ready" });
})();
</script>`;
