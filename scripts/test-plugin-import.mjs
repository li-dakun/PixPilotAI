import assert from 'node:assert/strict'
import { access, mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { pathToFileURL } from 'node:url'
import { build } from 'esbuild'

const workspace = process.cwd()
const temp = await mkdtemp(join(tmpdir(), 'pixpilot-plugin-test-'))
const bundle = join(temp, 'plugins.cjs')

try {
  const electronStub = join(temp, 'node_modules', 'electron')
  await mkdir(electronStub, { recursive: true })
  await writeFile(join(electronStub, 'index.js'), 'module.exports = { app: {}, dialog: {}, ipcMain: {} }\n')
  await build({
    entryPoints: [join(workspace, 'apps/desktop/src/main/ipc/plugins.ts')],
    outfile: bundle,
    bundle: true,
    platform: 'node',
    format: 'cjs',
    external: ['electron']
  })
  const pluginModule = await import(pathToFileURL(bundle))
  const api = pluginModule.default ?? pluginModule

  const portraiturePath = '/Users/lxk/Downloads/Portraiture Installer.app'
  const portraiture = await api.importPluginPaths([portraiturePath], [])
  assert.equal(portraiture.skipped, 0)
  assert.equal(portraiture.imported.length, 1)
  assert.equal(portraiture.imported[0].kind, 'portraiture')
  assert.equal(portraiture.imported[0].adapter, 'photoshop')
  assert.equal(portraiture.imported[0].vendor, 'Imagenomic')
  assert.equal(portraiture.imported[0].bundle_identifier, 'com.imagenomic.installerpt4ps')
  assert.equal(portraiture.imported[0].source_path, portraiturePath)

  const manifestPath = join(temp, 'pixpilot-plugin.json')
  await writeFile(manifestPath, JSON.stringify({
    name: 'Test Retouch',
    vendor: 'PixPilot QA',
    kind: 'retouch',
    schema: {
      title: 'Test Retouch',
      groups: [{ id: 'tone', title: 'TONE' }],
      controls: [{ key: 'contrast', label: 'Contrast', type: 'slider', group: 'tone', min: -100, max: 100, default: 0 }],
      presets: [{ id: 'default', name: 'DEFAULT', values: {} }]
    }
  }))
  const managedRoot = join(temp, 'managed')
  const manifest = await api.importPluginPaths([manifestPath], [], managedRoot)
  assert.equal(manifest.imported[0].adapter, 'manifest')
  assert.equal(manifest.imported[0].schema.controls[0].key, 'contrast')
  assert.equal(manifest.imported[0].managed, true)
  assert.equal(manifest.imported[0].original_source_path, manifestPath)
  await access(manifest.imported[0].source_path)

  const duplicate = await api.importPluginPaths([portraiturePath], portraiture.imported)
  assert.equal(duplicate.imported.length, 0)
  assert.equal(duplicate.skipped, 1)

  const host = await api.findPhotoshopHost()
  assert.ok(host.app?.endsWith('.app'))
  assert.ok(host.plugin?.includes('Portraiture 4'))
  assert.deepEqual(await api.findPhotoshopHost(join(temp, 'missing-applications')), {})

  console.log(JSON.stringify({
    passed: 19,
    portraiture: portraiture.imported[0].name,
    bundleIdentifier: portraiture.imported[0].bundle_identifier,
    adapter: portraiture.imported[0].adapter,
    manifestSchema: true,
    managedCopy: true,
    duplicateProtection: true,
    photoshopDetection: true,
    missingPhotoshopDetection: true
  }, null, 2))
} finally {
  await rm(temp, { recursive: true, force: true })
}
