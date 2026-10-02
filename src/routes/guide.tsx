import { createFileRoute, Link } from "@tanstack/react-router";
import { Printer } from "lucide-react";
import { Button } from "@/components/ui/button";

export const Route = createFileRoute("/guide")({
  head: () => ({
    meta: [
      { title: "คู่มือติดตั้ง FaceGate | ตู้สแกนใบหน้าโรงเรียน" },
      { name: "description", content: "คู่มือติดตั้ง FaceGate ทีละขั้น: โปรแกรม กล้อง ประตู รหัสใบอนุญาต และการแก้ปัญหาที่พบบ่อย พิมพ์เป็น PDF ได้" },
      { property: "og:title", content: "คู่มือติดตั้ง FaceGate" },
      { property: "og:description", content: "ติดตั้งตู้สแกนใบหน้าโรงเรียนทีละขั้น พร้อมวิธีแก้ปัญหาที่พบบ่อย" },
      { property: "og:type", content: "article" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Guide,
});

const sections: { title: string; items: string[] }[] = [
  {
    title: "1. เตรียมเครื่อง",
    items: [
      "ซีพียู Intel Celeron J4125 ขึ้นไป (แนะนำ N100) · แรม 8 GB · SSD 64 GB",
      "Windows 10/11 64-bit หรือ Ubuntu 20.04 ขึ้นไป",
      "เว็บแคม 720p ขึ้นไป หรือกล้อง IP ที่มีที่อยู่ RTSP",
      "รุ่น All-in-One ต้องต่ออินเทอร์เน็ต · รุ่น Standalone ไม่ต้องใช้เน็ต",
    ],
  },
  {
    title: "2. ติดตั้งโปรแกรม",
    items: [
      "Windows: ดาวน์โหลด FaceGate-<รุ่น>-Setup.exe ดับเบิลคลิก กด Next ยอมรับเงื่อนไข เลือกสร้างไอคอนและเปิดอัตโนมัติ แล้วกด Install",
      "Linux: sudo apt install ./FaceGate-<รุ่น>-linux-amd64.deb แล้วเปิด FaceGate จากเมนูโปรแกรม",
      "ถอนการติดตั้ง: Windows ไปที่ Settings → Apps → FaceGate · Linux ใช้ sudo apt remove facegate-<รุ่น>",
    ],
  },
  {
    title: "3. ตั้งค่าครั้งแรก (Standalone)",
    items: [
      "เปิดโปรแกรมครั้งแรกจะเข้าตัวช่วยตั้งค่า 5 ขั้น",
      "ใส่รหัสใบอนุญาต (ขึ้นต้น FG1.) ระบบจะตั้งชื่อโรงเรียนให้ตามรหัส",
      "ตั้งรหัสผู้ดูแลอย่างน้อย 6 ตัวอักษร",
      "เลือกกล้อง: เว้นว่างเพื่อใช้เว็บแคม หรือใส่ที่อยู่ RTSP แล้วดูภาพทดสอบ",
      "ทดสอบประตู (ข้ามได้ถ้าไม่มี) แล้วกดเสร็จสิ้น",
      "All-in-One: ใส่ Device Key จากหลังบ้านเว็บ เมนู “ติดตั้งโปรแกรม”",
    ],
  },
  {
    title: "4. ติดตั้งกล้อง",
    items: [
      "ติดกล้องสูง 140–150 ซม. ก้มลง 5–10 องศา",
      "ทำจุดยืนบนพื้นห่างกล้อง 60–90 ซม.",
      "ให้แสงส่องหน้าคน อย่าหันกล้องเข้าหาหน้าต่างหรือแสงจ้า",
      "ลงทะเบียนใบหน้าคนละ 3–5 ภาพ (หน้าตรง เงยเล็กน้อย ก้มเล็กน้อย)",
    ],
  },
  {
    title: "5. ติดตั้งประตู",
    items: [
      "ต่อบอร์ด micro:bit หรือ ESP32 ผ่านสาย USB: รีเลย์ที่ P0 บัซเซอร์ที่ P1 เซอร์โวที่ P2",
      "ใช้ไฟเลี้ยงแยกสำหรับกลอนไฟฟ้า อย่าดึงไฟจากบอร์ดโดยตรง",
      "ทดสอบเปิดจากหลังบ้าน เมนู “ประตู”",
    ],
  },
  {
    title: "6. แก้ปัญหาที่พบบ่อย",
    items: [
      "ไม่มีภาพกล้อง: ถอด–เสียบกล้องใหม่ ปิดโปรแกรมอื่นที่ใช้กล้อง หรือตรวจที่อยู่ RTSP",
      "สแกนไม่ติด: ยืนตรงกรอบ เพิ่มแสง และลงทะเบียนภาพเพิ่ม",
      "ตู้ไม่ขึ้นในหลังบ้าน (All-in-One): ตรวจ Device Key และอินเทอร์เน็ต",
      "ประตูไม่เปิด: ตรวจสาย USB และไฟเลี้ยงกลอน",
      "ขึ้นแถบเตือนใบอนุญาต: ติดต่อผู้จำหน่ายเพื่อต่ออายุ ระบบยังสแกนได้ตามปกติ",
    ],
  },
];

function Guide() {
  return (
    <main className="min-h-screen bg-background text-foreground print:bg-white">
      <div className="mx-auto max-w-3xl px-6 py-10">
        <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
          <Link to="/download" className="text-sm text-primary">← กลับหน้าดาวน์โหลด</Link>
          <Button onClick={() => window.print()}><Printer className="size-4" /> พิมพ์ / บันทึกเป็น PDF</Button>
        </div>
        <h1 className="mt-6 font-display text-3xl font-bold">คู่มือติดตั้ง FaceGate</h1>
        <p className="mt-2 text-muted-foreground">ติดตั้งตู้สแกนใบหน้าโรงเรียนทีละขั้น สำหรับรุ่น All-in-One และ Standalone</p>
        <div className="mt-8 space-y-6">
          {sections.map((s) => (
            <section key={s.title} className="break-inside-avoid rounded-2xl border bg-card p-5">
              <h2 className="font-display text-xl font-bold">{s.title}</h2>
              <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
                {s.items.map((i) => <li key={i}>{i}</li>)}
              </ul>
            </section>
          ))}
        </div>
      </div>
    </main>
  );
}
