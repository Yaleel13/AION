import { NextResponse } from "next/server"
import { hasOwnerAccess, requireCsrfHeader } from "@/lib/aion/owner-session"
import { runtimeRequestId } from "@/lib/aion/runtime-correlation"

const LOOPBACK_HOSTS = new Set(["127.0.0.1", "localhost", "::1", "[::1]"])

function localRuntimeEnabled(): boolean {
  return (process.env.AION_RUNTIME_MODE ?? "").trim().toLowerCase() === "local"
}

function isLoopbackHostname(hostname: string): boolean {
  return LOOPBACK_HOSTS.has(hostname.trim().toLowerCase())
}

function effectivePort(url: URL): string {
  if (url.port) return url.port
  return url.protocol === "https:" ? "443" : "80"
}

function requestIsLocalAndSameOrigin(request: Request): boolean {
  try {
    const requestUrl = new URL(request.url)
    let requestHostname = requestUrl.hostname
    let requestPort = effectivePort(requestUrl)

    const hostHeader = request.headers.get("host")
    if (hostHeader) {
      const hostUrl = new URL(`${requestUrl.protocol}//${hostHeader}`)
      if (!isLoopbackHostname(hostUrl.hostname)) return false
      requestHostname = hostUrl.hostname
      requestPort = effectivePort(hostUrl)
    }

    if (!isLoopbackHostname(requestHostname)) return false

    const fetchSite = request.headers.get("sec-fetch-site")
    if (fetchSite && fetchSite !== "same-origin" && fetchSite !== "none") return false

    const origin = request.headers.get("origin")
    if (!origin) return true

    const originUrl = new URL(origin)
    return (
      isLoopbackHostname(originUrl.hostname) &&
      originUrl.protocol === requestUrl.protocol &&
      effectivePort(originUrl) === requestPort
    )
  } catch {
    return false
  }
}

export async function GET(request: Request) {
  if (!requestIsLocalAndSameOrigin(request)) {
    return NextResponse.json({ available: false, reason: "loopback-only" }, { status: 403 })
  }

  if (!localRuntimeEnabled()) {
    return NextResponse.json({ available: false, reason: "local-runtime-disabled" })
  }

  if (!hasOwnerAccess(request)) return NextResponse.json({ available: false })

  try {
    const response = await runtimeVoiceRequest("readiness", request)
    const data = await response?.json()
    if (response?.ok && typeof data?.available === "boolean") {
      return NextResponse.json(data, { headers: { "Cache-Control": "no-store" } })
    }
  } catch {
    // The local service may still be starting.
  }
  return NextResponse.json({ available: false, reason: "Local voice readiness is unavailable from the runtime." })
}

export async function POST(request: Request) {
  if (!requestIsLocalAndSameOrigin(request)) {
    return NextResponse.json({ error: "AION local voice is available only from the loopback interface." }, { status: 403 })
  }

  if (!localRuntimeEnabled()) {
    return NextResponse.json({ error: "Local voice is unavailable outside AION local mode." }, { status: 503 })
  }
  if (!hasOwnerAccess(request)) {
    return NextResponse.json({ error: "Owner authentication required." }, { status: 401 })
  }
  const csrfError = requireCsrfHeader(request)
  if (csrfError) return csrfError
  const target = new URL(request.url)
  if (request.headers.get("host")) target.host = request.headers.get("host")!
  if (request.headers.get("origin") !== target.origin || new URL(request.url).search) {
    return NextResponse.json({ error: "Same-origin voice request required." }, { status: 403 })
  }
  let context: { project?: "aion" | "elaria" }
  try {
    const body: unknown = await request.json()
    if (!body || Array.isArray(body) || typeof body !== "object"
      || Object.keys(body).some(key => key !== "project")
      || ("project" in body && body.project !== "aion" && body.project !== "elaria")) {
      return NextResponse.json({ error: "Voice accepts only optional project context." }, { status: 400 })
    }
    context = body
  } catch {
    return NextResponse.json({ error: "Voice accepts only optional project context." }, { status: 400 })
  }
  try {
    const response = await runtimeVoiceRequest("turn", request, context)
    if (!response) return NextResponse.json({ error: "Configure a loopback AION runtime URL." }, { status: 503 })
    const requestId = runtimeRequestId(response.headers.get("x-aion-request-id"))
    const data = await response.json() as Record<string, unknown>
    if (!response.ok || data.ok !== true || data.status !== "succeeded" || typeof data.transcript !== "string" || typeof data.reply !== "string") {
      const error = typeof data.error === "string" ? data.error.slice(0, 250) : "Local voice unavailable."
      return NextResponse.json({ error }, { status: 503 })
    }
    return NextResponse.json({
      transcript: data.transcript.slice(0, 2_000), reply: data.reply.slice(0, 2_000),
      ...("project" in data ? { project: data.project } : {}),
      status: "succeeded", ...(requestId ? { requestId } : {}),
    }, { headers: { "Cache-Control": "no-store" } })
  } catch {
    return NextResponse.json({ error: "Local voice unavailable." }, { status: 503 })
  }
}

function runtimeVoiceRequest(action: "readiness" | "turn", request: Request, context = {}) {
  const runtime = new URL(process.env.AION_RUNTIME_URL ?? "http://127.0.0.1:8000")
  if (runtime.protocol !== "http:" || !isLoopbackHostname(runtime.hostname) || runtime.username || runtime.password || runtime.search || runtime.hash || runtime.pathname !== "/") return null
  const capture = action === "turn"
  return fetch(new URL(`/owner/voice/${action}`, runtime), {
    cache: "no-store",
    redirect: "error",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${process.env.AION_OWNER_TOKEN ?? ""}`,
    },
    ...(capture ? { method: "POST", body: JSON.stringify(context) } : {}),
    signal: AbortSignal.any([request.signal, AbortSignal.timeout(capture ? 460_000 : 12_000)]),
  })
}
