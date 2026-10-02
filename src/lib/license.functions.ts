import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";
import { requireSupabaseAuth } from "@/integrations/supabase/auth-middleware";

/** Issues an offline-verifiable FaceGate license key (Ed25519 signed). */
export const issueLicense = createServerFn({ method: "POST" })
  .middleware([requireSupabaseAuth])
  .inputValidator((d) =>
    z
      .object({
        school_name: z.string().trim().min(2).max(200),
        edition: z.enum(["standalone", "allinone"]),
        expires_on: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
        note: z.string().trim().max(500).optional(),
      })
      .parse(d),
  )
  .handler(async ({ data, context }) => {
    const { data: isAdmin } = await context.supabase.rpc("has_role", {
      _user_id: context.userId,
      _role: "admin",
    });
    if (!isAdmin) throw new Error("Forbidden");
    const pem = process.env["LICENSE_PRIVATE_KEY"];
    if (!pem) throw new Error("License signing key is not configured");
    const { createPrivateKey, sign, randomUUID } = await import("crypto");
    const key = createPrivateKey({ key: Buffer.from(pem, "base64"), format: "der", type: "pkcs8" });
    const id = randomUUID();
    const payload = Buffer.from(
      JSON.stringify({ i: id, s: data.school_name, e: data.edition, x: data.expires_on }),
    ).toString("base64url");
    const sig = sign(null, Buffer.from(payload), key).toString("base64url");
    const license_key = `FG1.${payload}.${sig}`;
    const { error } = await context.supabase.from("licenses").insert({
      id,
      school_name: data.school_name,
      edition: data.edition,
      expires_on: data.expires_on,
      license_key,
      note: data.note || null,
      created_by: context.userId,
    });
    if (error) throw new Error(error.message);
    return { license_key };
  });
