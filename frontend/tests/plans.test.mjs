import test from 'node:test'
import assert from 'node:assert/strict'
import { aiPlanBody, assumptionsBody, assumptionsToForm, kes, planBody, rowsFromSuggestions, validatePlanForm } from '../src/plansLogic.js'
import { parseRoute, routeHref } from '../src/router.js'

const form = (over = {}) => ({
  name: 'Plan', farm_id: '', total_area_value: '20', area_unit: 'acre', reserve_percent: '10',
  goals: '', water: '', labour: '', budget: '',
  enterprises: [{ name: ' Tilapia ', weight: '3', min_area: '' }, { name: '', weight: '1', min_area: '' }],
  ...over,
})

test('plan form validation', () => {
  assert.equal(validatePlanForm(form()), '')
  assert.match(validatePlanForm(form({ name: ' ' })), /name/)
  assert.match(validatePlanForm(form({ total_area_value: '' })), /area/)
  assert.equal(validatePlanForm(form({ total_area_value: '', farm_id: 'f1' })), '')
  assert.match(validatePlanForm(form({ enterprises: [{ name: '', weight: '1' }] })), /enterprise/)
  assert.match(validatePlanForm(form({ enterprises: [{ name: 'A', weight: '0' }] })), /priority/)
  assert.match(validatePlanForm(form({ reserve_percent: '60' })), /reserve/i)
})

test('planBody drops blank rows and trims names', () => {
  const body = planBody(form())
  assert.deepEqual(body.enterprises, [{ name: 'Tilapia', weight: 3 }])
  assert.equal(body.total_area_value, 20)
  assert.equal(body.farm_id, undefined)
})

test('aiPlanBody sends names only', () => {
  assert.deepEqual(aiPlanBody(form()).enterprises, ['Tilapia'])
  assert.equal('name' in aiPlanBody(form()), false)
})

test('suggestions become form rows with notes', () => {
  const rows = rowsFromSuggestions([{ name: 'Chicken', priority: 4, why: 'w', considerations: [], things_to_check: [], risks: [], category: 'other' }])
  assert.equal(rows[0].weight, '4')
  assert.equal(rows[0].ai_notes.why, 'w')
})

test('assumptions round trip between minor units and shillings', () => {
  const stored = { cost_lines: [{ category: 'Feed', amount_minor: 150050, basis: 'per_area' }], yield_per_area: 100, yield_unit: 'kg', price_minor: 30000 }
  const f = assumptionsToForm(stored)
  assert.equal(f.cost_lines[0].amount, '1500.5')
  assert.equal(f.price, '300')
  const body = assumptionsBody(f)
  assert.equal(body.cost_lines[0].amount, 1500.5)
  assert.equal(body.price, 300)
  assert.equal(body.yield_unit, 'kg')
})

test('empty yield sends no unit', () => {
  const body = assumptionsBody({ cost_lines: [], yield_per_area: '', yield_unit: 'kg', price: '' })
  assert.deepEqual(body, { cost_lines: [], yield_per_area: null, yield_unit: null, price: null })
})

test('kes and route', () => {
  assert.equal(kes(12345), 123.45)
  assert.equal(kes(null), null)
  assert.deepEqual(parseRoute(routeHref('plans', 'abc')), { name: 'plans', param: 'abc' })
})
