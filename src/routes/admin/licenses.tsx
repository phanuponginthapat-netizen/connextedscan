import { useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useServerFn } from "@tanstack/react-start";
import { Copy } from "lucide-react";
import { supabase } from "@/integrations/supabase/client";
import { issueLicense } from "@/lib/license.functions";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export const Route = createFileRoute("/admin/licenses")({
  head: () => ({
    meta: [
      { title: "รหัสใบอนุญาต | FaceGate" },
      { name: "description", content: "ออกรหัสใบอนุญาตสำหรับโรงเรียนที่ติดตั้ง FaceGate" },
    ],
  }),
  component: Licenses,
});

function nextYear() {
  const d = new Date();
  d.setFullYear(d.getFullYear() + 1);
  return d.toISOString().slice(0, 10);
}

function Licenses() {
  const qc = useQueryClient();
  const issue = useServerFn(issueLicense);
  const [school, setSchool] = useState("");
  const [edition, setEdition] = useState<"standalone" | "allinone">("standalone");
  const [expires, setExpires] = useState(nextYear());
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [lastKey, setLastKey] = useState<string | null>(null);

  const { data } = useQuery({
    queryKey: ["licenses"],
    queryFn: async () => {
      const { data, error } = await supabase.from("licenses").select("*").order("created_at", { ascending: false });
      if (error) throw error;
      return data;
    },
  });

  async function submit() {
    setBusy(true);
    setErr(null);
    try {
      const r = await issue({ data: { school_name: school, edition, expires_on: expires, note } });
      setLastKey(r.license_key);
      setSchool("");
      setNote("");
      qc.invalidateQueries({ queryKey: ["licenses"] });
    } catch (e) {
      setErr(e instanceof Error && e.message === "Forbidden" ? "เฉพาะผู้ดูแลระบบเท่านั้น" : "ออกรหัสไม่สำเร็จ");
    }
    setBusy(false);
  }

  const today = new Date().toISOString().slice(0, 10);
  return (
    <div className="space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-bold">รหัสใบอนุญาต</h1>
        <p className="text-sm text-muted-foreground">ออกรหัสให้โรงเรียน ตู้ตรวจรหัสได้แม้ไม่มีอินเทอร์เน็ต รหัสหมดอายุแล้วตู้ยังสแกนได้ แต่จะขึ้นข้อความเตือนให้ต่ออายุ</p>
      </div>
      <div className="grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-2">
        <div className="space-y-1 sm:col-span-2"><Label>ชื่อโรงเรียน (ต้องตรงกับที่ตั้งในเครื่อง)</Label><Input value={school} onChange={(e) => setSchool(e.target.value)} maxLength={200} /></div>
        <div className="space-y-1"><Label>รุ่น</Label>
          <select className="h-10 w-full rounded-md border bg-background px-3 text-sm" value={edition} onChange={(e) => setEdition(e.target.value as "standalone" | "allinone")}>
            <option value="standalone">Standalone (จบในเครื่อง)</option>
            <option value="allinone">All-in-One (ต่อระบบกลาง)</option>
          </select>
        </div>
        <div className="space-y-1"><Label>วันหมดอายุ</Label><Input type="date" value={expires} onChange={(e) => setExpires(e.target.value)} /></div>
        <div className="space-y-1 sm:col-span-2"><Label>หมายเหตุ</Label><Input value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} /></div>
        <div className="sm:col-span-2 flex items-center gap-3">
          <Button disabled={busy || school.trim().length < 2} onClick={submit}>{busy ? "กำลังออกรหัส…" : "ออกรหัสใบอนุญาต"}</Button>
          {err && <span className="text-sm text-destructive">{err}</span>}
        </div>
        {lastKey && <KeyBox value={lastKey} />}
      </div>
      <div className="grid gap-3">
        {data?.map((l) => (
          <div key={l.id} className="rounded-xl border bg-card p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold">{l.school_name} <span className="text-sm text-muted-foreground">· {l.edition === "standalone" ? "Standalone" : "All-in-One"}</span></div>
              <span className={l.expires_on < today ? "text-sm text-destructive" : "text-sm text-muted-foreground"}>
                {l.expires_on < today ? "หมดอายุ " : "ใช้ได้ถึง "}{new Date(l.expires_on).toLocaleDateString("th-TH", { dateStyle: "long" })}
              </span>
            </div>
            {l.note && <p className="text-sm text-muted-foreground">{l.note}</p>}
            <KeyBox value={l.license_key} />
          </div>
        ))}
      </div>
    </div>
  );
}

function KeyBox({ value }: { value: string }) {
  return (
    <div className="mt-2 flex items-start gap-2 rounded-lg border bg-muted/50 p-2 sm:col-span-2">
      <code className="flex-1 break-all font-mono text-xs">{value}</code>
      <Button size="sm" variant="secondary" onClick={() => navigator.clipboard.writeText(value)}><Copy className="size-4" /></Button>
    </div>
  );
}
