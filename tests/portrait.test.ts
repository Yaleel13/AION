import assert from "node:assert/strict"
import test from "node:test"
import { readFileSync } from "node:fs"

// @ts-expect-error Node's strip-types runner resolves the source extension directly.
import { hasValidJpegFrame } from "../lib/aion/portrait-format.ts"

test("the canonical asset has JPEG framing and the validator rejects truncated data", () => {
  assert.equal(hasValidJpegFrame(readFileSync(new URL("../public/aion-canon.jpg", import.meta.url))), true)
  assert.equal(hasValidJpegFrame(Uint8Array.from([0xff, 0xd8, 0x00, 0xff, 0xd9])), true)
  assert.equal(hasValidJpegFrame(Uint8Array.from([0xff, 0xd8, 0x00, 0x01])), false)
})
