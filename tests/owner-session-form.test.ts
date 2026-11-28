import assert from "node:assert/strict"
import test from "node:test"

// @ts-expect-error Node's strip-types runner resolves the source extension directly.
import { normalizeOwnerTokenInput } from "../lib/aion/owner-token.ts"

const syntheticToken = "synthetic-owner-token-for-form-regression"

test("normalizes the exact owner-token forms accepted by the browser form", () => {
  for (const submitted of [
    syntheticToken,
    `AION_OWNER_TOKEN=${syntheticToken}`,
    `export AION_OWNER_TOKEN=${syntheticToken}`,
    `AION_OWNER_TOKEN="${syntheticToken}"`,
  ]) {
    assert.equal(normalizeOwnerTokenInput(submitted), syntheticToken)
  }
})

test("does not alter unrelated submitted values", () => {
  assert.equal(normalizeOwnerTokenInput("wrong-token"), "wrong-token")
})
