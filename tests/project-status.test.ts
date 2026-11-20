import assert from "node:assert/strict"
import test from "node:test"

// @ts-expect-error Node's strip-types runner resolves the source extension directly.
import { capabilityReply, isProjectStatusQuestion, projectStatusContext, projectStatusReply } from "../lib/aion/project-status.ts"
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

test("recognizes project-status questions", () => {
  assert.equal(isProjectStatusQuestion("Where are we in building your OS?"), true)
  assert.equal(isProjectStatusQuestion("What is the weather today?"), false)
})

test("status source distinguishes active, unavailable, and planned work", () => {
  const context = projectStatusContext(snapshot)
  const reply = projectStatusReply(snapshot)
  assert.match(context, /llama3\.2:1b-instruct-q4_K_M/)
  assert.match(reply, /tested/i)
  assert.match(reply, /unavailable|unverified/i)
  assert.match(reply, /Planned/)
  assert.doesNotMatch(reply, /proprietary model/i)
})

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
