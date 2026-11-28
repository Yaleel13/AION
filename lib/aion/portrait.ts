import { readFileSync } from "node:fs"
import { join } from "node:path"
import { hasValidJpegFrame } from "./portrait-format"

export const AION_PORTRAIT_FALLBACK = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 260 369" role="img" aria-labelledby="title desc">
  <title id="title">AION portrait unavailable</title>
  <desc id="desc">The canonical AION portrait asset could not be decoded.</desc>
  <defs>
    <radialGradient id="halo" cx="50%" cy="35%" r="70%">
      <stop offset="0%" stop-color="#1b9fff" stop-opacity=".55"/>
      <stop offset="55%" stop-color="#32206d" stop-opacity=".38"/>
      <stop offset="100%" stop-color="#06101f" stop-opacity="1"/>
    </radialGradient>
    <linearGradient id="line" x1="0%" x2="100%" y1="0%" y2="100%">
      <stop offset="0%" stop-color="#7ee7ff"/>
      <stop offset="100%" stop-color="#8f6bff"/>
    </linearGradient>
  </defs>
  <rect width="260" height="369" rx="72" fill="#06101f"/>
  <ellipse cx="130" cy="145" rx="94" ry="116" fill="url(#halo)" stroke="#4ddcff" stroke-opacity=".35"/>
  <path d="M75 238c17-34 40-51 55-51s38 17 55 51l17 56H58z" fill="#0b1c35" stroke="url(#line)" stroke-width="3"/>
  <path d="M89 143c0-34 17-64 41-64s41 30 41 64c0 34-17 58-41 58s-41-24-41-58Z" fill="#0b1629" stroke="url(#line)" stroke-width="3"/>
  <path d="M104 139h13m26 0h13M117 171c9 7 17 7 26 0" fill="none" stroke="#7ee7ff" stroke-linecap="round" stroke-width="4"/>
  <circle cx="111" cy="139" r="3" fill="#7ee7ff"/><circle cx="149" cy="139" r="3" fill="#7ee7ff"/>
  <text x="130" y="334" fill="#b9dfff" font-family="sans-serif" font-size="12" letter-spacing="2" text-anchor="middle">PORTRAIT UNAVAILABLE</text>
</svg>`

function decodeCanonicalPortrait() {
  try {
    const image = readFileSync(join(process.cwd(), "public", "aion-canon.jpg"))
    return hasValidJpegFrame(image) ? image : null
  } catch {
    return null
  }
}

export function portraitAsset() {
  const image = decodeCanonicalPortrait()
  return image
    ? { body: image, contentType: "image/jpeg" }
    : { body: AION_PORTRAIT_FALLBACK, contentType: "image/svg+xml" }
}
