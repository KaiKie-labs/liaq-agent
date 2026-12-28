// electron-builder configuration for the Windows x64 NSIS installer.
//
// THIS IS SEPARATE FROM electron-builder.config.cjs (MSIX). Nothing here
// touches the MSIX target, its minVersion, Store builds, or release workflows.
// The NSIS path is opt-in: it is selected by HERMES_DESKTOP_WIN_FORMAT=nsis
// in scripts/bundles/desktop.py and by the desktop-nsis-installer CI workflow.
//
// Produces a per-user NSIS .exe installer (no administrator elevation required)
// that works on Windows 10 19045 and later. Manual update approach: no
// electron-updater feed, no AppInstaller, no Azure signing, no R2 secrets.

'use strict'

const path = require('node:path')

const {
  light,
  store,
  displayName,
  appId,
  appNamePascal,
  artifactNamePascal,
  windowsExecutableName,
} = require('./product-identity.cjs')

const releaseBuild = Boolean(process.env.HERMES_PAYLOAD_TAG)
const { releaseVersion, artifactFileVersion } = require('../../scripts/msix-shared.mjs')

const payloadTagVersion = releaseBuild ? releaseVersion(process.env.HERMES_PAYLOAD_TAG || '') : null
const artifactVersionPattern = payloadTagVersion && payloadTagVersion.includes('+')
  ? artifactFileVersion(payloadTagVersion)
  : '${version}'

const electronVersion = require('./package.json').devDependencies.electron

// NSIS builds never publish to a feed: updates are manual (download + reinstall).
const publish = null

/** @type {import("app-builder-lib").Configuration} */
module.exports = {
  electronVersion,
  appId,
  productName: displayName,
  executableName: displayName,
  protocols: [
    {
      name: `${displayName} Protocol`,
      schemes: ['hermes']
    }
  ],
  artifactName: `${artifactNamePascal}-${artifactVersionPattern}-${os()}-${arch()}.${ext()}`,
  icon: 'assets/icon',
  publish,
  extraMetadata: {
    name: appNamePascal,
    desktopName: appId
  },
  directories: {
    output: 'release'
  },
  files: ['dist/**', 'package.json'],
  // The NSIS config does not stage MSIX appx assets, Copilot extensions, or
  // Store manifests. beforeBuild returns false so electron-builder skips its
  // default node_modules collection step (keeps packaging deterministic).
  beforeBuild: async () => false,
  beforePack: 'scripts/before-pack.mjs',
  afterExtract: 'scripts/after-extract.mjs',
  afterPack: 'scripts/after-pack.mjs',
  asar: {
    unpack: ['**/*.node', '**/prebuilds/**', 'dist/**']
  },
  extraResources: [
    {
      from: 'build/install-stamp.json',
      to: 'install-stamp.json'
    },
    ...(['bundled', 'store'].includes(process.env.HERMES_DESKTOP_VARIANT || '')
      ? [{ from: 'build/agent-payload', to: 'agent-payload' }]
      : []),
    {
      from: 'assets/icon.ico',
      to: 'icon.ico'
    }
  ],
  win: {
    executableName: windowsExecutableName,
    legalTrademarks: displayName,
    target: ['nsis'],
    // No signing: NSIS test builds are unsigned. Azure signing is opt-in via
    // the existing MSIX workflow only.
  },
  nsis: {
    // Per-user install: no administrator elevation required.
    // oneClick = silent install; allowToChangeInstallationDirectory only
    // applies to assisted (oneClick: false) installers.
    perMachine: false,
    oneClick: true,
    allowToChangeInstallationDirectory: false,
    createDesktopShortcut: true,
    createStartMenuShortcut: true,
    shortcutName: displayName,
    runAfterFinish: false,
    // No license file shown during install (MSIX config doesn't set one either).
    // LICENSE is at the repo root, not in apps/desktop, so it cannot be
    // referenced from the NSIS config without a relative path escape.
    // NSIS installer artifact name.
    artifactName: `${artifactNamePascal}-${artifactVersionPattern}-setup-${os()}-${arch()}.${ext()}`
  }
  // No mac, dmg, linux, or msix sections: NSIS is Windows-only.
}

function os() {
  return process.platform === 'win32' ? 'win' : process.platform
}

function arch() {
  return process.arch
}

function ext() {
  return process.platform === 'win32' ? 'exe' : 'zip'
}
