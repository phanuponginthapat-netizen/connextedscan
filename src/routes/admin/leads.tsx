import { createFileRoute } from "@tanstack/react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { supabase } from "@/integrations/supabase/client";
import { Button } from "@/components/ui/button";

export const Route = createFileRoute("/admin/leads")({
  head: () => ({ meta: [{ title: "ผู้สนใจสนับสนุน | FaceGate" }, { name: "description", content: "รายชื่อผู้สนใจสนับสนุนโครงการ" }] }),
  component: Leads,
});

const interestLabel: Record<string, string> = { invest: "ร่วมลงทุน", sponsor: "สนับสนุน", pilot: "โรงเรียนนำร่อง", partner: "พันธมิตร", other: "อื่น ๆ" };
const statusLabel: Record<string, string> = { new: "ใหม่", contacted: "ติดต่อแล้ว", closed: "ปิดแล้ว" };

function Leads() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["investor-leads"],
    queryFn: async () => {
      const { data, error } = await supabase.from("investor_leads").select("*").order("created_at", { ascending: false });
      if (error) throw error;
      return data;
    },
  });
  async function setStatus(id: string, status: string) {
    await supabase.from("investor_leads").update({ status }).eq("id", id);
    qc.invalidateQueries({ queryKey: ["investor-leads"] });
  }
  return (
    <div className="space-y-4 p-6">
      <div>
        <h1 className="text-2xl font-bold">ผู้สนใจสนับสนุน</h1>
        <p className="text-sm text-muted-foreground">ข้อมูลจากฟอร์มในหน้านำเสนอโครงการ (เห็นได้เฉพาะผู้ดูแลระบบ)</p>
      </div>
      {isLoading ? <p>กำลังโหลด…</p> : !data?.length ? <p className="text-muted-foreground">ยังไม่มีผู้ติดต่อ</p> : (
        <div className="grid gap-3">
          {data.map((l) => (
            <div key={l.id} className="rounded-xl border bg-card p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="font-semibold">{l.full_name} {l.organization ? <span className="text-muted-foreground">· {l.organization}</span> : null}</div>
                  <div className="text-sm text-muted-foreground">{l.email}{l.phone ? ` · ${l.phone}` : ""} · {interestLabel[l.interest] ?? l.interest} · {new Date(l.created_at).toLocaleString("th-TH", { timeZone: "Asia/Bangkok", hour12: false })}</div>
                </div>
                <div className="flex gap-1">
                  {Object.keys(statusLabel).map((s) => (
                    <Button key={s} size="sm" variant={l.status === s ? "default" : "outline"} onClick={() => setStatus(l.id, s)}>{statusLabel[s]}</Button>
                  ))}
                </div>
              </div>
              {l.message ? <p className="mt-2 whitespace-pre-line text-sm">{l.message}</p> : null}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
