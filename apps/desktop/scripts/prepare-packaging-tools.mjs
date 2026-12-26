#!/usr/bin/env node
import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import * as https from 'node:https'
import { spawnSync } from 'node:child_process'
import { parseArgs } from 'node:util'
import { lockImporters } from '../../../scripts/build/pnpm-lock.mjs'
import { isMain } from './utils.mjs'
import { publishPackagingInputs, readPackagingInputs, treeDigest } from './prepared-packaging.mjs'
import { ensureWindowsBundleTools } from './windows-bundle-tools.mjs'
import { prepareDmgbuild } from './prepare-dmgbuild.mjs'
import { prepareElectronRuntime } from '../../../scripts/build/electron-runtime.mjs'
import { retryTransient } from '../../../scripts/build/transient-failures.mjs'

/** @param {string} source @param {string} name @returns {string} */
export function pinnedPackageRoot(source, name) {
  const require = createRequire(path.join(source, 'apps/desktop/package.json'))
  const entry = require.resolve(name)
  let directory = path.dirname(entry)
  while (!fs.existsSync(path.join(directory, 'package.json'))) {
    const parent = path.dirname(directory)
    if (parent === directory) throw new Error(`Cannot locate installed ${name}`)
    directory = parent
  }
  const installed = JSON.parse(fs.readFileSync(path.join(directory, 'package.json'), 'utf8'))
  const desktop = lockImporters(fs.readFileSync(path.join(source, 'pnpm-lock.yaml'), 'utf8'))['apps/desktop'] ?? {}
  const locked = desktop.devDependencies?.[name] ?? desktop.dependencies?.[name]
  // A locked version carries its peer resolution as a suffix: 1.2.3(react@19.3.0).
  if (!locked || locked.version.replace(/\(.*$/, '') !== installed.version || installed.name !== name) {
    throw new Error(`Installed ${name} is not the source's lock-pinned package; prepare Node dependencies first`)
  }
  return directory
}

/** @param {string} target @returns {'x64' | 'arm64'} */
export function packagingTargetArch(target) {
  if (target === `${process.platform}-x64`) return 'x64'
  if (target === `${process.platform}-arm64`) return 'arm64'
  throw new Error(`Packaging preparation requires a same-OS x64/arm64 target, got ${target}`)
}

/**
 * The unpacked host Electron, refused unless it is the desktop lock's version and complete.
 * @param {string} source @returns {string}
 */
function installedElectronDist(source) {
  prepareElectronRuntime({ source, install: false })
  return path.join(pinnedPackageRoot(source, 'electron'), 'dist')
}

/** @param {string[]} formats @returns {boolean} */
export function isUnpackedOnly(formats) {
  return formats.length > 0 && formats.every(format => format === 'dir')
}

/** @param {NodeJS.ProcessEnv} [env] @returns {boolean} */
function windowsSigningRequested(env = process.env) {
  // Unified signing gate: Azure Trusted Signing requires all three vars
  // (endpoint, account, profile) — anything less means signing cannot
  // complete, so don't acquire Windows Kits tools. Direct signtool
  // (CSC_LINK/WIN_CSC_LINK) is the alternative signing path.
  // This matches batch-sign-binaries.mjs#azureSigningConfigured and
  // electron-builder.config.cjs#windowsSigning so all three gates agree.
  return Boolean(
    env.AZURE_SIGN_ENDPOINT && env.AZURE_SIGN_ACCOUNT && env.AZURE_SIGN_PROFILE
  ) || (
    env.CSC_IDENTITY_AUTO_DISCOVERY !== 'false' &&
    Boolean(env.WIN_CSC_LINK || env.CSC_LINK)
  )
}

/** @param {string[]} formats @param {NodeJS.Platform} [platform] @param {NodeJS.ProcessEnv} [env] @returns {boolean} */
export function requiresWindowsSigningTools(formats, platform = process.platform, env = process.env) {
  // Any packaged Windows format (msix, zip, nsis-installer) may need the
  // Windows signing toolchain (makeappx/signtool/dlib/.NET) for signing.
  // NSIS uses makensis (fetched by electron-builder itself) and sevenZip
  // (already acquired for any non-dir format); neither needs signtool or
  // the ATS runtime. Unpacked dir builds never need it.
  const packaged = formats.some(format => format !== 'dir' && format !== 'nsis')
  return platform === 'win32' && (packaged || windowsSigningRequested(env))
}

/** @param {string} from @param {string} to @returns {string} */
function copyTool(from, to) {
  fs.rmSync(to, { recursive: true, force: true })
  fs.cpSync(from, to, { recursive: true, verbatimSymlinks: true })
  return to
}

/** @param {string} from @param {string} to @returns {{ path: string, digest: string | null }} */
export function syncDirectoryTool(from, to) {
  try {
    if (fs.lstatSync(to).isDirectory()) {
      const versionFile = path.join(from, 'version')
      const targetVersion = path.join(to, 'version')
      if (!fs.existsSync(versionFile) || fs.readFileSync(versionFile, 'utf8') === fs.readFileSync(targetVersion, 'utf8')) {
        const digest = treeDigest(to)
        if (treeDigest(from) === digest) return { path: to, digest }
      }
    }
  } catch {
    return { path: copyTool(from, to), digest: null }
  }
  return { path: copyTool(from, to), digest: null }
}

/**
 * Read electron-builder.env from the desktop dir and overlay it onto env with
 * dotenv expansion. Missing file returns env unchanged.
 * @param {string} source @param {NodeJS.ProcessEnv} [env] @param {string} [envDir] @returns {NodeJS.ProcessEnv}
 */
export function resolveBuilderEnv(source, env = process.env, envDir = path.join(source, 'apps/desktop')) {
  const envFile = path.join(envDir, 'electron-builder.env')
  let data
  try {
    data = fs.readFileSync(envFile, 'utf8')
  } catch (error) {
    if (/** @type {NodeJS.ErrnoException} */ (error).code === 'ENOENT') return env
    throw error
  }
  const require = createRequire(path.join(pinnedPackageRoot(source, 'app-builder-lib'), 'package.json'))
  const parsed = require('dotenv').parse(data)
  /** @type {NodeJS.ProcessEnv} */
  const effective = { ...env }
  for (const [key, value] of Object.entries(parsed)) {
    if (!Object.prototype.hasOwnProperty.call(effective, key)) effective[key] = value
  }
  require('dotenv-expand').expand({ parsed, processEnv: effective })
  return effective
}

/**
 * electron-builder's bundled icon-tool.js is CommonJS (uses require()).
 * The desktop package.json declares "type":"module", which would make Node
 * treat icon-tool.js as a module and die with 'require is not defined in ES
 * module scope'. The icons package.json overrides the parent type for that
 * directory only, so the script runs as CommonJS (#132172).
 * @param {string} out packaged tools output root
 */
export function markIconsToolsetCommonJS(out) {
  fs.writeFileSync(path.join(out, 'icons', 'package.json'), '{"type":"commonjs"}\n')
}

/**
 * Acquire bytes without signing credentials. Builder modules are loaded only
 * after the explicit cache root has been selected, before their lazy state runs.
 * @param {{ source: string, out: string, cache: string, target?: string, formats?: string[], dmgbuild?: string, reuse?: boolean }} options
 * @returns {Promise<string>}
 */
async function preparePackagingTools({ source, out, cache, target = `${process.platform}-${process.arch}`, formats, dmgbuild, reuse = false }) {
  source = fs.realpathSync(source)
  out = path.resolve(out)
  cache = path.resolve(cache)
  fs.mkdirSync(out, { recursive: true })
  packagingTargetArch(target)
  const manifest = path.join(out, 'prepared.json')
  // Default the package format BEFORE signing-tool selection so that
  // requiresWindowsSigningTools and isUnpackedOnly always see a defined array.
  formats ??= process.platform === 'win32' ? ['msix'] : process.platform === 'darwin' ? ['dmg', 'zip'] : ['AppImage']
  let needWindowsTools = false
  try {
    // Resolve builder env vars consistently for all win32 builds before
    // selecting Windows preparation tools. Azure and direct-certificate
    // signing configuration may come from electron-builder.env.
    const signingEnv = process.platform === 'win32'
      ? resolveBuilderEnv(source)
      : process.env
    needWindowsTools = requiresWindowsSigningTools(formats, process.platform, signingEnv)
  } catch (error) {
    fs.rmSync(manifest, { force: true })
    throw error
  }
  if (reuse && target === `${process.platform}-${process.arch}` && isUnpackedOnly(formats) && !process.env.CUSTOM_DMGBUILD_PATH) {
    try {
      const prepared = readPackagingInputs(manifest, source, target)
      if (isUnpackedOnly(prepared.formats)
          && Boolean(prepared.windows) === needWindowsTools
          && fs.lstatSync(prepared.electron).isDirectory()) {
        return fs.realpathSync(manifest)
      }
    } catch {
      // Stale, missing, or damaged receipts fall through to fresh preparation below.
    }
  }
  fs.rmSync(manifest, { force: true })
  const builderRoot = pinnedPackageRoot(source, 'app-builder-lib')
  pinnedPackageRoot(source, 'electron-builder')
  const require = createRequire(path.join(source, 'apps/desktop/package.json'))
  const config = require(path.join(source, 'apps/desktop/electron-builder.config.cjs'))
  if (process.env.CUSTOM_DMGBUILD_PATH) throw new Error('Preparation must select the pinned dmgbuild supplier, not CUSTOM_DMGBUILD_PATH')
  const supported = process.platform === 'win32' ? ['dir', 'msix', 'nsis', 'zip'] : process.platform === 'darwin' ? ['dir', 'dmg', 'zip'] : ['dir', 'AppImage', 'deb', 'rpm', 'zip']
  if (formats.some(format => !supported.includes(format))) throw new Error(`Unsupported prepared package formats: ${formats.join(', ')}`)
  const dmg = formats.includes('dmg') ? prepareDmgbuild({ source, out, cache, binary: dmgbuild }) : null
  const previousCache = process.env.ELECTRON_BUILDER_CACHE
  process.env.ELECTRON_BUILDER_CACHE = path.join(cache, 'builder')
  try {
    // electron-builder does not retry its toolset downloads (its retry checks a different HttpError
    // class than @electron/get throws), and GitHub's release CDN answers 618 (jwt:expired) to a
    // stale redirect that a fresh request passes. Its cache keeps what already arrived, so a retry
    // fetches only what failed, here instead of failing the whole build (or install, or update).
    return await retryTransient(
      () => acquirePackagingTools({ source, out, cache, target, formats, builderRoot, config, dmgbuild: dmg, needWindowsTools }),
      { label: 'Acquiring packaging tools' })
  } finally {
    if (previousCache === undefined) delete process.env.ELECTRON_BUILDER_CACHE
    else process.env.ELECTRON_BUILDER_CACHE = previousCache
  }
}

/**
 * Acquire the NSIS compiler (makensis.exe) for NSIS packaging.
 * Downloads the NSIS binary distribution zip from SourceForge, extracts it,
 * locates makensis.exe within the archive, and copies it to the output directory.
 * Records path, version, and SHA-256 digest in the prepared receipt.
 * @param {{ out: string, cache: string, builderRoot: string, config: import('app-builder-lib').Configuration, resourcesDir: string }} options
 * @returns {Promise<{ path: string, version: string, digest: string | null } | null>}
 */
export async function acquireMakensis({ out }) {
  const makensisDir = path.join(out, 'makensis')
  fs.mkdirSync(makensisDir, { recursive: true })
  const makensisPath = path.join(makensisDir, 'makensis.exe')
  const version = process.env.MAKENSIS_VERSION || '3.09'
  const url = process.env.MAKENSIS_DOWNLOAD_URL || defaultMakensisUrl()

  const tmpZip = path.join(makensisDir, '.nsis-download.zip')
  const extractDir = path.join(makensisDir, '.nsis-extract')

  try {
    await downloadFile(url, tmpZip)
    await extractArchive(tmpZip, extractDir)
    const sourceMakensis = findMakensisExe(extractDir, version)
    if (!sourceMakensis) {
      throw new Error(`makensis.exe not found in NSIS ${version} archive downloaded from ${url}`)
    }
    fs.copyFileSync(sourceMakensis, makensisPath)
    const digest = fileDigest(makensisPath)
    return { path: makensisPath, version, digest }
  } finally {
    fs.rmSync(tmpZip, { force: true })
    fs.rmSync(extractDir, { recursive: true, force: true })
  }
}

/** Extract a zip archive using PowerShell's Expand-Archive (Windows built-in). */
export function extractArchive(zipPath, destDir) {
  const result = spawnSync('powershell.exe', [
    '-NoProfile', '-ExecutionPolicy', 'Bypass',
    '-Command',
    '$ErrorActionPreference="Stop"; Expand-Archive -Path $env:NSIS_ZIP -DestinationPath $env:NSIS_DEST -Force'
  ], {
    encoding: 'utf8',
    env: { ...process.env, NSIS_ZIP: zipPath, NSIS_DEST: destDir }
  })
  if (result.status !== 0) {
    throw new Error(`Failed to extract NSIS archive: ${result.stderr || result.stdout || 'unknown error'}`)
  }
}

/** Find makensis.exe within extracted NSIS archive contents. */
export function findMakensisExe(root, version) {
  const candidates = [
    path.join(root, 'makensis.exe'),
    path.join(root, 'Bin', 'makensis.exe'),
    path.join(root, 'nsis', 'makensis.exe'),
    path.join(root, `nsis-${version}`, 'makensis.exe'),
    path.join(root, `nsis-${version}`, 'Bin', 'makensis.exe'),
  ]
  for (const candidate of candidates) {
    try {
      if (fs.statSync(candidate).isFile()) return candidate
    } catch { /* continue */ }
  }
  // Recursive fallback
  function search(dir) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name)
      if (entry.isDirectory()) {
        const found = search(full)
        if (found) return found
      } else if (entry.name === 'makensis.exe') {
        return full
      }
    }
    return null
  }
  return search(root)
}

/** Default NSIS download URL: SourceForge binary distribution zip. */
export function defaultMakensisUrl() {
  const version = process.env.MAKENSIS_VERSION || '3.09'
  return `https://sourceforge.net/projects/nsis/files/NSIS%203/${version}/nsis-${version}.zip/download`
}

/** @param {string} url @param {string} dest @returns {Promise<void>} */
async function downloadFile(url, dest) {
  return new Promise((resolve, reject) => {
    const file = fs.createWriteStream(dest)
    https.get(url, response => {
      if (response.statusCode !== 200) {
        fs.unlinkSync(dest)
        reject(new Error(`Failed to download ${url}: HTTP ${response.statusCode}`))
        return
      }
      response.pipe(file)
      file.on('finish', () => {
        file.close()
        resolve()
      })
    }).on('error', err => {
      fs.unlinkSync(dest)
      reject(err)
    })
  })
}

/**
 * @param {{ source: string, out: string, cache: string, target: string, formats: string[], builderRoot: string, config: import('app-builder-lib').Configuration, dmgbuild: string | null, needWindowsTools: boolean }} options
 * @returns {Promise<string>}
 */
async function acquirePackagingTools({ source, out, cache, target, formats, builderRoot, config, dmgbuild, needWindowsTools }) {
  /** @param {string} relative */
  const load = (relative) => import(pathToFileURL(path.join(builderRoot, 'dist', relative)).href)
  const resourcesDir = path.join(source, 'apps/desktop', config.directories?.buildResources || 'build')
  // An unpacked (dir) build neither archives, converts icons, nor signs/packs MSIX (unless signing env is set),
  // and on the host arch it reuses the lock-verified runtime install.js already unpacked.
  const unpackedOnly = isUnpackedOnly(formats)
  const hostRuntime = unpackedOnly && packagingTargetArch(target) === process.arch
  const [archive, archiveTool, iconTools] = await Promise.all([
    hostRuntime ? null : load('util/electronGet.js').then(electronGet =>
      electronGet.downloadElectronArtifactZip({ version: config.electronVersion, platformName: process.platform,
        arch: packagingTargetArch(target), artifactName: 'electron', cacheDir: path.join(cache, 'electron') })),
    unpackedOnly ? null : load('toolsets/7zip.js').then(sevenZip => sevenZip.getPath7za()),
    unpackedOnly ? null : load('toolsets/icons.js').then(icons => icons.getIconsToolsetPath(config.toolsets?.icons, resourcesDir)),
  ])
  /** @type {Map<string, string>} */
  const digests = new Map()
  let electron
  if (hostRuntime) {
    const synced = syncDirectoryTool(installedElectronDist(source), path.join(out, 'electron'))
    electron = synced.path
    if (synced.digest) digests.set(electron, synced.digest)
  } else {
    electron = copyTool(/** @type {string} */ (archive), path.join(out, 'electron.zip'))
  }
  /** @type {import('./prepared-packaging.mjs').PackagingToolsets} */
  const toolsets = {}
  if (archiveTool) toolsets.sevenZip = copyTool(path.dirname(path.dirname(archiveTool)), path.join(out, 'sevenZip'))
  if (iconTools) {
    toolsets.icons = copyTool(iconTools, path.join(out, 'icons'))
    markIconsToolsetCommonJS(out)
  }
  let windows = null
  if (needWindowsTools) {
    const builder = await load('toolsets/winCodeSign.js')
    const tools = await ensureWindowsBundleTools({ config, resourcesDir, signing: true, load: async () => builder, prepared: null })
    const kitRoot = copyTool(path.dirname(path.dirname(tools.makeappx)), path.join(out, 'winCodeSign'))
    if (!tools.dlib || !tools.dotnetRoot) throw new Error('Windows preparation requires the ATS dlib and paired .NET runtime')
    fs.cpSync(path.dirname(tools.dlib), path.join(kitRoot, path.basename(path.dirname(tools.signtool))), { recursive: true })
    const rcedit = await builder.getRceditBundle(config.toolsets?.winCodeSign, resourcesDir)
    fs.copyFileSync(rcedit.x64, path.join(kitRoot, 'rcedit-x64.exe'))
    fs.copyFileSync(rcedit.x86, path.join(kitRoot, 'rcedit-x86.exe'))
    const kit = path.join(kitRoot, path.basename(path.dirname(tools.makeappx)))
    windows = { makeappx: path.join(kit, 'makeappx.exe'), signtool: path.join(kit, 'signtool.exe'),
      dlib: path.join(kit, 'Azure.CodeSigning.Dlib.dll'), dotnetRoot: copyTool(tools.dotnetRoot, path.join(out, 'dotnet')) }
    toolsets.winCodeSign = kitRoot
  } else if (process.platform === 'win32') {
    // Unpacked (dir) or non-signing Windows build: no makeappx/signtool/dlib/.NET runtime needed.
    fs.rmSync(path.join(out, 'winCodeSign'), { recursive: true, force: true })
    fs.rmSync(path.join(out, 'dotnet'), { recursive: true, force: true })
  }
  let makensis = null
  if (formats.includes('nsis') && process.platform === 'win32') {
    makensis = await acquireMakensis({ out, cache, builderRoot, config, resourcesDir })
  }
  if (formats.includes('AppImage')) {
    const appimage = await load('toolsets/appimage.js')
    const { Arch } = await import(pathToFileURL(path.join(builderRoot, 'dist/index.js')).href)
    const tools = await appimage.getAppImageTools(config.toolsets?.appimage, Arch[packagingTargetArch(target)], resourcesDir)
    toolsets.appimage = copyTool(path.dirname(tools.mksquashfs), path.join(out, 'appimage'))
  }
  if (formats.some(format => format === 'deb' || format === 'rpm')) {
    const fpm = await load('toolsets/fpm.js')
    toolsets.fpm = copyTool(path.dirname(await fpm.getFpmPath(config.toolsets?.fpm, resourcesDir)), path.join(out, 'fpm'))
  }
  return publishPackagingInputs({ source, out, target, formats, electron, toolsets, windows, dmgbuild, digests, makensis })
}

if (isMain(import.meta.url)) {
  const { values } = parseArgs({ options: {
    source: { type: 'string' }, out: { type: 'string' }, cache: { type: 'string' }, target: { type: 'string' },
    format: { type: 'string', multiple: true }, dmgbuild: { type: 'string' }, reuse: { type: 'boolean', default: false },
  } })
  if (!values.source || !values.out || !values.cache) throw new Error('Usage: prepare-packaging-tools.mjs --source REPO --out WORK/packager --cache CACHE/packager [--target same-OS-target] [--format FORMAT] [--dmgbuild PM_BINARY] [--reuse]')
  console.log(await preparePackagingTools({ source: values.source, out: values.out, cache: values.cache, target: values.target, formats: values.format, dmgbuild: values.dmgbuild, reuse: values.reuse }))
}
