export function resolveChatMode(modes: readonly string[]) {
  if (modes.includes('web')) return 'research' as const
  if (modes.includes('local')) return 'knowledge' as const
  return 'chat' as const
}
