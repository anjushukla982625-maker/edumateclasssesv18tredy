import { admin, asUser, handle, HttpError, requireUser, type Caller } from "../_shared/common.ts";
import { downloadUrl, fileSize } from "../_shared/b2.ts";

const LOGO_KEY = /^branding\/logo\.(png|jpg|jpeg)$/;

Deno.serve(handle(async (req) => {
  const body = await req.json().catch(() => ({}));
  const key = typeof body.key === "string" ? body.key : "";
  if (!key || key.length > 300 || key.includes("..")) throw new HttpError(400, "No file given.");

  let pdfId: number | null = null;
  let allowed = false;
  let caller: Caller | null = null;

  if (LOGO_KEY.test(key)) {
    // The school logo is public, so it works on the login screen before anyone signs in.
    allowed = true;
  } else {
    caller = await requireUser(req);
    if (key.startsWith("avatars/")) {
      const { data } = await admin.from("profiles").select("id").eq("avatar_key", key).limit(1);
      allowed = !!data?.length;
    } else {
      // The caller's own token is used, so RLS decides what they may see.
      const uc = asUser(caller.token);
      const { data: pdf } = await uc.from("pdfs").select("id").eq("b2_key", key).maybeSingle();
      if (pdf) {
        allowed = true;
        pdfId = pdf.id;
      } else {
        const { data: vid } = await uc.from("videos").select("id").eq("b2_key", key).maybeSingle();
        allowed = !!vid;
      }
    }
  }
  if (!allowed) throw new HttpError(404, "File not found.");
  if ((await fileSize(key)) === null) {
    throw new HttpError(404, "This file is missing from storage. Ask your teacher to upload it again.");
  }

  // Count the download only now, when a real link is issued.
  if (pdfId !== null && caller) {
    await admin.from("downloads").insert({ pdf_id: pdfId, user_id: caller.user.id });
  }
  return Response.json({ url: await downloadUrl(key) });   // expires in 3600 seconds
}));
