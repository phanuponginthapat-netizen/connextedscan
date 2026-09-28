import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { authenticateDevice, corsPreflight, jsonResponse } from "@/lib/kiosk-auth.server";

const bodySchema = z.object({
  /** face-api descriptor measured in the tablet browser */
  descriptor: z.array(z.number().finite()).length(128),
  geometry: z.record(z.string(), z.number()).optional(),
  direction: z.enum(["in", "out"]).optional(),
  snapshot: z.string().optional(),
});

function distance(a: number[], b: number[]): number {
  let sum = 0;
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i += 1) {
    const d = (a[i] ?? 0) - (b[i] ?? 0);
    sum += d * d;
  }
  return Math.sqrt(sum);
}

/**
 * Scan endpoint for the tablet/phone scanner. The browser measures the face,
 * the server decides who it is and whether the scan is allowed, so an old
 * tablet can replace the kiosk PC.
 */
export const Route = createFileRoute("/api/public/kiosk/web-scan")({
  server: {
    handlers: {
      OPTIONS: () => corsPreflight(),
      POST: async ({ request }) => {
        const device = await authenticateDevice(request);
        if (!device) return jsonResponse({ error: "invalid device key" }, 401);

        const parsed = bodySchema.safeParse(await request.json());
        if (!parsed.success) return jsonResponse({ error: "invalid body" }, 400);

        const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
        const { recordScan } = await import("@/lib/kiosk-attendance.server");

        const { data: settings, error: settingsError } = await supabaseAdmin
          .from("settings")
          .select("allow_web_scan, web_match_threshold, next_person_delay_seconds, voice_denied_text")
          .eq("id", true)
          .maybeSingle();

        if (settingsError) return jsonResponse({ error: "verification unavailable" }, 503);

        if (settings && settings.allow_web_scan === false) {
          return jsonResponse({
            result: "denied",
            message: "โหมดสแกนผ่านเว็บถูกปิดอยู่ กรุณาเปิดในหน้าตั้งค่า",
            next_delay_seconds: settings.next_person_delay_seconds ?? 5,
          });
        }

        const threshold = Number(settings?.web_match_threshold ?? 0.42);

        const { data: faces, error: facesError } = await supabaseAdmin
          .from("student_faces")
          .select("student_id, web_embedding, source, students!inner(is_active)")
          .eq("status", "ready")
          .eq("students.is_active", true)
          .not("web_embedding", "is", null)
          .neq("source", "auto")
          .limit(5001);

        // A truncated gallery could make a stranger look unambiguous. Fail closed.
        if (facesError || (faces?.length ?? 0) >= 1000) return jsonResponse({ error: "verification unavailable" }, 503);

        const query = parsed.data.descriptor;
        const perPerson = new Map<string, number>();

        for (const face of faces ?? []) {
          const emb = face.web_embedding as number[] | null;
          if (!emb || emb.length !== query.length || emb.some((v) => !Number.isFinite(v))) continue;
          const d = distance(query, emb);
          perPerson.set(face.student_id, Math.min(d, perPerson.get(face.student_id) ?? Number.POSITIVE_INFINITY));
        }

        const ranked = [...perPerson.entries()].sort((a, b) => a[1] - b[1]);
        const [bestId, best] = ranked[0] ?? [null, Number.POSITIVE_INFINITY];
        const second = ranked[1]?.[1] ?? Number.POSITIVE_INFINITY;

        // Strict: cap at 0.32 even if the setting is looser, and require a clear
        // gap to the next person so look-alikes are not confused.
        const strict = Math.min(threshold, 0.32);
        if (!bestId || best > strict || second - best < 0.1) {
          return jsonResponse({
            result: "unknown",
            message: "ไม่พบใบหน้าในระบบ กรุณาติดต่อเจ้าหน้าที่",
            speak: settings?.voice_denied_text ?? "ไม่พบข้อมูล กรุณาติดต่อเจ้าหน้าที่",
            next_delay_seconds: settings?.next_person_delay_seconds ?? 5,
          });
        }

        // Distance 0 = identical; turn it into a 0-1 confidence for the log.
        const confidence = Math.max(0, Math.min(1, 1 - best / Math.max(threshold * 2, 0.01)));

        const result = await recordScan({
          studentId: bestId,
          confidence,
          direction: parsed.data.direction ?? null,
          geometry: parsed.data.geometry ?? null,
          webEmbedding: query,
          snapshot: parsed.data.snapshot ?? null,
          deviceName: device.name,
          deviceDefaultDirection: device.default_direction,
        });

        return jsonResponse({ ...result, match_distance: best, runner_up_distance: second });
      },
    },
  },
});
