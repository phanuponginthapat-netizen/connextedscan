import { useCallback, useEffect, useRef, useState } from "react";
import { Link, createFileRoute } from "@tanstack/react-router";
import { CheckCircle2, Clock3, Loader2, Settings2, Sparkles, User, Users, Volume2, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useCms } from "@/lib/cms-client";
import { FaceBoxOverlay } from "@/components/people/FaceBoxOverlay";
import type { FaceBox, FacePoint } from "@/lib/face-web";

export const Route = createFileRoute("/kiosk")({
  head: () => ({
    meta: [
      { title: "ตู้สแกนใบหน้า | FaceGate" },
      { name: "description", content: "หน้าจอตู้สแกนใบหน้าเข้า-ออกโรงเรียน พร้อมเสียงขานชื่อภาษาไทย" },
      { property: "og:title", content: "ตู้สแกนใบหน้า | FaceGate" },
      { property: "og:description", content: "หน้าจอตู้สแกนใบหน้าเข้า-ออกโรงเรียนพร้อมเสียงขานชื่อ" },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: Kiosk,
});

type ScanResult = {
  result: "ok" | "duplicate" | "denied" | "multiple_faces" | "unknown";
  message: string;
  speak?: string;
  next_delay_seconds?: number;
  student?: {
    full_name: string;
    class_room: string | null;
    student_code: string;
    person_type?: string | null;
    department?: string | null;
    position?: string | null;
  } | null;
  direction?: "in" | "out";
  avatar_url?: string | null;
  registered_face_url?: string | null;
  snapshot_url?: string | null;
  confidence?: number;
  face_detection?: LiveDetection;
};

type LiveDetection = {
  box: FaceBox;
  landmarks: FacePoint[];
  frame: { width: number; height: number };
  score: number;
};

type RecentScan = {
  id: string;
  name: string;
  detail: string;
  role: string;
  direction: "in" | "out";
  time: string;
  avatarUrl: string | null;
  snapshotUrl: string | null;
};

/** ตำแหน่ง/ชั้นเรียนของผู้สแกน สำหรับแสดงบนหน้าจอ */
function personRole(s: NonNullable<ScanResult["student"]>) {
  if (s.person_type === "staff") {
    const parts = [s.department, s.position].filter(Boolean).join(" / ");
    return `บุคลากร${parts ? ` • ${parts}` : ""}`;
  }
  return `นักเรียน${s.class_room ? ` • ชั้น ${s.class_room}` : ""}`;
}

type TodayStats = {
  /** real Thai time from the server — the kiosk PC clock may be wrong */
  server_time?: string;
  school_name?: string;
  screensaver_mode?: string;
  people?: number;
  present?: number;
  students_present?: number;
  staff_present?: number;
  total_students?: number;
  total_staff?: number;
  absent_students?: number;
  absent_staff?: number;
  late?: number;
  on_time?: number;
  absent?: number;
  left?: number;
  windows_closed?: boolean;
  is_workday?: boolean;
  /** check-in only school: no closing time, no late marking */
  checkin_only?: boolean;
  /** show the statistics board after this many minutes without a scan (0 = off) */
  idle_stats_minutes?: number;
  /** visitors who scanned in today */
  visitors_present?: number;
  /** self-service visitor registration through the kiosk QR code is open */
  visitor_register_enabled?: boolean;
};

type GuideState = "idle" | "no_face" | "multiple_faces" | "scanning";

type FaceGateDesktopApi = {
  isFaceGate?: boolean;
  getAgentStatus?: () => Promise<{
    state?: string;
    message?: string;
    lastError?: string;
    python?: string;
    logPath?: string;
    attempts?: number;
  }>;
  restartAgent?: () => Promise<boolean>;
  openSettings?: () => Promise<void>;
  openAgentLog?: () => Promise<void>;
};

const AGENT_KEY = "facegate_agent_url";

function Kiosk() {
  const { t } = useCms();
  const videoRef = useRef<HTMLVideoElement>(null);
  const busyRef = useRef(false);
  const lastShotRef = useRef<string | null>(null);
  const lastDurationRef = useRef(0);
  const [agentUrl, setAgentUrl] = useState("http://127.0.0.1:8899");
  const [showConfig, setShowConfig] = useState(false);
  const [status, setStatus] = useState<"idle" | "scanning" | "cooldown">("idle");
  const [guide, setGuide] = useState<GuideState>("idle");
  const [guideHint, setGuideHint] = useState("");
  const [result, setResult] = useState<ScanResult | null>(null);
  const [liveDetection, setLiveDetection] = useState<LiveDetection | null>(null);
  const [countdown, setCountdown] = useState(0);
  const [camError, setCamError] = useState<string | null>(null);
  const [agentOnline, setAgentOnline] = useState<boolean | null>(null);
  const [agentMessage, setAgentMessage] = useState("");
  const [agentDetail, setAgentDetail] = useState("");
  const [agentWaitSeconds, setAgentWaitSeconds] = useState(0);
  const [knownFaces, setKnownFaces] = useState<number | null>(null);
  const [agentStats, setAgentStats] = useState<{
    known_faces?: number;
    cached_images?: number;
    pending_uploads?: number;
    last_sync?: number | null;
    stale?: boolean;
  } | null>(null);

  const [recent, setRecent] = useState<RecentScan[]>([]);
  const [broadcastMedia, setBroadcastMedia] = useState<Array<{ id: string; title: string; media_type: "image" | "video"; duration_seconds: number; volume?: number; url: string }>>([]);
  const [mediaIndex, setMediaIndex] = useState(0);
  const [voiceOn, setVoiceOn] = useState(false);
  const [display, setDisplay] = useState({
    show_recent: true,
    mirror: true,
    rotate: 0,
    show_clock: true,
    voice_enabled: true,
    voice_rate: 1,
    voice_volume: 1,
    news_enabled: false,
    news_text: "",
  });
  // Boot gate: the scan screen only appears once the camera, the FaceGate
  // program and the voice are all ready, so the kiosk works at full speed
  // from the very first scan.
  const [powerInfo, setPowerInfo] = useState<{
    screen_off?: boolean;
    pending?: { action?: string; at?: number } | null;
  } | null>(null);
  const [powerCountdown, setPowerCountdown] = useState(0);
  const [todayStats, setTodayStats] = useState<TodayStats | null>(null);
  const [camReady, setCamReady] = useState(false);
  const [booted, setBooted] = useState(false);
  // Difference between real (server) time and this PC's clock, so a wrong
  // clock on the kiosk machine never shows or records the wrong time.
  const clockOffsetRef = useRef(0);
  // Keep the first server/client render identical; the real server-corrected
  // clock starts immediately after hydration.
  const [now, setNow] = useState(() => new Date(0));
  // Last time somebody actually used the kiosk (face seen, scan, or a touch).
  // Used to rest the screen on the statistics board without ever stopping
  // the camera, so the next person is scanned the moment they step up.
  const [lastActivity, setLastActivity] = useState(() => Date.now());
  const bumpActivity = useCallback(() => setLastActivity(Date.now()), []);
  // QR code that lets outside visitors register themselves on their phone.
  const [visitorQr, setVisitorQr] = useState<string | null>(null);
  const visitorMode = Boolean(todayStats?.visitor_register_enabled);
  useEffect(() => {
    if (!visitorMode) {
      setVisitorQr(null);
      return;
    }
    let stopped = false;
    const build = async () => {
      try {
        const QRCode = await import("qrcode");
        const url = `${window.location.origin}/visit`;
        const data = await QRCode.toDataURL(url, { width: 512, margin: 1 });
        if (!stopped) setVisitorQr(data);
      } catch {
        if (!stopped) setVisitorQr(null);
      }
    };
    void build();
    return () => {
      stopped = true;
    };
  }, [visitorMode]);

  useEffect(() => {
    window.addEventListener("pointerdown", bumpActivity);
    window.addEventListener("keydown", bumpActivity);
    return () => {
      window.removeEventListener("pointerdown", bumpActivity);
      window.removeEventListener("keydown", bumpActivity);
    };
  }, [bumpActivity]);
  const displayRef = useRef(display);
  displayRef.current = display;
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    setNow(new Date(Date.now() + clockOffsetRef.current));
    const timer = setInterval(
      () => setNow(new Date(Date.now() + clockOffsetRef.current)),
      1000,
    );
    return () => clearInterval(timer);
  }, []);

  const thaiVoice = () => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return null;
    return window.speechSynthesis.getVoices().find((v) => v.lang?.toLowerCase().startsWith("th")) ?? null;
  };

  // Play a sentence with the voice clip stored on this device. Needed on
  // machines with no Thai system voice, such as the FaceGate desktop app.
  const speakViaServer = useCallback(async (text: string) => {
    const { getVoiceClip } = await import("@/lib/voice-cache");
    const blob = await getVoiceClip(text);
    const audio = audioRef.current ?? new Audio();
    audioRef.current = audio;
    const url = URL.createObjectURL(blob);
    audio.src = url;
    audio.onended = () => URL.revokeObjectURL(url);
    await audio.play();
  }, []);

  // Browsers block spoken audio until the person interacts with the page.
  const enableVoice = useCallback(() => {
    if (typeof window === "undefined") return;
    // Unlock the shared audio element with the user gesture.
    const audio = audioRef.current ?? new Audio();
    audioRef.current = audio;
    audio.muted = true;
    audio.src =
      "data:audio/mpeg;base64,SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjU4LjI5LjEwMAAAAAAAAAAAAAAA//tQxAADB8AhSmxhIIEVCSiJrDCQBTcu3UrAIwUdkRgQbFAZC1CQEwTJ9mjRvBA4UOLD8nKVOWfh+UlK3z/177OXrfOdKl7pyn3Xf//WreyTRUoAWgBgkOAGbZHBgG1OF6zM82DWbZaUmMBptgQhGjsyYqc9ae9XFz280948NMBWInljyzsNRFLPWdnZGWrddDsjK1unuSrVN9jJsK8KuQtQCtMBjCEtImISdNKJOopIpBFpNSMbIHCSRpRR5iakjTiyzLhchUUBwCgyKiweBv/7UsQbg8isVMRMYMSAAAA0gAAABEVEQU1FMy45OS41VVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVQ==";
    void audio.play().catch(() => {});
    audio.muted = false;
    if ("speechSynthesis" in window) {
      window.speechSynthesis.getVoices();
      const warm = new SpeechSynthesisUtterance("เปิดเสียงเรียบร้อย");
      warm.lang = "th-TH";
      const v = thaiVoice();
      if (v) {
        warm.voice = v;
        window.speechSynthesis.cancel();
        window.speechSynthesis.resume();
        window.speechSynthesis.speak(warm);
      }
    }
    if (!thaiVoice()) void speakViaServer("เปิดเสียงเรียบร้อย").catch(() => {});
    // Keep the common sentences on this device so they play instantly later.
    void import("@/lib/voice-cache").then((m) =>
      m.prewarmVoiceClips([
        "เปิดเสียงเรียบร้อย",
        "ยืนยันตัวตนไม่สำเร็จ กรุณาลองใหม่",
        "ไม่พบข้อมูลใบหน้า กรุณาลงทะเบียนก่อน",
        "กรุณายื่นใบหน้าให้ตรงกรอบทีละคน",
      ]),
    );
    setVoiceOn(true);
  }, [speakViaServer]);

  const speak = useCallback(
    (text: string) => {
      if (typeof window === "undefined" || !voiceOn) return;
      const cfg = displayRef.current;
      if (!cfg.voice_enabled) return;
      const voice = thaiVoice();
      if (voice && "speechSynthesis" in window) {
        const synth = window.speechSynthesis;
        synth.cancel();
        synth.resume();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = "th-TH";
        utter.rate = cfg.voice_rate || 1;
        utter.volume = cfg.voice_volume ?? 1;
        utter.voice = voice;
        utter.onerror = () => void speakViaServer(text).catch(() => {});
        synth.speak(utter);
        return;
      }
      // No Thai system voice (FaceGate on Windows): use the cloud voice.
      void speakViaServer(text).catch(() => {});
    },
    [voiceOn, speakViaServer],
  );

  // The latest scans come from the shared record, so every screen shows the
  // same list and it stays complete after the program is restarted.
  const loadRecent = useCallback(async () => {
    try {
      const res = await fetch("/api/public/kiosk/recent");
      if (!res.ok) return;
      const data = (await res.json()) as {
        items?: Array<{
          id: string;
          name: string;
          detail: string;
          role?: string;
          direction: "in" | "out";
          scanned_at: string;
          avatar_url: string | null;
          snapshot_url: string | null;
        }>;
        display?: {
          show_recent?: boolean;
          mirror?: boolean;
          rotate?: number;
          show_clock?: boolean;
          voice_enabled?: boolean;
          voice_rate?: number;
          voice_volume?: number;
          news_enabled?: boolean;
          news_text?: string;
        };
        broadcast_media?: Array<{ id: string; title: string; media_type: "image" | "video"; duration_seconds: number; volume?: number; url: string }>;
      };
      if (data.display) {
        setDisplay({
          show_recent: data.display.show_recent ?? true,
          mirror: data.display.mirror ?? true,
          rotate: Number(data.display.rotate ?? 0),
          show_clock: data.display.show_clock ?? true,
          voice_enabled: data.display.voice_enabled ?? true,
          voice_rate: Number(data.display.voice_rate ?? 1),
          voice_volume: Number(data.display.voice_volume ?? 1),
          news_enabled: data.display.news_enabled ?? false,
          news_text: data.display.news_text ?? "",
        });
      }
      setBroadcastMedia(data.broadcast_media ?? []);
      setRecent(
        (data.items ?? []).map((item) => ({
          id: item.id,
          name: item.name,
          detail: item.detail,
          role: item.role ?? "",
          direction: item.direction,
          time: new Date(item.scanned_at).toLocaleTimeString("th-TH-u-ca-buddhist-nu-latn", {
            hour: "2-digit",
            minute: "2-digit",
            hour12: false,
          }),
          avatarUrl: item.avatar_url,
          snapshotUrl: item.snapshot_url,
        })),
      );
    } catch {
      /* offline: keep showing the list already on screen */
    }
  }, []);

  useEffect(() => {
    const idleMinutes = Number(todayStats?.idle_stats_minutes ?? 0);
    const isResting =
      (todayStats?.screensaver_mode ?? "stats") === "stats" &&
      Boolean(
        todayStats?.windows_closed ||
          powerInfo?.screen_off ||
          (idleMinutes > 0 && now.getTime() - lastActivity >= idleMinutes * 60_000),
      );
    if (!isResting || broadcastMedia.length === 0) return;
    const item = broadcastMedia[mediaIndex % broadcastMedia.length];
    if (!item || item.media_type === "video") return;
    const timer = setTimeout(() => setMediaIndex((value) => (value + 1) % broadcastMedia.length), Math.max(3, item.duration_seconds) * 1000);
    return () => clearTimeout(timer);
  }, [todayStats, powerInfo?.screen_off, now, lastActivity, broadcastMedia, mediaIndex]);

  useEffect(() => {
    void loadRecent();
    const t = setInterval(() => void loadRecent(), 15000);
    return () => clearInterval(t);
  }, [loadRecent]);

  useEffect(() => {
    const saved = localStorage.getItem(AGENT_KEY);
    if (saved) setAgentUrl(saved);
    window.speechSynthesis?.getVoices();
    const onVoices = () => window.speechSynthesis?.getVoices();
    window.speechSynthesis?.addEventListener?.("voiceschanged", onVoices);
    return () => window.speechSynthesis?.removeEventListener?.("voiceschanged", onVoices);
  }, []);

  // Inside the FaceGate program sound may start on its own, so turn the voice
  // on automatically instead of asking the person to tap a button. On a plain
  // browser the first touch anywhere on the screen turns it on.
  useEffect(() => {
    if (typeof window === "undefined" || voiceOn) return;
    const desktop = Boolean((window as unknown as { electronAPI?: { isFaceGate?: boolean } }).electronAPI?.isFaceGate);
    if (desktop) {
      const timer = setTimeout(() => enableVoice(), 600);
      return () => clearTimeout(timer);
    }
    const onGesture = () => enableVoice();
    window.addEventListener("pointerdown", onGesture, { once: true });
    window.addEventListener("keydown", onGesture, { once: true });
    return () => {
      window.removeEventListener("pointerdown", onGesture);
      window.removeEventListener("keydown", onGesture);
    };
  }, [voiceOn, enableVoice]);

  // Is the face-recognition program on this PC reachable?
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const check = async () => {
      let online = false;
      try {
        const res = await fetch(`${agentUrl.replace(/\/$/, "")}/health`, {
          signal: AbortSignal.timeout(3000),
          cache: "no-store",
        });
        const data = (await res.json()) as {
          ok?: boolean;
          known_faces?: number;
          cached_images?: number;
          pending_uploads?: number;
          last_sync?: number | null;
          stale?: boolean;
        };
        if (cancelled) return;
        online = !!data.ok;
        setAgentOnline(online);
        setKnownFaces(data.known_faces ?? null);
        setAgentStats(online ? data : null);
      } catch {
        if (!cancelled) {
          setAgentOnline(false);
          setKnownFaces(null);
          setAgentStats(null);
        }
      }
      // Look again quickly while the program is still starting up, then relax.
      if (!cancelled) timer = setTimeout(check, online ? 10000 : 1000);
    };
    check();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [agentUrl]);

  // Electron can tell us why its background process stopped. Previously the
  // page showed an endless spinner whenever Python or a model failed to start.
  useEffect(() => {
    if (typeof window === "undefined" || agentOnline === true) {
      setAgentWaitSeconds(0);
      setAgentMessage("");
      setAgentDetail("");
      return;
    }
    const desktop = (window as unknown as { electronAPI?: FaceGateDesktopApi }).electronAPI;
    let cancelled = false;
    const startedAt = Date.now();
    const inspect = async () => {
      setAgentWaitSeconds(Math.floor((Date.now() - startedAt) / 1000));
      if (!desktop?.getAgentStatus) return;
      try {
        const next = await desktop.getAgentStatus();
        if (cancelled) return;
        setAgentMessage(next.message || next.lastError || "");
        setAgentDetail(
          [
            next.python ? `Python: ${next.python}` : "",
            next.lastError ? `รายละเอียด: ${next.lastError}` : "",
            next.logPath ? `บันทึก: ${next.logPath}` : "",
          ]
            .filter(Boolean)
            .join("\n"),
        );
      } catch {
        // An older FaceGate shell has no diagnostics; the health check remains active.
      }
    };
    void inspect();
    const timer = setInterval(() => void inspect(), 1000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [agentOnline]);

  const restartDesktopAgent = useCallback(async () => {
    const desktop = (window as unknown as { electronAPI?: FaceGateDesktopApi }).electronAPI;
    setAgentMessage("กำลังเปิดตัวประมวลผลใบหน้าใหม่…");
    setAgentOnline(null);
    await desktop?.restartAgent?.();
  }, []);

  const openDesktopSettings = useCallback(async () => {
    const desktop = (window as unknown as { electronAPI?: FaceGateDesktopApi }).electronAPI;
    if (desktop?.openSettings) await desktop.openSettings();
    else setShowConfig(true);
  }, []);

  const [ipCamInput, setIpCamInput] = useState("");
  const [camSourceVersion, setCamSourceVersion] = useState(0);
  const saveIpCamera = useCallback(async () => {
    try {
      const res = await fetch(`${agentUrl.replace(/\/$/, "")}/camera/source`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ url: ipCamInput.trim() }),
      });
      const d = (await res.json()) as { ok?: boolean; error?: string };
      if (!d.ok) { setCamError(d.error ?? "ตั้งค่ากล้องไม่สำเร็จ"); return; }
      setCamReady(false);
      setCamSourceVersion((v) => v + 1);
    } catch {
      setCamError("ติดต่อโปรแกรมบนเครื่องไม่ได้ จึงตั้งกล้อง IP ไม่ได้");
    }
  }, [agentUrl, ipCamInput]);

  const openAgentLog = useCallback(async () => {
    const desktop = (window as unknown as { electronAPI?: FaceGateDesktopApi }).electronAPI;
    await desktop?.openAgentLog?.();
  }, []);


  useEffect(() => {
    let stream: MediaStream | null = null;
    let cancelled = false;
    let raf = 0;
    const base = agentUrl.replace(/\/$/, "");
    // IP / RTSP camera: the desktop program re-serves it as MJPEG; we paint it
    // onto a canvas and feed that to the same <video> the scan loop reads.
    const ipCamera = async (): Promise<MediaStream | null> => {
      try {
        const src = (await (await fetch(`${base}/camera/source`, { cache: "no-store" })).json()) as { enabled?: boolean };
        if (!src.enabled) return null;
        const img = new Image();
        img.crossOrigin = "anonymous";
        img.src = `${base}/camera/stream.mjpg?t=${Date.now()}`;
        await new Promise<void>((ok, bad) => {
          img.onload = () => ok();
          img.onerror = () => bad(new Error("ip camera"));
          setTimeout(() => bad(new Error("timeout")), 15000);
        });
        const canvas = document.createElement("canvas");
        canvas.width = img.naturalWidth || 1280;
        canvas.height = img.naturalHeight || 720;
        const g = canvas.getContext("2d");
        const draw = () => {
          try { g?.drawImage(img, 0, 0, canvas.width, canvas.height); } catch { /* frame not ready */ }
          raf = requestAnimationFrame(draw);
        };
        draw();
        return canvas.captureStream(15);
      } catch {
        return null;
      }
    };
    (async () => {
      const ip = await ipCamera();
      const s = ip ?? (await navigator.mediaDevices
        .getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" } })
        .catch(() => null));
      if (cancelled) { s?.getTracks().forEach((t) => t.stop()); return; }
      if (!s) { setCamError("เปิดกล้องไม่ได้ กรุณาอนุญาตการใช้กล้องแล้วรีเฟรชหน้าจอ"); return; }
      stream = s;
      if (videoRef.current) videoRef.current.srcObject = s;
      setCamError(null);
      setCamReady(true);
    })();
    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [agentUrl, camSourceVersion]);

  // Enter the scan screen only when everything the kiosk needs is ready.
  // On the desktop program the voice turns itself on; in a plain browser the
  // person taps the boot screen once (browsers require a gesture for sound).
  useEffect(() => {
    if (booted) return;
    const voiceReady = voiceOn || !display.voice_enabled;
    if (camReady && agentOnline === true && voiceReady) setBooted(true);
  }, [booted, camReady, agentOnline, voiceOn, display.voice_enabled]);

  // One reusable drawing surface: creating a canvas for every frame makes the
  // kiosk PC work much harder than it needs to.
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const capture = useCallback((video: HTMLVideoElement, quality: number) => {
    // More detail on distant faces, without processing a full HD frame on a low-power kiosk.
    const maxWidth = 960;
    const scale = video.videoWidth > maxWidth ? maxWidth / video.videoWidth : 1;
    const width = Math.round(video.videoWidth * scale);
    const height = Math.round(video.videoHeight * scale);
    // Straighten the frame before the AI sees it, so a sideways-mounted camera
    // still gives the detector an upright face.
    const rot = (((displayRef.current.rotate ?? 0) % 360) + 360) % 360;
    const swap = rot === 90 || rot === 270;
    const outW = swap ? height : width;
    const outH = swap ? width : height;
    let canvas = canvasRef.current;
    if (!canvas) {
      canvas = document.createElement("canvas");
      canvasRef.current = canvas;
    }
    if (canvas.width !== outW || canvas.height !== outH) {
      canvas.width = outW;
      canvas.height = outH;
    }
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.save();
      ctx.translate(outW / 2, outH / 2);
      ctx.rotate((rot * Math.PI) / 180);
      ctx.drawImage(video, -width / 2, -height / 2, width, height);
      ctx.restore();
    }
    return canvas.toDataURL("image/jpeg", quality);
  }, []);

  const scanOnce = useCallback(async () => {
    const video = videoRef.current;
    if (!video || video.readyState < 2 || busyRef.current) return;
    if (!agentOnline || !booted) return;
    busyRef.current = true;
    setStatus("scanning");
    setGuide("scanning");
    try {
      const startedAt = performance.now();
      const dataUrl = capture(video, 0.72);
      lastShotRef.current = dataUrl;
      const res = await fetch(`${agentUrl.replace(/\/$/, "")}/scan`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ image: dataUrl }),
      });
      lastDurationRef.current = performance.now() - startedAt;
      const data = (await res.json()) as Omit<ScanResult, "result"> & { result?: string };
      setLiveDetection(data.face_detection ?? null);
      // Somebody is in front of the camera: wake the screen from the stats board.
      if (data.face_detection || (data.result && data.result !== "no_face")) bumpActivity();
      if (!data.result || data.result === "no_face") {
        setGuide("no_face");
        // The local program knows why it could not read the face (too far,
        // outside the frame): show that instead of one generic line.
        setGuideHint(data.message ?? "");
        setStatus("idle");
        busyRef.current = false;
        return;
      }
      if (data.result === "multiple_faces") {
        setGuideHint(data.message ?? "");
        setGuide("multiple_faces");
        setStatus("idle");
        busyRef.current = false;
        return;
      }
      const scan = data as unknown as ScanResult;
      const shotUrl = scan.snapshot_url ?? lastShotRef.current;
      setResult({ ...scan, snapshot_url: shotUrl });
      if (scan.result === "ok" && scan.student) void loadRecent();
      if (scan.speak) speak(scan.speak);
      const delay = scan.next_delay_seconds ?? 5;
      setStatus("cooldown");
      setCountdown(delay);
      const timer = setInterval(() => {
        setCountdown((c) => {
          if (c <= 1) {
            clearInterval(timer);
            setResult(null);
            setGuide("idle");
            setStatus("idle");
            busyRef.current = false;
            return 0;
          }
          return c - 1;
        });
      }, 1000);
    } catch {
      setLiveDetection(null);
      setAgentOnline(false);
      setGuide("idle");
      setStatus("idle");
      busyRef.current = false;
    }
  }, [agentUrl, agentOnline, booted, capture, speak, loadRecent, bumpActivity]);

  // Pace the scanning to how fast this PC actually answers: a slow machine
  // gets breathing room instead of piling up frames it cannot process.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const tick = () => {
      if (stopped) return;
      if (!busyRef.current) void scanOnce();
      const last = lastDurationRef.current;
       // Requests never overlap; keep the gap short so three matching frames
       // can arrive promptly even on an older All-in-One PC.
       const wait = last > 1200 ? 200 : 100;
      timer = setTimeout(tick, wait);
    };
    timer = setTimeout(tick, 100);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [scanOnce]);

  // Power saving: ask the local program whether the screen should be dark and
  // whether the PC is about to switch itself off, so staff can stop it in time.
  useEffect(() => {
    let stopped = false;
    const poll = async () => {
      try {
        const res = await fetch(`${agentUrl}/power/status`, {
          signal: AbortSignal.timeout(3000),
        });
        const body = (await res.json()) as {
          screen_off?: boolean;
          pending?: { action?: string; at?: number } | null;
        };
        if (stopped) return;
        setPowerInfo(body);
        const at = body.pending?.at ? Number(body.pending.at) * 1000 : 0;
        setPowerCountdown(at ? Math.max(0, Math.round((at - Date.now()) / 1000)) : 0);
      } catch {
        if (!stopped) setPowerInfo(null);
      }
    };
    void poll();
    const timer = setInterval(() => void poll(), 3000);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [agentUrl]);

  // Today's figures for the summary board shown once both scan windows close.
  useEffect(() => {
    let stopped = false;
    const load = async () => {
      try {
        const res = await fetch("/api/public/kiosk/today-stats");
        const body = (await res.json()) as TodayStats;
        if (body.server_time) {
          const t = Date.parse(body.server_time);
          if (!Number.isNaN(t)) clockOffsetRef.current = t - Date.now();
        }
        if (!stopped) setTodayStats(body);
      } catch {
        // keep the last known numbers on a network hiccup
      }
    };
    void load();
    const timer = setInterval(() => void load(), 60_000);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, []);

  const sendPowerCommand = useCallback(
    async (command: string) => {
      try {
        await fetch(`${agentUrl}/power/command`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ command }),
        });
      } catch {
        // the kiosk must never break because a power command failed
      }
    },
    [agentUrl],
  );

  const tone =
    result?.result === "ok"
      ? "border-primary bg-primary/10"
      : result?.result === "duplicate"
        ? "border-accent bg-accent/10"
        : "border-destructive bg-destructive/10";

  const guideColor =
    guide === "multiple_faces"
      ? "border-destructive text-destructive"
      : guide === "no_face"
        ? "border-muted-foreground text-muted-foreground"
        : "border-primary text-primary";

  const logo = t("brand.logo_url");

  const scanPercent = Math.max(0, Math.min(100, Math.round((result?.confidence ?? liveDetection?.score ?? 0) * 1000) / 10));
  const resultTime = now.toLocaleTimeString("th-TH-u-ca-buddhist-nu-latn", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
  const dateText = now.toLocaleDateString("th-TH-u-ca-buddhist-nu-latn", {
    weekday: "long",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  const success = result?.result === "ok";
  const schoolName = t("brand.school_name") || "โรงเรียนของเรา";
  const welcomeSetting = t("kiosk.welcome");
  const welcomePrefix =
    welcomeSetting === "ยินดีต้อนรับกลับโรงเรียน!" || welcomeSetting === "ยินดีต้อนรับกลับโรงเรียน"
      ? "ยินดีต้อนรับเข้าสู่"
      : welcomeSetting || "ยินดีต้อนรับเข้าสู่";
  const welcomeText = welcomePrefix.includes("{school}")
    ? welcomePrefix.replaceAll("{school}", schoolName)
    : `${welcomePrefix}${schoolName}`;
  const todayLabel = t("kiosk.today_label") === "เข้าเรียนวันนี้" ? "วันนี้" : t("kiosk.today_label");
  const subtitleRaw = t("kiosk.subtitle");
  const subtitle =
    subtitleRaw === "ยืนให้ใบหน้าอยู่ในกรอบทีละคน" || subtitleRaw === "กรุณามองกล้องในกรอบวงรี"
      ? "กรุณายืนให้ใบหน้าตรงกับกรอบใบหน้าบนหน้าจอ"
      : subtitleRaw;

  // Resting screen: after the configured quiet period, or once the scan
  // windows close, or when the power plan blanks the screen. The camera and
  // the scan loop keep running underneath, so the board disappears again as
  // soon as a face appears.
  const checkinOnly = Boolean(todayStats?.checkin_only);
  const idleMinutes = Number(todayStats?.idle_stats_minutes ?? 0);
  const idleRest = idleMinutes > 0 && now.getTime() - lastActivity >= idleMinutes * 60_000;
  const showSaver =
    (todayStats?.screensaver_mode ?? "stats") === "stats" &&
    Boolean(todayStats?.windows_closed || powerInfo?.screen_off || idleRest);
  const saverGroups = [
    { label: "นักเรียน", total: todayStats?.total_students ?? 0, present: todayStats?.students_present ?? 0, absent: todayStats?.absent_students ?? 0 },
    { label: "บุคลากร", total: todayStats?.total_staff ?? 0, present: todayStats?.staff_present ?? 0, absent: todayStats?.absent_staff ?? 0 },
  ];
  const activeMedia = broadcastMedia[mediaIndex % Math.max(1, broadcastMedia.length)];

  return (
    <main className="kiosk-screen flex h-screen w-screen flex-col overflow-hidden bg-background font-sans">
      <header className="kiosk-header z-20 grid min-h-20 shrink-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-4 border-b bg-card/95 px-5 py-3 shadow-sm backdrop-blur md:px-8">
        <div className="flex min-w-0 items-center gap-3">
          {logo ? (
            <img src={logo} alt={t("brand.name")} className="size-12 shrink-0 rounded-xl border bg-card object-contain p-1" />
          ) : (
            <div className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-panel">
              <Sparkles className="size-6" />
            </div>
          )}
          <div className="min-w-0">
            <h1 className="truncate font-display text-lg font-bold text-foreground md:text-xl">{t("brand.school_name")}</h1>
            <p className="truncate text-xs font-medium text-muted-foreground">{t("kiosk.title")}</p>
          </div>
        </div>

        <div className="kiosk-today hidden items-center gap-3 rounded-full border bg-muted/70 px-5 py-2 text-sm font-semibold md:flex">
          <span className="size-2 animate-pulse rounded-full bg-success" />
          <span>{todayLabel}</span>
          <span>· นักเรียน</span>
          <strong className="text-primary">{todayStats?.students_present ?? 0}</strong>
          <span>คน · บุคลากร</span>
          <strong className="text-primary">{todayStats?.staff_present ?? 0}</strong>
          <span>คน</span>
          {visitorMode && (
            <>
              <span>· ผู้มาเยือน</span>
              <strong className="text-primary">{todayStats?.visitors_present ?? 0}</strong>
              <span>คน</span>
            </>
          )}
        </div>

        <div className="kiosk-clock flex shrink-0 items-center gap-3">
          <div className="hidden items-center gap-2 text-primary sm:flex">
            <Users className="size-5" />
            <Clock3 className="size-5" />
          </div>
          {display.show_clock && (
            <div className="border-l pl-3 text-right">
              <p className="font-display text-xl font-bold tabular-nums text-foreground md:text-2xl">{resultTime}</p>
              <p className="text-[10px] font-medium text-muted-foreground md:text-xs">{dateText}</p>
            </div>
          )}
          <Button variant="ghost" size="icon" onClick={() => setShowConfig((v) => !v)} title="ตั้งค่าเครื่อง">
            <Settings2 className="size-4" />
          </Button>
        </div>
      </header>

      {showConfig && (
        <div className="z-30 flex shrink-0 items-end gap-2 border-b bg-card p-3">
          <div className="flex-1">
            <Label>ที่อยู่โปรแกรมบนเครื่องนี้</Label>
            <Input value={agentUrl} onChange={(e) => { setAgentUrl(e.target.value); localStorage.setItem(AGENT_KEY, e.target.value); }} />
          </div>
          <div className="flex-1">
            <Label>กล้อง IP / RTSP (เว้นว่าง = เว็บแคม)</Label>
            <Input value={ipCamInput} placeholder="rtsp://user:pass@192.168.1.64:554/stream1" onChange={(e) => setIpCamInput(e.target.value)} />
          </div>
          <Button variant="secondary" onClick={saveIpCamera}>ใช้กล้องนี้</Button>
          <Link to="/admin"><Button variant="secondary">หลังบ้าน</Button></Link>
        </div>
      )}

      <section className="kiosk-layout grid min-h-0 flex-1 grid-cols-1 overflow-auto bg-muted/40 lg:grid-cols-[3fr_2fr] lg:overflow-hidden">
        <div className="kiosk-camera relative min-h-[52vh] overflow-hidden bg-camera [container-type:size] lg:min-h-0">
          <video
            ref={videoRef}
            autoPlay
            muted
            playsInline
            className="absolute left-1/2 top-1/2 object-cover"
            style={{
              width: Math.abs(display.rotate) % 180 !== 0 ? "100cqh" : "100%",
              height: Math.abs(display.rotate) % 180 !== 0 ? "100cqw" : "100%",
              transform: `translate(-50%, -50%) rotate(${display.rotate}deg)${display.mirror ? " scaleX(-1)" : ""}`,
            }}
          />
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-b from-camera/55 via-transparent to-camera/55" />

          <div className="absolute left-5 top-5 flex items-center gap-2 rounded-full bg-camera/75 px-3 py-1.5 text-xs font-bold text-camera-foreground backdrop-blur">
            <span className="size-2 animate-pulse rounded-full bg-destructive" /> {t("kiosk.live_label")}
          </div>

          {liveDetection && !result ? (
            <FaceBoxOverlay boxes={[liveDetection.box]} frame={liveDetection.frame} mirrored={display.mirror} landmarks={liveDetection.landmarks} tech tone={guide === "multiple_faces" ? "bad" : "ok"} label={`${t("kiosk.guide_scanning")} ${scanPercent}%`} />
          ) : (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <div className={`relative h-[min(80cqh,92cqw)] w-[min(80cqh,92cqw)] rounded-3xl border ${guideColor} ${guide === "scanning" ? "animate-glow-pulse" : ""}`}>
                <span className="absolute -left-1 -top-1 size-12 rounded-tl-2xl border-l-4 border-t-4 border-current" />
                <span className="absolute -right-1 -top-1 size-12 rounded-tr-2xl border-r-4 border-t-4 border-current" />
                <span className="absolute -bottom-1 -left-1 size-12 rounded-bl-2xl border-b-4 border-l-4 border-current" />
                <span className="absolute -bottom-1 -right-1 size-12 rounded-br-2xl border-b-4 border-r-4 border-current" />
              </div>
            </div>
          )}

          <div className="absolute bottom-5 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-xl border border-camera-foreground/15 bg-camera/75 px-5 py-2 text-center text-[clamp(0.7rem,1.5vw,0.875rem)] font-medium text-camera-foreground backdrop-blur">
            {agentOnline === false ? "กรุณาเปิดโปรแกรม FaceGate" : guide === "multiple_faces" ? (guideHint || t("kiosk.guide_multiple")) : guide === "no_face" ? (guideHint || t("kiosk.guide_no_face")) : status === "scanning" ? t("kiosk.guide_scanning") : t("kiosk.guide_idle")}
          </div>

          {camError && <div className="absolute inset-0 flex items-center justify-center bg-camera p-6 text-center text-destructive-foreground">{camError}</div>}
        </div>

        <aside className="kiosk-side flex min-h-[40vh] flex-col overflow-hidden border-l bg-card p-5 md:p-7 lg:min-h-0">
          {result ? (
            <div className="kiosk-result animate-rise h-full">
              <div className="flex items-center gap-3">
                <div className={`flex size-12 items-center justify-center rounded-2xl ${success ? "bg-success/10 text-success" : "bg-destructive/10 text-destructive"}`}>
                  {success ? <Sparkles className="size-6" /> : <XCircle className="size-6" />}
                </div>
                <h2 className="font-display text-2xl font-extrabold">{success ? welcomeText : result.message}</h2>
              </div>
              <div className="kiosk-profile my-6 flex flex-col items-center text-center">
                <div className="relative">
                  {result.avatar_url ? <img src={result.avatar_url} alt={result.student?.full_name ?? "ผู้สแกน"} className="size-36 rounded-full border-8 border-background object-cover shadow-panel" /> : <div className="flex size-36 items-center justify-center rounded-full bg-muted"><User className="size-12 text-muted-foreground" /></div>}
                  <span className={`absolute bottom-1 right-1 flex size-10 items-center justify-center rounded-full border-4 border-card ${success ? "bg-success text-success-foreground" : "bg-destructive text-destructive-foreground"}`}>
                    {success ? <CheckCircle2 className="size-6" /> : <XCircle className="size-6" />}
                  </span>
                </div>
                <h3 className="mt-5 font-display text-2xl font-extrabold">{result.student?.full_name ?? result.message}</h3>
                {result.student && <p className="mt-1 font-semibold text-primary">{personRole(result.student)}</p>}
              </div>
              <div className="grid grid-cols-2 gap-3">
                <InfoTile label={t("kiosk.class_label")} value={result.student?.class_room || result.student?.department || "—"} />
                <InfoTile label={t("kiosk.id_label")} value={result.student?.student_code || "—"} />
              </div>
              <div className="mt-auto space-y-3 border-t pt-5">
                <div className="flex items-center justify-between rounded-xl bg-muted p-4"><span className="text-sm font-semibold text-muted-foreground">{t("kiosk.time_label")}</span><strong className="font-display text-xl tabular-nums text-primary">{resultTime} น.</strong></div>
                <div className={`flex items-center justify-center gap-3 rounded-2xl p-4 text-lg font-bold ${success ? "bg-success text-success-foreground" : "bg-destructive text-destructive-foreground"}`}>
                  {success ? <CheckCircle2 className="size-6" /> : <XCircle className="size-6" />}
                  {success ? t("kiosk.success_label") : result.message}
                </div>
                <p className="text-center text-xs text-muted-foreground">{t("kiosk.next_person")}ในอีก {countdown} วินาที</p>
              </div>
            </div>
          ) : (
            <div className="kiosk-waiting flex h-full min-h-0 flex-col">
              <div className="kiosk-ready rounded-2xl bg-primary p-5 text-primary-foreground">
                <p className="text-xs font-semibold opacity-75">FACEGATE READY</p>
                <h2 className="mt-1 whitespace-nowrap font-display text-[clamp(0.8rem,1.7vw,1.3rem)] font-bold">{subtitle}</h2>
                <p className="mt-2 text-sm opacity-80">{agentOnline === true ? `ระบบพร้อม • ลงทะเบียนแล้ว ${knownFaces ?? 0} ใบหน้า` : "กำลังเชื่อมต่อระบบประมวลผล"}</p>
              </div>
              <div className={`kiosk-waiting-content mt-4 min-h-0 flex-1 ${visitorMode ? "has-visitor" : ""}`}>
                {visitorMode && (
                  <div className="kiosk-visitor rounded-2xl border-2 border-primary/30 bg-card p-4 text-center">
                    <p className="font-display text-base font-bold text-primary">ผู้มาเยือน / บุคลากรภายนอก</p>
                    <p className="mt-1 text-xs text-muted-foreground">สแกน QR code นี้เพื่อลงทะเบียนเข้าโรงเรียน</p>
                    {visitorQr ? (
                      <img src={visitorQr} alt="QR code ลงทะเบียนผู้มาเยือน" className="mx-auto mt-3 w-40 rounded-xl border bg-white p-2" />
                    ) : (
                      <div className="mx-auto mt-3 flex size-40 items-center justify-center rounded-xl border bg-muted text-xs text-muted-foreground">กำลังสร้าง QR…</div>
                    )}
                    <p className="mt-2 text-xs text-muted-foreground">กรอกข้อมูลและถ่ายภาพใบหน้า แล้วมาสแกนที่ตู้นี้ • วันนี้เข้าแล้ว {todayStats?.visitors_present ?? 0} คน</p>
                  </div>
                )}
                <div className="kiosk-recent flex min-h-0 flex-1 flex-col">
                  <div className="flex items-center justify-between"><h3 className="font-display text-lg font-bold">สแกนเข้าล่าสุด</h3><span className="text-xs text-muted-foreground">{recent.length} รายการ</span></div>
                  <div className="mt-3 min-h-0 flex-1 space-y-2 overflow-y-auto">
                    {recent.length === 0 ? <p className="rounded-xl border border-dashed p-6 text-center text-sm text-muted-foreground">ยังไม่มีรายการสแกน</p> : recent.map((item) => (
                      <div key={item.id} className="flex items-center gap-3 rounded-xl border p-2">
                        {item.avatarUrl ? <img src={item.avatarUrl} alt={item.name} className="size-11 rounded-lg object-cover" /> : <div className="flex size-11 items-center justify-center rounded-lg bg-muted"><User className="size-4" /></div>}
                        <div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold">{item.name}</p><p className="truncate text-xs text-muted-foreground">{item.role || item.detail}</p></div>
                        <div className="text-right text-xs"><strong className="text-primary">{item.direction === "in" ? "เข้า" : "ออก"}</strong><p className="text-muted-foreground">{item.time}</p></div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}
        </aside>
      </section>

      {display.news_enabled && display.news_text.trim() !== "" && <NewsMarquee text={display.news_text.trim()} />}

      {!booted && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-background p-6">
          <div className="w-full max-w-md rounded-2xl border bg-card p-8 text-center shadow-panel">
            <Loader2 className="mx-auto size-9 animate-spin text-primary" />
            <h2 className="mt-4 font-display text-xl font-bold">กำลังเตรียม {t("kiosk.title")}</h2>
            <p className="mt-2 text-sm text-muted-foreground">{agentMessage || "กำลังเปิดกล้อง ระบบประมวลผล และเสียงประกาศ"}</p>
            {display.voice_enabled && !voiceOn && <Button className="mt-5 w-full" onClick={enableVoice}><Volume2 className="size-4" /> เปิดเสียงและเริ่มใช้งาน</Button>}
            {agentOnline !== true && agentWaitSeconds >= 8 && <div className="mt-5 space-y-2"><p className="text-sm text-destructive">ตัวประมวลผลใบหน้ายังไม่พร้อม</p>{agentDetail && <pre className="max-h-28 overflow-auto text-left text-xs text-muted-foreground whitespace-pre-wrap">{agentDetail}</pre>}<div className="flex gap-2"><Button className="flex-1" onClick={() => void restartDesktopAgent()}>ลองเปิดใหม่</Button><Button className="flex-1" variant="secondary" onClick={() => void openDesktopSettings()}>ตรวจการตั้งค่า</Button><Button variant="outline" size="icon" onClick={() => void openAgentLog()} title="ดูบันทึกปัญหา"><Settings2 className="size-4" /></Button></div></div>}
          </div>
        </div>
      )}

      {showSaver && (
        <div role="button" tabIndex={0} className="fixed inset-0 z-[75] grid bg-camera text-camera-foreground lg:grid-cols-[1.35fr_1fr]" onClick={() => { bumpActivity(); if (powerInfo?.screen_off) void sendPowerCommand("screen_on"); }} onKeyDown={bumpActivity}>
          <div className="relative min-h-[38vh] overflow-hidden bg-black">
            {activeMedia ? activeMedia.media_type === "video" ? <video key={activeMedia.id} src={activeMedia.url} autoPlay muted={(activeMedia.volume ?? 30) <= 0} loop={broadcastMedia.length <= 1} playsInline className="absolute inset-0 h-full w-full object-contain" ref={(el) => { if (el) { el.volume = Math.min(Math.max(activeMedia.volume ?? 30, 0), 100) / 100; el.play().catch(() => { el.muted = true; el.play().catch(() => {}); }); } }} onEnded={() => { if (broadcastMedia.length > 1) setMediaIndex((value) => (value + 1) % broadcastMedia.length); }} /> : <img key={activeMedia.id} src={activeMedia.url} alt="สื่อประชาสัมพันธ์" className="absolute inset-0 h-full w-full object-contain" /> : (
              <div className="flex h-full flex-col items-center justify-center gap-6 p-10 text-center">
                {logo ? (
                  <img src={logo} alt="" className="size-28 rounded-3xl border border-camera-foreground/10 bg-card object-contain p-3 shadow-panel" />
                ) : (
                  <span className="grid size-28 place-items-center rounded-3xl bg-primary text-primary-foreground shadow-panel">
                    <Sparkles className="size-12" />
                  </span>
                )}
                <p className="font-display text-4xl font-bold">{todayStats?.school_name || t("brand.name")}</p>
              </div>
            )}
          </div>
          <div className="flex min-h-0 flex-col justify-center gap-5 overflow-auto p-6 md:p-10">
            <div className="flex items-center gap-4">
              {logo ? (
                <img src={logo} alt="" className="size-16 shrink-0 rounded-2xl border border-camera-foreground/10 bg-card object-contain p-2 shadow-panel" />
              ) : (
                <span className="grid size-16 shrink-0 place-items-center rounded-2xl bg-primary text-primary-foreground shadow-panel">
                  <Sparkles className="size-7" />
                </span>
              )}
              <div className="min-w-0">
                <p className="text-xs font-semibold tracking-[0.18em] uppercase opacity-60">สรุปการมาโรงเรียนวันนี้</p>
                <h2 className="truncate font-display text-3xl font-bold">{todayStats?.school_name || t("brand.name")}</h2>
                <p className="text-sm opacity-60">{dateText} · {resultTime} น.</p>
              </div>
            </div>
            {saverGroups.map((group) => (
              <section key={group.label} className="border-t border-camera-foreground/15 pt-4">
                <div className="flex items-end justify-between">
                  <h3 className="font-display text-xl font-bold">{group.label}</h3>
                  <p className="text-sm opacity-60">ในระบบ {group.total} คน</p>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-3">
                  <div className="rounded-2xl bg-camera-foreground/10 p-4">
                    <p className="text-xs font-semibold uppercase tracking-wide opacity-65">มาวันนี้</p>
                    <strong className="mt-1 block font-display text-5xl tabular-nums text-success">{group.present}</strong>
                  </div>
                  <div className="rounded-2xl bg-camera-foreground/10 p-4">
                    <p className="text-xs font-semibold uppercase tracking-wide opacity-65">ขาด</p>
                    <strong className="mt-1 block font-display text-5xl tabular-nums">{group.absent}</strong>
                  </div>
                </div>
              </section>
            ))}
            <p className="text-sm opacity-60">กล้องพร้อมสแกนตลอดเวลา — เดินเข้ากรอบเพื่อสแกนได้ทันที</p>
          </div>
        </div>
      )}

      {powerInfo?.pending && <div role="dialog" aria-modal="true" className="fixed inset-0 z-[80] flex items-center justify-center bg-camera/80 p-4 backdrop-blur"><div className="w-full max-w-md rounded-2xl bg-card p-8 text-center shadow-panel"><p className="text-xl font-semibold">{powerInfo.pending.action === "sleep" ? "กำลังจะพักเครื่อง" : "กำลังจะปิดเครื่อง"}</p><p className="mt-2 text-5xl font-bold text-primary">{powerCountdown}</p><Button className="mt-5 w-full" onClick={() => void sendPowerCommand("cancel")}>ยังใช้งานอยู่ — ยกเลิก</Button></div></div>}
    </main>
  );
}

function InfoTile({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border bg-muted/50 p-4">
      <span className="text-xs font-semibold text-muted-foreground">{label}</span>
      <p className="mt-1 truncate font-display text-lg font-bold text-foreground">{value}</p>
    </div>
  );
}

/**
 * Scrolling news bar. The track slides -50%, so it renders two identical
 * halves; each half repeats the text enough times to fill the bar, which
 * prevents a short message from appearing twice on screen at once.
 */
function NewsMarquee({ text }: { text: string }) {
  const barRef = useRef<HTMLDivElement>(null);
  const itemRef = useRef<HTMLSpanElement>(null);
  const [copies, setCopies] = useState(1);

  useEffect(() => {
    const measure = () => {
      const bar = barRef.current;
      const item = itemRef.current;
      if (!bar || !item) return;
      const itemWidth = item.getBoundingClientRect().width;
      const barWidth = bar.getBoundingClientRect().width;
      if (itemWidth <= 0 || barWidth <= 0) return;
      // One half must be at least as wide as the bar for a seamless -50% loop.
      setCopies(Math.max(1, Math.ceil(barWidth / itemWidth) + 1));
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [text]);

  const half = (
    <>
      {Array.from({ length: copies }).map((_, i) => (
        <span key={i} ref={i === 0 ? itemRef : undefined} className="flex items-center gap-16">
          <span>{text}</span>
          <span aria-hidden="true" className="text-muted-foreground">•</span>
        </span>
      ))}
    </>
  );

  return (
    <footer
      ref={barRef}
      className="mt-3 shrink-0 overflow-hidden rounded-full border bg-card/80 px-5 py-2 shadow-panel backdrop-blur"
    >
      <div className="facegate-marquee flex w-max gap-16 whitespace-nowrap text-sm font-medium">
        {half}
        <span aria-hidden="true" className="flex gap-16">{half}</span>
      </div>
    </footer>
  );
}
