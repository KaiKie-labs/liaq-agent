"""Shared process-group teardown for the repo's lint/check runners.

``scripts/check`` and ``scripts/ci/lint_baseline.py`` each launch pinned lint / type-check jobs
as subprocesses in their own process group (``start_new_session`` on POSIX,
``CREATE_NEW_PROCESS_GROUP`` on Windows). When a job overruns its timeout — or is being torn
down for any reason — the whole group must come down: killing only the direct child (what
``subprocess.run`` does) would orphan grandchild type-checker workers. The job's stdout/stderr
pipes must then be drained without letting a surviving descendant crash or hang the run.

This module is the single implementation of that teardown so the two runners cannot drift.
Spawning stays with the callers (each builds its own ``Popen``), so the detached-spawn guard's
view of every runner is unchanged; nothing here introduces a new detached spawn.

Two entry points:

* :func:`terminate_process_group` — SIGTERM the job's group, escalate to SIGKILL, reap it.
* :func:`collect_after_terminate` — terminate, then drain the pipes into ``(rc, out, err)``.

The drain in :func:`collect_after_terminate` is bounded on purpose. A descendant outside the
killed group (e.g. a detached worker that called ``setsid`` and still holds a pipe write-end)
keeps ``communicate`` from ever seeing EOF; an unguarded drain would raise an uncaught
``subprocess.TimeoutExpired`` that crashes the whole check instead of reporting one job as
timed out. On drain timeout the job is already being torn down as failed, so we close our pipe
ends and recover whatever output the drain did capture rather than propagating. A deadline hit
is never reported as success: :func:`collect_after_terminate` maps a zero or missing returncode
(a leader that trapped SIGTERM and exited 0, or a job that could not be reaped) to the signal
that tore the job down.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys

__all__ = ["collect_after_terminate", "terminate_process_group"]

# Bounded waits, mirroring the values the runners used before this logic was shared.
_TERM_GRACE_S = 10.0   # how long a SIGTERM'd job gets to exit before SIGKILL escalation
_KILL_GRACE_S = 10.0   # how long to reap after SIGKILL before giving up
_DRAIN_GRACE_S = 10.0  # how long to drain pipes after teardown before returning empty output


def _close_quietly(pipe) -> None:
    """Close a pipe handle, ignoring anything that goes wrong (best-effort fd hygiene)."""
    try:
        if pipe is not None:
            pipe.close()
    except OSError:
        pass


def _drain_text(value: object) -> str:
    """Coerce a ``TimeoutExpired`` output/stderr payload (None, bytes or str) to text."""
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


# A job that hit its deadline is torn down through :func:`terminate_process_group`: the group
# receives SIGTERM and, if needed, SIGKILL. A leader that traps SIGTERM and exits 0 would
# otherwise hand its own exit code back as the job's result, reporting a timed-out job as
# SUCCESS (defect D1 / CodeRabbit MAJOR-1). Callers of this module reach
# :func:`collect_after_terminate` only from a timeout path, so a zero-or-missing returncode
# is mapped to the signal that tore the job down — the failure the deadline actually produced.
_TIMED_OUT_RC = -getattr(signal, "SIGTERM", 15)


def _reported_rc(proc: subprocess.Popen) -> int:
    """The returncode callers report after a timeout teardown — never 0, never None.

    ``None`` means the process was never reaped (e.g. SIGKILL'd but stuck in uninterruptible
    sleep): the job still did not complete, so it still reports the teardown signal rather
    than a fabricated success.
    """
    rc = proc.returncode
    if rc is None or rc == 0:
        return _TIMED_OUT_RC
    return rc


def _start_time_fingerprint(pid: int) -> float | None:
    """Stable per-process identity for the reuse guard (psutil create_time), or None when
    unavailable (psutil missing, pid gone, unreadable). Discovery is best effort and must not
    break teardown: callers treat None as "unknown, proceed conservatively"."""
    try:
        import psutil
    except ImportError:
        return None  # psutil not installed: fingerprinting unavailable, never fatal
    try:
        return psutil.Process(pid).create_time()
    except (psutil.Error, OSError, ValueError):
        # NoSuchProcess/ZombieProcess/AccessDenied (the psutil.Error base covers the whole
        # hierarchy), an unreadable proc entry, or a malformed pid: the fingerprint is
        # unavailable, which callers already treat as best effort — not worth propagating.
        return None


def _group_leader_still_ours(pid: int, baseline: float | None) -> bool:
    """False only when a LIVE process at ``pid`` carries a different start-time fingerprint than
    ``baseline`` — proof the pid was recycled into a different process whose group is not ours to
    signal (mirrors terminal_backends/local.py #43044: only a live leader with a different start
    time proves recycling). Gone or unreadable → best effort: POSIX never recycles a PGID while
    any member of the group is alive, so a best-effort signal is safe (an empty group is ESRCH)."""
    if baseline is None:
        return True
    current = _start_time_fingerprint(pid)
    if current is None:
        return True
    return current == baseline


def terminate_process_group(
    proc: subprocess.Popen,
    *,
    term_grace: float = _TERM_GRACE_S,
    kill_grace: float = _KILL_GRACE_S,
) -> None:
    """Terminate ``proc``'s whole process group so no children are orphaned.

    Each job is started in its own process group (``start_new_session`` on POSIX,
    ``CREATE_NEW_PROCESS_GROUP`` on Windows), so ``proc`` leads that group and the group is the
    unit of teardown. Escalates SIGTERM -> SIGKILL and reaps ``proc``; it never raises for a job
    that will not die — the caller reports the non-zero returncode.

    For a group leader the SIGKILL escalation is unconditional (defect D2 / CodeRabbit MAJOR-2):
    a same-group descendant that ignores SIGTERM must not survive the job's teardown just because
    the leader exited promptly. The leader is still reaped first, bounded by ``term_grace``; the
    escalation sweep then reaches only survivors of the job's own group — POSIX never recycles a
    PGID while any member of the group is alive, and an empty group is just ESRCH.
    """
    if sys.platform == "win32":
        try:
            result = subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                capture_output=True, timeout=15, check=False,
            )
            if result.returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
        # taskkill is missing, refused, or timed out: fall back to killing the direct
        # child so the runner never leaves the job behind (CodeRabbit MINOR-3).
        try:
            proc.kill()
        except OSError:
            pass
        return
    # POSIX-only below: os.killpg and the signal constants do not exist on Windows; the win32
    # branch returns above, so these lines never run there.
    try:
        pgid = os.getpgid(proc.pid)
    except OSError:
        return  # already gone, or not a process we can signal
    # Signal the group only when proc actually leads it. start_new_session makes it the leader
    # (pgid == pid); the == check mirrors agent/deadline.kill_process_tree so that a target which
    # is somehow not a leader is signalled directly instead of killpg'ing a group that might
    # include the caller's own.
    leads_group = pgid == proc.pid
    # PID/PGID-reuse guard (mirrors terminal_backends/local.py #43044): record the leader's
    # start-time identity BEFORE the first signal. A group whose leader was recycled into a
    # different process is never signalled.
    baseline = _start_time_fingerprint(proc.pid)
    if not _group_leader_still_ours(proc.pid, baseline):
        return
    sigkill = getattr(signal, "SIGKILL", signal.SIGTERM)
    try:
        if leads_group:
            os.killpg(pgid, signal.SIGTERM)  # windows-footgun: ok — POSIX-only (win32 returns above)
        else:
            proc.terminate()
    except OSError:
        pass
    leader_exited = False
    try:
        proc.wait(timeout=term_grace)  # bounded; reaps the leader
        leader_exited = True
    except subprocess.TimeoutExpired:
        pass
    except OSError:
        return
    # Escalate. For a group leader the sweep is unconditional (D2): the leader may have exited
    # on SIGTERM — or on its own — while a SIGTERM-ignoring descendant keeps the group alive.
    # For a non-leader target, whose group is not ours to signal, escalate only while it is
    # still alive after the grace wait.
    try:
        if leads_group:
            os.killpg(pgid, sigkill)  # windows-footgun: ok — POSIX-only (win32 returns above)
        elif not leader_exited:
            proc.kill()
    except OSError:
        pass
    try:
        proc.wait(timeout=kill_grace)  # windows-footgun: ok — POSIX-only (win32 returns above)
    except (subprocess.TimeoutExpired, OSError):
        pass  # SIGKILL'd but still unreaped (e.g. uninterruptible sleep); caller reports returncode


def collect_after_terminate(
    proc: subprocess.Popen,
    *,
    drain_grace: float = _DRAIN_GRACE_S,
) -> tuple[int, str, str]:
    """Terminate ``proc``'s group, then drain its pipes; return ``(returncode, stdout, stderr)``.

    The drain is bounded: a descendant outside the killed group can keep a pipe write-end open,
    so an unguarded ``communicate`` would raise an uncaught ``subprocess.TimeoutExpired`` and
    crash the run. On drain timeout the job is already being torn down as failed, so we recover
    whatever output the drain did capture (the exception carries it), close our pipe ends, and
    return instead of propagating. The returncode is the job's own when it is a real failure
    code, and :func:`_reported_rc` guarantees it is never 0 or None — a deadline hit is never
    mistaken for success, even when the leader trapped SIGTERM and exited 0.
    """
    terminate_process_group(proc)
    try:
        out, err = proc.communicate(timeout=drain_grace)
    except subprocess.TimeoutExpired as exc:
        out = _drain_text(exc.output)
        err = _drain_text(exc.stderr)
        _close_quietly(proc.stdout)
        _close_quietly(proc.stderr)
        return _reported_rc(proc), out, err
    return _reported_rc(proc), out or "", err or ""