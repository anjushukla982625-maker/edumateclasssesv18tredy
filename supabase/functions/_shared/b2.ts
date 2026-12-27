import {
  S3Client, GetObjectCommand, PutObjectCommand, DeleteObjectCommand,
  HeadObjectCommand, ListObjectsV2Command,
} from "npm:@aws-sdk/client-s3@3";
import { getSignedUrl } from "npm:@aws-sdk/s3-request-presigner@3";

export const BUCKET = Deno.env.get("B2_BUCKET")!;

export const s3 = new S3Client({
  region: Deno.env.get("B2_REGION") ?? "us-east-005",
  endpoint: Deno.env.get("B2_ENDPOINT")!,
  credentials: {
    accessKeyId: Deno.env.get("B2_KEY_ID")!,
    secretAccessKey: Deno.env.get("B2_APP_KEY")!,
  },
  forcePathStyle: true,
  requestChecksumCalculation: "WHEN_REQUIRED",
  responseChecksumValidation: "WHEN_REQUIRED",
});

/** Returns the file size in bytes, or null if the file is not in storage. */
export async function fileSize(key: string): Promise<number | null> {
  try {
    const r = await s3.send(new HeadObjectCommand({ Bucket: BUCKET, Key: key }));
    return r.ContentLength ?? 0;
  } catch {
    return null;
  }
}

export function downloadUrl(key: string): Promise<string> {
  return getSignedUrl(s3, new GetObjectCommand({ Bucket: BUCKET, Key: key }), { expiresIn: 3600 });
}

export function uploadUrl(key: string, contentType: string): Promise<string> {
  return getSignedUrl(
    s3,
    new PutObjectCommand({ Bucket: BUCKET, Key: key, ContentType: contentType }),
    { expiresIn: 900 },
  );
}

export async function removeFile(key: string): Promise<void> {
  await s3.send(new DeleteObjectCommand({ Bucket: BUCKET, Key: key }));
}

export async function pingStorage(): Promise<void> {
  await s3.send(new ListObjectsV2Command({ Bucket: BUCKET, MaxKeys: 1 }));
}
