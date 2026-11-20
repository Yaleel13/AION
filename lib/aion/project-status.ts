export type ProjectStatusSnapshot = {
  model: string
  modelSource: "live-runtime-status" | "configured-aion-local-model"
  localRuntimeEnabled: boolean
  context: number
  maxTokens: number
  runtimeAvailable: boolean | null
  deviceReadiness: "unverified"
}

const PROJECT_STATUS_DATE = "2026-11-20"
const PROJECT_STATUS_SOURCES = [
  "live FastAPI /runtime/status response",
  "AION_LOCAL_MODEL and local profile environment",
  "docs/AION_LOCAL_FIRST_ROADMAP.md",
  "docs/AION_ARCHITECTURE.md",
  "focused preflight, owner, and backup tests",
]

const TESTED_STATUS = [
  "Loopback FastAPI runtime and Boardroom service paths are implemented and tested for ports 8000 and 3001.",
  "Owner session persistence, protected capabilities, approvals, and audit boundaries are tested.",
  "SQLite conversation memory and non-destructive WAL-safe backup, verification, and isolated restore are tested.",
  "The installed smaller Ollama model is verified through the full Boardroom-to-runtime conversation path.",
]

const UNAVAILABLE_STATUS = [
  "The EMEET microphone is disconnected, so owner-initiated voice is unavailable; no recording was made.",
  "General camera understanding is not operational.",
  "No Arduino or robot serial device is connected, and no actuator or sensor test has been run.",
  "aion:latest remains selectable, but it did not return within the host's 120-second bounded generation test.",
]

const PLANNED_STATUS = [
  "A simulated hardware adapter must be completed before physical robot integration.",
  "Vision, encrypted/off-host backup, and broader capability/plugin discovery remain future work.",
  "A bootable AION operating system is not the current product; AION is presently a Linux application stack.",
]

const PROJECT_STATUS_PATTERNS = [
  /\bwhere are we\b.*\b(build|building|aion|os|project)\b/i,
  /\bhow (?:is|are) (?:aion|the os|the project) .*coming\b/i,
  /\bwhat (?:has been|is) (?:built|implemented|complete|completed)\b/i,
  /\b(?:project|build|building) status\b/i,
  /\bwhat remains\b/i,
  /\broadmap\b/i,
]

export function isProjectStatusQuestion(message: string): boolean {
  return PROJECT_STATUS_PATTERNS.some((pattern) => pattern.test(message.trim()))
}

export function projectStatusContext(snapshot: ProjectStatusSnapshot): string {
  const runtime = snapshot.localRuntimeEnabled
    ? `${snapshot.modelSource === "live-runtime-status" ? "live runtime reports" : "configuration selects"} local Ollama model ${snapshot.model}`
    : "local Ollama runtime is not enabled"
  const runtimeAvailability = snapshot.runtimeAvailable === true
    ? "FastAPI /runtime/status is reachable now"
    : snapshot.runtimeAvailable === false
      ? "FastAPI /runtime/status is not reachable now"
      : "FastAPI availability is unverified"
  return `Verified AION project status (${PROJECT_STATUS_DATE}):
- Runtime: Boardroom is serving this response; ${runtimeAvailability}. ${runtime}; local context is ${snapshot.context} and normal output is bounded at ${snapshot.maxTokens} tokens.
- Tested: ${TESTED_STATUS.join(" ")}
- Device readiness: ${snapshot.deviceReadiness}; this status path does not access microphones, cameras, or actuators.
- Last host evidence: ${UNAVAILABLE_STATUS.join(" ")}
- Planned: ${PLANNED_STATUS.join(" ")}
Sources: ${PROJECT_STATUS_SOURCES.join("; ")}.
Use only these distinctions when describing AION's build status. Do not describe AION as a proprietary model or claim unavailable features are operational.`
}

export function projectStatusReply(snapshot: ProjectStatusSnapshot): string {
  const runtime = snapshot.localRuntimeEnabled
    ? `${snapshot.modelSource === "live-runtime-status" ? "live local Ollama runtime with" : "configured local Ollama with"} ${snapshot.model}`
    : "the local Ollama runtime is disabled"
  const runtimeAvailability = snapshot.runtimeAvailable === true
    ? "FastAPI runtime status is reachable now"
    : snapshot.runtimeAvailable === false
      ? "FastAPI runtime status is unavailable now"
      : "FastAPI runtime availability is unverified"
  return [
    `Verified AION build status as of ${PROJECT_STATUS_DATE}:`,
    `1. Foundation — Boardroom is serving this response; ${runtimeAvailability}. ${TESTED_STATUS[0]} ${TESTED_STATUS[1]}`,
    `2. Local intelligence — I am running through ${runtime}. The current local profile is context ${snapshot.context} with a normal output bound of ${snapshot.maxTokens} tokens. ${TESTED_STATUS[3]} aion:latest remains selectable, but ${UNAVAILABLE_STATUS[3].replace(/^aion:latest remains selectable, but /, "")}`,
    `3. Memory and recovery — ${TESTED_STATUS[2]}`,
    `4. Device and feature readiness — Current device readiness is ${snapshot.deviceReadiness}; this status path does not access microphones, cameras, or actuators. Last host evidence: ${UNAVAILABLE_STATUS.slice(0, 3).join(" ")}`,
    `5. Planned next — ${PLANNED_STATUS.join(" ")}`,
    `Sources — ${PROJECT_STATUS_SOURCES.join("; ")}.`,
  ].join("\n")
}

export function capabilityReply(snapshot: ProjectStatusSnapshot): string {
  const voice = "Voice/device readiness is unverified in this response; no microphone, camera, or actuator was accessed."
  const modelDescription = snapshot.modelSource === "live-runtime-status"
    ? `live runtime reports ${snapshot.model}`
    : `configuration selects ${snapshot.model}; the active generation model is unverified`
  return `I am AION, a local-first operating environment backed by FastAPI, Next.js Boardroom, SQLite memory, controlled capabilities, and Ollama. My local runtime is ${snapshot.localRuntimeEnabled ? "enabled" : "disabled"}; ${modelDescription}. This is an installed local model, not a proprietary model created by AION's developers.

Tested and available: owner-controlled Boardroom access, durable conversation memory, fixed least-privilege capabilities, approvals and audit, local Ollama conversation, and WAL-safe backup/isolated restore.

Unavailable: ${voice} General camera understanding is not operational, and no robot hardware is connected according to the last host evidence. I do not have arbitrary shell, sudo, unrestricted filesystem, or actuator authority.

Planned: simulated hardware, vision, broader connector discovery, and packaging work remain.`
}
