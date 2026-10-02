"""
FaceGate local agent
--------------------
Runs on the kiosk PC (Intel Atom + webcam) next to the browser kiosk page.

Responsibilities
1. Sync students, settings and face embeddings from the cloud.
2. Compute ArcFace embeddings (InsightFace buffalo_l) for photos registered in
   the admin site, and upload them back.
3. Receive a webcam frame from the browser, match it against known embeddings,
   run a simple anti-spoof (liveness) check, and record attendance in the cloud.

Start with:  python agent.py
"""

import base64
import io
from datetime import datetime, timezone
import json
import os
import platform
import threading
import time
from typing import Any

import cv2
import numpy as np
import requests
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import clock
import door
import power
from face_engine import Face, FaceEngine
from pydantic import BaseModel

# Standalone build: everything (database, admin pages, kiosk screen) lives on
# this PC, so the "cloud" the agent talks to is its own local API.
#
# LAN mode adds a second role: one PC keeps the data (the hub, FACEGATE_STANDALONE=1)
# and extra kiosks run as satellites (FACEGATE_HUB_URL=http://<hub-ip>:8899) that
# scan with their own camera but read and write the hub's database.
STANDALONE = os.environ.get("FACEGATE_STANDALONE", "") in ("1", "true", "on", "yes")
PORT_ENV = int(os.environ.get("FACEGATE_PORT", "8899"))


def _hub_url() -> str:
    raw = os.environ.get("FACEGATE_HUB_URL", "").strip().rstrip("/")
    if not raw:
        return ""
    if not raw.startswith("http"):
        raw = f"http://{raw}"
    if not raw.endswith("/local"):
        raw = f"{raw}/local"
    return raw


HUB_URL = _hub_url()
SATELLITE = bool(HUB_URL)
if SATELLITE:
    STANDALONE = False
CLOUD_URL = (
    HUB_URL
    if SATELLITE
    else f"http://127.0.0.1:{PORT_ENV}/local"
    if STANDALONE
    else os.environ.get("FACEGATE_CLOUD_URL", "https://connextedscan.lovable.app")
)
DEVICE_KEY = os.environ.get("FACEGATE_DEVICE_KEY", "local") if STANDALONE else os.environ.get("FACEGATE_DEVICE_KEY", "")
SYNC_SECONDS = int(os.environ.get("FACEGATE_SYNC_SECONDS", "30"))
PORT = int(os.environ.get("FACEGATE_PORT", "8899"))
AGENT_VERSION = "1.6.0"


def default_cache_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.join(
        os.path.expanduser("~"), ".local", "share"
    )
    return os.path.join(base, "FaceGate", "cache")


CACHE_DIR = os.environ.get("FACEGATE_CACHE_DIR", default_cache_dir())
IMAGE_DIR = os.path.join(CACHE_DIR, "images")
FACES_FILE = os.path.join(CACHE_DIR, "faces.json")
STUDENTS_FILE = os.path.join(CACHE_DIR, "students.json")
SETTINGS_FILE = os.path.join(CACHE_DIR, "settings.json")
OUTBOX_FILE = os.path.join(CACHE_DIR, "outbox.jsonl")

os.makedirs(IMAGE_DIR, exist_ok=True)

HEADERS = {"x-device-key": DEVICE_KEY, "content-type": "application/json"}

app = FastAPI(title="FaceGate Agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if STANDALONE:
    import local_api
    import local_ui
    from fastapi.responses import HTMLResponse, RedirectResponse

    app.include_router(local_api.router, prefix="/local")

    @app.get("/kiosk")
    def kiosk_screen():  # offline kiosk screen
        return HTMLResponse(local_ui.KIOSK_HTML)

    @app.get("/admin")
    def admin_screen():  # offline admin pages
        return HTMLResponse(local_ui.ADMIN_HTML)

    @app.get("/visit")
    def visit_screen():  # visitor self-registration (opened from the kiosk QR code)
        return HTMLResponse(local_ui.VISIT_HTML)

    @app.get("/setup")
    def setup_screen():  # first-run wizard: license, school, admin, camera, door
        import local_setup_ui

        return HTMLResponse(local_setup_ui.SETUP_HTML)

    @app.get("/")
    def home_screen():
        import localdb

        if not localdb.kv_get("setup_done", False) and not localdb.admin_configured():
            return RedirectResponse("/setup")
        return RedirectResponse("/kiosk")


if SATELLITE:
    # A satellite kiosk has no database of its own: it shows the same offline
    # kiosk screen and forwards every data request to the hub PC on the LAN.
    import local_ui
    from fastapi import Request as _Request
    from fastapi.responses import HTMLResponse, RedirectResponse, Response as _Response

    @app.get("/kiosk")
    def kiosk_screen_satellite():
        return HTMLResponse(local_ui.KIOSK_HTML)

    @app.get("/visit")
    def visit_screen_satellite():
        return HTMLResponse(local_ui.VISIT_HTML)

    @app.get("/")
    def home_screen_satellite():
        return RedirectResponse("/kiosk")

    @app.api_route("/local/{path:path}", methods=["GET", "POST", "DELETE"])
    async def hub_proxy(path: str, request: _Request):
        from starlette.concurrency import run_in_threadpool

        body = await request.body() if request.method != "GET" else None

        def call():
            return requests.request(
                request.method,
                f"{HUB_URL}/{path}",
                headers={"x-device-key": DEVICE_KEY,
                         "content-type": request.headers.get("content-type", "application/json")},
                params=dict(request.query_params),
                data=body,
                timeout=30,
            )

        try:
            res = await run_in_threadpool(call)
        except Exception as exc:  # noqa: BLE001
            return _Response(
                content=json.dumps({"detail": f"ติดต่อเครื่องแม่ไม่ได้: {exc}"}, ensure_ascii=False),
                status_code=503,
                media_type="application/json",
            )
        return _Response(
            content=res.content,
            status_code=res.status_code,
            media_type=res.headers.get("content-type"),
        )


# ArcFace. det_size kept small so an Intel Atom can keep up.
# The models are loaded in the background so the kiosk page can connect to the
# program straight away instead of waiting for onnxruntime to warm up.
_engine: FaceEngine | None = None
_engine_lock = threading.Lock()


def get_engine() -> FaceEngine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = FaceEngine(det_size=(320, 320))
        return _engine


class _LazyEngine:
    """Loads the real engine on first use."""

    def __getattr__(self, name: str) -> Any:
        return getattr(get_engine(), name)


face_app = _LazyEngine()

state: dict[str, Any] = {
    "faces": {},  # face_id -> {student_id, embedding, geometry, version}
    "matrix": np.zeros((0, 512), dtype=np.float32),  # normalised embeddings
    "owners": [],  # student_id per row
    "geoms": [],  # landmark geometry per row
    "students": {},
    "settings": {},
    "last_sync": None,
    "last_activity": time.time(),
    "power": {},
    "camera_ok": None,
}
lock = threading.Lock()
outbox_lock = threading.Lock()


# --- Local cache -----------------------------------------------------------
def write_json_atomic(path: str, payload: Any) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    os.replace(tmp, path)


def read_json(path: str, fallback: Any) -> Any:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return fallback


def rebuild_matrix_locked() -> None:
    """Rebuild the search matrix from state['faces']. Caller holds the lock."""
    rows, owners, geoms = [], [], []
    for face in state["faces"].values():
        vec = np.array(face.get("embedding") or [], dtype=np.float32)
        if vec.size == 512 and np.all(np.isfinite(vec)) and np.linalg.norm(vec) > 0 and face.get("student_id") in state["students"]:
            rows.append(normalise(vec))
            owners.append(face["student_id"])
            geoms.append(face.get("geometry") or None)
    state["matrix"] = np.vstack(rows) if rows else np.zeros((0, 512), dtype=np.float32)
    state["owners"] = owners
    state["geoms"] = geoms


def save_cache() -> None:
    with lock:
        faces = dict(state["faces"])
        students = list(state["students"].values())
        settings = dict(state["settings"])
    try:
        write_json_atomic(FACES_FILE, faces)
        write_json_atomic(STUDENTS_FILE, students)
        write_json_atomic(SETTINGS_FILE, settings)
    except Exception as exc:  # noqa: BLE001
        print(f"[agent] cache write failed: {exc}")


def load_cache() -> None:
    faces = read_json(FACES_FILE, {}) or {}
    students = read_json(STUDENTS_FILE, []) or []
    settings = read_json(SETTINGS_FILE, {}) or {}
    with lock:
        state["faces"] = {k: v for k, v in faces.items() if isinstance(v, dict) and v.get("source") != "auto"}
        state["students"] = {s["id"]: s for s in students if isinstance(s, dict)}
        state["settings"] = settings
        rebuild_matrix_locked()
    print(f"[agent] loaded {len(faces)} cached faces from {CACHE_DIR}")


def prune_images(valid_ids: set[str]) -> None:
    try:
        for name in os.listdir(IMAGE_DIR):
            if os.path.splitext(name)[0] not in valid_ids:
                os.remove(os.path.join(IMAGE_DIR, name))
    except Exception:  # noqa: BLE001
        pass


def cache_image(face_id: str, data: bytes) -> None:
    try:
        tmp = os.path.join(IMAGE_DIR, f"{face_id}.tmp")
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, os.path.join(IMAGE_DIR, f"{face_id}.jpg"))
    except Exception:  # noqa: BLE001
        pass


def cached_image(face_id: str) -> bytes | None:
    path = os.path.join(IMAGE_DIR, f"{face_id}.jpg")
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except Exception:  # noqa: BLE001
        return None


# --- Offline outbox --------------------------------------------------------
def outbox_count() -> int:
    with outbox_lock:
        try:
            with open(OUTBOX_FILE, encoding="utf-8") as fh:
                return sum(1 for line in fh if line.strip())
        except Exception:  # noqa: BLE001
            return 0


def outbox_append(payload: dict) -> None:
    with outbox_lock:
        try:
            with open(OUTBOX_FILE, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] outbox write failed: {exc}")


def outbox_flush() -> None:
    with outbox_lock:
        try:
            with open(OUTBOX_FILE, encoding="utf-8") as fh:
                lines = [line for line in fh if line.strip()]
        except Exception:  # noqa: BLE001
            return
        if not lines:
            return
        remaining: list[str] = []
        for line in lines:
            try:
                requests.post(
                    f"{CLOUD_URL}/api/public/kiosk/attendance",
                    headers=HEADERS,
                    data=line.encode("utf-8"),
                    timeout=20,
                ).raise_for_status()
            except Exception:  # noqa: BLE001
                remaining.append(line)
        try:
            if remaining:
                with open(f"{OUTBOX_FILE}.tmp", "w", encoding="utf-8") as fh:
                    fh.writelines(remaining)
                os.replace(f"{OUTBOX_FILE}.tmp", OUTBOX_FILE)
            else:
                os.remove(OUTBOX_FILE)
        except Exception:  # noqa: BLE001
            pass


def outbox_loop() -> None:
    while True:
        try:
            outbox_flush()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(30)



def normalise(vec: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vec)
    return vec / norm if norm else vec


# --- Facial geometry -------------------------------------------------------
# ArcFace gives 5 landmarks: left eye, right eye, nose, left mouth, right mouth.
# We turn them into scale-invariant ratios (every distance divided by the
# eye-to-eye distance), which describe the individual layout of the face:
# how far the nose sits from each eye, mouth width, nose-to-mouth distance and
# so on. This is used as a second opinion on top of the ArcFace embedding.
GEOMETRY_KEYS = [
    "nose_left_eye",
    "nose_right_eye",
    "nose_eye_mid",
    "mouth_width",
    "nose_mouth_mid",
    "eye_mid_mouth_mid",
    "left_eye_mouth_left",
    "right_eye_mouth_right",
    "face_width",
    "face_height",
    "eye_asymmetry",
]


def geometry_features(face) -> dict[str, float] | None:
    kps = getattr(face, "kps", None)
    if kps is None or len(kps) < 5:
        return None
    pts = np.array(kps, dtype=np.float32)
    left_eye, right_eye, nose, mouth_l, mouth_r = pts[0], pts[1], pts[2], pts[3], pts[4]
    eye_dist = float(np.linalg.norm(right_eye - left_eye))
    if eye_dist < 1e-3:
        return None

    eye_mid = (left_eye + right_eye) / 2.0
    mouth_mid = (mouth_l + mouth_r) / 2.0
    x1, y1, x2, y2 = [float(v) for v in face.bbox]

    d = lambda a, b: float(np.linalg.norm(a - b)) / eye_dist  # noqa: E731
    nose_l = d(nose, left_eye)
    nose_r = d(nose, right_eye)

    feats = {
        "nose_left_eye": nose_l,
        "nose_right_eye": nose_r,
        "nose_eye_mid": d(nose, eye_mid),
        "mouth_width": d(mouth_l, mouth_r),
        "nose_mouth_mid": d(nose, mouth_mid),
        "eye_mid_mouth_mid": d(eye_mid, mouth_mid),
        "left_eye_mouth_left": d(left_eye, mouth_l),
        "right_eye_mouth_right": d(right_eye, mouth_r),
        "face_width": (x2 - x1) / eye_dist,
        "face_height": (y2 - y1) / eye_dist,
        "eye_asymmetry": abs(nose_l - nose_r) / max(nose_l + nose_r, 1e-3),
    }
    return {k: round(float(v), 5) for k, v in feats.items()}


def geometry_similarity(a: dict | None, b: dict | None) -> float | None:
    """1.0 = identical proportions. Relative difference, averaged."""
    if not a or not b:
        return None
    diffs = []
    for key in GEOMETRY_KEYS:
        av, bv = a.get(key), b.get(key)
        if av is None or bv is None:
            continue
        denom = abs(av) + abs(bv)
        if denom < 1e-6:
            continue
        diffs.append(abs(av - bv) / denom)
    if not diffs:
        return None
    return float(max(0.0, 1.0 - 2.0 * (sum(diffs) / len(diffs))))


# Size of the on-screen oval guide, as a share of the camera picture.
# Faces outside this oval belong to people walking past, not to the person
# being scanned, so they are ignored.
GUIDE_RX = 0.46
GUIDE_RY = 0.52
# Anyone whose face reaches within this much of the oval counts as crowding it.
GUIDE_MARGIN = 1.25


_confirm: dict[str, dict] = {}
_confirm_lock = threading.Lock()


def reset_confirmation(camera: str) -> None:
    with _confirm_lock:
        _confirm.pop(camera, None)


def confirm_face(camera: str, student_id: str, query: np.ndarray) -> bool:
    """Count matching observations independently for each physical camera."""
    now_t = time.time()
    with _confirm_lock:
        previous = _confirm.get(camera, {})
        prior_query = previous.get("query")
        same_face = (
            isinstance(prior_query, np.ndarray)
            and prior_query.shape == query.shape
            and float(prior_query @ query) >= 0.65
        )
        if previous.get("id") != student_id or not same_face or now_t - float(previous.get("t") or 0) > 3.0:
            count = 1
        else:
            count = int(previous.get("count") or 0) + 1
        if count >= 3:
            _confirm.pop(camera, None)
            return True
        _confirm[camera] = {"id": student_id, "t": now_t, "count": count, "query": query.copy()}
        return False


def confirmation_pending(camera: str) -> bool:
    with _confirm_lock:
        return camera in _confirm


def inside_guide_margin(dets, i: int, cx: float, cy: float, rx: float, ry: float) -> bool:
    fx = (float(dets[i, 0]) + float(dets[i, 2])) / 2.0
    fy = (float(dets[i, 1]) + float(dets[i, 3])) / 2.0
    return ((fx - cx) / (rx * GUIDE_MARGIN)) ** 2 + ((fy - cy) / (ry * GUIDE_MARGIN)) ** 2 <= 1.0



def embed_image(bgr: np.ndarray):
    # Never silently enroll the largest person in a group photo as somebody else.
    with lock:
        det_min = float(state["settings"].get("detector_min_score") or 0.5)
    dets, kpss = face_app.detect(bgr, det_thresh=max(0.5, det_min))
    if dets.shape[0] != 1:
        return None
    return Face(bbox=dets[0, :4], kps=kpss[0], det_score=float(dets[0, 4]),
                normed_embedding=face_app.embed(bgr, kpss[0]))


def laplacian_sharpness(bgr: np.ndarray) -> float:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def looks_like_a_real_person(bgr: np.ndarray, face) -> bool:
    """Cheap anti-spoof: printed photos / phone screens are flat and blurry."""
    x1, y1, x2, y2 = [int(v) for v in face.bbox]
    crop = bgr[max(y1, 0):y2, max(x1, 0):x2]
    if crop.size == 0:
        return False
    sharpness = laplacian_sharpness(crop)
    colour_spread = float(np.std(crop.reshape(-1, 3), axis=0).mean())
    return sharpness > 45 and colour_spread > 18


def crop_face_jpeg(bgr: np.ndarray, face, margin: float = 0.35) -> str | None:
    """JPEG (base64) of the scanned face, kept as evidence in the cloud."""
    x1, y1, x2, y2 = [int(v) for v in face.bbox]
    w, h = x2 - x1, y2 - y1
    mx, my = int(w * margin), int(h * margin)
    crop = bgr[max(y1 - my, 0): y2 + my, max(x1 - mx, 0): x2 + mx]
    if crop.size == 0:
        return None
    if crop.shape[0] > 480:
        scale = 480 / crop.shape[0]
        crop = cv2.resize(crop, (int(crop.shape[1] * scale), 480))
    ok, buf = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    return base64.b64encode(buf).decode() if ok else None


def device_health() -> dict:
    """Free disk space, camera and door status, reported on every sync so the
    school sees a problem on the health page before it stops the kiosk."""
    info: dict[str, Any] = {}
    try:
        import shutil

        usage = shutil.disk_usage(os.path.dirname(os.path.abspath(__file__)))
        info["disk_free_mb"] = int(usage.free / (1024 * 1024))
    except Exception:
        pass
    cam = state.get("camera_ok")
    if isinstance(cam, bool):
        info["camera_ok"] = cam
    try:
        door_state = door.status()
        info["door_ok"] = bool(door_state.get("connected")) if door_state.get("enabled") else True
    except Exception:
        info["door_ok"] = False
    bat = power.battery()
    if bat:
        info["battery_percent"] = bat["percent"]
        if bat.get("plugged") is not None:
            info["battery_plugged"] = bat["plugged"]
    notes = []
    if bat and bat["percent"] <= 20 and not bat.get("plugged"):
        notes.append("แบตเตอรี่ใกล้หมด")
    if info.get("disk_free_mb") is not None and info["disk_free_mb"] < 1024:
        notes.append("พื้นที่ดิสก์เหลือน้อย")
    if info.get("camera_ok") is False:
        notes.append("กล้องไม่ตอบสนอง")
    if info.get("door_ok") is False:
        notes.append("ไม่พบ micro:bit ประตู")
    info["health_note"] = " • ".join(notes)
    return info


def sync_once() -> None:
    with lock:
        known = {fid: f.get("version") or "" for fid, f in state["faces"].items()}

    res = requests.post(
        f"{CLOUD_URL}/api/public/kiosk/sync",
        headers=HEADERS,
        json={
            "known": known,
            "agent_version": AGENT_VERSION,
            "platform": f"{platform.system()} {platform.release()}".strip(),
            **device_health(),
        },
        timeout=30,
    )
    res.raise_for_status()
    data = res.json()

    incremental = bool(data.get("incremental"))
    changed = data.get("embeddings", []) or []
    removed = data.get("removed", []) or []

    with lock:
        faces = dict(state["faces"]) if incremental else {}
        for item in changed:
            if not item.get("embedding"):
                continue
            faces[item["id"]] = {
                "student_id": item["student_id"],
                "embedding": item["embedding"],
                "geometry": item.get("geometry") or None,
                "source": item.get("source") or "upload",
                "version": item.get("version") or "",
            }
        for face_id in removed:
            faces.pop(face_id, None)
        state["faces"] = faces
        state["students"] = {s["id"]: s for s in data.get("students", [])}
        state["settings"] = data.get("settings") or {}
        state["last_sync"] = time.time()
        door_cfg = door_config_from_settings(state["settings"])
        rebuild_matrix_locked()
        valid_ids = set(faces.keys())

    save_cache()
    prune_images(valid_ids)
    try:
        door.configure(door_cfg)
    except Exception as exc:  # noqa: BLE001
        print(f"[door] config push failed: {exc}")
    if changed or removed:
        print(f"[agent] sync: +{len(changed)} / -{len(removed)} faces (total {len(valid_ids)})")

    pending = data.get("pending", [])
    if pending:
        process_pending(pending)


def process_pending(pending: list[dict]) -> None:
    """Compute embeddings for newly registered photos and send them back.

    Photos are kept on disk so the embeddings can be recomputed later without
    downloading them again.
    """
    results = []
    for item in pending:
        try:
            img_bytes = cached_image(item["id"])
            if img_bytes is None:
                img_bytes = requests.get(item["url"], timeout=30).content
                cache_image(item["id"], img_bytes)
            arr = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_COLOR)
            face = embed_image(arr) if arr is not None else None
            if face is None:
                results.append({"face_id": item["id"], "error": "ไม่พบใบหน้าในรูปนี้"})
                continue
            results.append(
                {
                    "face_id": item["id"],
                    "embedding": normalise(face.normed_embedding).tolist(),
                    "geometry": geometry_features(face),
                    "quality": float(getattr(face, "det_score", 0.0)),
                }
            )
        except Exception as exc:  # noqa: BLE001
            results.append({"face_id": item["id"], "error": str(exc)[:200]})

    upload = requests.post(
        f"{CLOUD_URL}/api/public/kiosk/embeddings",
        headers=HEADERS,
        json={"results": results},
        timeout=60,
    )
    upload.raise_for_status()

    # Make the new faces usable straight away instead of waiting for the next
    # sync round trip: a visitor who just registered can scan immediately.
    owners = {item["id"]: item.get("student_id") for item in pending}
    applied = 0
    with lock:
        for res in results:
            if res.get("error") or not res.get("embedding"):
                continue
            student_id = owners.get(res["face_id"])
            if not student_id:
                continue
            state["faces"][res["face_id"]] = {
                "student_id": student_id,
                "embedding": res["embedding"],
                "geometry": res.get("geometry"),
                "source": next((item.get("source") or "upload" for item in pending if item["id"] == res["face_id"]), "upload"),
                "version": datetime.now(timezone.utc).isoformat(),
            }
            applied += 1
        if applied:
            rebuild_matrix_locked()
    if applied:
        save_cache()
    print(f"[agent] processed {len(results)} registration photos (+{applied} ready now)")



# --- Remote control, stranger alerts, visitors and self-update ----------------

_fails = {"count": 0, "last": 0.0, "reported": False, "escalated": False}


def note_failed_scan(snapshot: str | None) -> dict:
    """Capture once, report once, then escalate once on the fifth attempt."""
    now = time.time()
    if now - _fails["last"] > 120:
        _fails["count"] = 0
        _fails["reported"] = False
        _fails["escalated"] = False
    _fails["last"] = now
    _fails["count"] += 1
    with lock:
        threshold = max(5, int(state["settings"].get("failed_alert_threshold") or 5))
    first_report = not _fails["reported"]
    escalation = _fails["count"] >= threshold and not _fails["escalated"]
    if not first_report and not escalation:
        return {"attempts": _fails["count"], "escalated": _fails["escalated"]}
    message = (
        "บุคคลไม่ทราบชื่อกำลังพยายามบุกรุกโรงเรียน กรุณาดำเนินมาตรการรักษาความปลอดภัย"
        if escalation
        else "พบบุคคลที่ไม่ใช่บุคลากรหรือนักเรียนของโรงเรียน กรุณาตรวจสอบ"
    )
    try:
        requests.post(
            f"{CLOUD_URL}/api/public/kiosk/alert",
            headers=HEADERS,
            json={
                "attempts": _fails["count"],
                "snapshot": snapshot if first_report else None,
                "kind": "intrusion_attempt" if escalation else "unknown_person",
                "message": message,
                "detail": message,
            },
            timeout=10,
        )
        if first_report:
            _fails["reported"] = True
        if escalation:
            _fails["escalated"] = True
    except Exception as exc:  # noqa: BLE001
        print(f"[agent] alert failed: {exc}")
    return {"attempts": _fails["count"], "escalated": escalation or _fails["escalated"]}


def log_visitor(snapshot: str | None, direction: str | None) -> dict | None:
    """Event mode: record guests instead of turning them away silently."""
    try:
        res = requests.post(
            f"{CLOUD_URL}/api/public/kiosk/visitor",
            headers=HEADERS,
            json={"snapshot": snapshot, "direction": direction or "in"},
            timeout=15,
        )
        data = res.json()
        return data if data.get("result") == "visitor" else None
    except Exception as exc:  # noqa: BLE001
        print(f"[agent] visitor log failed: {exc}")
        return None


def command_once() -> None:
    res = requests.post(
        f"{CLOUD_URL}/api/public/kiosk/door-command", headers=HEADERS, json={}, timeout=15
    )
    res.raise_for_status()
    data = res.json()

    free_open = bool(data.get("free_open"))
    state["free_open"] = free_open
    if free_open and data.get("door_enabled", True):
        # Keep the barrier up during assembly time; refreshed every loop.
        door.open_door(90)

    command = data.get("command")
    if command == "open":
        door.open_door(float(data.get("seconds") or 5))
        print("[agent] remote open")
    elif command == "free":
        state["free_open"] = True
        door.open_door(float(data.get("seconds") or 300))
        print("[agent] remote free-open")
    elif command == "lock":
        state["free_open"] = False
        door.deny()
        print("[agent] remote lock")


def power_once() -> None:
    """Ask the cloud for remote power buttons and enforce the daily schedule."""
    res = requests.post(
        f"{CLOUD_URL}/api/public/kiosk/power-command",
        headers=HEADERS,
        json={},
        timeout=20,
    )
    res.raise_for_status()
    data = res.json() or {}
    with lock:
        state["power"] = data
        last_activity = float(state.get("last_activity") or time.time())

    command = data.get("command")
    if command == "wake":
        # Any online FaceGate machine on the same LAN can wake a sleeping kiosk.
        print("[power] remote command: wake")
        power.wake_lan(
            str(data.get("wake_mac") or ""),
            str(data.get("wake_broadcast") or "255.255.255.255"),
            int(data.get("wake_port") or 9),
        )
    elif command:
        print(f"[power] remote command: {command}")
        power.apply(str(command), 60)

    if data.get("power_saving_enabled"):
        idle_minutes = float(data.get("screen_idle_minutes") or 0)
        idle = idle_minutes > 0 and (time.time() - last_activity) > idle_minutes * 60
        should_be_off = bool(data.get("screen_off_window")) or idle
        currently_off = bool(power.status().get("screen_off"))
        if should_be_off and not currently_off:
            power.screen_off()
        elif not should_be_off and currently_off:
            power.screen_on()

        if data.get("power_off_due") and not power.pending():
            action = str(data.get("power_off_action") or "shutdown")
            print(f"[power] scheduled {action} in 60s")
            power.schedule(action, 60)

    power.tick()


def power_loop() -> None:
    while True:
        try:
            power_once()
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] power poll failed: {exc}")
        try:
            power.tick()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(5)


class PowerRequest(BaseModel):
    command: str
    seconds: int | None = None


@app.get("/power/status")
def power_status():
    with lock:
        cloud = dict(state.get("power") or {})
    return {"ok": True, "cloud": cloud, **power.status()}


@app.post("/power/command")
def power_command(req: PowerRequest):
    """Run a power action locally (used by the kiosk screen and the test page)."""
    if req.command in ("screen_on", "cancel"):
        with lock:
            state["last_activity"] = time.time()
    ok = power.apply(req.command, int(req.seconds or 60))
    return {"ok": ok, **power.status()}


def command_loop() -> None:
    while True:
        try:
            command_once()
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] door command poll failed: {exc}")
        time.sleep(6)


def self_update_once() -> bool:
    """Download newer program files from the school server when they change."""
    with lock:
        if not state["settings"].get("auto_update_enabled", True):
            return False
    res = requests.get(f"{CLOUD_URL}/api/public/agent/manifest.json", timeout=20)
    res.raise_for_status()
    manifest = res.json()
    here = os.path.dirname(os.path.abspath(__file__))
    changed = False
    for name, remote_hash in (manifest.get("files") or {}).items():
        if not name or not remote_hash:
            continue
        target = os.path.join(here, name)
        local_hash = None
        if os.path.exists(target):
            import hashlib

            with open(target, "rb") as fh:
                local_hash = hashlib.sha256(fh.read()).hexdigest()
        if local_hash == remote_hash:
            continue
        body = requests.get(f"{CLOUD_URL}/api/public/agent/{name}", timeout=60).content
        import hashlib as _h

        if _h.sha256(body).hexdigest() != remote_hash:
            continue
        with open(target, "wb") as fh:
            fh.write(body)
        changed = True
        print(f"[agent] updated {name}")
    return changed


def notify_daily_loop() -> None:
    """Standalone only: mail/LINE the list of people who never arrived today."""
    sent_for = ""
    while True:
        try:
            import local_api
            import local_notify
            import local_rules

            settings = local_api.db.get_settings()
            today = local_rules.bangkok_date_iso()
            wanted = str(settings.get("notify_daily_time") or "17:00")
            due = local_rules.bangkok_minutes() >= local_rules.time_to_minutes(wanted)
            workday = local_rules.is_work_day(settings, local_rules.bangkok_weekday())
            if due and workday and sent_for != today and settings.get("notify_absent", True):
                subject, body = local_api.absent_summary_text()
                local_notify.send("absent", subject, body)
                sent_for = today
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] daily notification failed: {exc}")
        time.sleep(60)


def update_loop() -> None:
    while True:
        time.sleep(3600)
        if STANDALONE:
            continue
        try:
            if self_update_once():
                print("[agent] มีเวอร์ชันใหม่ กรุณาปิดและเปิดโปรแกรมอีกครั้ง")
                state["update_ready"] = True
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] update check failed: {exc}")


def second_camera_loop() -> None:
    """Optional exit camera: scans on its own and records the set direction."""
    cap = None
    index = -1
    while True:
        with lock:
            wanted = int(state["settings"].get("second_camera_index", -1) or -1)
            direction = str(state["settings"].get("second_camera_direction") or "out")
        if wanted < 0:
            if cap is not None:
                cap.release()
                cap, index = None, -1
            time.sleep(5)
            continue
        if cap is None or index != wanted:
            if cap is not None:
                cap.release()
            cap = cv2.VideoCapture(wanted)
            index = wanted
            print(f"[agent] second camera #{wanted} -> {direction}")
        ok, frame = cap.read()
        if not ok or frame is None:
            time.sleep(2)
            continue
        try:
            ok_jpg, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if ok_jpg:
                result = run_scan(base64.b64encode(buf).decode(), None if direction == "auto" else direction, camera="secondary")
                if result.get("result") == "ok":
                    time.sleep(float(result.get("next_delay_seconds") or 5))
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] second camera scan failed: {exc}")
        time.sleep(0.8)


def sync_loop() -> None:
    while True:
        try:
            sync_once()
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] sync failed: {exc}")
        time.sleep(SYNC_SECONDS)


class ScanRequest(BaseModel):
    image: str


_live = {"at": 0.0}


def push_live_frame(image: str) -> None:
    """Send a small preview picture so staff can watch the queue remotely."""
    if SATELLITE or STANDALONE:
        return
    with lock:
        if not state["settings"].get("live_view_enabled", True):
            return
        status = str(state.get("last_status") or "")
    now = time.time()
    if now - _live["at"] < 2.0:
        return
    _live["at"] = now

    def send() -> None:
        try:
            small = image
            arr = cv2.imdecode(np.frombuffer(base64.b64decode(
                image.split(",")[-1]), np.uint8), cv2.IMREAD_COLOR)
            if arr is not None:
                height = max(1, int(320 * arr.shape[0] / arr.shape[1]))
                ok, buf = cv2.imencode(".jpg", cv2.resize(arr, (320, height)),
                                       [int(cv2.IMWRITE_JPEG_QUALITY), 55])
                if ok:
                    small = base64.b64encode(buf).decode()
            requests.post(f"{CLOUD_URL}/api/public/kiosk/live", headers=HEADERS,
                          json={"image": small, "status": status}, timeout=10)
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] live frame failed: {exc}")

    threading.Thread(target=send, daemon=True).start()


def detection_payload(dets: np.ndarray, kpss: np.ndarray, index: int, width: float, height: float):
    """Small visual payload for the kiosk overlay; recognition stays local."""
    x1, y1, x2, y2 = [float(value) for value in dets[index, :4]]
    return {
        "box": {"x": x1, "y": y1, "width": x2 - x1, "height": y2 - y1},
        "landmarks": [{"x": float(point[0]), "y": float(point[1])} for point in kpss[index]],
        "frame": {"width": width, "height": height},
        "score": round(float(dets[index, 4]), 4),
    }


def door_react(body: dict) -> dict:
    """Drive the micro:bit door lock from the decision made in the cloud."""
    with lock:
        settings = dict(state["settings"])
    if not settings.get("door_enabled", True):
        return body
    if state.get("free_open"):
        body["door"] = "free"
        return body
    seconds = float(settings.get("door_open_seconds") or 0) or None
    result = body.get("result")
    try:
        if result == "ok":
            body["door"] = "opened" if door.open_door(seconds) else "offline"
        elif result in ("denied", "duplicate", "out_of_window", "multiple_faces"):
            if settings.get("door_deny_alarm", True):
                door.deny()
            body["door"] = "locked"
    except Exception as exc:  # noqa: BLE001
        print(f"[door] control failed: {exc}")
    return body


def door_config_from_settings(settings: dict) -> dict:
    """Turn the cloud door settings into the micro:bit servo config."""
    return {
        "down": settings.get("door_angle_down", 10),
        "up": settings.get("door_angle_up", 100),
        "step": settings.get("door_move_step", 3),
        "delay": settings.get("door_move_delay_ms", 12),
        "hold": 1 if settings.get("door_hold_power", True) else 0,
        "buzzer": 1 if settings.get("door_buzzer_enabled", False) else 0,
        "relay": 1 if settings.get("door_use_relay", False) else 0,
        "manual": settings.get("door_open_seconds", 5),
        "invert": 1 if settings.get("door_invert_servo", False) else 0,
    }


class DoorRequest(BaseModel):
    seconds: float | None = None


@app.get("/door/status")
def door_status():
    return door.status()


@app.post("/door/test")
def door_test(req: DoorRequest):
    ok = door.open_door(req.seconds)
    return {"ok": ok, **door.status()}


@app.post("/door/close")
def door_close():
    ok = door.close_door()
    return {"ok": ok, **door.status()}


@app.post("/door/config")
def door_config():
    """Re-send the servo settings from the cloud to the micro:bit."""
    with lock:
        settings = dict(state["settings"])
    ok = door.configure(door_config_from_settings(settings))
    return {"ok": ok, **door.status()}


@app.get("/health")
def health():
    with lock:
        known_faces = int(state["matrix"].shape[0])
        students = len(state["students"])
        last_sync = state["last_sync"]
    try:
        cached_images = len(os.listdir(IMAGE_DIR))
    except Exception:  # noqa: BLE001
        cached_images = 0
    stale = last_sync is None or (time.time() - float(last_sync)) > SYNC_SECONDS * 3
    return {
        "ok": True,
        "known_faces": known_faces,
        "students": students,
        "last_sync": last_sync,
        "stale": stale,
        "cached_images": cached_images,
        "pending_uploads": outbox_count(),
        "cache_dir": CACHE_DIR,
        "engine_ready": _engine is not None,
        "door": door.status(),
        "power": power.status(),
    }




# -- IP / RTSP camera ---------------------------------------------------
# The kiosk screen normally uses a USB webcam through the browser. When an
# RTSP (or HTTP MJPEG) address is set, this program reads that camera and
# re-serves it as MJPEG so the scan screen can use it like a webcam.
CAMERA_FILE = os.path.join(CACHE_DIR, "camera.json")
_ipcam: dict[str, Any] = {"url": "", "frame": None, "at": 0.0, "error": "", "thread": False}
_ipcam_lock = threading.Lock()


def _load_camera_url() -> str:
    try:
        with open(CAMERA_FILE, encoding="utf-8") as fh:
            local = str(json.load(fh).get("url") or "").strip()
    except Exception:  # noqa: BLE001
        local = ""
    if local:
        return local
    with lock:
        return str(state["settings"].get("camera_url") or "").strip() if STANDALONE else ""


def _valid_camera_url(url: str) -> bool:
    return url == "" or url.lower().startswith(("rtsp://", "rtsps://", "http://", "https://"))


def _ipcam_loop() -> None:
    cap = None
    opened = ""
    while True:
        url = _load_camera_url()
        if not url:
            if cap is not None:
                cap.release()
                cap, opened = None, ""
            with _ipcam_lock:
                _ipcam.update(url="", frame=None, error="")
            time.sleep(2)
            continue
        if cap is None or opened != url:
            if cap is not None:
                cap.release()
            os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;5000000")
            cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
            try:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:  # noqa: BLE001
                pass
            opened = url
            with _ipcam_lock:
                _ipcam["url"] = url
        ok, frame = cap.read() if cap.isOpened() else (False, None)
        if not ok or frame is None:
            with _ipcam_lock:
                _ipcam["error"] = "เชื่อมต่อกล้อง IP ไม่ได้ กำลังลองใหม่"
            cap.release()
            cap = None
            time.sleep(3)
            continue
        h, w = frame.shape[:2]
        if w > 1280:
            frame = cv2.resize(frame, (1280, int(h * 1280 / w)))
        ok_jpg, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
        if ok_jpg:
            with _ipcam_lock:
                _ipcam.update(frame=buf.tobytes(), at=time.time(), error="")


def _ensure_ipcam() -> None:
    with _ipcam_lock:
        if _ipcam["thread"]:
            return
        _ipcam["thread"] = True
    threading.Thread(target=_ipcam_loop, daemon=True).start()


def _mask(url: str) -> str:
    if "@" in url and "://" in url:
        scheme, rest = url.split("://", 1)
        return f"{scheme}://***@{rest.split('@', 1)[1]}"
    return url


class CameraSource(BaseModel):
    url: str = ""


@app.get("/camera/source")
def camera_source():
    _ensure_ipcam()
    url = _load_camera_url()
    with _ipcam_lock:
        live = _ipcam["frame"] is not None and time.time() - float(_ipcam["at"]) < 5
        error = _ipcam["error"]
    return {"enabled": bool(url), "url": _mask(url), "live": live, "error": error}


@app.post("/camera/source")
def set_camera_source(body: CameraSource):
    url = body.url.strip()
    if not _valid_camera_url(url):
        return {"ok": False, "error": "ที่อยู่กล้องต้องขึ้นต้นด้วย rtsp:// หรือ http://"}
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(CAMERA_FILE, "w", encoding="utf-8") as fh:
        json.dump({"url": url}, fh)
    _ensure_ipcam()
    return {"ok": True, "enabled": bool(url)}


@app.get("/camera/stream.mjpg")
def camera_stream():
    from fastapi.responses import StreamingResponse

    _ensure_ipcam()

    def frames():
        last = 0.0
        while True:
            with _ipcam_lock:
                frame, at = _ipcam["frame"], float(_ipcam["at"])
            if frame is None or at == last:
                time.sleep(0.03)
                continue
            last = at
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})


_motion: dict[str, dict[str, Any]] = {}

_clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))


def scene_is_static(bgr: np.ndarray, camera: str) -> bool:
    """True when the frame looks the same as the previous one (nobody there).

    Detection + recognition are by far the heaviest part on a low-power CPU,
    so an unchanged frame is skipped before any model runs. A full detection is
    forced every few skipped frames so a person standing perfectly still (or a
    slow/dim camera with little frame-to-frame noise) is never missed.
    """
    motion = _motion.setdefault(camera, {"prev": None, "visual": None, "skips": 0})
    small = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), (64, 48))
    prev = motion.get("prev")
    motion["prev"] = small
    if prev is None:
        motion["skips"] = 0
        return False
    diff = float(np.mean(cv2.absdiff(prev, small)))
    # Once a face has passed the first match, check every subsequent frame;
    # a person standing still should not have to wait through skipped frames.
    if confirmation_pending(camera):
        motion["skips"] = 0
        return False
    if diff >= 1.0:
        motion["skips"] = 0
        return False
    skips = int(motion.get("skips") or 0) + 1
    if skips >= 3:  # re-check still scenes promptly for someone entering quietly
        motion["skips"] = 0
        return False
    motion["skips"] = skips
    return True


def normalize_lighting(bgr: np.ndarray) -> np.ndarray:
    """Even out day/night, backlit and shadowed frames before detection.

    Auto gamma pulls very dark or very bright frames back to a mid exposure and
    CLAHE lifts local contrast (faces against a bright window, half-shadowed
    faces, warm evening light), which is what the detector actually needs.
    """
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    light, a_ch, b_ch = cv2.split(lab)
    mean = float(np.mean(light))
    if mean < 5.0:
        mean = 5.0
    # target a mid-grey exposure of ~128
    gamma = float(np.clip(np.log(128.0 / 255.0) / np.log(mean / 255.0), 0.45, 2.2))
    if abs(gamma - 1.0) > 0.08:
        table = np.array(
            [((i / 255.0) ** (1.0 / gamma)) * 255 for i in range(256)], dtype=np.uint8
        )
        light = cv2.LUT(light, table)
    light = _clahe.apply(light)
    return cv2.cvtColor(cv2.merge((light, a_ch, b_ch)), cv2.COLOR_LAB2BGR)


def detect_adaptive(bgr: np.ndarray, det_min: float, min_coverage: float = 0.015) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Detect faces, retrying with light correction and a larger input.

    Pass 1 is the cheap everyday path. Only when nothing usable is found do the
    heavier passes run, so an Intel Atom keeps its speed in good light and still
    finds faces in poor light.
    """
    frame_area = float(bgr.shape[0] * bgr.shape[1])

    def usable(dets: np.ndarray) -> bool:
        return any(
            float(det[4]) >= det_min
            and float((det[2] - det[0]) * (det[3] - det[1])) / frame_area >= min_coverage
            for det in dets
        )

    dets, kpss = face_app.detect(bgr)
    if usable(dets):
        return dets, kpss, bgr

    fixed = normalize_lighting(bgr)
    dets2, kpss2 = face_app.detect(fixed)
    if usable(dets2):
        return dets2, kpss2, fixed

    # Last resort: bigger detector input finds smaller / farther faces.
    dets3, kpss3 = face_app.detect(fixed, det_size=(512, 512))
    if usable(dets3):
        return dets3, kpss3, fixed
    return dets2 if dets2.shape[0] else dets, kpss2 if dets2.shape[0] else kpss, fixed


@app.post("/scan")
def scan(req: ScanRequest):
    push_live_frame(req.image)
    return run_scan(req.image)


@app.post("/test/scan")
def test_scan(req: ScanRequest):
    """Recognise a face and drive the door, but never record attendance.

    Used by the backend "test scan + door" screen so staff can verify the
    micro:bit reacts to a successful match without polluting the history.
    """
    return run_scan(req.image, dry_run=True)


def run_scan(image: str, direction: str | None = None, dry_run: bool = False, camera: str = "primary"):
    with lock:
        state["last_activity"] = time.time()

    raw = image.split(",", 1)[-1]
    arr = cv2.imdecode(np.frombuffer(base64.b64decode(raw), np.uint8), cv2.IMREAD_COLOR)
    with lock:
        state["camera_ok"] = arr is not None
    if arr is None:
        reset_confirmation(camera)
        return {"result": "no_face", "message": ""}
    raw_frame = arr

    with lock:
        matrix = state["matrix"]
        owners = list(state["owners"])
        geoms = list(state["geoms"])
        settings = dict(state["settings"])

    threshold = float(settings.get("match_threshold") or 0.45)
    delay = int(settings.get("next_person_delay_seconds") or 5)
    det_min = float(settings.get("detector_min_score") or 0.5)
    configured_coverage = float(settings.get("min_face_coverage") or 0.0)
    # Older schools inherited the original 10% or 3% defaults. Give those
    # installations the improved distance without overriding other custom values.
    min_coverage = (
        0.015 if any(abs(configured_coverage - old) < 0.0001 for old in (0.10, 0.03))
        else configured_coverage
    )
    min_coverage = max(min_coverage, 0.01)

    if scene_is_static(arr, camera):
        return {
            "result": "no_face",
            "message": "",
            "face_detection": _motion.get(camera, {}).get("visual"),
        }

    # Detect only (cheap); the expensive embedding runs for one face at most.
    dets, kpss, arr = detect_adaptive(arr, det_min, min_coverage)
    strong = [i for i in range(dets.shape[0]) if float(dets[i, 4]) >= det_min]
    if not strong:
        reset_confirmation(camera)
        _motion[camera]["visual"] = None
        return {"result": "no_face", "message": ""}

    frame_h, frame_w = float(arr.shape[0]), float(arr.shape[1])
    frame_area = frame_h * frame_w
    areas = {
        i: float((dets[i, 2] - dets[i, 0]) * (dets[i, 3] - dets[i, 1])) for i in strong
    }
    # Only faces big enough to matter count as "people standing at the kiosk".
    big = [i for i in strong if areas[i] / frame_area >= min_coverage]
    if not big:
        reset_confirmation(camera)
        return {
            "result": "no_face",
            "message": "กรุณาเข้าใกล้กล้องอีกนิด",
        }

    # Anyone walking past behind the person being scanned is simply ignored:
    # only faces sitting inside the on-screen oval guide are considered.
    cx, cy = frame_w / 2.0, frame_h / 2.0
    rx, ry = frame_w * GUIDE_RX, frame_h * GUIDE_RY

    def inside_guide(i: int) -> bool:
        fx = (float(dets[i, 0]) + float(dets[i, 2])) / 2.0
        fy = (float(dets[i, 1]) + float(dets[i, 3])) / 2.0
        return ((fx - cx) / rx) ** 2 + ((fy - cy) / ry) ** 2 <= 1.0

    present = [i for i in big if inside_guide(i)]
    if not present:
        reset_confirmation(camera)
        return {
            "result": "no_face",
            "message": "กรุณาจัดใบหน้าให้อยู่ในกรอบ",
        }
    if len(present) > 1:
        reset_confirmation(camera)
        visual_index = max(present, key=lambda i: areas[i])
        return {
            "result": "multiple_faces",
            "message": "พบหลายใบหน้าในกรอบ กรุณาแสกนทีละคน",
            "speak": "พบหลายใบหน้า กรุณาเข้ามาคนเดียว",
            "next_delay_seconds": 3,
            "face_detection": detection_payload(dets, kpss, visual_index, frame_w, frame_h),
        }
    # A second person inside the frame but outside the oval is fine; someone
    # crowding right at the edge of the oval is not.
    idx_main = max(present, key=lambda i: areas[i])
    for i in big:
        if i == idx_main:
            continue
        if areas[i] >= areas[idx_main] * 0.6 and inside_guide_margin(dets, i, cx, cy, rx, ry):
            reset_confirmation(camera)
            return {
                "result": "multiple_faces",
                "message": "มีคนอื่นอยู่ใกล้กรอบเกินไป กรุณาแสกนทีละคน",
                "speak": "กรุณาเข้ามาคนเดียว",
                "next_delay_seconds": 3,
            }

    idx = present[0]
    visual = detection_payload(dets, kpss, idx, frame_w, frame_h)
    _motion[camera]["visual"] = visual
    face = Face(
        bbox=dets[idx, :4],
        kps=kpss[idx],
        det_score=float(dets[idx, 4]),
        normed_embedding=face_app.embed(arr, kpss[idx]),
    )

    # Anti-spoof must inspect the unenhanced camera frame. CLAHE can make a
    # replayed screen/photo appear artificially sharp and colourful.
    if settings.get("require_liveness") and not looks_like_a_real_person(
        cv2.resize(raw_frame, (arr.shape[1], arr.shape[0])), face
    ):
        reset_confirmation(camera)
        return {
            "result": "denied",
            "message": "ตรวจพบว่าไม่ใช่บุคคลจริง",
            "speak": "ไม่สามารถยืนยันตัวตนได้ กรุณามองกล้องอีกครั้ง",
            "next_delay_seconds": delay,
            "face_detection": visual,
        }

    if matrix.shape[0] == 0:
        reset_confirmation(camera)
        return {
            "result": "denied",
            "message": "ยังไม่มีข้อมูลใบหน้าในระบบ",
            "speak": "ยังไม่มีข้อมูลใบหน้าในระบบ",
            "next_delay_seconds": delay,
            "face_detection": visual,
        }

    query = normalise(face.normed_embedding)
    live_geometry = geometry_features(face)
    scores = matrix @ query
    # Identity selection must use ArcFace alone. Geometry is a secondary veto,
    # never a way to promote a weak embedding into another person's identity.
    per_student: dict[str, float] = {}
    for i, owner in enumerate(owners):
        value = float(scores[i])
        if value > per_student.get(owner, -2.0):
            per_student[owner] = value

    ranked = sorted(per_student.items(), key=lambda kv: kv[1], reverse=True)
    student_id, best_score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else -1.0

    # Strict gate: never accept below a safe ArcFace floor even if the admin
    # lowered the setting, and the raw embedding (not geometry) must agree.
    strict = max(threshold, 0.58)
    raw_best = max(
        (float(scores[i]) for i, o in enumerate(owners) if o == student_id), default=-1.0
    )
    rejected = best_score < strict or raw_best < strict

    if rejected:
        reset_confirmation(camera)
        snapshot = crop_face_jpeg(arr, face)
        failure = note_failed_scan(snapshot)
        if settings.get("visitor_mode"):
            visitor = log_visitor(snapshot, direction)
            if visitor:
                return {**visitor, "face_detection": visual}
        return door_react({
            "result": "denied",
            "message": (
                "ท่านกำลังพยายามบุกรุกโรงเรียน ทางเราจำเป็นต้องใช้มาตรการรักษาความปลอดภัย"
                if failure.get("escalated")
                else "ท่านไม่ใช่บุคลากรหรือนักเรียนของเรา กรุณาติดต่อเจ้าหน้าที่"
            ),
            "speak": (
                "ท่านกำลังพยายามบุกรุกโรงเรียน ทางเราจำเป็นต้องใช้มาตรการรักษาความปลอดภัย"
                if failure.get("escalated")
                else settings.get("voice_denied_text") or "ท่านไม่ใช่บุคลากรหรือนักเรียนของเรา กรุณาติดต่อเจ้าหน้าที่"
            ),
            "next_delay_seconds": delay,
            "face_detection": visual,
        })

    # Two people scoring almost the same means the frame is not good enough to
    # tell them apart — ask for another scan instead of guessing.
    if best_score - runner_up < 0.12 and runner_up > 0:
        reset_confirmation(camera)
        return {
            "result": "denied",
            "message": "ภาพไม่ชัดพอ กรุณามองกล้องตรงๆ อีกครั้ง",
            "speak": "กรุณามองกล้องอีกครั้ง",
            "next_delay_seconds": 2,
            "face_detection": visual,
        }

    # A single lucky frame must never unlock the door. Confirm independently
    # for each physical camera so two entrances cannot validate each other.
    if not confirm_face(camera, student_id, query):
        return {"result": "no_face", "message": "กำลังยืนยันตัวตน...", "face_detection": visual}

    rows_of_student = [i for i, owner in enumerate(owners) if owner == student_id]
    confidence = float(max(scores[i] for i in rows_of_student))
    geometry_score = None
    if live_geometry:
        sims = [
            geometry_similarity(live_geometry, geoms[i]) for i in rows_of_student
        ]
        sims = [s for s in sims if s is not None]
        if sims:
            geometry_score = max(sims)

    geometry_min = max(0.55, float(settings.get("geometry_min_score") or 0.55))
    if geometry_score is not None and geometry_score < geometry_min:
        reset_confirmation(camera)
        return door_react({
            "result": "denied",
            "message": "สัดส่วนใบหน้าไม่ตรงกับข้อมูลที่ลงทะเบียน",
            "speak": settings.get("voice_denied_text") or "ยืนยันตัวตนไม่สำเร็จ กรุณาลองใหม่",
            "next_delay_seconds": delay,
            "face_detection": visual,
        })

    # Test mode: prove the match and the door reaction, record nothing.
    if dry_run:
        with lock:
            person = state["students"].get(student_id) or {}
        name = person.get("full_name") or "ผู้ใช้งาน"
        return {
            "result": "ok",
            "test": True,
            "student_id": student_id,
            "name": name,
            "confidence": round(confidence, 4),
            "geometry_score": None if geometry_score is None else round(float(geometry_score), 4),
            "message": f"จำใบหน้าได้: {name} (ไม่บันทึกประวัติ)",
            "next_delay_seconds": 0,
            "face_detection": visual,
        }

    payload = {

        "student_id": student_id,
        "confidence": round(confidence, 4),
        "embedding": query.tolist(),
    }
    if direction in ("in", "out"):
        payload["direction"] = direction
    if geometry_score is not None:
        payload["geometry_score"] = round(float(geometry_score), 4)
    if live_geometry:
        payload["geometry"] = live_geometry
    snapshot = crop_face_jpeg(arr, face)
    if snapshot:
        payload["snapshot"] = snapshot

    last_error = None
    for attempt in range(2):
        try:
            res = requests.post(
                f"{CLOUD_URL}/api/public/kiosk/attendance",
                headers=HEADERS,
                json=payload,
                timeout=15,
            )
            res.raise_for_status()
            _fails["count"] = 0
            return door_react({**res.json(), "face_detection": visual})
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt == 0:
                time.sleep(0.6)

    # Without central verification the door must stay closed. Never queue an
    # attendance record that might become a false success after reconnection.
    print(f"[agent] verification unavailable, scan denied: {last_error}")
    with lock:
        state["last_upload_error"] = str(last_error)[:200]
    return door_react({
        "result": "verification_unavailable",
        "offline": True,
        "message": "ตรวจสอบกับระบบกลางไม่ได้ ประตูยังไม่เปิด กรุณาติดต่อเจ้าหน้าที่",
        "speak": "ระบบกลางไม่พร้อม กรุณาติดต่อเจ้าหน้าที่",
        "next_delay_seconds": delay,
        "face_detection": visual,
    })


def open_firewall(port: int) -> None:
    """Best-effort: let other PCs on the school network reach this program.

    Windows blocks incoming connections by default, which shows up as
    "refused to connect" in the browser on a teacher's PC. Adding the rule
    needs administrator rights; when it fails we simply carry on.
    """
    if os.name != "nt":
        return
    try:
        import subprocess

        name = f"FaceGate {port}"
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={name}"],
            capture_output=True, timeout=15, check=False,
        )
        done = subprocess.run(
            ["netsh", "advfirewall", "firewall", "add", "rule", f"name={name}",
             "dir=in", "action=allow", "protocol=TCP", f"localport={port}",
             "profile=private,domain"],
            capture_output=True, timeout=15, check=False,
        )
        print(f"[agent] firewall rule for port {port}: {'ok' if done.returncode == 0 else 'skipped'}")
    except Exception as exc:  # noqa: BLE001
        print(f"[agent] firewall rule skipped: {exc}")


if __name__ == "__main__":
    import uvicorn

    if not DEVICE_KEY and not STANDALONE:
        raise SystemExit("ตั้งค่า FACEGATE_DEVICE_KEY ก่อนเริ่มโปรแกรม (ดูรหัสได้ในหน้าตั้งค่าระบบ)")
    if SATELLITE:
        print(f"[agent] LAN kiosk mode — hub: {HUB_URL}")
    if STANDALONE:
        import local_api

        def embed_photo(jpeg: bytes) -> dict:
            """Turn a registration photo into an ArcFace embedding (local admin)."""
            arr = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            if arr is None:
                raise ValueError("อ่านไฟล์ภาพไม่ได้")
            face = embed_image(arr)
            if face is None:
                raise ValueError("ไม่พบใบหน้าในภาพนี้ กรุณาถ่ายใหม่ให้เห็นหน้าชัดเจน")
            return {
                "embedding": normalise(np.asarray(face.normed_embedding, dtype=np.float32)).tolist(),
                "geometry": geometry_features(face),
                "quality": round(min(1.0, laplacian_sharpness(arr) / 200.0), 3),
            }

        local_api.set_embedder(embed_photo)
        print(f"[agent] standalone mode — data in {local_api.db.DATA_DIR}")

    clock.sync_now()
    clock.start()
    load_cache()
    door.start()
    threading.Thread(target=sync_loop, daemon=True).start()
    threading.Thread(target=outbox_loop, daemon=True).start()
    threading.Thread(target=command_loop, daemon=True).start()
    threading.Thread(target=power_loop, daemon=True).start()
    threading.Thread(target=update_loop, daemon=True).start()
    threading.Thread(target=second_camera_loop, daemon=True).start()
    if STANDALONE:
        threading.Thread(target=notify_daily_loop, daemon=True).start()

    def warm_engine() -> None:
        try:
            get_engine()
            print("[agent] face models ready")
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] loading face models failed: {exc}")

    threading.Thread(target=warm_engine, daemon=True).start()

    # The standalone PC always answers the school LAN so staff can open the
    # reports from another computer without restarting anything. Access still
    # needs an admin login, and satellites still need a device key.
    host = "127.0.0.1"
    if os.environ.get("FACEGATE_BIND"):
        host = os.environ["FACEGATE_BIND"]
    elif STANDALONE or SATELLITE:
        host = "0.0.0.0"  # noqa: S104 — school LAN only
        try:
            open_firewall(PORT)
        except Exception as exc:  # noqa: BLE001
            print(f"[agent] opening the network port failed: {exc}")
        if STANDALONE:
            try:
                import local_api

                # The address shown in the admin site must be the port we really
                # listen on, otherwise staff type a port nothing answers on.
                local_api.db.save_settings({"lan_port": PORT})
            except Exception as exc:  # noqa: BLE001
                print(f"[agent] saving the LAN port failed: {exc}")
        print(f"[agent] LAN ready — open http://<this-pc-ip>:{PORT}/admin")

    uvicorn.run(app, host=host, port=PORT)
