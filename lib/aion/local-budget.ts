export const LOCAL_HISTORY_LIMIT = 8
export const MAX_RECOVERY_TOKENS = 256

export function recoveryTokenBudget(maxTokens: number, finishReason: string | undefined): number {
  if (finishReason !== "length" || maxTokens >= MAX_RECOVERY_TOKENS) return maxTokens
  return Math.min(maxTokens * 2, MAX_RECOVERY_TOKENS)
}
