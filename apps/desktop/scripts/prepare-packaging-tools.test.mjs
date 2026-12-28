import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { spawnSync } from 'node:child_process'
import { createRequire } from 'node:module'
import { afterEach, test } from 'vitest'
import { markIconsToolsetCommonJS, requiresWindowsSigningTools, packagingTargetArch, stageNsisToolset, assertPreparedNsisToolset, pinnedPackageRoot } from './prepare-packaging-tools.mjs'

/** @type {string[]} */
const roots = []
afterEach(() => roots.splice(0).forEach(root => fs.rmSync(root, { recursive: true, force: true })))

function iconsFixture() {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'packager-icons-'))
  roots.push(out)
  fs.writeFileSync(path.join(out, 'package.json'), '{"type":"module"}')
  const icons = path.join(out, 'icons')
  fs.mkdirSync(icons)
  fs.writeFileSync(path.join(icons, 'icon-tool.js'),
    'const fs = require("node:fs"); process.stdout.write("commonjs ran")\n')
  return { out, icons }
}

test('icons toolset is marked CommonJS so Node can run the bundled icon-tool.js', () => {
  const { out, icons } = iconsFixture()
  const before = spawnSync(process.execPath, [path.join(icons, 'icon-tool.js')], { encoding: 'utf8' })
  assert.notEqual(before.status, 0)
  assert.match(before.stderr, /require is not defined|ES module/i)
  markIconsToolsetCommonJS(out)
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(icons, 'package.json'), 'utf8')), { type: 'commonjs' })
  const after = spawnSync(process.execPath, [path.join(icons, 'icon-tool.js')], { encoding: 'utf8' })
  assert.equal(after.status, 0)
  assert.match(after.stdout, /commonjs ran/)
})

test('marking the icons toolset CommonJS is idempotent', () => {
  const { out, icons } = iconsFixture()
  markIconsToolsetCommonJS(out)
  markIconsToolsetCommonJS(out)
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(icons, 'package.json'), 'utf8')), { type: 'commonjs' })
})

test('requiresWindowsSigningTools: nsis does not need the MSIX signing toolchain', () => {
  assert.equal(requiresWindowsSigningTools(['nsis'], 'win32', {}), false)
  assert.equal(requiresWindowsSigningTools(['dir'], 'win32', {}), false)
  assert.equal(requiresWindowsSigningTools(['nsis'], 'win32', { AZURE_SIGN_ENDPOINT: 'x', AZURE_SIGN_ACCOUNT: 'y', AZURE_SIGN_PROFILE: 'z' }), true)
})

test('requiresWindowsSigningTools: msix still needs the MSIX signing toolchain', () => {
  assert.equal(requiresWindowsSigningTools(['msix'], 'win32'), true)
  assert.equal(requiresWindowsSigningTools(['msix', 'nsis'], 'win32'), true)
})

test('requiresWindowsSigningTools: zip is a packaged format needing Windows tools', () => {
  assert.equal(requiresWindowsSigningTools(['zip'], 'win32'), true)
  assert.equal(requiresWindowsSigningTools(['zip'], 'win32', {}), true)
})

test('requiresWindowsSigningTools: non-Windows platforms never need it', () => {
  assert.equal(requiresWindowsSigningTools(['msix'], 'darwin'), false)
  assert.equal(requiresWindowsSigningTools(['nsis'], 'linux'), false)
})

test('packagingTargetArch: accepts current platform x64 and arm64', () => {
  assert.equal(packagingTargetArch(`${process.platform}-x64`), 'x64')
  assert.equal(packagingTargetArch(`${process.platform}-arm64`), 'arm64')
})

test('packagingTargetArch: rejects unsupported architectures', () => {
  assert.throws(() => packagingTargetArch(`${process.platform}-ia32`), /requires a same-OS x64\/arm64 target/)
  assert.throws(() => packagingTargetArch(`other-${process.arch}`), /requires a same-OS x64\/arm64 target/)
})

test('electron-builder.config.cjs windowsSigning: no signing vars -> no signing', async () => {
  const { createRequire } = await import('node:module')
  const require = createRequire(import.meta.url)
  const originalEnv = { ...process.env }
  try {
    process.env.AZURE_SIGN_ENDPOINT = ''
    process.env.AZURE_SIGN_ACCOUNT = ''
    process.env.AZURE_SIGN_PROFILE = ''
    process.env.CSC_LINK = ''
    process.env.WIN_CSC_LINK = ''
    process.env.CSC_IDENTITY_AUTO_DISCOVERY = 'true'
    delete require.cache[require.resolve('../electron-builder.config.cjs')]
    const config = require('../electron-builder.config.cjs')
    assert.equal(config.win.sign, undefined)
  } finally {
    process.env = originalEnv
    delete require.cache[require.resolve('../electron-builder.config.cjs')]
  }
})

test('electron-builder.config.cjs windowsSigning: Azure vars -> custom hook', async () => {
  const { createRequire } = await import('node:module')
  const require = createRequire(import.meta.url)
  const originalEnv = { ...process.env }
  try {
    process.env.AZURE_SIGN_ENDPOINT = 'https://example.com'
    process.env.AZURE_SIGN_ACCOUNT = 'account'
    process.env.AZURE_SIGN_PROFILE = 'profile'
    process.env.CSC_LINK = ''
    process.env.WIN_CSC_LINK = ''
    delete require.cache[require.resolve('../electron-builder.config.cjs')]
    const config = require('../electron-builder.config.cjs')
    assert.equal(config.win.sign.type, 'signtool')
    assert.equal(config.win.sign.sign, './scripts/batch-sign-binaries.mjs')
    assert.deepEqual(config.win.sign.signingHashAlgorithms, ['sha256'])
  } finally {
    process.env = originalEnv
    delete require.cache[require.resolve('../electron-builder.config.cjs')]
  }
})

test('electron-builder.config.cjs windowsSigning: direct cert only -> certificateFile (native Electron Builder)', async () => {
  const { createRequire } = await import('node:module')
  const require = createRequire(import.meta.url)
  const originalEnv = { ...process.env }
  try {
    process.env.AZURE_SIGN_ENDPOINT = ''
    process.env.AZURE_SIGN_ACCOUNT = ''
    process.env.AZURE_SIGN_PROFILE = ''
    process.env.CSC_LINK = 'https://cert.example.com/cert.pfx'
    process.env.WIN_CSC_LINK = ''
    process.env.CSC_KEY_PASSWORD = 'password'
    process.env.CSC_IDENTITY_AUTO_DISCOVERY = 'true'
    delete require.cache[require.resolve('../electron-builder.config.cjs')]
    const config = require('../electron-builder.config.cjs')
    assert.equal(config.win.sign.type, undefined)
    assert.equal(config.win.sign.certificateFile, 'https://cert.example.com/cert.pfx')
    assert.equal(config.win.sign.certificatePassword, 'password')
    assert.deepEqual(config.win.sign.signingHashAlgorithms, ['sha256'])
  } finally {
    process.env = originalEnv
    delete require.cache[require.resolve('../electron-builder.config.cjs')]
  }
})

test('electron-builder.config.cjs windowsSigning: both Azure and direct cert -> Azure takes priority', async () => {
  const { createRequire } = await import('node:module')
  const require = createRequire(import.meta.url)
  const originalEnv = { ...process.env }
  try {
    process.env.AZURE_SIGN_ENDPOINT = 'https://example.com'
    process.env.AZURE_SIGN_ACCOUNT = 'account'
    process.env.AZURE_SIGN_PROFILE = 'profile'
    process.env.CSC_LINK = 'https://cert.example.com/cert.pfx'
    delete require.cache[require.resolve('../electron-builder.config.cjs')]
    const config = require('../electron-builder.config.cjs')
    assert.equal(config.win.sign.type, 'signtool')
    assert.equal(config.win.sign.sign, './scripts/batch-sign-binaries.mjs')
    assert.equal(config.win.sign.certificateFile, undefined)
  } finally {
    process.env = originalEnv
    delete require.cache[require.resolve('../electron-builder.config.cjs')]
  }
})

// --- NSIS toolset staging (replaces the deleted custom makensis downloader) ---

/**
 * A minimal nsis-bundle fixture mirroring electron-builder's nsis-bundle-3.12
 * layout: a `windows` tree (Bin/makensis.exe, Stubs, Include, Plugins) plus the
 * elevate.exe and makensis.cmd launcher at the bundle root.
 */
function nsisBundleFixture() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'nsis-bundle-'))
  roots.push(root)
  const bundle = path.join(root, 'nsis-bundle')
  for (const dir of [path.join(bundle, 'windows', 'Bin'), path.join(bundle, 'windows', 'Stubs'),
    path.join(bundle, 'windows', 'Include'), path.join(bundle, 'windows', 'Plugins', 'x86-unicode')]) {
    fs.mkdirSync(dir, { recursive: true })
  }
  fs.writeFileSync(path.join(bundle, 'windows', 'Bin', 'makensis.exe'), 'makensis fixture')
  fs.writeFileSync(path.join(bundle, 'windows', 'Plugins', 'x86-unicode', 'StdUtils.dll'), 'plugin fixture')
  fs.writeFileSync(path.join(bundle, 'elevate.exe'), 'elevate fixture')
  // The launcher lives at the bundle root; staging must deliberately not copy it.
  fs.writeFileSync(path.join(bundle, 'makensis.cmd'), '@echo off\r\n')
  return { root, bundle }
}

test('stageNsisToolset stages the windows tree with elevate.exe and never the makensis.cmd launcher', () => {
  const { bundle } = nsisBundleFixture()
  const out = path.join(path.dirname(bundle), 'out')
  const staged = stageNsisToolset(bundle, out)
  assert.equal(staged, path.join(out, 'nsis'))
  assert.ok(fs.statSync(path.join(staged, 'Bin', 'makensis.exe')).isFile())
  assert.ok(fs.statSync(path.join(staged, 'elevate.exe')).isFile())
  assert.ok(fs.statSync(path.join(staged, 'Stubs')).isDirectory())
  assert.ok(fs.statSync(path.join(staged, 'Include')).isDirectory())
  assert.ok(fs.statSync(path.join(staged, 'Plugins')).isDirectory())
  // A staged makensis.cmd would route the build through the batch launcher whose -X
  // arguments cross-spawn 7.1.2 double-quotes; it must never be staged.
  assert.equal(fs.existsSync(path.join(staged, 'makensis.cmd')), false)
  assertPreparedNsisToolset(staged)
})

test('staging fails clearly when the bundle lacks elevate.exe', () => {
  const { bundle } = nsisBundleFixture()
  fs.rmSync(path.join(bundle, 'elevate.exe'))
  const out = path.join(path.dirname(bundle), 'out')
  assert.throws(() => stageNsisToolset(bundle, out), /elevate\.exe/)
})

test('staging fails clearly when the bundle lacks Bin/makensis.exe', () => {
  const { bundle } = nsisBundleFixture()
  fs.rmSync(path.join(bundle, 'windows', 'Bin', 'makensis.exe'))
  const out = path.join(path.dirname(bundle), 'out')
  assert.throws(() => stageNsisToolset(bundle, out), /Bin[\\/]makensis\.exe/)
})

test('assertPreparedNsisToolset rejects a staged makensis.cmd launcher', () => {
  const { bundle } = nsisBundleFixture()
  const out = path.join(path.dirname(bundle), 'out')
  const staged = stageNsisToolset(bundle, out)
  fs.writeFileSync(path.join(staged, 'makensis.cmd'), '@echo off')
  assert.throws(() => assertPreparedNsisToolset(staged), /makensis\.cmd/)
})

test.runIf(process.platform === 'win32')('the staged toolset resolves to Bin/makensis.exe with NSISDIR and compiles a spaced -XOutFile through cross-spawn', async () => {
  const { pathToFileURL } = await import('node:url')
  const source = path.resolve(import.meta.dirname, '../../..')
  const builderRoot = pinnedPackageRoot(source, 'app-builder-lib')
  const nsis = await import(pathToFileURL(path.join(builderRoot, 'dist', 'toolsets', 'nsis.js')).href)
  // The spawner builder-util actually uses (NsisTarget -> spawnAndWriteWithOutput -> cross-spawn).
  const crossSpawn = createRequire(path.join(builderRoot, 'package.json'))('cross-spawn')
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'nsis-integration-'))
  roots.push(out)
  const previousCache = process.env.ELECTRON_BUILDER_CACHE
  process.env.ELECTRON_BUILDER_CACHE = path.join(out, 'builder-cache')
  try {
    const resourcesDir = path.join(source, 'apps', 'desktop', 'build')
    // Real acquisition: electron-builder's checksummed nsis-bundle, downloaded and extracted.
    const entry = await nsis.getMakeNsisPath(undefined, resourcesDir)
    const staged = stageNsisToolset(path.dirname(entry.path), out)
    // The builder re-resolves the staged directory as a custom file:// toolset. With no
    // makensis.cmd staged it must land on Bin/makensis.exe with NSISDIR at the toolset.
    const resolved = await nsis.getMakeNsisPath({ url: `file://${staged}` }, resourcesDir)
    assert.equal(resolved.path, path.join(staged, 'Bin', 'makensis.exe'))
    assert.equal(resolved.env?.NSISDIR, staged)
    // Compile through cross-spawn with the output as ONE quoted argv element exactly like
    // NsisTarget's `-XOutFile "<path>"`. The script omits OutFile so -XOutFile decides the
    // location; a doubled-quote regression (the makensis.cmd batch path) dies here with
    // "unterminated string" instead of writing the installer.
    const work = path.join(out, 'work')
    fs.mkdirSync(work)
    const outFile = path.join(work, 'out file.exe')
    const script = 'Unicode true\r\nSection\r\nStdUtils::GetParameter /NOUNLOAD $0 "x" ""\r\nSectionEnd\r\n'
    const child = crossSpawn(resolved.path, [`-XOutFile "${outFile}"`, '-WX', '-'], {
      cwd: work, env: { ...process.env, ...(resolved.env ?? {}) }, stdio: ['pipe', 'pipe', 'pipe'],
    })
    let stderr = ''
    child.stderr.setEncoding('utf8')
    child.stderr.on('data', chunk => { stderr += chunk })
    const code = await new Promise((resolve, reject) => {
      child.on('error', reject)
      child.on('close', resolve)
      child.stdin.end(script)
    })
    assert.equal(code, 0, `makensis exited ${code}: ${stderr}`)
    assert.ok(fs.statSync(outFile).isFile(), 'installer was not written to the spaced -XOutFile path')
  } finally {
    if (previousCache === undefined) delete process.env.ELECTRON_BUILDER_CACHE
    else process.env.ELECTRON_BUILDER_CACHE = previousCache
  }
})
