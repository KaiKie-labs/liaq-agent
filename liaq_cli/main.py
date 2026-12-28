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
import uuid
from pathlib import Path

# Mark this process as a 'liaq' invocation for any downstream checks
os.environ["_LIAQ_COMMAND"] = "1"

# Apply liaq home precedence: LIAQ_HOME > product default (~/.liaq).
# Liaq always uses its own home unless LIAQ_HOME is explicitly set, so a
# pre-existing HERMES_HOME (from a Hermes install) never silently redirects
# Liaq into a Hermes configuration directory. The two products stay isolated.
def _liaq_home() -> str:
    liaq_home = os.environ.get("LIAQ_HOME", "").strip()
    if not liaq_home:
        if "LOCALAPPDATA" in os.environ:
            # Windows: match the installer's %LOCALAPPDATA%\liaq default home.
            local_appdata = os.environ["LOCALAPPDATA"].strip()
            if local_appdata:
                liaq_home = os.path.join(local_appdata, "liaq")
            elif sys.platform == "win32":
                liaq_home = str(Path.home() / "AppData" / "Local" / "liaq")
            else:
                liaq_home = str(Path.home() / ".liaq")
        else:
            liaq_home = str(Path.home() / ".liaq")
    return liaq_home


def _path_key(path: str) -> str:
    path = os.path.expanduser(path)
    # "link/.." is not lexical on disk: resolve such paths the way the
    # filesystem will. Others keep their spelling, so symlink aliases work.
    resolve = os.path.realpath if ".." in Path(path).parts else os.path.abspath
    return os.path.normcase(resolve(path))


def _is_liaq_profile(path: str, liaq_home: str) -> bool:
    profiles = os.path.join(liaq_home, "profiles")
    parents = {_path_key(profiles)}
    if ".." in Path(path).parts:
        parents = {os.path.normcase(os.path.realpath(profiles))}
    return os.path.dirname(_path_key(path)) in parents


# A profile can be deleted and recreated under the same name while a session is
# still open. Each profile carries a random id; the session hands the id it
# selected to its children, so they never move to the replacement silently.
_INSTANCE_FILE = ".instance-id"
_INSTANCE_ENV = "LIAQ_PROFILE_INSTANCE"


def _instance_id(home: str) -> str:
    try:
        return (Path(home) / _INSTANCE_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _bind_profile_instance(home: str, liaq_home: str) -> None:
    """Record which profile instance this process runs in, for its children."""
    os.environ.pop(_INSTANCE_ENV, None)
    if not (_is_liaq_profile(home, liaq_home) and os.path.isdir(home)):
        return
    try:
        with open(os.path.join(home, _INSTANCE_FILE), "x", encoding="utf-8") as handle:
            handle.write(uuid.uuid4().hex)
    except OSError:
        pass  # already there, or a read-only profile
    token = _instance_id(home)
    if token:
        os.environ[_INSTANCE_ENV] = f"{token}|{home}"


# The one inherited HERMES_HOME that is Liaq's own: a named profile under the
# Liaq home. A session running in a profile hands it to the liaq commands it
# spawns; resetting it to the root would move them to another profile's data.
def _select_home() -> tuple[str, str, bool]:
    """Set HERMES_HOME; return (liaq home, inherited home, inherited profile was replaced)."""
    liaq_home = _liaq_home()
    inherited = os.environ.get("HERMES_HOME", "").strip()
    bound_id, _, bound_home = os.environ.get(_INSTANCE_ENV, "").partition("|")
    keep = bool(inherited) and _is_liaq_profile(inherited, liaq_home)
    replaced = bool(
        keep and bound_home and _path_key(bound_home) == _path_key(inherited)
        and _instance_id(inherited) != bound_id
    )
    if not keep or replaced:
        os.environ["HERMES_HOME"] = liaq_home
    return liaq_home, inherited, replaced


_selected = _select_home()
argv_before = list(sys.argv)
# Importing the shared implementation applies -p/--profile and the saved active
# profile to HERMES_HOME, so it has to come before any subcommand handled here.
from hermes_cli.main import main

# The import strips -p/--profile when it used one: that is a fresh selection.
if _selected[2] and sys.argv == argv_before:
    sys.exit(
        f"liaq: the profile this session started in ({_selected[1]}) was deleted or replaced. "
        "Choose a profile with -p <name> (-p default for the main one), or start a new session."
    )
_bind_profile_instance(os.environ["HERMES_HOME"], _selected[0])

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

if __name__ == "__main__":
    main()
