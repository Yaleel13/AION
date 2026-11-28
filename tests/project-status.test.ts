import assert from "node:assert/strict"
import test from "node:test"

// @ts-expect-error Node's strip-types runner resolves the source extension directly.
import { capabilityReply } from "../lib/aion/project-status.ts"
// @ts-expect-error Node's strip-types runner resolves the source extension directly.
import { recoveryTokenBudget } from "../lib/aion/local-budget.ts"

const snapshot = {
  model: "llama3.2:1b-instruct-q4_K_M",
  modelSource: "live-runtime-status" as const,
  localRuntimeEnabled: true,
  context: 1024,
  maxTokens: 128,
  runtimeAvailable: true,
  deviceReadiness: "unverified" as const,
}

test("capability reply identifies local model and disconnected voice", () => {
  const reply = capabilityReply(snapshot)
  assert.match(reply, /llama3\.2:1b-instruct-q4_K_M/)
  assert.match(reply, /not a proprietary model/i)
  assert.match(reply, /readiness is unverified/i)
})

test("length finishes receive one bounded recovery budget", () => {
  assert.equal(recoveryTokenBudget(128, "length"), 256)
  assert.equal(recoveryTokenBudget(256, "length"), 256)
  assert.equal(recoveryTokenBudget(128, "stop"), 128)
})
