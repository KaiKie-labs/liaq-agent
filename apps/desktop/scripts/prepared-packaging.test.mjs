import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { afterEach, test } from 'vitest'
import * as prepared from './prepared-packaging.mjs'
import { toolsetArguments, validatePreparedBuilderArgs } from './run-electron-builder.mjs'
import { spawn, spawnSync } from 'node:child_process'
import http from 'node:http'

/** @type {string[]} */
const roots = []
afterEach(() => roots.splice(0).forEach(root => fs.rmSync(root, { recursive: true, force: true })))

/** @returns {{ source: string, out: string, electron: string, sevenZip: string, icons: string }} */
function fixture() {
  const source = fs.mkdtempSync(path.join(os.tmpdir(), 'prepared-packager-'))
  roots.push(source)
  const out = path.join(source, 'work')
  fs.mkdirSync(path.join(source, 'apps/desktop'), { recursive: true })
  fs.writeFileSync(path.join(source, 'pnpm-lock.yaml'), "lockfileVersion: '9.0'\n")
  fs.writeFileSync(path.join(source, 'apps/desktop/package.json'), '{}')
  fs.writeFileSync(path.join(source, 'apps/desktop/electron-builder.config.cjs'), 'module.exports = {}')
  const electron = path.join(out, 'electron.zip')
  const sevenZip = path.join(out, 'sevenZip')
  const icons = path.join(out, 'icons')
  fs.mkdirSync(path.join(sevenZip, 'bin'), { recursive: true })
  fs.mkdirSync(icons)
  fs.writeFileSync(electron, 'verified archive fixture')
  fs.writeFileSync(path.join(sevenZip, 'bin', process.platform === 'win32' ? '7za.exe' : '7za'), 'archive utility fixture')
  fs.writeFileSync(path.join(icons, 'icon-tool.js'), 'icon tool fixture')
  return { source, out, electron, sevenZip, icons }
}

test('a failed preparation invalidates an earlier completion claim before loading suppliers', () => {
  const { source, out } = fixture()
  const manifest = path.join(out, 'prepared.json')
  fs.writeFileSync(manifest, '{}')
  const result = spawnSync(process.execPath, [path.join(import.meta.dirname, 'prepare-packaging-tools.mjs'),
    '--source', source, '--out', out, '--cache', path.join(source, 'cache')], { encoding: 'utf8' })
  assert.notEqual(result.status, 0)
  assert.equal(fs.existsSync(manifest), false)
  assert.match(result.stderr, /lock|install|pinned/i)
})

test('prepared inputs are path-bound and reject changed or missing bytes without repair', async () => {
  const inputs = fixture()
  const manifest = await prepared.publishPackagingInputs({
    ...inputs, target: 'linux-x64', formats: ['dir'],
    toolsets: { sevenZip: inputs.sevenZip, icons: inputs.icons },
  })
  const result = prepared.readPackagingInputs(manifest, inputs.source, 'linux-x64')
  assert.equal(result.electron, inputs.electron)
  assert.throws(() => validatePreparedBuilderArgs([], result), /run preparation again/)
  assert.throws(() => validatePreparedBuilderArgs(['--dir', '-c.electronDist=/another.zip'], result), /run preparation again/)
  validatePreparedBuilderArgs(['--dir', '-c.extraMetadata.version=1.2.3'], result)
  fs.writeFileSync(inputs.electron, 'corrupt')
  assert.throws(() => prepared.readPackagingInputs(manifest, inputs.source, 'linux-x64'), /run preparation again/i)
  assert.equal(fs.readFileSync(inputs.electron, 'utf8'), 'corrupt')
  fs.rmSync(inputs.electron)
  assert.throws(() => prepared.readPackagingInputs(manifest, inputs.source, 'linux-x64'), /run preparation again/i)
})

// Windows dir preparation still acquires the signing kit (winCodeSign), so only POSIX skips every download.
test.runIf(process.platform !== 'win32')('an unpacked build prepares from the lock-pinned install with every release host unreachable', async () => {
  const source = path.resolve(import.meta.dirname, '../../..')
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'prepared-dir-offline-'))
  roots.push(root)
  /** @type {string[]} */
  const requests = []
  const server = http.createServer((request, response) => {
    requests.push(String(request.url))
    response.writeHead(504).end()
  })
  await new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve(undefined)))
  const mirror = `http://127.0.0.1:${/** @type {import('node:net').AddressInfo} */ (server.address()).port}/`
  try {
    const out = path.join(root, 'packager')
    const child = spawn(process.execPath, [path.join(import.meta.dirname, 'prepare-packaging-tools.mjs'),
      '--source', source, '--out', out, '--cache', path.join(root, 'cache'), '--format', 'dir'], {
      env: { ...process.env, ELECTRON_BUILDER_BINARIES_MIRROR: mirror, ELECTRON_BUILDER_DANGEROUSLY_ALLOW_HTTP: 'true',
        ELECTRON_MIRROR: mirror, HTTPS_PROXY: mirror, HTTP_PROXY: mirror, NO_PROXY: '' },
      stdio: ['ignore', 'pipe', 'pipe'],
    })
    let stderr = ''
    child.stderr.on('data', chunk => { stderr += chunk })
    const status = await new Promise(resolve => child.on('close', resolve))
    assert.equal(status, 0, stderr)
    assert.deepEqual(requests, [])
    const inputs = prepared.readPackagingInputs(path.join(out, 'prepared.json'), source)
    assert.deepEqual(inputs.toolsets, {})
    assert.ok(fs.statSync(inputs.electron).isDirectory())
  } finally {
    await new Promise(resolve => server.close(resolve))
  }
})

test('packaged formats still require the archive and icon tools', async () => {
  const inputs = fixture()
  const manifest = await prepared.publishPackagingInputs({
    ...inputs, target: 'linux-x64', formats: ['AppImage'], toolsets: { sevenZip: inputs.sevenZip },
  })
  assert.throws(() => prepared.readPackagingInputs(manifest, inputs.source, 'linux-x64'), /archive or icon tool/)
})

/** A staged nsis toolset directory: the builder consumes it as a file:// custom toolset. */
function nsisToolsetFixture(out) {
  const nsis = path.join(out, 'nsis')
  fs.mkdirSync(path.join(nsis, 'Bin'), { recursive: true })
  fs.writeFileSync(path.join(nsis, 'Bin', 'makensis.exe'), 'makensis fixture')
  fs.writeFileSync(path.join(nsis, 'elevate.exe'), 'elevate fixture')
  return nsis
}

test('readPackagingInputs: a manifest with the nsis toolset is accepted for win32-x64 without Windows signing tools', async () => {
  const inputs = fixture()
  const nsis = nsisToolsetFixture(inputs.out)
  const manifest = await prepared.publishPackagingInputs({
    ...inputs, target: 'win32-x64', formats: ['nsis'],
    toolsets: { sevenZip: inputs.sevenZip, icons: inputs.icons, nsis },
    windows: null,
  })
  const result = prepared.readPackagingInputs(manifest, inputs.source, 'win32-x64')
  assert.deepEqual(result.formats, ['nsis'])
  assert.equal(result.windows, null)
  assert.equal(result.toolsets.winCodeSign, undefined)
  assert.equal(result.toolsets.nsis, nsis)
})

test('readPackagingInputs: nsis on win32 without the nsis toolset rejects receipt', async () => {
  const inputs = fixture()
  const manifest = await prepared.publishPackagingInputs({
    ...inputs, target: 'win32-x64', formats: ['nsis'],
    toolsets: { sevenZip: inputs.sevenZip, icons: inputs.icons },
    windows: null,
  })
  assert.throws(() => prepared.readPackagingInputs(manifest, inputs.source, 'win32-x64'), /Missing prepared NSIS toolset/)
})

test('readPackagingInputs: a changed file inside the staged nsis toolset is rejected', async () => {
  const inputs = fixture()
  const nsis = nsisToolsetFixture(inputs.out)
  const manifest = await prepared.publishPackagingInputs({
    ...inputs, target: 'win32-x64', formats: ['nsis'],
    toolsets: { sevenZip: inputs.sevenZip, icons: inputs.icons, nsis },
    windows: null,
  })
  // Tamper with the staged toolset after publishing: the tree digest no longer matches.
  fs.writeFileSync(path.join(nsis, 'Bin', 'makensis.exe'), 'tampered')
  assert.throws(() => prepared.readPackagingInputs(manifest, inputs.source, 'win32-x64'), /Missing or changed packaging input/)
})

test('readPackagingInputs: an nsis toolset path outside the work directory is rejected', async () => {
  const inputs = fixture()
  const nsis = nsisToolsetFixture(inputs.out)
  const manifest = await prepared.publishPackagingInputs({
    ...inputs, target: 'win32-x64', formats: ['nsis'],
    toolsets: { sevenZip: inputs.sevenZip, icons: inputs.icons, nsis },
    windows: null,
  })
  // Repoint the receipt's nsis toolset at a directory outside the work root.
  const outside = fs.mkdtempSync(path.join(os.tmpdir(), 'nsis-outside-'))
  roots.push(outside)
  const receipt = JSON.parse(fs.readFileSync(manifest, 'utf8'))
  receipt.toolsets.nsis = outside
  fs.writeFileSync(manifest, JSON.stringify(receipt, null, 2))
  assert.throws(() => prepared.readPackagingInputs(manifest, inputs.source, 'win32-x64'), /outside its work directory/)
})

test('readPackagingInputs: msix on win32-x64 is valid without the nsis toolset', async () => {
  const inputs = fixture()
  const winCodeSign = path.join(inputs.out, 'winCodeSign')
  fs.mkdirSync(winCodeSign, { recursive: true })
  fs.writeFileSync(path.join(winCodeSign, 'makeappx.exe'), 'makeappx fixture')
  fs.writeFileSync(path.join(winCodeSign, 'signtool.exe'), 'signtool fixture')
  fs.writeFileSync(path.join(winCodeSign, 'Azure.CodeSigning.Dlib.dll'), 'dlib fixture')
  const manifest = await prepared.publishPackagingInputs({
    ...inputs, target: 'win32-x64', formats: ['msix'],
    toolsets: { sevenZip: inputs.sevenZip, icons: inputs.icons, winCodeSign },
    windows: { makeappx: path.join(winCodeSign, 'makeappx.exe'), signtool: path.join(winCodeSign, 'signtool.exe'), dlib: path.join(winCodeSign, 'Azure.CodeSigning.Dlib.dll') },
  })
  const result = prepared.readPackagingInputs(manifest, inputs.source, 'win32-x64')
  assert.deepEqual(result.formats, ['msix'])
  assert.equal(result.toolsets.nsis, undefined)
})

test('readPackagingInputs: zip on win32-x64 requires Windows signing tools', async () => {
  const inputs = fixture()
  const winCodeSign = path.join(inputs.out, 'winCodeSign')
  fs.mkdirSync(winCodeSign, { recursive: true })
  fs.writeFileSync(path.join(winCodeSign, 'makeappx.exe'), 'makeappx fixture')
  fs.writeFileSync(path.join(winCodeSign, 'signtool.exe'), 'signtool fixture')
  fs.writeFileSync(path.join(winCodeSign, 'Azure.CodeSigning.Dlib.dll'), 'dlib fixture')
  const manifest = await prepared.publishPackagingInputs({
    ...inputs, target: 'win32-x64', formats: ['zip'],
    toolsets: { sevenZip: inputs.sevenZip, icons: inputs.icons, winCodeSign },
    windows: { makeappx: path.join(winCodeSign, 'makeappx.exe'), signtool: path.join(winCodeSign, 'signtool.exe'), dlib: path.join(winCodeSign, 'Azure.CodeSigning.Dlib.dll') },
  })
  const result = prepared.readPackagingInputs(manifest, inputs.source, 'win32-x64')
  assert.deepEqual(result.formats, ['zip'])
  assert.equal(result.toolsets.nsis, undefined)
})

test('readPackagingInputs: zip without Windows tools on win32 rejects', async () => {
  const inputs = fixture()
  const manifest = await prepared.publishPackagingInputs({
    ...inputs, target: 'win32-x64', formats: ['zip'],
    toolsets: { sevenZip: inputs.sevenZip, icons: inputs.icons },
    windows: null,
  })
  assert.throws(() => prepared.readPackagingInputs(manifest, inputs.source, 'win32-x64'), /Missing Windows tool selection/)
})

test('run-electron-builder hands a prepared nsis toolset to the builder as -c.toolsets.nsis.url like every other toolset', () => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'builder-toolset-'))
  roots.push(out)
  const nsis = nsisToolsetFixture(out)
  // An explicit tools root keeps the copy out of the repository's build directory.
  const toolsRoot = path.join(out, 'prepared-packaging-tools')
  const args = toolsetArguments({ toolsets: { nsis } }, toolsRoot)
  assert.deepEqual(args, [`-c.toolsets.nsis.url=file://${path.join(toolsRoot, 'nsis')}`])
  // The toolset was copied under the requested root, ready for the builder's file:// lookup.
  assert.ok(fs.statSync(path.join(toolsRoot, 'nsis', 'Bin', 'makensis.exe')).isFile())
})
