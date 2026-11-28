export function hasValidJpegFrame(image: Uint8Array) {
  return image.length >= 4
    && image[0] === 0xff
    && image[1] === 0xd8
    && image[image.length - 2] === 0xff
    && image[image.length - 1] === 0xd9
}
