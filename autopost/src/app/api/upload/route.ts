import { NextResponse } from "next/server";
import { handleUpload, type HandleUploadBody } from "@vercel/blob/client";
import { getUserId } from "@/lib/auth";
import { ALLOWED_TYPES, MAX_UPLOAD_BYTES, saveLocalUpload, storageMode } from "@/lib/storage";

/**
 * Media upload.
 *  - blob mode:  the browser calls this to get a short-lived client token, then uploads straight to Vercel Blob.
 *  - local mode: the browser posts the file here (multipart).
 */
export async function POST(req: Request) {
  const userId = await getUserId();
  if (!userId) return NextResponse.json({ error: "Ikke innlogget" }, { status: 401 });

  if (storageMode() === "blob") {
    try {
      const body = (await req.json()) as HandleUploadBody;
      const json = await handleUpload({
        body,
        request: req,
        onBeforeGenerateToken: async () => ({
          allowedContentTypes: ALLOWED_TYPES,
          maximumSizeInBytes: MAX_UPLOAD_BYTES,
          addRandomSuffix: true,
          tokenPayload: userId,
        }),
      });
      return NextResponse.json(json);
    } catch (e) {
      return NextResponse.json({ error: (e as Error).message }, { status: 400 });
    }
  }

  const file = (await req.formData()).get("file");
  if (!(file instanceof File)) return NextResponse.json({ error: "Mangler fil" }, { status: 400 });
  try {
    return NextResponse.json({ url: await saveLocalUpload(file) });
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 400 });
  }
}
