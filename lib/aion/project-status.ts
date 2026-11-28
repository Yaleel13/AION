export type ProjectStatusSnapshot = {
  model: string
  modelSource: "live-runtime-status" | "configured-aion-local-model"
  localRuntimeEnabled: boolean
  context: number
  maxTokens: number
  runtimeAvailable: boolean | null
  deviceReadiness: "unverified"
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
