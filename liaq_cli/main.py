#!/usr/bin/env python3
"""Liaq CLI - Main entry point.

This is a thin wrapper that establishes the 'liaq' command identity
and LIAQ_HOME handling before delegating to the shared hermes_cli implementation.

The LIAQ_HOME environment variable takes precedence for the liaq command, allowing
a separate home directory when explicitly configured. When LIAQ_HOME is not set,
liaq uses its own product default (~/.liaq, or %LOCALAPPDATA%\\liaq on Windows);
a pre-existing HERMES_HOME is deliberately NOT used as a fallback, so a Hermes
installation never silently redirects Liaq into a Hermes configuration directory.
The two products stay isolated (pinned by tests/hermes_cli/test_liaq_installer.py
and tests/test_liaq_home_resolution.py).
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

# Apply liaq home precedence: LIAQ_HOME > product default (~/.liaq).
# Liaq always uses its own home unless LIAQ_HOME is explicitly set, so a
# pre-existing HERMES_HOME (from a Hermes install) never silently redirects
# Liaq into a Hermes configuration directory. The two products stay isolated.
liaq_home = os.environ.get("LIAQ_HOME", "").strip()
if liaq_home:
    os.environ["HERMES_HOME"] = liaq_home
elif "LOCALAPPDATA" in os.environ:
    # Windows: match the installer's %LOCALAPPDATA%\liaq default home.
    local_appdata = os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
    os.environ["HERMES_HOME"] = os.path.join(local_appdata, "liaq")
else:
    os.environ["HERMES_HOME"] = str(Path.home() / ".liaq")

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
