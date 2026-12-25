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
timed out. On drain timeout the job is already being torn down as failed, so we recover
whatever output the drain did capture rather than propagating: on POSIX we also close our
pipe ends (the selector runs in this thread, so no reader can be blocked on them), while on
Windows CPython's daemon reader threads own the pipes and the ``TimeoutExpired`` it raises
carries no output there, so the already-captured bytes are recovered from the reader buffers
and the handles are deliberately left to the threads instead of closed under a blocked
reader. A deadline hit is never reported as success: :func:`collect_after_terminate` maps a
zero or missing returncode (a leader that trapped SIGTERM and exited 0, or a job that could
not be reaped) to the signal that tore the job down.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time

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
    """Coerce a captured-output payload to text.

    Accepts None, bytes, str, or a list/tuple of byte/str chunks such as
    CPython's Windows reader-thread buffers (``Popen._stdout_buff`` /
    ``_stderr_buff``): those threads append whatever they read, so with
    ``text=True`` the chunks can be strings rather than bytes, and CPython
    may occasionally park an exception object in a buffer. Byte chunks are
    decoded safely; string chunks are joined as-is; mixed chunks are
    normalized to text first. Non-chunk values render as text and are never
    joined, so a timed-out drain never crashes while recovering diagnostics.
    """
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        chunks = []
        for chunk in value:
            if isinstance(chunk, bytes):
                chunks.append(chunk.decode("utf-8", "replace"))
            elif isinstance(chunk, str):
                chunks.append(chunk)
            else:
                # Exception object or other non-chunk payload: render as text.
                chunks.append(str(chunk))
        return "".join(chunks)
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if isinstance(value, str):
        return value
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


def _is_zombie(pid: int) -> bool:
    """True when ``pid`` is an exited-but-unreaped child (a zombie), False otherwise.

    Best effort: ``False`` when the platform cannot tell (no ``/proc``, psutil absent),
    which callers must read as "keep waiting" — never as "safe to reap". This is a latency
    optimization only; the caller's safety comes from never reaping, not from this answer,
    so a false negative costs time but never correctness.
    """
    # Linux (and any /proc host): the state field is the first token after the last ')'.
    # A zombie reads 'Z'; a live process reads 'R'/'S'/'D'/etc.
    try:
        with open(f"/proc/{pid}/stat", "rb") as fh:
            stat = fh.read().decode("ascii", "replace")
        return stat.rsplit(")", 1)[1].split()[0] == "Z"
    except (OSError, IndexError):
        pass
    # psutil fallback for hosts without /proc that still expose process state.
    try:
        import psutil
    except ImportError:
        return False
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except (psutil.Error, OSError, ValueError):
        return False


def _wait_leader_exit_unreaped(proc: subprocess.Popen, grace: float) -> None:
    """Wait up to ``grace`` for ``proc`` to exit WITHOUT reaping it.

    The leader is deliberately left as an exited-but-unreaped zombie (or, if it never
    exits, simply stays alive) so its pid — and therefore its numeric PGID — stays
    allocated. That pins the process group against recycling for the caller's SIGKILL
    sweep, which can then only ever reach the original group's members: a fully-reaped
    empty group would free its pgid for reuse, but an unreaped leader, even alone in an
    otherwise-empty group, does not (verified on Linux).

    Exit is detected best-effort via :func:`_is_zombie` so the common case returns as
    soon as the leader dies; when neither ``/proc`` nor psutil can tell, the wait runs
    the full ``grace``. Never a hang: the loop is bounded by ``grace`` and a missed
    detection only costs latency, not safety.
    """
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        if _is_zombie(proc.pid):
            return
        time.sleep(0.05)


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
    the leader exited promptly. To keep that numeric-pgid sweep safe against PGID reuse, the
    leader is left UNREAPED (a zombie) through it — bounded by ``term_grace`` — and reaped only
    afterwards: an unreaped leader pins its pgid, so the group cannot be recycled and the sweep
    can only ever reach the job's own group (see :func:`_wait_leader_exit_unreaped`).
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
    if leads_group:
        # PGID-reuse-safe escalation: keep the leader UNREAPED through the SIGKILL sweep.
        #
        # The sweep signals the group by its NUMERIC pgid. If the leader were reaped and the
        # group emptied first, the kernel could recycle that pgid for an unrelated successor
        # group and the sweep would signal strangers. An exited-but-UNREAPED leader (a
        # zombie) keeps its pid — and therefore its pgid — allocated, pinning the group for
        # the sweep's duration (verified on Linux: a zombie alone pins an otherwise-empty
        # group's pgid; a fully-reaped empty group frees it for reuse). So we wait for the
        # leader to exit WITHOUT reaping it, sweep, and only then reap.
        #
        # Exit detection (:func:`_is_zombie`) is a latency optimization so the common case
        # returns as soon as the leader dies; safety comes from never reaping here, so a
        # missed detection merely runs the full grace — it never signals a stray group and
        # never hangs (the loop is bounded by ``term_grace``).
        _wait_leader_exit_unreaped(proc, term_grace)
        # For a group leader the sweep is unconditional (D2): the leader may have exited on
        # SIGTERM — or on its own — while a SIGTERM-ignoring descendant keeps the group alive.
        try:
            os.killpg(pgid, sigkill)  # windows-footgun: ok — POSIX-only (win32 returns above)
        except OSError:
            pass
    else:
        # Non-leader target: its group is not ours to signal, so there is no group sweep and
        # no pgid-reuse exposure. Popen.send_signal guards pid recycling (bpo-38630), so
        # reap-then-kill is safe; escalate only while the target is still alive.
        leader_exited = False
        try:
            proc.wait(timeout=term_grace)  # bounded; reaps the leader
            leader_exited = True
        except subprocess.TimeoutExpired:
            pass
        except OSError:
            return
        if not leader_exited:
            try:
                proc.kill()
            except OSError:
                pass
    # Reap. Leader case: the zombie pinned through the sweep is reaped here (its exit status
    # becomes returncode). Non-leader case: a no-op when the target already exited above.
    # Bounded; an unreaped SIGKILL'd child (e.g. uninterruptible sleep) leaves returncode
    # None, which _reported_rc maps to the teardown signal rather than a fabricated success.
    try:
        proc.wait(timeout=kill_grace)  # windows-footgun: ok — POSIX-only (win32 returns above)
    except (subprocess.TimeoutExpired, OSError):
        pass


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
        # CPython attaches the bytes captured so far to TimeoutExpired.output/.stderr on
        # POSIX (_check_timeout builds them from the selector buffers), but NOT on
        # Windows: there communicate() reads the pipes in daemon reader threads and raises
        # a bare TimeoutExpired while those threads stay blocked, with whatever they
        # already read parked in the Popen's private _stdout_buff/_stderr_buff lists.
        # Recover from those buffers as a best effort — CPython internal API present across
        # the supported range (verified on 3.12-3.14; the threaded Windows communicate and
        # its buffers date to 3.8). The getattr form yields no diagnostics rather than
        # crashing if a release ever drops them, so a timed-out job never loses output its
        # readers already captured, and subclasses omitting the attributes are safe.
        out = _drain_text(getattr(exc, "output", None)) or _drain_text(getattr(proc, "_stdout_buff", None))
        err = _drain_text(getattr(exc, "stderr", None)) or _drain_text(getattr(proc, "_stderr_buff", None))
        if sys.platform != "win32":
            # POSIX: communicate() reads through a selector in THIS thread — no reader
            # thread can still be blocked on these pipes, so closing them is safe.
            _close_quietly(proc.stdout)
            _close_quietly(proc.stderr)
        # Windows: the daemon reader threads own these pipe handles. A thread that already
        # finished closed its own pipe; a thread still blocked on a surviving writer must
        # not have its handle closed underneath it — that races the blocked read (and
        # CPython's buffered reader is not thread-safe) and can wedge past the drain
        # deadline this call advertises. Leave the handles to the reader threads /
        # interpreter exit: a bounded failure, not an unbounded join.
        return _reported_rc(proc), out, err
    return _reported_rc(proc), out or "", err or ""