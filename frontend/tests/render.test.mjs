// Renders the real React components on the server using Vite's own module loader.
// No browser or extra packages are needed. These check what the user would read on screen.
import test, { before, after } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'

let server
let ResultReport, ProteinCombobox, App, ImageDropzone

before(async () => {
  server = await createServer({ server: { middlewareMode: true }, appType: 'custom', logLevel: 'error' })
  ResultReport = (await server.ssrLoadModule('/src/components/ResultReport.jsx')).default
  ProteinCombobox = (await server.ssrLoadModule('/src/components/ProteinCombobox.jsx')).default
  ImageDropzone = (await server.ssrLoadModule('/src/components/ImageDropzone.jsx')).default
  App = (await server.ssrLoadModule('/src/App.jsx')).default
})
after(async () => server?.close())

const html = (component, props) => renderToStaticMarkup(createElement(component, props))

function analysis(mode, extra = {}) {
  return {
    success: true,
    input_mode: mode,
    analysis: {
      input_mode: mode,
      structured: true,
      identification: { common_name: 'Mealworm larvae', scientific_name: 'Tenebrio molitor', protein_category: 'Insect', confidence: 'Medium', reasoning: 'Matches.' },
      visible_observations: mode === 'text_only' ? [] : ['Tan, segmented larvae.'],
      user_reported_observations: mode === 'image_only' ? [] : ['The user reports dark patches.'],
      potential_issues: [
        { issue: 'Dark patches', concern_level: 'Moderate', visual_evidence: 'Dark patches noted.', possible_explanations: ['Pre-pupal darkening', 'Injury'], confidence: 'Low', recommended_action: 'Monitor.' },
      ],
      overall_assessment: 'Monitor the batch.',
      immediate_actions: ['Check humidity.'],
      prevention_and_good_practice: ['Keep substrate dry.'],
      expert_or_lab_confirmation: 'Ask an entomologist.',
      limitations: 'Not a diagnosis.',
      standard_limitations: 'Standard limitation text.',
      ...extra,
    },
  }
}

test('image-only report shows photo observations and no "reported by you" section', () => {
  const out = html(ResultReport, { result: analysis('image_only') })
  assert.match(out, /Photo analysed/)
  assert.match(out, /Seen in the photo/)
  assert.doesNotMatch(out, /Reported by you/)
  assert.match(out, /Screening aid, not a diagnosis/)
  assert.match(out, /Standard limitation text\./)
})

test('text-only report never claims a photo was seen', () => {
  const out = html(ResultReport, { result: analysis('text_only') })
  assert.match(out, /Description only, no image examined/)
  assert.match(out, /No image was examined/)
  assert.match(out, /Reported by you/)
  assert.doesNotMatch(out, /Seen in the photo/)
  assert.doesNotMatch(out, /Photo analysed/)
})

test('image plus text report keeps both sources apart', () => {
  const out = html(ResultReport, { result: analysis('image_and_text') })
  assert.match(out, /Seen in the photo/)
  assert.match(out, /Reported by you/)
  assert.match(out, /Photo and your description/)
})

test('report shows confidence with accessible text and concern level in words', () => {
  const out = html(ResultReport, { result: analysis('image_only') })
  assert.match(out, /aria-label="identification confidence: Medium \(2 of 3\)"/)
  assert.match(out, /Moderate concern/)
  assert.match(out, /does not mean a disease has been confirmed/)
})

test('empty issue list shows the safe "no clear abnormality" message, not "safe"', () => {
  const out = html(ResultReport, { result: analysis('image_only', { potential_issues: [] }) })
  assert.match(out, /No clear abnormality was identified/)
  assert.match(out, /does not prove the sample is safe/)
})

test('unstructured model output shows a warning with the raw reply', () => {
  const out = html(ResultReport, { result: analysis('text_only', { structured: false, raw_analysis: 'free text reply' }) })
  assert.match(out, /could not be read in the expected format/)
  assert.match(out, /free text reply/)
})

test('report text is escaped, not injected as HTML', () => {
  const out = html(ResultReport, { result: analysis('image_only', { overall_assessment: '<img src=x onerror=alert(1)>' }) })
  assert.doesNotMatch(out, /<img src=x/)
  assert.match(out, /&lt;img src=x/)
})

test('protein combobox is an accessible, editable combobox with a free-text hint', () => {
  const out = html(ProteinCombobox, { label: 'Protein source', value: 'Duckweed lab strain 7', onChange() {}, optional: true })
  assert.match(out, /role="combobox"/)
  assert.match(out, /<label[^>]*>Protein source/)
  assert.match(out, /value="Duckweed lab strain 7"/)
  assert.match(out, /type any protein name/)
  assert.match(out, /aria-expanded="false"/)
})

test('image dropzone offers buttons as well as drag and drop', () => {
  const out = html(ImageDropzone, { file: null, preview: '', onFile() {}, onClear() {} })
  assert.match(out, /Drag a photo here/)
  assert.match(out, /Choose photo/)
  assert.match(out, /Use camera/)
})

test('app renders navigation, three input modes, and keeps the Farmer Guide', () => {
  const out = html(App, {})
  assert.match(out, /Skip to main content/)
  assert.match(out, /aria-label="Main"/)
  for (const label of ['Analyse sample', 'Farmer Guide', 'How it works']) assert.match(out, new RegExp(label))
  for (const label of ['Photo', 'Description', 'Photo \\+ description']) assert.match(out, new RegExp(`<span>${label}</span>`))
  assert.match(out, /Get farming guidance/)
  assert.match(out, /Protein type/)
  assert.match(out, /cannot confirm disease or food safety/)
})
