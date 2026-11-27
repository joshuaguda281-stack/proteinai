import test from 'node:test'
import assert from 'node:assert/strict'
import { keyPoints, sortIssues } from '../src/reportLogic.js'

const issue = (level, action = '') => ({ issue: level, concern_level: level, recommended_action: action })

test('issues are sorted with the most serious first', () => {
  const sorted = sortIssues([issue('Low'), issue('High'), issue('Unclear'), issue('Moderate')])
  assert.deepEqual(sorted.map(i => i.concern_level), ['High', 'Moderate', 'Low', 'Unclear'])
})

test('key points use the most serious concern and its next step', () => {
  const k = keyPoints({ potential_issues: [issue('Moderate', 'Check roots'), issue('High', 'Isolate plants')], identification: { confidence: 'Medium' } })
  assert.deepEqual(k, { level: 'High', count: 2, firstStep: 'Isolate plants', needsExpert: true, uncertainId: false })
})

test('no concerns falls back to the first immediate action', () => {
  const k = keyPoints({ potential_issues: [], immediate_actions: ['Keep it dry'], identification: { confidence: 'Low' } })
  assert.equal(k.level, null)
  assert.equal(k.firstStep, 'Keep it dry')
  assert.equal(k.needsExpert, false)
  assert.equal(k.uncertainId, true)
})

test('missing data does not crash', () => {
  assert.deepEqual(keyPoints(undefined), { level: null, count: 0, firstStep: '', needsExpert: false, uncertainId: true })
})
