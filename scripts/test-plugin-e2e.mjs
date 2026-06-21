import assert from 'node:assert/strict'

const endpoint = process.argv[2]
if (!endpoint) throw new Error('Usage: node scripts/test-plugin-e2e.mjs <websocket-url>')

const socket = new WebSocket(endpoint)
await new Promise((resolve, reject) => {
  socket.onopen = resolve
  socket.onerror = reject
})

let sequence = 0
const pending = new Map()
socket.onmessage = (event) => {
  const message = JSON.parse(event.data)
  const task = pending.get(message.id)
  if (!task) return
  pending.delete(message.id)
  if (message.error) task.reject(new Error(message.error.message))
  else task.resolve(message.result)
}

function call(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++sequence
    pending.set(id, { resolve, reject })
    socket.send(JSON.stringify({ id, method, params }))
  })
}

async function evaluate(expression) {
  const result = await call('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.text)
  return result.result.value
}

async function waitFor(expression, label, timeout = 20_000) {
  const start = Date.now()
  while (Date.now() - start < timeout) {
    if (await evaluate(expression)) return
    await new Promise((resolve) => setTimeout(resolve, 100))
  }
  throw new Error(`Timed out waiting for ${label}`)
}

await call('Runtime.enable')
await call('Page.enable')
await call('Page.reload', { ignoreCache: true })
await waitFor("document.readyState === 'complete' && Boolean(document.querySelector('.album-nav.active') && document.querySelector('.cell.sel'))", 'application start')
assert.equal(await evaluate(`(() => { const button = [...document.querySelectorAll('.app-rail button')].find((item) => item.title === '滤镜预设'); button?.click(); return Boolean(button && !button.disabled) })()`), true)
await waitFor("Boolean(document.querySelector('.preset-workspace'))", 'preset workspace')
assert.equal(await evaluate(`(() => { const button = [...document.querySelectorAll('.preset-inspector-tabs button')].find((item) => item.textContent?.trim() === '插件'); button?.click(); return Boolean(button) })()`), true)
await waitFor("Boolean(document.querySelector('.preset-plugin-list'))", 'plugin list')

const imported = await evaluate("window.api.listImportedPlugins().then(result => result.plugins.find(item => item.name === 'Portraiture Installer'))")
assert.equal(imported.kind, 'portraiture')
assert.equal(imported.builtin, undefined)
assert.equal(imported.adapter, 'photoshop')
assert.equal(imported.bundle_identifier, 'com.imagenomic.installerpt4ps')
assert.equal(imported.original_source_path, '/Users/lxk/Downloads/Portraiture Installer.app')
assert.equal(imported.managed, true)
assert.match(imported.source_path, /\/plugins\/bundles\/[^/]+\/Portraiture Installer\.app$/)

assert.equal(await evaluate(`(() => { const item = [...document.querySelectorAll('.preset-plugin-item')].find((node) => node.textContent?.includes('Portraiture Installer')); item?.click(); return Boolean(item) })()`), true)
await waitFor("document.querySelector('.preset-import-message')?.textContent.includes('已通过 Photoshop 打开 Portraiture 4')", 'Photoshop hosted Portraiture launch', 30_000)
assert.equal(await evaluate("Boolean(document.querySelector('.plg-modal'))"), false, 'PixPilot must not emulate the Portraiture panel')
assert.equal(await evaluate("Boolean(document.querySelector('.preset-plugin-item.on'))"), false, 'hosted plugin must not use the PixPilot native effect state')

console.log(JSON.stringify({
  passed: 12,
  importedExternalOnly: true,
  managedCopy: true,
  photoshopHosted: true,
  noEmulatedPortraitureUi: true,
  missingPhotoshopCoveredByUnitTest: true
}, null, 2))
socket.close()
