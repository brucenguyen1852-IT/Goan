import { useEffect, useRef, useState } from "react";
import { Button } from "@goan/ui";
import { api, request } from "@/api/client";
import { message } from "@/lib";

interface Call { id: string; status: "ringing" | "active" | "ended"; answer: string | null; end_reason: string | null; ice_servers: RTCIceServer[] }

const CONNECT_MS = 30_000;
const WHY: Record<string, string> = {
  missed: "Tài xế không nghe máy. App bản cũ chưa có gọi video, tài xế cần cập nhật app.",
  declined: "Tài xế từ chối cuộc gọi",
  failed: "Không nối được cuộc gọi",
  replaced: "Cuộc gọi đã mở ở cửa sổ khác",
};

function hang(id: string, failed: boolean): void {
  request(`/ops/calls/${id}/end`, { method: "POST", body: JSON.stringify({ failed }), keepalive: true }).catch(() => undefined);
}

async function media(): Promise<MediaStream> {
  const audio = { echoCancellation: true, noiseSuppression: true };
  try {
    return await navigator.mediaDevices.getUserMedia({ audio, video: { width: { ideal: 640 }, height: { ideal: 480 } } });
  } catch {
    return navigator.mediaDevices.getUserMedia({ audio });
  }
}

function gathered(pc: RTCPeerConnection): Promise<void> {
  return new Promise((done) => {
    if (pc.iceGatheringState === "complete") return done();
    setTimeout(done, 2500);
    pc.addEventListener("icegatheringstatechange", () => { if (pc.iceGatheringState === "complete") done(); });
  });
}

export function VideoCall({ appId, name, onClose }: { appId: string; name: string; onClose: () => void }) {
  const far = useRef<HTMLVideoElement>(null);
  const near = useRef<HTMLVideoElement>(null);
  const mic = useRef<MediaStreamTrack | null>(null);
  const hangUp = useRef<() => void>(() => undefined);
  const [line, setLine] = useState("Đang mở camera và micro…");
  const [live, setLive] = useState(false);
  const [over, setOver] = useState(false);
  const [muted, setMuted] = useState(false);
  const [sec, setSec] = useState(0);

  useEffect(() => {
    let dead = false, id = "", timer = 0, answeredAt = 0, linked = false;
    let stream: MediaStream | null = null, pc: RTCPeerConnection | null = null;

    function release(failed: boolean) {
      dead = true;
      clearTimeout(timer);
      stream?.getTracks().forEach((t) => t.stop());
      pc?.close();
      if (id) hang(id, failed);
    }
    const leave = () => { if (!dead) release(false); };
    function stop(text: string, failed = false) {
      if (dead) return;
      release(failed);
      setLive(false);
      setOver(true);
      setLine(text);
    }
    hangUp.current = () => stop("Đã gác máy");

    async function watch(link: RTCPeerConnection) {
      const call = await api.get<Call>(`/ops/calls/${id}`).catch(() => null);
      if (dead) return;
      if (call?.status === "ended") return stop(WHY[call.end_reason ?? ""] ?? "Cuộc gọi đã kết thúc");
      if (call?.status === "active" && !answeredAt) {
        answeredAt = Date.now();
        setLine("Đang nối máy…");
      }
      if (call?.answer && link.signalingState === "have-local-offer") {
        await link.setRemoteDescription({ type: "answer", sdp: call.answer }).catch(() => stop("Không nối được cuộc gọi", true));
      }
      if (answeredAt && !linked && Date.now() - answeredAt > CONNECT_MS) return stop("Không nối được cuộc gọi", true);
      if (!dead) timer = window.setTimeout(() => void watch(link), linked ? 2500 : 1000);
    }

    async function open() {
      const got = await media().catch(() => null);
      if (dead) return got?.getTracks().forEach((t) => t.stop());
      if (!got) return stop("Chưa mở được micro. Bấm biểu tượng cạnh địa chỉ trang để cho phép camera và micro, rồi gọi lại.");
      stream = got;
      mic.current = got.getAudioTracks()[0] ?? null;
      if (near.current) near.current.srcObject = got;
      setLine("Đang gọi…");
      const call = await api.post<Call>(`/ops/driver-applications/${appId}/video-call`);
      id = call.id;
      if (dead) return hang(id, false);
      const link = (pc = new RTCPeerConnection({ iceServers: call.ice_servers.map((s) => (s.username ? s : { urls: s.urls })) }));
      got.getTracks().forEach((t) => link.addTrack(t, got));
      if (!got.getVideoTracks().length) link.addTransceiver("video", { direction: "recvonly" });
      link.ontrack = (e) => { if (far.current) far.current.srcObject = e.streams[0] ?? null; };
      link.onconnectionstatechange = () => {
        if (link.connectionState === "connected") {
          linked = true;
          setLive(true);
          setLine("");
        }
        if (link.connectionState === "disconnected") setLine("Mạng yếu, đang nối lại…");
        if (link.connectionState === "failed") stop("Mất kết nối cuộc gọi", true);
      };
      await link.setLocalDescription(await link.createOffer());
      await gathered(link);
      if (dead) return;
      await api.post(`/ops/calls/${id}/sdp`, { sdp: link.localDescription?.sdp });
      setLine((now) => (now === "Đang gọi…" ? "Đang đổ chuông…" : now));
      void watch(link);
    }

    open().catch((e) => stop(message(e, "Không gọi được"), true));
    window.addEventListener("pagehide", leave);
    return () => {
      window.removeEventListener("pagehide", leave);
      leave();
    };
  }, [appId]);

  useEffect(() => {
    if (!live) return;
    const t = setInterval(() => setSec((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, [live]);

  function toggleMic() {
    if (mic.current) mic.current.enabled = muted;
    setMuted(!muted);
  }

  return (
    <section className={live ? "vcall live" : "vcall"} aria-label={`Gọi video với ${name}`}>
      <header>
        <b>{name}</b>
        <span className="mono">{live ? `${String(Math.floor(sec / 60)).padStart(2, "0")}:${String(sec % 60).padStart(2, "0")}` : ""}</span>
      </header>
      <div className="vcall-view">
        <video ref={far} className="far" autoPlay playsInline />
        <video ref={near} className="near" autoPlay playsInline muted hidden={over} />
        <p aria-live="polite">{line}</p>
      </div>
      <footer className="actions">
        {over ? <Button onClick={onClose}>Đóng</Button> : (
          <>
            <Button kind="danger" onClick={() => hangUp.current()}>Gác máy</Button>
            <Button aria-pressed={muted} onClick={toggleMic}>{muted ? "Bật micro" : "Tắt micro"}</Button>
            {live ? <Button onClick={() => void far.current?.requestFullscreen()}>Phóng to</Button> : null}
          </>
        )}
      </footer>
    </section>
  );
}
