import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { spawnSync } from 'node:child_process'
import { afterEach, test } from 'vitest'
import { markIconsToolsetCommonJS, requiresWindowsSigningTools, packagingTargetArch } from './prepare-packaging-tools.mjs'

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
