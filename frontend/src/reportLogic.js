// Pure helpers for the screening report. No React, so they can be tested with plain Node.
const ORDER = { High: 0, Moderate: 1, Low: 2, Unclear: 3 }

// Most serious concern first, so the reader sees what matters before scrolling.
export function sortIssues(issues) {
  return [...(issues ?? [])].sort((a, b) => (ORDER[a?.concern_level] ?? 3) - (ORDER[b?.concern_level] ?? 3))
}

// The few things a reader should take away. Only uses what the report already says; nothing is added.
export function keyPoints(analysis) {
  const issues = sortIssues(analysis?.potential_issues)
  const top = issues[0]
  const level = top ? (top.concern_level in ORDER ? top.concern_level : 'Unclear') : null
  const firstStep = (top?.recommended_action || analysis?.immediate_actions?.[0] || '').trim()
  const confidence = analysis?.identification?.confidence || 'Low'
  return {
    level,
    count: issues.length,
    firstStep,
    needsExpert: level === 'High',
    uncertainId: confidence === 'Low',
  }
}
