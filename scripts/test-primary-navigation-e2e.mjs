import assert from 'node:assert/strict'

const endpoint = process.argv[2]
if (!endpoint) throw new Error('Usage: node scripts/test-primary-navigation-e2e.mjs <websocket-url>')

const ws = new WebSocket(endpoint)
await new Promise((resolve, reject) => {
  ws.onopen = resolve
  ws.onerror = reject
})

let sequence = 0
const pending = new Map()
ws.onmessage = (event) => {
  const message = JSON.parse(event.data)
  if (!message.id || !pending.has(message.id)) return
  const task = pending.get(message.id)
  pending.delete(message.id)
  if (message.error) task.reject(new Error(message.error.message))
  else task.resolve(message.result)
}

function call(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++sequence
    pending.set(id, { resolve, reject })
    ws.send(JSON.stringify({ id, method, params }))
  })
}

async function evaluate(expression) {
  const result = await call('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.text)
  return result.result.value
}

async function waitFor(expression, label, timeout = 15000) {
  const started = Date.now()
  while (Date.now() - started < timeout) {
    if (await evaluate(expression)) return
    await new Promise((resolve) => setTimeout(resolve, 100))
  }
  throw new Error(`Timed out waiting for ${label}`)
}

async function railState() {
  return evaluate(`([...document.querySelectorAll('.app-rail button')].map(button => ({
    title: button.title,
    active: button.classList.contains('active'),
    disabled: button.disabled
  })))`)
}

async function assertOnlyActive(title) {
  const state = await railState()
  assert.deepEqual(state.filter((item) => item.active).map((item) => item.title), [title])
}

async function clickRail(title) {
  const clicked = await evaluate(`(() => {
    const button = [...document.querySelectorAll('.app-rail button')].find(item => item.title === ${JSON.stringify(title)})
    if (!button || button.disabled) return false
    button.click()
    return true
  })()`)
  assert.equal(clicked, true, `${title} should be enabled and clickable`)
}

await call('Runtime.enable')
await call('Page.enable')
await call('Page.reload', { ignoreCache: true })
await waitFor("document.readyState === 'complete'", 'cold-start document')
await waitFor("Boolean(document.querySelector('.album-nav.active') && document.querySelector('.cell.sel'))", 'default album and first photo')

const initial = await evaluate(`({
  activeAlbum: document.querySelector('.album-nav.active .album-main')?.title ?? null,
  firstAlbum: document.querySelector('.album-nav .album-main')?.title ?? null,
  selectedPhoto: document.querySelector('.cell.sel .fn')?.textContent?.trim() ?? null,
  firstPhoto: document.querySelector('.cell .fn')?.textContent?.trim() ?? null
})`)
assert.ok(initial.activeAlbum)
assert.equal(initial.activeAlbum, initial.firstAlbum)
assert.ok(initial.selectedPhoto)
assert.equal(initial.selectedPhoto, initial.firstPhoto)
await assertOnlyActive('相薄概览')

await clickRail('选片')
await waitFor("Boolean(document.querySelector('.grid') && !document.querySelector('.project-overview'))", 'selection workspace')
await assertOnlyActive('选片')

await clickRail('AI 修图')
await waitFor("Boolean(document.querySelector('.pmd-editor'))", 'editor workspace')
await assertOnlyActive('AI 修图')

await clickRail('滤镜预设')
await waitFor("Boolean(document.querySelector('.preset-workspace'))", 'preset workspace')
await assertOnlyActive('滤镜预设')
const importedPresetApiCount = await evaluate("window.api.listPresets().then(result => result.presets.length)")
if (importedPresetApiCount > 0) {
  await waitFor("Boolean(document.querySelector('.preset-list > .preset-item.imported'))", 'imported preset cards')
}
assert.equal(await evaluate("document.querySelector('select[aria-label=\"当前预设\"]')?.value"), '')
assert.equal(await evaluate("document.querySelector('.preset-view-tools button[title=\"恢复原始图片\"]')?.disabled"), true)

const previewBeforePreset = await evaluate("document.querySelector('.preset-canvas img')?.src ?? ''")
const presetApplied = await evaluate(`(async () => {
  const photos = [...document.querySelectorAll('.preset-filmstrip button')]
  const select = document.querySelector('select[aria-label="当前预设"]')
  const imported = (await window.api.listPresets()).presets[0]
  if (photos.length < 2 || !select) return false
  photos[1].click()
  const value = imported ? 'imported:' + imported.id : 'builtin:nikon-clear'
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set
  setter.call(select, value)
  select.dispatchEvent(new Event('change', { bubbles: true }))
  return { imported: Boolean(imported) }
})()`)
assert.ok(presetApplied)
await waitFor(`document.querySelector('.preset-canvas img')?.src.includes('/retouched/') && document.querySelector('.preset-canvas img')?.src !== ${JSON.stringify(previewBeforePreset)} && !document.querySelector('.preset-rendering')`, 'preset render result', 30000)

const moduleTitles = await evaluate(`([...document.querySelectorAll('.preset-section-title')].map(button => button.textContent?.trim().replace(/^[▾▸]\s*/, ''))) `)
assert.deepEqual(moduleTitles.map((title) => title?.replace(/已调整$/, '').trim()), [
  '基本编辑', '色阶和曲线', '明度、色度和色相调整', '人像增强', '调整详细信息',
  '修整', '调整构图', '相机和镜头调整', '变更记录'
])
if (presetApplied.imported) {
  await waitFor("document.querySelector('.preset-inspector header small')?.textContent.includes('精确解析')", 'imported profile inspection')
}

const openedAllModules = await evaluate(`(() => {
  const sections = [...document.querySelectorAll('.preset-module')]
  for (const section of sections) if (!section.classList.contains('open')) section.querySelector('.preset-section-title')?.click()
  return sections.length
})()`)
assert.equal(openedAllModules, 9)
await waitFor("document.querySelectorAll('.preset-module.open').length === 9", 'all inspector modules')

const previewBeforeAdjustment = await evaluate("document.querySelector('.preset-canvas img')?.src ?? ''")
const adjusted = await evaluate(`(() => {
  const input = document.querySelector('input[type="range"][aria-label="对比度"]')
  if (!input) return false
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set
  setter.call(input, '1')
  input.dispatchEvent(new Event('input', { bubbles: true }))
  input.dispatchEvent(new Event('change', { bubbles: true }))
  return true
})()`)
assert.equal(adjusted, true)
await waitFor(`document.querySelector('.preset-canvas img')?.src.includes('/retouched/') && document.querySelector('.preset-canvas img')?.src !== ${JSON.stringify(previewBeforeAdjustment)} && !document.querySelector('.preset-rendering')`, 'manual adjustment render', 30000)

const resetClicked = await evaluate(`(() => { const button = [...document.querySelectorAll('button')].find(item => item.textContent?.trim() === '重设全部调整'); button?.click(); return Boolean(button) })()`)
assert.equal(resetClicked, true)
await waitFor("document.querySelector('input[type=\"range\"][aria-label=\"对比度\"]')?.value === '0'", 'reset adjustments')

const compareClicked = await evaluate(`(() => { const button = [...document.querySelectorAll('.preset-view-tools button')].find(item => item.textContent?.includes('对比')); button?.click(); return Boolean(button) })()`)
assert.equal(compareClicked, true)
await waitFor("document.querySelectorAll('.preset-compare-view img').length === 2", 'side-by-side compare')

const zoomClicked = await evaluate(`(() => { const button = document.querySelector('.preset-view-tools button[aria-label="放大图片"]'); button?.click(); return Boolean(button) })()`)
assert.equal(zoomClicked, true)
await waitFor("document.querySelector('.preset-zoom-value')?.textContent === '125%'", 'linked compare zoom')
const compareTransforms = await evaluate("[...document.querySelectorAll('.preset-compare-view img')].map(image => image.style.transform)")
assert.equal(compareTransforms.length, 2)
assert.equal(compareTransforms[0], compareTransforms[1])
assert.ok(compareTransforms[0].includes('scale(1.25)'))

await call('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: ' ', code: 'Space', windowsVirtualKeyCode: 32, nativeVirtualKeyCode: 49 })
await waitFor("document.querySelector('.preset-canvas')?.classList.contains('hand-active')", 'space hand mode')
const canvasRect = await evaluate(`(() => { const rect = document.querySelector('.preset-canvas')?.getBoundingClientRect(); return rect ? { x: rect.x, y: rect.y, width: rect.width, height: rect.height } : null })()`)
assert.ok(canvasRect)
const handX = canvasRect.x + canvasRect.width * 0.5
const handY = canvasRect.y + canvasRect.height * 0.5
await call('Input.dispatchMouseEvent', { type: 'mousePressed', x: handX, y: handY, button: 'left', buttons: 1, clickCount: 1 })
await call('Input.dispatchMouseEvent', { type: 'mouseMoved', x: handX + 45, y: handY + 30, button: 'left', buttons: 1 })
await call('Input.dispatchMouseEvent', { type: 'mouseReleased', x: handX + 45, y: handY + 30, button: 'left', buttons: 0, clickCount: 1 })
await waitFor("[...document.querySelectorAll('.preset-compare-view img')].every(image => image.style.transform.includes('translate(45px, 30px)'))", 'linked hand pan')
await call('Input.dispatchKeyEvent', { type: 'keyUp', key: ' ', code: 'Space', windowsVirtualKeyCode: 32, nativeVirtualKeyCode: 49 })
await waitFor("!document.querySelector('.preset-canvas')?.classList.contains('hand-active')", 'exit hand mode')

const exportClicked = await evaluate(`(() => { const button = [...document.querySelectorAll('.preset-view-tools button')].find(item => item.textContent?.includes('导出')); button?.click(); return Boolean(button) })()`)
assert.equal(exportClicked, true)
await waitFor("document.querySelector('.preset-export-message')?.textContent.includes('/预设调整/')", 'preset export path', 30000)

const originalReset = await evaluate(`(() => { const button = document.querySelector('.preset-view-tools button[title="恢复原始图片"]'); button?.click(); return Boolean(button) })()`)
assert.equal(originalReset, true)
await waitFor("document.querySelector('select[aria-label=\"当前预设\"]')?.value === '' && !document.querySelector('.preset-compare-view') && document.querySelector('.preset-zoom-value')?.textContent === '100%'", 'restore original state')
await waitFor("document.querySelector('.preset-canvas > img')?.src.includes('/original/')", 'original image after reset')

const pluginTabClicked = await evaluate(`(() => { const button = [...document.querySelectorAll('.preset-inspector-tabs button')].find(item => item.textContent?.trim() === '插件'); button?.click(); return Boolean(button) })()`)
assert.equal(pluginTabClicked, true)
await waitFor("Boolean(document.querySelector('.preset-plugin-panel'))", 'plugin tab')
await evaluate(`([...document.querySelectorAll('.preset-inspector-tabs button')].find(item => item.textContent?.trim() === '调整'))?.click()`)
await waitFor("Boolean(document.querySelector('select[aria-label=\"当前预设\"]'))", 'adjustment tab restored')

const panelToggleResult = await evaluate(`(() => { const button = document.querySelector('.preset-panel-toggle'); button?.click(); return Boolean(button) })()`)
assert.equal(panelToggleResult, true)
await waitFor("document.querySelector('.preset-workspace')?.classList.contains('panel-closed')", 'collapsed inspector')
await evaluate("document.querySelector('.preset-panel-toggle')?.click()")
await waitFor("document.querySelector('.preset-workspace')?.classList.contains('panel-open')", 'expanded inspector')

await clickRail('相薄概览')
await waitFor("Boolean(document.querySelector('.project-overview') && document.querySelector('.cell.sel'))", 'album workspace after round trip')
await assertOnlyActive('相薄概览')

console.log(JSON.stringify({
  passed: 34,
  defaultAlbum: initial.activeAlbum,
  defaultPhoto: initial.selectedPhoto,
  route: ['相薄概览', '选片', 'AI 修图', '滤镜预设', '相薄概览'],
  presetApplied: true,
  importedPresetCovered: presetApplied.imported,
  importedPresetApiCount,
  inspectorModules: moduleTitles,
  manualAdjustmentRendered: true,
  panelToggleCovered: true,
  dropdownDefaultEmpty: true,
  compareZoomPanLinked: true,
  originalResetCovered: true,
  exportFolderCovered: '预设调整'
}, null, 2))
ws.close()
