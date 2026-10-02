import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { z } from "zod";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2, Rocket, ScanFace, ShieldCheck, Users, Wallet, WifiOff, DoorOpen, Siren } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useCms } from "@/lib/cms-client";
import { supabase } from "@/integrations/supabase/client";

export const Route = createFileRoute("/pitch")({
  head: () => ({
    meta: [
      { title: "FaceGate | นำเสนอโครงการและร่วมสนับสนุน" },
      { name: "description", content: "โครงการ FaceGate ระบบสแกนใบหน้าเข้าโรงเรียนที่ใช้ได้แม้ไม่มีเน็ต เปิดรับผู้สนับสนุนและโรงเรียนนำร่อง" },
      { property: "og:title", content: "FaceGate | นำเสนอโครงการและร่วมสนับสนุน" },
      { property: "og:description", content: "ร่วมสนับสนุนระบบสแกนใบหน้าเพื่อความปลอดภัยของโรงเรียนไทย" },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Pitch,
});

const leadSchema = z.object({
  full_name: z.string().trim().min(1, "กรุณากรอกชื่อ").max(120),
  organization: z.string().trim().max(160).optional(),
  email: z.string().trim().email("อีเมลไม่ถูกต้อง").max(200),
  phone: z.string().trim().max(40).optional(),
  interest: z.enum(["invest", "sponsor", "pilot", "partner", "other"]),
  message: z.string().trim().max(2000).optional(),
});

const interests = [
  { v: "invest", l: "ร่วมลงทุน" },
  { v: "sponsor", l: "สนับสนุนทุน/อุปกรณ์" },
  { v: "pilot", l: "โรงเรียนนำร่อง" },
  { v: "partner", l: "พันธมิตรธุรกิจ" },
  { v: "other", l: "อื่น ๆ" },
] as const;

function Pitch() {
  const { t } = useCms();
  const [form, setForm] = useState({ full_name: "", organization: "", email: "", phone: "", interest: "invest", message: "" });
  const [sending, setSending] = useState(false);
  const [done, setDone] = useState(false);

  async function submit(e: React.FormEvent): Promise<void> {
    e.preventDefault();
    const parsed = leadSchema.safeParse(form);
    if (!parsed.success) { toast.error(parsed.error.issues[0]?.message ?? "ข้อมูลไม่ครบ"); return; }
    setSending(true);
    const d = parsed.data;
    const { error } = await supabase.from("investor_leads").insert({
      full_name: d.full_name, email: d.email, interest: d.interest,
      organization: d.organization || null, phone: d.phone || null, message: d.message || null,
    });
    setSending(false);
    if (error) { toast.error("ส่งไม่สำเร็จ กรุณาลองใหม่"); return; }
    setDone(true);
  }

  const features = [
    { icon: ScanFace, title: "ArcFace ในเครื่อง", body: "ตรวจใบหน้าในเครื่องตู้ ยืนยัน 3 ภาพก่อนบันทึก" },
    { icon: WifiOff, title: "ใช้ได้แม้ไม่มีเน็ต", body: "รุ่น Standalone เก็บข้อมูลในโรงเรียนทั้งหมด" },
    { icon: DoorOpen, title: "ประตูอัจฉริยะ", body: "เปิดประตูหรือไม้กั้นอัตโนมัติเมื่อยืนยันตัวตนสำเร็จ" },
    { icon: Users, title: "ระบบผู้มาเยือน", body: "ลงทะเบียนผ่าน QR และเข้าได้เฉพาะวันที่ลงทะเบียน" },
    { icon: Siren, title: "เตือนผู้บุกรุก", body: "เก็บภาพคนที่ไม่ได้ลงทะเบียนและแจ้งหลังบ้านทันที" },
    { icon: ShieldCheck, title: "ข้อมูลเป็นของโรงเรียน", body: "ไม่ส่งใบหน้าไปเก็บที่อื่น สอดคล้องแนวทาง PDPA" },
  ];
  const metrics = [1, 2, 3, 4].map((i) => ({ v: t(`pitch.metric_${i}_value`), l: t(`pitch.metric_${i}_label`) }));

  return (
    <div className="min-h-screen bg-background text-foreground" style={{ fontFamily: "Manrope, 'Noto Sans Thai', system-ui, sans-serif" }}>
      <header className="sticky top-0 z-20 border-b bg-background/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
          <Link to="/" className="flex items-center gap-2 font-bold text-primary"><ScanFace className="size-6" />{t("brand.name")}</Link>
          <div className="flex gap-2">
            <Button asChild variant="ghost" size="sm"><Link to="/download">ดาวน์โหลด</Link></Button>
            <Button asChild size="sm"><a href="#contact">ร่วมสนับสนุน</a></Button>
          </div>
        </div>
      </header>

      <section className="bg-gradient-to-br from-primary to-accent text-primary-foreground">
        <div className="mx-auto max-w-6xl px-5 py-20 md:py-28">
          <p className="mb-4 inline-block rounded-full bg-primary-foreground/15 px-4 py-1 text-sm">{t("pitch.eyebrow")}</p>
          <h1 className="max-w-3xl text-4xl font-extrabold leading-tight md:text-5xl" style={{ fontFamily: "Sora, 'Noto Sans Thai', sans-serif" }}>{t("pitch.title")}</h1>
          <p className="mt-5 max-w-2xl text-lg opacity-90">{t("pitch.subtitle")}</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button asChild size="lg" variant="secondary"><a href="#contact">ขอนัดคุย</a></Button>
            <Button asChild size="lg" variant="outline" className="border-primary-foreground/40 bg-transparent text-primary-foreground hover:bg-primary-foreground/10"><Link to="/kiosk">ดูตัวอย่างตู้สแกน</Link></Button>
          </div>
        </div>
      </section>

      <section className="mx-auto -mt-10 grid max-w-6xl grid-cols-2 gap-4 px-5 md:grid-cols-4">
        {metrics.map((m) => (
          <div key={m.l} className="rounded-2xl border bg-card p-5 shadow-sm">
            <div className="text-2xl font-extrabold text-primary md:text-3xl">{m.v}</div>
            <div className="mt-1 text-sm text-muted-foreground">{m.l}</div>
          </div>
        ))}
      </section>

      <section className="mx-auto grid max-w-6xl gap-10 px-5 py-16 md:grid-cols-2">
        <div>
          <h2 className="mb-5 text-2xl font-bold">{t("pitch.problem_title")}</h2>
          <ul className="space-y-3">
            {[1, 2, 3, 4].map((i) => (
              <li key={i} className="flex gap-3 rounded-xl border bg-card p-4"><AlertTriangle className="mt-0.5 size-5 shrink-0 text-destructive" />{t(`pitch.problem_${i}`)}</li>
            ))}
          </ul>
        </div>
        <div>
          <h2 className="mb-5 text-2xl font-bold">{t("pitch.solution_title")}</h2>
          <p className="rounded-2xl border bg-secondary p-6 leading-relaxed">{t("pitch.solution_body")}</p>
        </div>
      </section>

      <section className="bg-muted/50 py-16">
        <div className="mx-auto max-w-6xl px-5">
          <h2 className="mb-8 text-2xl font-bold">จุดเด่นของระบบ</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {features.map((f) => (
              <div key={f.title} className="rounded-2xl border bg-card p-6">
                <f.icon className="mb-3 size-8 text-primary" />
                <h3 className="font-semibold">{f.title}</h3>
                <p className="mt-1 text-sm text-muted-foreground">{f.body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl gap-10 px-5 py-16 md:grid-cols-2">
        <div>
          <h2 className="mb-5 flex items-center gap-2 text-2xl font-bold"><Rocket className="size-6 text-primary" />{t("pitch.roadmap_title")}</h2>
          <ol className="space-y-3">
            {[1, 2, 3, 4].map((i) => (
              <li key={i} className="flex gap-3"><span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-sm font-bold text-primary-foreground">{i}</span><span className="pt-0.5">{t(`pitch.roadmap_${i}`)}</span></li>
            ))}
          </ol>
        </div>
        <div className="rounded-2xl border bg-card p-6">
          <h2 className="mb-2 flex items-center gap-2 text-2xl font-bold"><Wallet className="size-6 text-primary" />{t("pitch.funding_title")}</h2>
          <p className="mb-5 text-lg font-semibold text-accent">{t("pitch.funding_goal")}</p>
          <ul className="space-y-2">
            {[1, 2, 3].map((i) => (<li key={i} className="flex gap-2"><CheckCircle2 className="mt-0.5 size-5 shrink-0 text-primary" />{t(`pitch.funding_${i}`)}</li>))}
          </ul>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-5 pb-16">
        <h2 className="mb-4 text-2xl font-bold">{t("pitch.team_title")}</h2>
        <p className="whitespace-pre-line rounded-2xl border bg-card p-6 text-muted-foreground">{t("pitch.team_body")}</p>
      </section>

      <section id="contact" className="bg-gradient-to-br from-primary to-accent py-16 text-primary-foreground">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 md:grid-cols-2">
          <div>
            <h2 className="text-3xl font-bold">{t("pitch.contact_title")}</h2>
            <p className="mt-3 opacity-90">{t("pitch.contact_body")}</p>
          </div>
          <div className="rounded-2xl bg-card p-6 text-card-foreground shadow-xl">
            {done ? (
              <div className="py-10 text-center"><CheckCircle2 className="mx-auto mb-3 size-12 text-primary" /><p className="text-lg font-semibold">ขอบคุณครับ ได้รับข้อมูลแล้ว</p><p className="text-sm text-muted-foreground">ทีมงานจะติดต่อกลับโดยเร็ว</p></div>
            ) : (
              <form onSubmit={submit} className="space-y-3">
                <Input placeholder="ชื่อ-นามสกุล *" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} maxLength={120} />
                <Input placeholder="หน่วยงาน / บริษัท" value={form.organization} onChange={(e) => setForm({ ...form, organization: e.target.value })} maxLength={160} />
                <div className="grid gap-3 sm:grid-cols-2">
                  <Input type="email" placeholder="อีเมล *" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} maxLength={200} />
                  <Input placeholder="เบอร์โทร" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} maxLength={40} />
                </div>
                <div className="flex flex-wrap gap-2">
                  {interests.map((i) => (
                    <button type="button" key={i.v} onClick={() => setForm({ ...form, interest: i.v })} className={`rounded-full border px-3 py-1 text-sm ${form.interest === i.v ? "border-primary bg-primary text-primary-foreground" : "bg-background"}`}>{i.l}</button>
                  ))}
                </div>
                <Textarea placeholder="ข้อความเพิ่มเติม" rows={4} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} maxLength={2000} />
                <Button type="submit" className="w-full" disabled={sending}>{sending ? "กำลังส่ง…" : "ส่งข้อมูล"}</Button>
              </form>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
