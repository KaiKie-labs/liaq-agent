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

# Apply liaq home precedence: LIAQ_HOME > HERMES_HOME > platform default
# This MUST happen before importing hermes_cli.main, because that module's
# top-level code reads HERMES_HOME for early configuration lookup.
liaq_home = os.environ.get("LIAQ_HOME", "").strip()
if liaq_home:
    # LIAQ_HOME explicitly set and non-empty: it wins over HERMES_HOME for liaq
    os.environ["HERMES_HOME"] = liaq_home
elif not os.environ.get("HERMES_HOME", "").strip():
    # Neither LIAQ_HOME nor HERMES_HOME set: use Liaq's own default (~/.liaq)
    os.environ["HERMES_HOME"] = str(Path.home() / ".liaq")
# If LIAQ_HOME not set or empty but HERMES_HOME is set, preserve it as a
# compatibility fallback — existing Hermes installations are not disturbed.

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
