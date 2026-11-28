import { fetchOwnerUpstream } from "@/lib/aion/owner-upstream"
import { hasValidOwnerSession, requireCsrfHeader } from "@/lib/aion/owner-session"

const GET_ROUTES = new Map([
  ["dashboard", "/owner/dashboard"],
])

const POST_ROUTES = new Map([
  ["campaign/seed", "/owner/campaign/seed"],
  ["leads/scan", "/owner/leads/scan"],
  ["paper/tick", "/owner/paper/tick"],
  ["autonomy/daily-report", "/owner/autonomy/daily-report"],
  ["kill-switch", "/owner/kill-switch"],
  ["fulfill/paid-orders", "/owner/fulfill/paid-orders"],
])

function reply(body: unknown, status: number) {
  return Response.json(body, { status, headers: { "Cache-Control": "no-store" } })
}

function sameOrigin(req: Request) {
  const origin = req.headers.get("origin")
  if (!origin) return true
  const target = new URL(req.url)
  const host = req.headers.get("host")
  if (host) target.host = host
  return origin === target.origin
}

function runtimeBase() {
  let runtime: URL
  try {
    runtime = new URL(process.env.AION_RUNTIME_URL ?? "http://127.0.0.1:8000")
  } catch {
    return null
  }
  if (
    !["http:", "https:"].includes(runtime.protocol)
    || !["localhost", "127.0.0.1", "[::1]"].includes(runtime.hostname)
    || runtime.username
    || runtime.password
    || runtime.search
    || runtime.hash
    || runtime.pathname !== "/"
  ) {
    return null
  }
  return runtime
}

export async function GET(
  req: Request,
  { params }: { params: Promise<{ path: string[] }> },
) {
  if (!hasValidOwnerSession(req.headers.get("cookie"))) return reply({ error: "Owner authentication required." }, 401)
  const path = (await params).path.join("/")
  const upstreamPath = GET_ROUTES.get(path)
  if (!upstreamPath) return reply({ error: "Owner route not found." }, 404)
  const ownerToken = process.env.AION_OWNER_TOKEN?.trim()
  if (!ownerToken) return reply({ error: "AION owner authentication is not configured." }, 503)
  const runtime = runtimeBase()
  if (!runtime) return reply({ error: "Owner runtime is temporarily unavailable." }, 503)

  try {
    const response = await fetchOwnerUpstream(new URL(upstreamPath, runtime), {
      method: "GET",
      headers: { Authorization: `Bearer ${ownerToken}` },
      signal: AbortSignal.any([req.signal, AbortSignal.timeout(10_000)]),
    })
    return new Response(response.body, { status: response.status, headers: response.headers })
  } catch {
    return reply({ error: "Owner runtime is temporarily unavailable." }, 503)
  }
}

export async function POST(
  req: Request,
  { params }: { params: Promise<{ path: string[] }> },
) {
  if (!hasValidOwnerSession(req.headers.get("cookie"))) return reply({ error: "Owner authentication required." }, 401)
  const csrfError = requireCsrfHeader(req)
  if (csrfError) return csrfError
  if (!sameOrigin(req)) return reply({ error: "Same-origin request required." }, 403)
  const path = (await params).path.join("/")
  const upstreamPath = POST_ROUTES.get(path)
  if (!upstreamPath) return reply({ error: "Owner route not found." }, 404)
  const ownerToken = process.env.AION_OWNER_TOKEN?.trim()
  if (!ownerToken) return reply({ error: "AION owner authentication is not configured." }, 503)
  const runtime = runtimeBase()
  if (!runtime) return reply({ error: "Owner runtime is temporarily unavailable." }, 503)

  let body = "{}"
  if (path === "kill-switch") {
    const engage = new URL(req.url).searchParams.get("engage")
    if (engage !== "0" && engage !== "1") return reply({ error: "Kill-switch action is invalid." }, 400)
    body = JSON.stringify({ engage: engage === "1" })
  }

  try {
    const response = await fetchOwnerUpstream(new URL(upstreamPath, runtime), {
      method: "POST",
      headers: {
        Authorization: `Bearer ${ownerToken}`,
        "Content-Type": "application/json",
      },
      body,
      signal: AbortSignal.any([req.signal, AbortSignal.timeout(30_000)]),
    })
    return new Response(response.body, { status: response.status, headers: response.headers })
  } catch {
    return reply({ error: "Owner runtime is temporarily unavailable." }, 503)
  }
}
