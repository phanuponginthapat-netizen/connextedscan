import { createFileRoute } from "@tanstack/react-router";
import { z } from "zod";
import { authenticateDevice, corsPreflight, jsonResponse } from "@/lib/kiosk-auth.server";

const bodySchema = z.object({
  student_id: z.string().uuid(),
  confidence: z.number().min(0).max(1),
  direction: z.enum(["in", "out"]).optional(),
  /** cosine score of the facial landmark geometry (eye/nose/mouth distances) */
  geometry_score: z.number().min(0).max(1).optional(),
  geometry: z.record(z.string(), z.number()).optional(),
  /** ArcFace embedding of the live scan, used only for verification */
  embedding: z.array(z.number().finite()).length(512),
  /** base64 JPEG of the captured face, stored as scan evidence */
  snapshot: z.string().optional(),
});

/**
 * Records a scan coming from the local ArcFace program. Enforces the
 * duplicate-scan cooldown and decides check-in vs check-out.
 */
export const Route = createFileRoute("/api/public/kiosk/attendance")({
  server: {
    handlers: {
      OPTIONS: () => corsPreflight(),
      POST: async ({ request }) => {
        const device = await authenticateDevice(request);
        if (!device) return jsonResponse({ error: "invalid device key" }, 401);

        const parsed = bodySchema.safeParse(await request.json());
        if (!parsed.success) return jsonResponse({ error: "invalid body" }, 400);

        // Re-check the claimed identity on the server. Device authentication
        // alone must not be enough to submit an arbitrary student id.
        const { supabaseAdmin } = await import("@/integrations/supabase/client.server");
        const { data: settings, error: settingsError } = await supabaseAdmin.from("settings").select("match_threshold").eq("id", true).maybeSingle();
        if (settingsError) return jsonResponse({ error: "verification unavailable" }, 503);
        const query = parsed.data.embedding;
        let verifiedScore = -1;
        let otherScore = -1;
        const pageSize = 500;
        // Check every enrolled person, not just the first 1000. Never approve
        // from a partial list: a later page may contain a closer look-alike.
        for (let offset = 0; ; offset += pageSize) {
          const { data: enrolled, error: facesError } = await supabaseAdmin
            .from("student_faces")
            .select("student_id, embedding, students!inner(is_active)")
            .eq("students.is_active", true)
            .eq("status", "ready")
            .neq("source", "auto")
            .not("embedding", "is", null)
            .order("id")
            .range(offset, offset + pageSize - 1);
          if (facesError || !enrolled) return jsonResponse({ error: "verification unavailable" }, 503);
          for (const row of enrolled) {
            const reference = row.embedding as number[] | null;
            if (!reference || reference.length !== query.length || reference.some((v) => !Number.isFinite(v))) continue;
            let dot = 0;
            let queryNorm = 0;
            let referenceNorm = 0;
            for (let i = 0; i < query.length; i += 1) {
              const q = query[i] ?? 0;
              const r = reference[i] ?? 0;
              dot += q * r;
              queryNorm += q * q;
              referenceNorm += r * r;
            }
            const denom = Math.sqrt(queryNorm) * Math.sqrt(referenceNorm);
            if (denom > 0) {
              const score = dot / denom;
              if (row.student_id === parsed.data.student_id) verifiedScore = Math.max(verifiedScore, score);
              else otherScore = Math.max(otherScore, score);
            }
          }
          if (enrolled.length < pageSize) break;
        }
        const strict = Math.max(Number(settings?.match_threshold ?? 0.58), 0.58);
        if (verifiedScore < strict || (otherScore > 0 && verifiedScore - otherScore < 0.12)) {
          return jsonResponse({
            result: "denied",
            message: "ใบหน้าไม่ตรงกับข้อมูลที่ลงทะเบียน กรุณาติดต่อเจ้าหน้าที่",
            next_delay_seconds: 3,
          });
        }

        const { recordScan } = await import("@/lib/kiosk-attendance.server");
        const body = await recordScan({
          studentId: parsed.data.student_id,
          confidence: verifiedScore,
          direction: parsed.data.direction ?? null,
          geometryScore: parsed.data.geometry_score ?? null,
          geometry: parsed.data.geometry ?? null,
          embedding: parsed.data.embedding ?? null,
          snapshot: parsed.data.snapshot ?? null,
          deviceName: device.name,
          deviceDefaultDirection: device.default_direction,
        });

        return jsonResponse(body);
      },
    },
  },
});
