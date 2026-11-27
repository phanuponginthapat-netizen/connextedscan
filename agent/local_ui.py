"""
Offline kiosk screen for the standalone build.
Same look as the online kiosk page (white/blue, big camera, live list),
but served by the program itself so it works with no internet.
"""

from local_admin_ui import ADMIN_HTML  # re-exported for agent.py  # noqa: F401

KIOSK_HTML = r"""<!doctype html>
<html lang="th">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>FaceGate — ตู้สแกนใบหน้า</title>
<style>
  :root { --primary:#1677b8; --accent:#2397cf; --ink:#263746; --success:#16a36a; --danger:#d83a4e; --soft:#edf5fa; --line:#d7e5ee; --paper:#f7fafc; }
  * { box-sizing:border-box; }
  html, body { height:100%; }
  body { margin:0; overflow:hidden; color:var(--ink); font-family:Manrope,"Noto Sans Thai","Segoe UI",system-ui,sans-serif; background:var(--paper); }
  button,input { font:inherit; }
  .top { height:88px; display:grid;grid-template-columns:minmax(0,1fr) auto auto; align-items:center; gap:20px; padding:12px 24px; color:#fff;background:linear-gradient(125deg,var(--primary),#0f5c94); border-bottom:1px solid rgba(255,255,255,.18);box-shadow:0 10px 28px rgba(24,72,108,.18);position:relative;z-index:4; }
  .brand { display:flex; align-items:center; gap:12px; min-width:0; }
  .brand img,.brandMark { width:50px;height:50px;border-radius:12px;object-fit:contain;background:#fff;color:var(--primary);display:grid;place-items:center;font-size:22px;padding:4px;box-shadow:0 8px 20px rgba(2,42,73,.22); }
  .brand b { display:block;font-family:Sora,"Noto Sans Thai",sans-serif;font-size:1.18rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis; }
  .brand span { display:block;color:rgba(255,255,255,.72);font-size:.74rem; }
  .today { border:1px solid rgba(255,255,255,.24);background:rgba(255,255,255,.12);border-radius:12px;padding:10px 18px;font-weight:700;white-space:nowrap;backdrop-filter:blur(10px); }
  .today b { color:#fff;font-family:Sora,sans-serif;font-size:1.14rem; }
  .timebox { display:flex;align-items:center;gap:12px;text-align:right; }
  .clock { font-family:Sora,sans-serif;font-size:1.72rem;font-weight:700;line-height:1;font-variant-numeric:tabular-nums; }
  .date { color:rgba(255,255,255,.7);font-size:.7rem;font-weight:600;margin-top:4px; }
  .adminBtn { border:1px solid rgba(255,255,255,.32);cursor:pointer;background:rgba(255,255,255,.14);color:#fff;font-weight:800;padding:10px 14px;border-radius:10px;transition:.2s ease; }.adminBtn:hover{background:#fff;color:var(--primary)}
  .app { display:grid;grid-template-columns:minmax(0,3fr) minmax(360px,2fr);height:calc(100vh - 88px);min-height:0; }
  .stage { position:relative;overflow:hidden;background:#101e2b;border:10px solid var(--paper);border-right:0; }
  video { position:absolute;left:50%;top:50%;translate:-50% -50%;width:100%;height:100%;object-fit:cover; }
  .stage { container-type:size; }
  .shade { position:absolute;inset:0;background:linear-gradient(180deg,rgba(7,18,34,.3),transparent 42%,rgba(7,18,34,.48));pointer-events:none; }
  .live { position:absolute;top:18px;left:18px;display:flex;align-items:center;gap:8px;background:rgba(7,18,34,.76);color:#fff;border:1px solid rgba(255,255,255,.18);border-radius:9px;padding:8px 12px;font-size:.72rem;font-weight:800;backdrop-filter:blur(8px); }
  .live i { width:8px;height:8px;border-radius:50%;background:#ef4444;animation:pulse 1.3s infinite; }
  .guide { position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:min(80cqh,92cqw);aspect-ratio:1;border:1px dashed rgba(255,255,255,.22);border-radius:20px;color:#45dfa0;box-shadow:inset 0 0 40px rgba(22,163,106,.08); }
  .corner { position:absolute;width:46px;height:46px;filter:drop-shadow(0 0 7px currentColor); }
  .c1{left:-3px;top:-3px;border-left:4px solid;border-top:4px solid;border-radius:16px 0 0}.c2{right:-3px;top:-3px;border-right:4px solid;border-top:4px solid;border-radius:0 16px 0 0}.c3{left:-3px;bottom:-3px;border-left:4px solid;border-bottom:4px solid;border-radius:0 0 0 16px}.c4{right:-3px;bottom:-3px;border-right:4px solid;border-bottom:4px solid;border-radius:0 0 16px}
  .banner { position:absolute;bottom:20px;left:50%;transform:translateX(-50%);max-width:96%;white-space:nowrap;text-align:center;padding:11px 20px;border-radius:10px;font-size:1rem;font-weight:700;color:#fff;background:var(--primary);border:1px solid rgba(255,255,255,.2);backdrop-filter:blur(10px);box-shadow:0 10px 28px rgba(0,0,0,.2); }
  .banner.ok { background:rgba(12,107,66,.88); }.banner.bad { background:rgba(145,26,38,.9); }
  .side { display:flex;flex-direction:column;min-height:0;padding:22px 26px;background:#fff;border:10px solid var(--paper); }
  .welcome { display:flex;align-items:center;gap:12px;font-family:Sora,"Noto Sans Thai",sans-serif;font-size:1.4rem;font-weight:800; }.welcome i{width:46px;height:46px;border-radius:12px;display:grid;place-items:center;background:var(--soft);color:var(--primary);font-style:normal}.profile{display:none;flex:1;min-height:0;flex-direction:column;align-items:center;padding-top:18px}.profile.show{display:flex;animation:rise .35s ease-out}.profile .avatar{width:136px;height:136px;border:6px solid #fff;box-shadow:0 0 0 3px var(--line),0 18px 35px rgba(18,59,103,.18);border-radius:18px;object-fit:cover;background:#e8eef5}.profile h2{font-family:Sora,"Noto Sans Thai",sans-serif;text-align:center;font-size:1.58rem;margin:16px 0 4px}.profile .role{color:var(--primary);font-weight:700}.facts{display:grid;grid-template-columns:1fr 1fr;gap:10px;width:100%;margin-top:18px}.fact{padding:13px;border:1px solid var(--line);border-radius:10px;background:var(--paper)}.fact small{display:block;color:#64748b;font-weight:700}.fact b{display:block;margin-top:4px;font-size:1.08rem}.resultTime{width:100%;display:flex;justify-content:space-between;margin-top:auto;padding:14px;border-radius:10px;background:var(--soft)}.resultBar{width:100%;padding:15px;margin-top:11px;border-radius:10px;text-align:center;background:var(--success);color:#fff;font-size:1.12rem;font-weight:800}.resultBar.bad{background:var(--danger)}
  .waiting { flex:1;min-height:0;display:flex;flex-direction:column;margin-top:18px; }.ready{padding:17px 18px;border-radius:12px;background:linear-gradient(130deg,var(--primary),#0f5c94);color:#fff;box-shadow:0 12px 26px rgba(22,119,184,.18)}.ready h2{font-family:Sora,"Noto Sans Thai",sans-serif;margin:4px 0;font-size:1.16rem;white-space:nowrap}.ready p{margin:0;opacity:.8;font-size:.82rem}.waitingContent{display:flex;flex:1;min-height:0;flex-direction:column;margin-top:13px;gap:13px}.recentPanel{display:flex;flex:1;min-height:0;flex-direction:column}.listTitle{display:flex;justify-content:space-between;margin:0 0 9px;font-family:Sora,"Noto Sans Thai",sans-serif;font-weight:800}.list { min-height:0;overflow:auto;display:flex;flex-direction:column;gap:8px; }.item{display:flex;align-items:center;gap:10px;border:1px solid var(--line);border-radius:10px;padding:8px;background:var(--paper)}.item img{width:42px;height:42px;border-radius:8px;object-fit:cover;background:#e6edf5}.item div{min-width:0;flex:1}.item b,.item span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.item span{font-size:.72rem;color:#64748b}.tag{font-size:.7rem;font-weight:800;color:var(--success);background:#e3f6ed;padding:4px 7px;border-radius:6px}
  .news{position:fixed;bottom:8px;left:20px;right:20px;z-index:10;overflow:hidden;white-space:nowrap;border-radius:10px;padding:8px;background:var(--primary);color:#fff;font-weight:700}.news div{display:inline-block;animation:run 30s linear infinite}@keyframes run{to{transform:translateX(-50%)}}@keyframes rise{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}@keyframes pulse{50%{opacity:.35}}
  .saver{position:fixed;inset:0;z-index:60;display:none;color:#fff;background:radial-gradient(1100px 640px at 82% -10%,#1d4f86 0%,#122c4e 46%,#0d1f38 100%)}.saver.show{display:grid;grid-template-columns:1.35fr 1fr}.saverMedia{min-height:38vh;overflow:hidden;background:rgba(4,10,20,.72);display:grid;place-items:center}.saverMedia img,.saverMedia video{width:100%;height:100%;object-fit:contain}.saverCenter{display:flex;flex-direction:column;align-items:center;gap:14px;text-align:center;padding:24px}.saverLogo{width:96px;height:96px;border-radius:20px;object-fit:contain;background:#fff;padding:8px;box-shadow:0 12px 30px rgba(0,0,0,.4)}.saverPanel{display:flex;flex-direction:column;justify-content:center;gap:18px;padding:34px 38px;min-width:0}.saverBrand{display:flex;align-items:center;gap:16px;min-width:0}.saverBrandLogo{width:64px;height:64px;border-radius:16px;object-fit:contain;background:#fff;padding:6px;box-shadow:0 10px 26px rgba(0,0,0,.35);flex:none}.saverMark{width:64px;height:64px;border-radius:16px;display:grid;place-items:center;background:var(--primary);font-size:26px;flex:none}.saverEyebrow{font-size:.68rem;font-weight:800;letter-spacing:.18em;text-transform:uppercase;opacity:.6}.saverSchool{font-family:Outfit,"Noto Sans Thai",sans-serif;font-size:clamp(1.3rem,2.6vw,1.9rem);font-weight:800;margin:3px 0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.saverDate{font-size:.82rem;opacity:.65}.saverGroup{border-top:1px solid rgba(255,255,255,.14);padding-top:16px}.saverHead{display:flex;align-items:end;justify-content:space-between}.saverHead b{font-family:Outfit,"Noto Sans Thai",sans-serif;font-size:1.05rem}.saverHead span{font-size:.8rem;opacity:.65}.saverGroup .grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:12px}.saverGroup .grid div{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.08);border-radius:14px;padding:14px 16px}.saverGroup .grid small{display:block;font-size:.75rem;font-weight:700;opacity:.65;text-transform:uppercase;letter-spacing:.06em}.saverGroup .grid b{display:block;margin-top:2px;font-family:Outfit,sans-serif;font-size:2.9rem;line-height:1.05;color:#70dda7;font-variant-numeric:tabular-nums}.saverGroup .grid div+div b{color:#fff}.saverFoot{display:flex;align-items:center;gap:8px;font-size:.8rem;opacity:.65}
  @media(max-width:850px){.today{display:none}.top{grid-template-columns:minmax(0,1fr) auto;padding:10px 14px}.app{grid-template-columns:1fr;height:calc(100vh - 88px);overflow:auto}.stage{min-height:55vh;border:8px solid var(--paper);border-bottom:0}.side{min-height:45vh;border-width:8px}.brand span{display:none}}
  @media(orientation:portrait) and (min-width:600px){
    .top{height:122px;display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-rows:auto auto;gap:7px 14px;padding:12px 20px}
    .brand{grid-column:1;grid-row:1}.brand span{display:block}.timebox{grid-column:2;grid-row:1}.clock{font-size:1.5rem}
    .today{display:block;grid-column:1/-1;grid-row:2;text-align:center;padding:7px 14px;min-width:0;overflow:hidden;text-overflow:ellipsis}
    .app{height:calc(100vh - 122px);grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(26rem,62%) minmax(0,38%);overflow:hidden}
    .stage{min-height:0;border:8px solid var(--paper);border-bottom:0}.guide{width:min(80cqh,92cqw)}
    .side{min-height:0;border:8px solid var(--paper);padding:16px 20px}
    .waiting{margin-top:14px}.waitingContent{display:grid;grid-template-columns:minmax(0,1fr);gap:18px}.waitingContent:has(.visitorBox[style*="display: flex"]){grid-template-columns:repeat(2,minmax(0,1fr))}.visitorBox{margin:0;min-width:0;min-height:0;justify-content:center;overflow:hidden}.visitorBox img{width:118px;height:118px}.recentPanel{min-width:0}
    .profile.show{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);grid-template-rows:auto auto minmax(0,1fr) auto;column-gap:22px;padding-top:8px;align-items:center}
    .profile .avatar{grid-column:1;grid-row:1/4;justify-self:center;width:112px;height:112px}.profile h2{grid-column:1;grid-row:4;margin:10px 0 4px;align-self:start}.profile .role{grid-column:1;grid-row:5;align-self:start;text-align:center}
    .facts{grid-column:2;grid-row:1;margin-top:0}.resultTime{grid-column:2;grid-row:2;margin-top:10px}.resultBar{grid-column:2;grid-row:3;margin-top:10px;align-self:start}
    .saver.show{grid-template-columns:1fr;grid-template-rows:minmax(36%,1fr) auto}.saverPanel{padding:24px}.saverGroup .grid{grid-template-columns:1fr 1fr}
  }
  @media(orientation:portrait) and (min-width:600px) and (max-height:950px){.app{grid-template-rows:minmax(22rem,58%) minmax(0,42%)}.side{padding-block:14px;overflow-y:auto}.visitorBox img{width:96px;height:96px}}
  @media(prefers-reduced-motion:reduce){*{animation-duration:.001ms!important;transition-duration:.001ms!important}}
.visitorBox{margin-bottom:12px;padding:12px;border-radius:12px;border:1px solid var(--line);border-top:4px solid var(--primary);background:var(--paper);text-align:center;display:flex;flex-direction:column;gap:6px;align-items:center}
.visitorBox b{color:var(--primary);font-size:1rem}
.visitorBox small{color:#64748b;font-size:.78rem}
.visitorBox img{width:150px;height:150px;border-radius:12px;border:1px solid #e2e8f0;background:#fff;padding:6px}
  body.license-warning .app { height:calc(100vh - 130px); }
  @media(orientation:portrait) and (min-width:600px){body.license-warning .app{height:calc(100vh - 164px)}}
  .welcome { min-width:0; }.welcome span { overflow-wrap:anywhere;font-size:1.15rem; }
  .waitingContent { display:grid;grid-template-columns:minmax(0,1fr);gap:14px; }
  .waitingContent.has-visitor { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .recentPanel,.visitorBox { min-width:0; }.visitorBox { margin:0; }.visitorBox small { overflow-wrap:anywhere;max-width:100%; }
  .banner { max-width:96%;white-space:normal; }.banner:not(.bad):not(.ok) { white-space:nowrap;font-size:1rem; }
  .saverMedia { position:relative; }.saverMedia video { position:static;translate:none; }
  @media(max-width:599px){.ready h2{font-size:.78rem}.waitingContent.has-visitor{gap:8px}.visitorBox{padding:8px}.visitorBox img{width:90px;height:90px}.banner:not(.bad):not(.ok){font-size:.7rem}.welcome span{font-size:1rem}}
</style>
</head>
<body>
<header class="top">
  <div class="brand"><div class="brandMark" id="logoFallback">✦</div><img id="logo" alt="" style="display:none"/><div><b id="school">FaceGate</b><span id="kioskTitle">ระบบสแกนใบหน้าเข้า-ออกโรงเรียน</span></div></div>
  <div class="today"><span id="todayLabel">วันนี้</span> · นักเรียน <b id="sStudents">0</b> คน · บุคลากร <b id="sStaff">0</b> คน</div>
  <div class="timebox"><div><div class="clock" id="clock">--:--:--</div><div class="date" id="date"></div></div><button class="adminBtn" onclick="location.href='/admin'">หลังบ้าน</button></div>
</header>
<div class="app">
  <div class="stage" id="stage"><video id="cam" autoplay playsinline muted></video><div class="shade"></div><div class="live"><i></i><span id="liveLabel">กล้องสด</span></div><div class="guide"><i class="corner c1"></i><i class="corner c2"></i><i class="corner c3"></i><i class="corner c4"></i></div><div class="banner" id="banner">กรุณายืนให้ใบหน้าตรงกับกรอบใบหน้าบนหน้าจอ</div>
  </div>
  <aside class="side"><div class="welcome"><i>✦</i><span id="welcome">ยินดีต้อนรับเข้าสู่โรงเรียนของเรา</span></div>
    <div class="profile" id="profile"><img class="avatar" id="profileAvatar" alt=""/><h2 id="profileName">—</h2><div class="role" id="profileRole">—</div><div class="facts"><div class="fact"><small id="classLabel">ชั้นเรียน</small><b id="profileClass">—</b></div><div class="fact"><small id="idLabel">รหัส</small><b id="profileId">—</b></div></div><div class="resultTime"><span id="timeLabel">เวลาเข้า-ออก</span><b id="scanTime">--:--:-- น.</b></div><div class="resultBar" id="resultBar">บันทึกสำเร็จ</div></div>
    <div class="waiting" id="waiting"><div class="ready"><small>FACEGATE READY</small><h2 id="subtitle">กรุณายืนให้ใบหน้าตรงกับกรอบใบหน้าบนหน้าจอ</h2><p id="readyDetail">ระบบพร้อมสำหรับการสแกน</p></div><div class="waitingContent"><div class="visitorBox" id="visitorBox" style="display:none"><b>ผู้มาเยือน / บุคลากรภายนอก</b><small>สแกน QR code นี้เพื่อลงทะเบียนเข้าโรงเรียน</small><img id="visitorQr" alt="QR code ลงทะเบียนผู้มาเยือน"/><small id="visitorUrl"></small><small>วันนี้เข้าแล้ว <b id="visitorCount">0</b> คน</small></div><div class="recentPanel"><div class="listTitle"><span>สแกนเข้าล่าสุด</span><small>วันนี้</small></div><div class="list" id="list"></div></div></div></div>
  </aside>
</div>
<div class="news" id="newsBox" style="display:none"><div id="news"></div></div>
<div class="saver" id="saver" onclick="wake()">
  <div class="saverMedia" id="saverMedia">
    <div class="saverCenter">
      <img class="saverLogo" id="saverLogo" alt="" style="display:none"/>
      <div id="saverTitle" style="font-family:Outfit,'Noto Sans Thai',sans-serif;font-size:2.2rem;font-weight:800;opacity:.9">สถิติวันนี้</div>
    </div>
  </div>
  <div class="saverPanel">
    <div class="saverBrand">
      <img class="saverBrandLogo" id="saverBrandLogo" alt="" style="display:none"/>
      <div class="saverMark" id="saverBrandMark" style="display:none">✦</div>
      <div style="min-width:0">
        <div class="saverEyebrow">สรุปการมาโรงเรียนวันนี้</div>
        <h1 class="saverSchool" id="saverSchool">โรงเรียนของเรา</h1>
        <span class="saverDate" id="saverDate"></span>
      </div>
    </div>
    <div class="saverGroup"><div class="saverHead"><b>นักเรียน</b><span>ในระบบ <b id="studentTotal">0</b> คน</span></div><div class="grid"><div><small>มาวันนี้</small><b id="studentPresent">0</b></div><div><small>ขาด</small><b id="studentAbsent">0</b></div></div></div>
    <div class="saverGroup"><div class="saverHead"><b>บุคลากร</b><span>ในระบบ <b id="staffTotal">0</b> คน</span></div><div class="grid"><div><small>มาวันนี้</small><b id="staffPresent">0</b></div><div><small>ขาด</small><b id="staffAbsent">0</b></div></div></div>
    <div class="saverFoot">📷 กล้องพร้อมสแกนตลอดเวลา — ยืนให้ใบหน้าตรงกับกรอบใบหน้าบนหน้าจอ</div>
  </div>
</div>
<script>
const $ = (id) => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[<>&"']/g,c=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'}[c]));
let display = { mirror: true, rotate: 0, voice_enabled: true, next_delay_seconds: 5 };
let broadcastMedia = [], broadcastIndex = 0, broadcastTimer = null;
let content = {};
let busy = false, pausedUntil = 0;

async function ipCameraStream(base) {
  try {
    const src = await (await fetch(base + '/camera/source', { cache: 'no-store' })).json();
    if (!src.enabled) return null;
    const img = new Image(); img.crossOrigin = 'anonymous';
    img.src = base + '/camera/stream.mjpg?t=' + Date.now();
    await new Promise((ok, bad) => { img.onload = ok; img.onerror = bad; setTimeout(bad, 15000); });
    const c = document.createElement('canvas');
    c.width = img.naturalWidth || 1280; c.height = img.naturalHeight || 720;
    const g = c.getContext('2d');
    (function draw() { try { g.drawImage(img, 0, 0, c.width, c.height); } catch (e) {} requestAnimationFrame(draw); })();
    return c.captureStream(15);
  } catch (e) { return null; }
}
async function startCamera() {
  const ip = await ipCameraStream('');
  if (ip) { $('cam').srcObject = ip; return; }
  try { $('cam').srcObject = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } } }); }
  catch (e) { say('ไม่พบกล้อง กรุณาตรวจสายกล้องแล้วเปิดโปรแกรมใหม่', 'bad'); }
}
function fitGuidance(){const heading=$('subtitle');if(!heading)return;heading.style.fontSize='1.16rem';const available=heading.clientWidth;if(available>0&&heading.scrollWidth>available){heading.style.fontSize=Math.max(11,18.56*available/heading.scrollWidth)+'px';}}
window.addEventListener('resize',fitGuidance);
var lastStatusText = '';
function say(text, kind) { const b = $('banner'); b.textContent = text; b.className = 'banner' + (kind ? ' ' + kind : ''); lastStatusText = text || ''; }
function applyCameraLook() {
  const rot = (((Number(display.rotate) || 0) % 360) + 360) % 360;
  const swap = rot === 90 || rot === 270;
  const cam = $('cam'); if (!cam) return;
  cam.style.width = swap ? '100cqh' : '100%';
  cam.style.height = swap ? '100cqw' : '100%';
  cam.style.transform = `rotate(${rot}deg)${display.mirror ? ' scaleX(-1)' : ''}`;
}
function showResult(d, captured) {
  const student = d.student || {};
  const ok = d.result === 'ok';
  $('waiting').style.display = 'none'; $('profile').className = 'profile show';
  $('profileAvatar').src = d.registered_face_url || d.avatar_url || '';
  $('profileName').textContent = student.full_name || d.message || 'ไม่พบข้อมูล';
  $('profileRole').textContent = student.person_type === 'visitor' ? 'ผู้มาเยือน / บุคลากรภายนอก' : student.person_type === 'staff'
    ? ['บุคลากร', student.department, student.position].filter(Boolean).join(' • ')
    : ['นักเรียน', student.class_room ? 'ชั้น ' + student.class_room : ''].filter(Boolean).join(' • ');
  $('profileClass').textContent = student.class_room || student.department || '—';
  $('profileId').textContent = student.student_code || '—';
  $('scanTime').textContent = serverNow().toLocaleTimeString('th-TH-u-ca-buddhist-nu-latn',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}) + ' น.';
  $('resultBar').className = 'resultBar' + (ok ? '' : ' bad');
  $('resultBar').textContent = ok ? (content.kiosk_success_label || 'บันทึกสำเร็จ') : d.message;
  setTimeout(() => { $('profile').className = 'profile'; $('waiting').style.display = ''; }, (d.next_delay_seconds || 5) * 1000);
}
let audioReady = false, thaiVoice = null, browserVoiceOk = false;
const clipCache = new Map();

function unlockAudio() {
  if (audioReady) return;
  audioReady = true;
  try { new AudioContext().resume(); } catch (e) {}
  if (window.speechSynthesis) speechSynthesis.resume();
}
document.addEventListener('click', unlockAudio, { once: true });
document.addEventListener('keydown', unlockAudio, { once: true });
document.addEventListener('touchstart', unlockAudio, { once: true });

function pickVoice() {
  if (!window.speechSynthesis) return;
  const voices = speechSynthesis.getVoices() || [];
  thaiVoice = voices.find((v) => (v.lang || '').toLowerCase().startsWith('th')) || null;
  browserVoiceOk = !!thaiVoice;
}
if (window.speechSynthesis) {
  pickVoice();
  speechSynthesis.onvoiceschanged = pickVoice;
}

function chime() {
  try {
    const ctx = new AudioContext();
    const osc = ctx.createOscillator(), gain = ctx.createGain();
    osc.frequency.value = 880; gain.gain.value = 0.12;
    osc.connect(gain).connect(ctx.destination);
    osc.start(); osc.stop(ctx.currentTime + 0.18);
  } catch (e) {}
}

async function speakOnDevice(text) {
  try {
    let url = clipCache.get(text);
    if (!url) {
      const res = await fetch('/local/api/public/kiosk/tts', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) return false;
      url = URL.createObjectURL(await res.blob());
      if (clipCache.size > 60) clipCache.clear();
      clipCache.set(text, url);
    }
    const audio = new Audio(url);
    audio.volume = Math.min(Math.max(Number(display.voice_volume || 1), 0), 1);
    audio.playbackRate = Math.min(Math.max(Number(display.voice_rate || 1), 0.5), 2);
    await audio.play();
    return true;
  } catch (e) { return false; }
}

async function speak(text) {
  if (!display.voice_enabled || !text) return;
  if (browserVoiceOk) {
    try {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = 'th-TH'; u.voice = thaiVoice;
      u.rate = Number(display.voice_rate || 1); u.volume = Number(display.voice_volume || 1);
      speechSynthesis.cancel(); speechSynthesis.speak(u);
      return;
    } catch (e) {}
  }
  const played = await speakOnDevice(text);
  if (!played) chime();
}

function drawRotated(v, c, w, h) {
  // Rotate the frame upright before the AI sees it, so a sideways camera still works.
  const rot = (((Number(display.rotate) || 0) % 360) + 360) % 360;
  const swap = rot === 90 || rot === 270;
  c.width = swap ? h : w; c.height = swap ? w : h;
  const ctx = c.getContext('2d');
  ctx.save(); ctx.translate(c.width / 2, c.height / 2); ctx.rotate(rot * Math.PI / 180);
  ctx.drawImage(v, -w / 2, -h / 2, w, h); ctx.restore();
}
function frame() {
  const v = $('cam'); if (!v.videoWidth) return null;
  const c = document.createElement('canvas');
  const w = Math.min(v.videoWidth, 960);
  drawRotated(v, c, w, Math.round(w * v.videoHeight / v.videoWidth));
  return c.toDataURL('image/jpeg', 0.82).split(',')[1];
}
// Live view: a small preview frame for the admin page, sent from the kiosk so
// staff can watch the queue over the school LAN. No video is stored.
function previewFrame(wide) {
  const v = $('cam'); if (!v.videoWidth) return null;
  const w = wide ? 480 : 320;
  const c = document.createElement('canvas');
  drawRotated(v, c, w, Math.round(w * v.videoHeight / v.videoWidth));
  return c.toDataURL('image/jpeg', wide ? 0.6 : 0.5);
}
// While staff are watching the live page the server asks for many more frames
// per second, so the admin sees smooth motion instead of a slideshow.
let previewDelay = 2000, previewSending = false, previewOkAt = 0, previewLoops = 0;
async function sendPreview() {
  if (display.live_view === false || previewSending) return;
  previewSending = true;
  try {
    const v = $('cam');
    // A paused or stalled camera is the usual reason the picture freezes on the
    // admin screen, so nudge it back to life before grabbing the frame.
    if (v && v.paused) { try { await v.play(); } catch (e) {} }
    const image = previewFrame(previewDelay < 500);
    if (image) {
      const res = await fetch('/local/api/public/kiosk/live', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ image, status: lastStatusText }),
      });
      const d = await res.json();
      previewDelay = Math.min(Math.max(Number(d.interval_ms) || 2000, 100), 5000);
      previewOkAt = Date.now();
    }
  } catch (e) { previewDelay = 2000; }
  previewSending = false;
}
async function previewLoop() {
  const mine = ++previewLoops;
  for (;;) {
    if (mine !== previewLoops) return;  // a newer loop took over
    await sendPreview();
    await new Promise((r) => setTimeout(r, previewDelay));
  }
}
previewLoop();
// Watchdog: if no frame reached the server for a while (stalled camera, a
// hung request, a browser that froze our timer) start the sender again so the
// admin page never sits on a frozen picture.
setInterval(() => {
  if (display.live_view === false) return;
  if (previewOkAt && Date.now() - previewOkAt < 12000) return;
  previewSending = false;
  previewDelay = 1000;
  previewLoop();
}, 8000);

async function tick() {
  if (busy || Date.now() < pausedUntil) return;
  const image = frame(); if (!image) return;
  busy = true;
  try {
    const res = await fetch('/scan', { method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ image }) });
    const d = await res.json();
    // Any face at the screen counts as activity, so the stats board steps
    // aside and the camera keeps scanning without a manual touch.
    if (d.result !== 'no_face') bumpActivity();
    if (d.result === 'ok') {
      say(d.message, 'ok'); showResult(d, 'data:image/jpeg;base64,' + image); speak(d.speak); loadRecent(); loadStats();
      pausedUntil = Date.now() + (d.next_delay_seconds || 5) * 1000;
    } else if (d.result === 'duplicate' || d.result === 'denied') {
      say(d.message, 'bad'); showResult(d, 'data:image/jpeg;base64,' + image); speak(d.speak); pausedUntil = Date.now() + 3000;
    } else if (d.message && d.result !== 'no_face') { say(d.message); }
    else { say($('subtitle').textContent); }
  } catch (e) {}
  busy = false;
}
async function loadBrand() {
  try {
    const c = await (await fetch('/local/api/public/kiosk/content')).json(); content = c;
    document.documentElement.style.setProperty('--primary', c.theme_primary || '#1d6fe0');
    document.documentElement.style.setProperty('--accent', c.theme_accent || '#0ea5e9');
    document.documentElement.style.setProperty('--ink', c.theme_ink || '#132a4f');
    $('school').textContent = c.school_name || c.brand_name || 'FaceGate';
    $('kioskTitle').textContent = c.kiosk_title || 'ระบบสแกนใบหน้าเข้า-ออกโรงเรียน';
    let sub = c.kiosk_subtitle || 'กรุณายืนให้ใบหน้าตรงกับกรอบใบหน้าบนหน้าจอ';
    if (sub === 'กรุณามองกล้องในกรอบวงรี' || sub === 'ยืนให้ใบหน้าอยู่ในกรอบทีละคน') sub = 'กรุณายืนให้ใบหน้าตรงกับกรอบใบหน้าบนหน้าจอ';
    $('subtitle').textContent = sub;
    fitGuidance();
    const school = c.school_name || c.brand_name || 'โรงเรียนของเรา';
    let welcome = c.kiosk_welcome || 'ยินดีต้อนรับเข้าสู่';
    if (welcome === 'ยินดีต้อนรับกลับโรงเรียน!' || welcome === 'ยินดีต้อนรับกลับโรงเรียน') welcome = 'ยินดีต้อนรับเข้าสู่';
    $('welcome').textContent = welcome.includes('{school}') ? welcome.replaceAll('{school}', school) : welcome + school;
    $('liveLabel').textContent = c.kiosk_live_label || 'กล้องสด';
    $('todayLabel').textContent = c.kiosk_today_label === 'เข้าเรียนวันนี้' ? 'วันนี้' : (c.kiosk_today_label || 'วันนี้');
    $('classLabel').textContent = c.kiosk_class_label || 'ชั้นเรียน'; $('idLabel').textContent = c.kiosk_id_label || 'รหัส'; $('timeLabel').textContent = c.kiosk_time_label || 'เวลาเข้า-ออก';
    if ($('saverTitle')) $('saverTitle').textContent = (c.school_name || '') + ' — สถิติวันนี้';
    if (c.logo_url) {
      $('logo').src = c.logo_url; $('logo').style.display = 'block'; $('logoFallback').style.display = 'none';
      if ($('saverLogo')) { $('saverLogo').src = c.logo_url; $('saverLogo').style.display = 'block'; }
      $('saverBrandLogo').src = c.logo_url; $('saverBrandLogo').style.display = 'block'; $('saverBrandMark').style.display = 'none';
    }
  } catch (e) {}
}
async function loadRecent() {
  try {
    const data = await (await fetch('/local/api/public/kiosk/recent')).json();
    display = data.display || display;
    broadcastMedia = data.broadcast_media || [];
    applyCameraLook();$('clock').parentElement.style.display=display.show_clock===false?'none':'';
    if (display.news_enabled && display.news_text) {
      $('newsBox').style.display = 'block';
      $('news').textContent = (display.news_text + '   •   ').repeat(8);
    } else { $('newsBox').style.display = 'none'; }
    $('list').innerHTML = (display.show_recent ? (data.items || []) : []).map((i) => `
      <div class="item"><img src="${i.snapshot_url || i.avatar_url || ''}" alt="" />
        <div><b>${esc(i.name)}</b><span>${esc(i.detail || '')} • ${new Date(i.scanned_at).toLocaleTimeString('th-TH-u-ca-buddhist-nu-latn',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hour12:false})}</span></div>
        <div class="tag ${i.direction === 'out' ? 'out' : ''}">${i.direction === 'out' ? 'ออก' : 'เข้า'}</div></div>`).join('')
      || '<div style="color:#94a3b8;font-size:.9rem">ยังไม่มีการสแกนวันนี้</div>';
  } catch (e) {}
}
let serverOffset = 0; // real Thai time minus this PC's clock
function serverNow() { return new Date(Date.now() + serverOffset); }
async function loadStats() {
  try {
    const s = await (await fetch('/local/api/public/kiosk/today-stats')).json();
    if (s.server_time) { const t = Date.parse(s.server_time); if (!isNaN(t)) serverOffset = t - Date.now(); }
    $('sStudents').textContent = s.students_present || 0;
    $('sStaff').textContent = s.staff_present || 0;
    // Visitor QR code: only shown while the admin keeps the mode open.
    const vBox = $('visitorBox');
    if (s.visitor_register_enabled) {
      const url = location.origin + '/visit';
      $('visitorQr').src = '/local/api/public/visit/qr.svg';
      $('visitorUrl').textContent = url;
      $('visitorCount').textContent = s.visitors_present || 0;
      vBox.style.display = 'flex';vBox.parentElement.classList.add('has-visitor');
    } else {
      vBox.style.display = 'none';vBox.parentElement.classList.remove('has-visitor');
    }
    $('studentTotal').textContent = s.total_students || 0; $('studentPresent').textContent = s.students_present || 0; $('studentAbsent').textContent = s.absent_students || 0;
    $('staffTotal').textContent = s.total_staff || 0; $('staffPresent').textContent = s.staff_present || 0; $('staffAbsent').textContent = s.absent_staff || 0;
    $('saverSchool').textContent = s.school_name || 'โรงเรียนของเรา'; $('saverDate').textContent = serverNow().toLocaleDateString('th-TH-u-ca-buddhist-nu-latn',{timeZone:'Asia/Bangkok',weekday:'long',day:'numeric',month:'long',year:'numeric'});
    checkinOnly = !!s.checkin_only;
    idleMinutes = Number(s.idle_stats_minutes || 0);
    statsMode = s.screensaver_mode === 'stats';
    windowsClosed = !!s.windows_closed;
    applySaver();
    // CCTV mode: the screen may rest, but the camera keeps watching and keeps
    // feeding the live page, so make sure the video never pauses.
    const v = $('cam');
    if (v && v.paused) { try { await v.play(); } catch (e) {} }
  } catch (e) {}
}
let statsMode = true, windowsClosed = false, checkinOnly = false, idleMinutes = 0;
let lastActivity = Date.now();
function bumpActivity() { lastActivity = Date.now(); applySaver(); }
function applySaver() {
  const idle = idleMinutes > 0 && Date.now() - lastActivity > idleMinutes * 60000;
  const show = statsMode && (windowsClosed || idle);
  $('saver').className = 'saver' + (show ? ' show' : '');
  if (show) showBroadcast(); else stopBroadcast();
}
let broadcastPlaying = null;
function stopBroadcast(){if(broadcastTimer)clearTimeout(broadcastTimer);broadcastTimer=null;const video=$('saverMedia').querySelector('video');if(video)video.pause();}
function showBroadcast() {
  const box=$('saverMedia');if(!box)return;
  if(!broadcastMedia.length){stopBroadcast();if(broadcastPlaying){box.replaceChildren();const center=document.createElement('div');center.className='saverCenter';if(content.logo_url){const logo=document.createElement('img');logo.className='saverLogo';logo.src=content.logo_url;logo.alt='';center.append(logo);}const title=document.createElement('h2');title.id='saverTitle';title.textContent=content.school_name||'สถิติวันนี้';center.append(title);box.append(center);broadcastPlaying=null;}return;}
  const item=broadcastMedia[broadcastIndex%broadcastMedia.length];
  const key=JSON.stringify([item.id,item.url,item.volume,item.duration_seconds]);
  if(broadcastPlaying===key){const video=box.querySelector('video');if(video&&video.paused)video.play().catch(()=>{});if(video||broadcastTimer)return;}
  stopBroadcast();broadcastPlaying=key;box.replaceChildren();
  if(item.media_type==='video'){
    const video=document.createElement('video');video.src=item.url;video.autoplay=true;video.playsInline=true;video.loop=broadcastMedia.length===1;video.volume=Math.min(Math.max(item.volume??30,0),100)/100;video.muted=video.volume===0;
    box.append(video);video.onended=nextBroadcast;video.onerror=()=>{broadcastTimer=setTimeout(nextBroadcast,3000);};
    video.play().catch(()=>{video.muted=true;video.play().catch(()=>{});});
  }else{const image=document.createElement('img');image.src=item.url;image.alt=item.title||'';box.append(image);broadcastTimer=setTimeout(nextBroadcast,Math.max(3,item.duration_seconds||10)*1000);}
}
function nextBroadcast(){stopBroadcast();broadcastPlaying=null;broadcastIndex=(broadcastIndex+1)%Math.max(1,broadcastMedia.length);if($('saver').classList.contains('show'))showBroadcast();}
function wake(){lastActivity=Date.now();$('saver').className='saver';stopBroadcast();}

window.addEventListener('pointerdown', bumpActivity);
window.addEventListener('keydown', bumpActivity);
function clock() {
  const now = serverNow();
  $('clock').textContent = now.toLocaleTimeString('th-TH-u-ca-buddhist-nu-latn', { timeZone:'Asia/Bangkok', hour: '2-digit', minute: '2-digit', second:'2-digit', hour12:false });
  $('date').textContent = now.toLocaleDateString('th-TH-u-ca-buddhist-nu-latn', { timeZone:'Asia/Bangkok', weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
}
loadBrand(); startCamera(); loadRecent(); loadStats(); clock();
setInterval(tick, 150); setInterval(loadRecent, 15000); setInterval(loadStats, 60000);
setInterval(applySaver, 5000);
setInterval(clock, 1000); setInterval(loadBrand, 15000);
</script>
<div id="licBanner" style="display:none;position:fixed;left:0;right:0;bottom:0;z-index:9999;background:#B7791F;color:#fff;font:600 15px Manrope,'Noto Sans Thai',sans-serif;text-align:center;padding:8px 12px"></div>
<script>
async function checkLicense(){
  try{
    const s = await fetch('/local/api/public/license').then(r=>r.json());
    if(!s.setup_done && !s.has_key){
      const st = await fetch('/local/api/local/auth/status').then(r=>r.json());
      if(!st.configured){ location.href='/setup'; return; }
    }
    const b = document.getElementById('licBanner');
    let t = '';
    if(!s.has_key) t = 'ยังไม่ได้ใส่รหัสใบอนุญาต — ระบบยังสแกนได้ตามปกติ กรุณาติดต่อผู้จำหน่าย';
    else if(!s.valid) t = (s.error || 'รหัสใบอนุญาตไม่ถูกต้อง') + ' — ระบบยังสแกนได้ตามปกติ';
    else if(s.expired) t = 'ใบอนุญาตหมดอายุแล้ว — ระบบยังสแกนได้และข้อมูลไม่หาย กรุณาต่ออายุ';
    b.textContent = t; b.style.display = t ? 'block' : 'none';
    document.body.classList.toggle('license-warning',!!t);
  }catch(e){}
}
checkLicense(); setInterval(checkLicense, 3600000);
</script>
</body>
</html>
"""


VISIT_HTML = r"""<!doctype html>
<html lang="th">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>ลงทะเบียนผู้มาเยือน</title>
<style>
*{box-sizing:border-box}
body{margin:0;font-family:"Noto Sans Thai",system-ui,sans-serif;background:#f1f5f9;color:#0f172a}
.wrap{max-width:520px;margin:0 auto;padding:18px}
h1{font-size:1.3rem;margin:.2rem 0}
p.lead{color:#64748b;font-size:.9rem;margin-top:0}
.card{background:#fff;border:1px solid #e2e8f0;border-radius:18px;padding:16px;margin-bottom:14px}
label{display:block;font-size:.82rem;color:#475569;margin:10px 0 4px}
input,select,textarea{width:100%;padding:10px;border:1px solid #cbd5e1;border-radius:12px;font:inherit}
video,canvas,img#shot{width:100%;border-radius:14px;background:#0f172a;aspect-ratio:4/3;object-fit:cover}
button{width:100%;padding:13px;border:0;border-radius:14px;background:#1d4ed8;color:#fff;font:inherit;font-weight:700;margin-top:12px}
button.ghost{background:#e2e8f0;color:#0f172a}
.msg{margin-top:10px;font-size:.88rem}
.bad{color:#dc2626}
.ok{background:#dcfce7;border:1px solid #16a34a;border-radius:14px;padding:14px;text-align:center}
.code{font-size:1.6rem;font-weight:800;color:#15803d;letter-spacing:1px}
</style>
</head>
<body>
<div class="wrap">
  <h1 id="title">ลงทะเบียนเข้าโรงเรียน</h1>
  <p class="lead">สำหรับผู้มาเยือนและบุคลากรภายนอก ใช้ได้เฉพาะวันนี้</p>
  <div id="closed" class="card" style="display:none">ขณะนี้ยังไม่เปิดรับลงทะเบียนผู้มาเยือน กรุณาติดต่อเจ้าหน้าที่</div>
  <div id="done" class="card" style="display:none">
    <div class="ok"><div>ลงทะเบียนสำเร็จ</div><div class="code" id="doneCode"></div>
    <div id="doneName"></div><small>กรุณาไปสแกนใบหน้าที่ตู้สแกนหน้าโรงเรียน</small></div>
  </div>
  <form id="form" class="card" style="display:none" onsubmit="return submitForm(event)">
    <label>ชื่อ-นามสกุล *</label><input id="full_name" required maxlength="120"/>
    <label>เพศ</label>
    <select id="gender"><option value="">ไม่ระบุ</option><option value="male">ชาย</option><option value="female">หญิง</option></select>
    <label>สังกัด / อาชีพ</label><input id="affiliation" maxlength="120"/>
    <label>เหตุผลในการเข้าโรงเรียน</label><textarea id="reason" rows="2" maxlength="300"></textarea>
    <label>ภาพใบหน้า *</label>
    <video id="cam" autoplay playsinline muted></video>
    <img id="shot" style="display:none" alt="ภาพใบหน้าที่ถ่าย"/>
    <button type="button" class="ghost" id="shotBtn" onclick="takePhoto()">ถ่ายภาพใบหน้า</button>
    <button type="submit" id="send">ลงทะเบียน</button>
    <div class="msg bad" id="msg"></div>
  </form>
</div>
<canvas id="canvas" style="display:none"></canvas>
<script>
const $ = (id) => document.getElementById(id);
let photo = null;
async function boot() {
  try {
    const s = await (await fetch('/local/api/public/visit/status')).json();
    if (s.school_name) { $('title').textContent = 'ลงทะเบียนเข้า' + s.school_name; document.title = 'ลงทะเบียนผู้มาเยือน · ' + s.school_name; }
    if (!s.enabled) { $('closed').style.display = 'block'; return; }
  } catch (e) {}
  $('form').style.display = 'block';
  try { $('cam').srcObject = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' } }); }
  catch (e) { $('msg').textContent = 'ไม่สามารถเปิดกล้องได้ กรุณาอนุญาตการใช้กล้อง'; }
}
function takePhoto() {
  const cam = $('cam'), c = $('canvas');
  c.width = cam.videoWidth || 640; c.height = cam.videoHeight || 480;
  c.getContext('2d').drawImage(cam, 0, 0, c.width, c.height);
  photo = c.toDataURL('image/jpeg', 0.9);
  $('shot').src = photo; $('shot').style.display = 'block'; $('cam').style.display = 'none';
  $('shotBtn').textContent = 'ถ่ายใหม่';
  $('cam').style.display = 'none';
}
async function submitForm(e) {
  e.preventDefault();
  $('msg').textContent = '';
  if (!photo) { $('msg').textContent = 'กรุณาถ่ายภาพใบหน้าก่อนลงทะเบียน'; return false; }
  $('send').disabled = true; $('send').textContent = 'กำลังลงทะเบียน…';
  try {
    const res = await fetch('/local/api/public/visit/register', {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        full_name: $('full_name').value, gender: $('gender').value,
        affiliation: $('affiliation').value, reason: $('reason').value, photo,
      }),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || 'ลงทะเบียนไม่สำเร็จ');
    $('form').style.display = 'none';
    $('doneCode').textContent = d.code; $('doneName').textContent = d.full_name;
    $('done').style.display = 'block';
    const cam = $('cam');
    if (cam.srcObject) cam.srcObject.getTracks().forEach((t) => t.stop());
  } catch (err) {
    $('msg').textContent = err.message || 'ลงทะเบียนไม่สำเร็จ กรุณาลองใหม่';
    $('send').disabled = false; $('send').textContent = 'ลงทะเบียน';
  }
  return false;
}
boot();
</script>
</body>
</html>
"""
