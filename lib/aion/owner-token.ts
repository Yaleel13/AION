export function normalizeOwnerTokenInput(value: string) {
  const trimmed = value.trim()
  const assignment = /^(?:export\s+)?AION_OWNER_TOKEN\s*=\s*(.*)$/.exec(trimmed)
  if (!assignment) return trimmed

  const configured = assignment[1].trim()
  if (
    configured.length >= 2
    && (configured.startsWith("\"") && configured.endsWith("\"")
      || configured.startsWith("'") && configured.endsWith("'"))
  ) {
    return configured.slice(1, -1)
  }
  return configured
}
