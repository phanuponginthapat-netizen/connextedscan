"""First-run setup wizard for FaceGate Standalone (served at /setup)."""

SETUP_HTML = r"""<!doctype html><html lang="th"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>ตั้งค่าครั้งแรก | FaceGate</title>
<style>
:root{--bg:#F7FAFC;--blue:#1677B8;--green:#16A36A;--ink:#263746;--mute:#6B7C8C;--line:#DCE6EE}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:Manrope,"Noto Sans Thai",system-ui,sans-serif}
header{background:linear-gradient(120deg,#0F5E93,var(--blue));color:#fff;padding:22px 28px}
h1,h2{font-family:Sora,"Noto Sans Thai",system-ui,sans-serif;margin:0}h1{font-size:22px}
main{max-width:720px;margin:28px auto;padding:0 18px}
.steps{display:flex;gap:6px;margin-bottom:18px}.steps span{flex:1;height:6px;border-radius:6px;background:var(--line)}
.steps span.on{background:var(--green)}
.card{background:#fff;border:1px solid var(--line);border-radius:16px;padding:24px;box-shadow:0 8px 24px rgba(22,119,184,.08)}
label{display:block;font-weight:600;margin:14px 0 6px}input,textarea{width:100%;padding:12px;border:1px solid var(--line);border-radius:10px;font:inherit}
textarea{min-height:90px;font-family:monospace;font-size:12px}
.row{display:flex;gap:10px;justify-content:space-between;margin-top:22px}
button{border:0;border-radius:10px;padding:12px 20px;font:inherit;font-weight:700;cursor:pointer;background:var(--blue);color:#fff}
button.ghost{background:#EAF2F8;color:var(--blue)}p.mute{color:var(--mute);margin:6px 0 0}
.msg{margin-top:12px;font-weight:600}.err{color:#C0392B}.ok{color:var(--green)}
img.cam{width:100%;aspect-ratio:4/3;object-fit:cover;background:#0b1620;border-radius:12px;margin-top:12px}
</style></head><body>
<header><h1>FaceGate · ตัวช่วยตั้งค่าครั้งแรก</h1><p style="margin:4px 0 0;opacity:.85">5 ขั้นตอน ใช้เวลาประมาณ 3 นาที</p></header>
<main><div class="steps" id="steps"></div><div class="card" id="card"></div></main>
<script>
const API="/local/api";let step=0,token=sessionStorage.getItem("fg_setup_token")||"";
const total=5;
async function j(url,opt={}){opt.headers=Object.assign({"Content-Type":"application/json"},token?{"X-Local-Token":token}:{},opt.headers||{});
 const r=await fetch(url,opt);const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.detail||"ไม่สำเร็จ");return d}
function msg(t,ok){document.getElementById("msg").innerHTML='<div class="msg '+(ok?"ok":"err")+'">'+t+'</div>'}
function nav(back,nextLabel,skip){return '<div id="msg"></div><div class="row">'+(back?'<button class="ghost" onclick="go(-1)">ย้อนกลับ</button>':'<span></span>')+
 '<span>'+(skip?'<button class="ghost" onclick="go(1)">ข้าม</button> ':'')+'<button id="next">'+nextLabel+'</button></span></div>'}
function go(d){step=Math.max(0,Math.min(total-1,step+d));render()}
const views=[
()=>`<h2>1. รหัสใบอนุญาต</h2><p class="mute">วางรหัสที่ได้รับจากผู้จำหน่าย (ขึ้นต้นด้วย FG1.) ตรวจได้แม้ไม่มีอินเทอร์เน็ต</p>
<label>รหัสใบอนุญาต</label><textarea id="lic"></textarea>`+nav(false,"ตรวจรหัสและไปต่อ"),
()=>`<h2>2. ข้อมูลโรงเรียน</h2><p class="mute">ชื่อโรงเรียนมาจากรหัสใบอนุญาต โลโก้และข้อความหน้าจอตั้งเพิ่มได้ภายหลังในหลังบ้าน</p>
<label>ชื่อโรงเรียน</label><input id="school" readonly>`+nav(true,"ถัดไป"),
()=>`<h2>3. รหัสผู้ดูแล</h2><p class="mute">ใช้เข้าหลังบ้านของเครื่องนี้ ยาวอย่างน้อย 6 ตัวอักษร</p>
<label>รหัสผ่าน</label><input id="pw" type="password"><label>ยืนยันรหัสผ่าน</label><input id="pw2" type="password">`+nav(true,"บันทึกรหัส"),
()=>`<h2>4. กล้อง</h2><p class="mute">เว้นว่างเพื่อใช้เว็บแคม หรือใส่ที่อยู่กล้อง IP เช่น rtsp://user:pass@192.168.1.64:554/stream1</p>
<label>กล้อง IP / RTSP</label><input id="cam" placeholder="เว้นว่าง = เว็บแคม"><img class="cam" id="camimg" alt="ภาพจากกล้อง">`+nav(true,"บันทึกและไปต่อ"),
()=>`<h2>5. ทดสอบประตู</h2><p class="mute">ถ้าต่อชุดประตูไว้ กดทดสอบแล้วประตูควรเปิด 3 วินาที ไม่มีประตูกดข้ามได้</p>
<button class="ghost" id="door">ทดสอบเปิดประตู</button>`+nav(true,"เสร็จสิ้น",false)
];
async function render(){
 document.getElementById("steps").innerHTML=Array.from({length:total},(_,i)=>'<span class="'+(i<=step?"on":"")+'"></span>').join("");
 document.getElementById("card").innerHTML=views[step]();const next=document.getElementById("next");
 if(step===0)next.onclick=async()=>{try{const d=await j(API+"/local/setup/license",{method:"POST",body:JSON.stringify({license_key:document.getElementById("lic").value})});
  msg("ใช้ได้: "+d.school+(d.expired?" (หมดอายุแล้ว — ใช้งานได้แต่ควรต่ออายุ)":" ถึง "+d.expires),true);setTimeout(()=>go(1),700)}catch(e){msg(e.message)}};
 if(step===1){const s=await fetch(API+"/public/license").then(r=>r.json());document.getElementById("school").value=s.school||"";next.onclick=()=>go(1)}
 if(step===2){const st=await fetch(API+"/local/auth/status").then(r=>r.json());
  if(st.configured&&!token){document.querySelector("#card p").textContent="ตั้งรหัสไว้แล้ว ใส่รหัสเดิมเพื่อเข้าสู่ระบบ";document.getElementById("pw2").parentNode;}
  next.onclick=async()=>{const pw=document.getElementById("pw").value;
   try{if(st.configured){token=(await j(API+"/local/auth/login",{method:"POST",body:JSON.stringify({password:pw})})).token}
    else{if(pw!==document.getElementById("pw2").value)return msg("รหัสผ่านทั้งสองช่องไม่ตรงกัน");token=(await j(API+"/local/auth/setup",{method:"POST",body:JSON.stringify({password:pw})})).token}
    sessionStorage.setItem("fg_setup_token",token);go(1)}catch(e){msg(e.message)}}}
 if(step===3){document.getElementById("camimg").src="/camera/stream.mjpg?t="+Date.now();
  try{const s=(await j(API+"/local/settings")).settings;document.getElementById("cam").value=s.camera_url||""}catch(e){}
  next.onclick=async()=>{try{await j(API+"/local/settings",{method:"POST",body:JSON.stringify({camera_url:document.getElementById("cam").value.trim()})});go(1)}catch(e){msg(e.message)}}}
 if(step===4){document.getElementById("door").onclick=async()=>{try{const r=await fetch("/door/test",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({seconds:3})}).then(r=>r.json());
   msg(r.ok?"ส่งคำสั่งเปิดประตูแล้ว":"ไม่พบชุดประตู ตรวจสาย USB แล้วลองใหม่",r.ok)}catch(e){msg("ไม่พบชุดประตู")}};
  next.onclick=async()=>{try{await j(API+"/local/setup/done",{method:"POST"});sessionStorage.removeItem("fg_setup_token");location.href="/admin"}catch(e){msg(e.message)}}}
}
render();
</script></body></html>"""
