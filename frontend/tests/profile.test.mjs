import test from 'node:test'
import assert from 'node:assert/strict'
import { profileRequest, profileSections } from '../src/profileLogic.js'

test('uses the identified name and scientific name', () => {
  assert.deepEqual(profileRequest({ common_name: 'Soybean', scientific_name: 'Glycine max' }, 'x', ' Kisumu '), { name: 'Soybean', location: 'Kisumu', scientific_name: 'Glycine max' })
})
test('falls back to the typed protein when identification is uncertain', () => {
  const r = profileRequest({ common_name: 'Identification uncertain', scientific_name: 'Glycine max' }, 'Soybean', '')
  assert.deepEqual(r, { name: 'Soybean', location: '' })
})
test('returns null when there is no usable name', () => {
  assert.equal(profileRequest({}, '', 'Kisumu'), null)
  assert.equal(profileRequest(null, ' ', ''), null)
})
test('sections skip empty lists and use the medium label', () => {
  const s = profileSections({ medium_label: 'Substrate', medium_advice: ['a'], climate: [], recommendations: ['b'] })
  assert.deepEqual(s.map(x => x.title), ['Substrate', 'Recommendations'])
  assert.deepEqual(profileSections(null), [])
})

test('location advice and checks are marked important', () => {
  const s = profileSections({ location_advice: ['a'], things_to_verify: ['b'], recommendations: ['c'] })
  assert.deepEqual(s.map(x => [x.title, x.important]), [['Recommendations', false], ['Advice for your location', true], ['Check locally before you commit', true]])
})
