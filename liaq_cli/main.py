#!/usr/bin/env python3
"""Liaq CLI - Main entry point.

This is a thin wrapper that establishes the 'liaq' command identity
and LIAQ_HOME handling before delegating to the shared hermes_cli implementation.

The LIAQ_HOME environment variable takes precedence over HERMES_HOME for the
liaq command, allowing a separate home directory when explicitly configured.
When LIAQ_HOME is not set, HERMES_HOME is used as a fallback, preserving
compatibility with existing Hermes installations.
"""

# Must be the very first thing: establish command identity and home resolution
# before any hermes imports. This runs before hermes_cli.main's module-level
# code (including _startup_fast.normalize_hermes_home_env(),
# _early_interface_config_path(), _apply_profile_override()).
import os
import sys
from pathlib import Path

# Mark this process as a 'liaq' invocation for any downstream checks
os.environ["_LIAQ_COMMAND"] = "1"

# Apply liaq home precedence: LIAQ_HOME > product default.
# The Liaq installer uses a product-specific home (%LOCALAPPDATA%\liaq on
# Windows, ~/.liaq on POSIX). Always ensure HERMES_HOME points there so the
# launcher and PM find the committed dependency environment under the right
# home. The launcher may have pre-set HERMES_HOME to the Hermes default
# (%LOCALAPPDATA%\hermes / ~/.hermes); override it so Liaq does not resolve
# Hermes state instead of its own. LIAQ_HOME overrides when set.
liaq_home = os.environ.get("LIAQ_HOME", "").strip()
if liaq_home:
    os.environ["HERMES_HOME"] = liaq_home
elif "LOCALAPPDATA" in os.environ:
    # Windows: match the installer's %LOCALAPPDATA%\liaq default home.
    local_appdata = os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
    os.environ["HERMES_HOME"] = os.path.join(local_appdata, "liaq")
elif not os.environ.get("HERMES_HOME", "").strip():
    os.environ["HERMES_HOME"] = str(Path.home() / ".liaq")
# On POSIX, an existing HERMES_HOME is preserved for compatibility with shared
# Hermes/Liaq homes; on Windows the Liaq home always wins.

# Handle liaq-specific subcommands before delegating
if len(sys.argv) > 1 and sys.argv[1] == "doctor":
    # Import and run liaq doctor
    from liaq_cli.doctor import run_doctor
    import argparse
    parser = argparse.ArgumentParser(description="Liaq Runtime diagnostics")
    parser.add_argument("--fix", action="store_true", help="Auto-fix issues where possible")
    parser.add_argument("--live", action="store_true", help="Run live network probes")
    args = parser.parse_args(sys.argv[2:])
    sys.exit(run_doctor(args))

# Now import and run the shared implementation
from hermes_cli.main import main

if __name__ == "__main__":
    main()
