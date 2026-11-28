import { createHmac, timingSafeEqual } from "node:crypto"
import { normalizeOwnerTokenInput } from "./owner-token"

export const OWNER_SESSION_COOKIE = "aion_owner_session"
const OWNER_SESSION_CONTEXT = "aion-owner-session-v1"
export { normalizeOwnerTokenInput } from "./owner-token"

function ownerToken() {
  return (process.env.AION_OWNER_TOKEN ?? "").trim()
}

function signExpiry(expiresAt: number) {
  const secret = ownerToken()
  if (!secret) return null
  return createHmac("sha256", secret)
    .update(`${OWNER_SESSION_CONTEXT}:${expiresAt}`)
    .digest("hex")
}

export function ownerSessionConfigured() {
  return ownerToken().length > 0
}

export function verifyOwnerToken(provided: string) {
  const expected = ownerToken()
  const normalized = normalizeOwnerTokenInput(provided)
  if (!expected || !normalized) return false
  const left = Buffer.from(normalized)
  const right = Buffer.from(expected)
  if (left.length !== right.length) return false
  return timingSafeEqual(left, right)
}

export function createOwnerSessionValue(maxAgeSeconds: number) {
  if (!ownerSessionConfigured()) return null
  const expiresAt = Math.floor(Date.now() / 1000) + maxAgeSeconds
  const signature = signExpiry(expiresAt)
  return signature ? `${expiresAt}.${signature}` : null
}

/** Header that must be present on all owner state-changing requests.  Set this
 *  on every owner POST/DELETE fetch in Boardroom components. */
export { AION_REQUEST_HEADER } from "./request-headers"

/**
 * Verify the CSRF double-submit header for owner state-changing requests.
 *
 * All owner POST/DELETE routes must call this in addition to
 * hasValidOwnerSession.  Browsers enforce the Same-Origin Policy for custom
 * request headers via CORS preflight, so a cross-origin attacker cannot set
 * this header — even if they somehow obtain a session cookie.
 *
 * The Next.js app sets `X-AION-Request: 1` on every fetch to an owner route.
 */
export function requireCsrfHeader(req: Request): Response | null {
  if (!req.headers.get("x-aion-request")) {
    return Response.json(
      { error: "Missing required request header. Ensure the request originates from the AION interface." },
      { status: 403 }
    )
  }
  return null
}

export function hasValidOwnerSession(cookieHeader: string | null) {
  if (!ownerSessionConfigured() || !cookieHeader) return false
  const raw = cookieHeader
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${OWNER_SESSION_COOKIE}=`))
    ?.slice(OWNER_SESSION_COOKIE.length + 1)
  if (!raw) return false

  const [expiresRaw, providedSignature, ...extra] = raw.split(".")
  if (extra.length > 0 || !expiresRaw || !providedSignature) return false
  const expiresAt = Number(expiresRaw)
  if (!Number.isInteger(expiresAt) || expiresAt <= Math.floor(Date.now() / 1000)) return false

  const expectedSignature = signExpiry(expiresAt)
  if (!expectedSignature) return false
  const left = Buffer.from(providedSignature)
  const right = Buffer.from(expectedSignature)
  if (left.length !== right.length) return false
  return timingSafeEqual(left, right)
}

/** Enabled only by the dedicated loopback desktop service. */
export function localDesktopEnabled() {
  return process.env.AION_LOCAL_DESKTOP === "1" &&
    process.env.AION_RUNTIME_MODE === "local" &&
    !process.env.VERCEL
}

export function isLocalDesktopRequest(headers: Headers) {
  if (!localDesktopEnabled()) return false

  const port = process.env.AION_DESKTOP_PORT || "3001"
  const host = headers.get("host")
  if (host !== `127.0.0.1:${port}` && host !== `localhost:${port}`) return false
  if (headers.has("forwarded")) return false
  const forwardedHost = headers.get("x-forwarded-host")
  if (forwardedHost && forwardedHost !== host) return false
  const forwardedPort = headers.get("x-forwarded-port")
  if (forwardedPort && forwardedPort !== port) return false
  const forwardedProtocol = headers.get("x-forwarded-proto")
  if (forwardedProtocol && forwardedProtocol !== "http") return false
  const peer = headers.get("x-forwarded-for")
  if (peer && peer !== "127.0.0.1" && peer !== "::1" && peer !== "::ffff:127.0.0.1") return false
  const site = headers.get("sec-fetch-site")
  if (site && site !== "same-origin" && site !== "none") return false
  const origin = headers.get("origin")
  return !origin || origin === `http://${host}`
}

export function hasOwnerAccess(request: Request) {
  if (localDesktopEnabled()) {
    if (!isLocalDesktopRequest(request.headers)) return false
    if (request.method === "GET" || request.method === "HEAD") return true
    return request.headers.get("origin") === `http://${request.headers.get("host")}`
  }
  return hasValidOwnerSession(request.headers.get("cookie"))
}
