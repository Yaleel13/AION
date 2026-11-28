import { portraitAsset } from "@/lib/aion/portrait"

export const dynamic = "force-static"

export function GET() {
  const asset = portraitAsset()

  return new Response(asset.body, {
    headers: {
      "Content-Type": asset.contentType,
      "Content-Length": String(typeof asset.body === "string" ? Buffer.byteLength(asset.body) : asset.body.byteLength),
      "Cache-Control": "public, max-age=3600, stale-while-revalidate=86400",
    },
  })
}
