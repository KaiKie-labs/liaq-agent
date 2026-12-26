import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { spawnSync } from 'node:child_process'
import { afterEach, test } from 'vitest'
import { markIconsToolsetCommonJS, requiresWindowsSigningTools, packagingTargetArch, findMakensisExe, extractArchive, defaultMakensisUrl, acquireMakensis } from './prepare-packaging-tools.mjs'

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

test('findMakensisExe: finds makensis.exe at archive root', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'makensis-root-'))
  roots.push(root)
  fs.writeFileSync(path.join(root, 'makensis.exe'), 'fixture')
  const found = findMakensisExe(root, '3.09')
  assert.equal(found, path.join(root, 'makensis.exe'))
})

test('findMakensisExe: finds makensis.exe in Bin subdirectory', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'makensis-bin-'))
  roots.push(root)
  const binDir = path.join(root, 'Bin')
  fs.mkdirSync(binDir, { recursive: true })
  fs.writeFileSync(path.join(binDir, 'makensis.exe'), 'fixture')
  const found = findMakensisExe(root, '3.09')
  assert.equal(found, path.join(binDir, 'makensis.exe'))
})

test('findMakensisExe: returns null when makensis.exe is not present', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'makensis-empty-'))
  roots.push(root)
  fs.mkdirSync(path.join(root, 'Other'), { recursive: true })
  fs.writeFileSync(path.join(root, 'Other', 'readme.txt'), 'fixture')
  const found = findMakensisExe(root, '3.09')
  assert.equal(found, null)
})

test('findMakensisExe: finds makensis.exe via recursive fallback', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'makensis-nested-'))
  roots.push(root)
  const deep = path.join(root, 'nsis-3.09', 'Bin', 'makensis.exe')
  fs.mkdirSync(path.dirname(deep), { recursive: true })
  fs.writeFileSync(deep, 'fixture')
  const found = findMakensisExe(root, '3.09')
  assert.equal(found, deep)
})

test('defaultMakensisUrl: returns SourceForge URL, not GitHub', () => {
  const originalEnv = { ...process.env }
  try {
    delete process.env.MAKENSIS_DOWNLOAD_URL
    delete process.env.MAKENSIS_VERSION
    const url = defaultMakensisUrl()
    assert.ok(url.startsWith('https://sourceforge.net/projects/nsis/'), `Expected SourceForge URL, got: ${url}`)
    assert.ok(url.includes('nsis-3.09.zip/download'), `Expected nsis-3.09.zip, got: ${url}`)
    assert.ok(!url.includes('github.com'), `Should not use GitHub releases, got: ${url}`)
  } finally {
    process.env = originalEnv
  }
})

test('defaultMakensisUrl: honors MAKENSIS_VERSION env var', () => {
  const originalEnv = { ...process.env }
  try {
    delete process.env.MAKENSIS_DOWNLOAD_URL
    process.env.MAKENSIS_VERSION = '3.10'
    const url = defaultMakensisUrl()
    assert.ok(url.includes('nsis-3.10.zip/download'), `Expected nsis-3.10.zip, got: ${url}`)
  } finally {
    process.env = originalEnv
  }
})

test('defaultMakensisUrl: returns SourceForge URL with version substitution', () => {
  const originalEnv = { ...process.env }
  try {
    delete process.env.MAKENSIS_DOWNLOAD_URL
    process.env.MAKENSIS_VERSION = '3.10'
    const url = defaultMakensisUrl()
    assert.ok(url.startsWith('https://sourceforge.net/projects/nsis/'), `Expected SourceForge URL, got: ${url}`)
    assert.ok(url.includes('nsis-3.10.zip/download'), `Expected nsis-3.10.zip, got: ${url}`)
    assert.ok(!url.includes('github.com'), `Should not use GitHub releases, got: ${url}`)
  } finally {
    process.env = originalEnv
  }
})

test.runIf(process.platform === 'win32')('extractArchive: extracts zip and finds makensis.exe', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'makensis-extract-'))
  roots.push(root)
  // Create a minimal zip with makensis.exe using PowerShell
  const zipPath = path.join(root, 'test.zip')
  const extractDir = path.join(root, 'extracted')
  fs.mkdirSync(extractDir, { recursive: true })
  // Create makensis.exe in a temp dir, zip it
  const srcDir = path.join(root, 'source')
  fs.mkdirSync(srcDir, { recursive: true })
  fs.writeFileSync(path.join(srcDir, 'makensis.exe'), 'makensis fixture')
  // Zip it using PowerShell
  const zipResult = spawnSync('powershell.exe', [
    '-NoProfile', '-ExecutionPolicy', 'Bypass',
    '-Command',
    'Compress-Archive -Path $env:SRC/* -DestinationPath $env:ZIP -Force'
  ], { encoding: 'utf8', env: { ...process.env, SRC: srcDir, ZIP: zipPath } })
  assert.equal(zipResult.status, 0, `Zip creation failed: ${zipResult.stderr}`)
  // Extract using our function
  extractArchive(zipPath, extractDir)
  const found = findMakensisExe(extractDir, '3.09')
  assert.notEqual(found, null)
  assert.ok(fs.existsSync(found))
})

test('acquireMakensis: throws on invalid download URL instead of silent fallback', async () => {
  const { acquireMakensis } = await import('./prepare-packaging-tools.mjs')
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'makensis-acquire-'))
  roots.push(out)
  const originalEnv = { ...process.env }
  try {
    process.env.MAKENSIS_DOWNLOAD_URL = 'https://example.com/nonexistent/nsis.zip'
    await assert.rejects(
      acquireMakensis({ out }),
      /Failed to download|makensis.exe not found|Failed to extract/
    )
  } finally {
    process.env = originalEnv
  }
  // Verify no stale makensis.exe was left behind
  const makensisPath = path.join(out, 'makensis', 'makensis.exe')
  assert.equal(fs.existsSync(makensisPath), false)
})
