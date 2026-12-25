"""Regression tests for scripts/process_group.py — the shared process-group teardown.

These cover the confirmed defects behind commit 3e75614f ("bound process-group
teardown so a pipe-holding descendant cannot crash the runners"):

* a timed-out job's whole process group must come down — no orphaned grandchildren;
* the SIGTERM→SIGKILL escalation and the final reap are bounded and never raise,
  even when ``proc.wait`` itself times out (an uninterruptible child);
* a descendant outside the killed group that still holds a pipe write-end must
  not crash the run: the drain is bounded, its partial output is recovered from
  ``TimeoutExpired.output/.stderr``, our pipe ends are closed, and the job's
  non-zero returncode is reported — a timeout is never mistaken for success;
* a target that is not its group leader is signalled directly instead of
  ``killpg``-ing a group that might include the caller (mirrors
  ``agent/deadline.kill_process_tree``);
* both runners (``scripts/check::_run``, ``scripts/ci/lint_baseline.py``) route
  their timeout path through the shared teardown instead of a private copy.

Process-spawning tests and the POSIX-primitive fakes carry the repo's native
``@pytest.mark.platforms("posix")`` gate (Linux and macOS discover them; Windows
excludes them — CodeRabbit MINOR-4); the Windows branch is covered with fakes that
are valid on every host. Nothing here may leave a process behind: every
spawn is torn down in ``finally``.
"""
import importlib.util
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from scripts import process_group
from scripts.process_group import collect_after_terminate, terminate_process_group

REPO = Path(__file__).resolve().parents[2]
# The repo's native host gate (tests/_fixtures/platform_gating.py): "posix" matches
# Linux and macOS and excludes Windows, so the POSIX-primitive tests are discovered
# on both POSIX hosts and skipped — never faked — on Windows.
requires_posix = pytest.mark.platforms("posix")


def _pid_gone(pid: int) -> bool:
    """True once the pid is dead — a zombie counts as gone (died, awaiting its reaper).

    ``kill(pid, 0)`` alone is not enough: on macOS it succeeds for an unreaped
    zombie (the pid still exists in the process table), so we must distinguish
    a live process from a dead-but-unreaped one. On /proc hosts the state field
    reads 'Z' for a zombie; elsewhere psutil exposes the same state. A zombie
    counts as gone because the process has exited and can no longer run.
    """
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return True
    # kill(pid, 0) succeeded: the pid still exists. Determine whether it is a
    # live process or an unreaped zombie, which counts as gone.
    stat_path = Path(f"/proc/{pid}/stat")  # Linux; macOS has no /proc
    if stat_path.exists():
        try:
            state = stat_path.read_text().rsplit(")", 1)[1].split()[0]
        except (FileNotFoundError, OSError):
            return False  # present but unreadable, or reaped between checks
        return state == "Z"
    # No /proc (macOS etc.): psutil exposes process state, including zombie.
    try:
        import psutil
    except ImportError:
        return False  # cannot determine; best effort, do not claim gone
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except (psutil.Error, OSError, ValueError):
        return False


def _wait_gone(pid: int, deadline_s: float = 5.0) -> bool:
    deadline = time.monotonic() + deadline_s
    while time.monotonic() < deadline:
        if _pid_gone(pid):
            return True
        time.sleep(0.1)
    return _pid_gone(pid)


def _popen(argv: list[str]) -> subprocess.Popen:
    """Start a job the way the runners do: pipes + its own process group."""
    return subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )


# --- actual process termination + bounded cleanup ------------------------------------------


def _wait_for_file(path: Path, deadline_s: float = 10.0) -> bool:
    """Existence-only readiness gate for content-free marker files (never parsed)."""
    deadline = time.monotonic() + deadline_s
    while time.monotonic() < deadline:
        if path.exists():
            return True
        time.sleep(0.05)
    return path.exists()


def _wait_for_pid(path: Path, deadline_s: float = 10.0) -> int:
    """Poll a fixture pidfile until its content parses as an int, and return the pid.

    Fixtures create the file before writing the pid, so existence alone can hand back
    an empty or partial read (CodeRabbit MINOR-5); parse-then-return closes that race
    without weakening the readiness guarantee. The last read error is raised once
    *deadline_s elapses, so a fixture that never started fails loudly.
    """
    deadline = time.monotonic() + deadline_s
    while True:
        try:
            return int(path.read_text().strip())
        except (OSError, ValueError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


@requires_posix
def test_teardown_kills_whole_group_not_just_the_child(tmp_path):
    marker = tmp_path / "grandchild.pid"
    child = tmp_path / "child.py"
    child.write_text(
        "import subprocess, sys, time\n"
        "gc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])\n"
        f"open({str(marker)!r}, 'w').write(str(gc.pid))\n"
        "time.sleep(300)\n",
        encoding="utf-8",
    )
    proc = _popen([sys.executable, str(child)])
    grandchild = None
    try:
        # Readiness gate: the child must have spawned (and named) its grandchild
        # before the teardown, or the test would prove nothing. Parse-then-read
        # closes the create-then-write pidfile race (CodeRabbit MINOR-5).
        try:
            grandchild = _wait_for_pid(marker)
        except OSError:
            pytest.fail("child never named its grandchild")
        with pytest.raises(subprocess.TimeoutExpired):
            proc.communicate(timeout=0.5)
        started = time.monotonic()
        rc, _out, _err = collect_after_terminate(proc, drain_grace=5.0)
        elapsed = time.monotonic() - started
        # Timeout truthfulness: the killed job reports a non-zero code, never success.
        assert rc is not None and rc != 0
        # Bounded cleanup: the teardown returned instead of hanging on the group.
        assert elapsed < 30, f"teardown was not bounded: {elapsed:.1f}s"
        assert _wait_gone(grandchild), f"grandchild {grandchild} survived the group teardown"
    finally:
        if grandchild is not None and not _pid_gone(grandchild):
            try:
                os.kill(grandchild, signal.SIGKILL)
            except OSError:
                pass
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)


@requires_posix
# The cleanup must SIGKILL the setsid escapee, which — after its parent dies in the
# teardown — is reparented to init and outside the test's process subtree: the
# live-system guard would block that kill, and this test genuinely delivers signals
# to processes it spawned itself (that is the behavior under test).
@pytest.mark.live_system_guard_bypass
def test_drain_survives_pipe_holding_escapee(tmp_path):
    """A setsid escapee keeps a pipe write-end open past the group teardown.

    The pre-fix runners drained with an unguarded ``communicate(timeout=10)``
    whose ``TimeoutExpired`` crashed the whole run; the shared drain must
    recover the partial output and return instead.
    """
    marker = tmp_path / "escapee.pid"
    escapee = tmp_path / "escapee.py"
    escapee.write_text(
        # No os.setsid() here: the child starts it with start_new_session=True, so it
        # is already its own session leader — a second setsid() would raise EPERM.
        "import pathlib, time\n"
        f"pathlib.Path({str(marker)!r}).write_text(str(__import__('os').getpid()))\n"
        "print('escapee-holds-pipe', flush=True)\n"
        "time.sleep(300)\n",
        encoding="utf-8",
    )
    child = tmp_path / "child.py"
    child.write_text(
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, {str(escapee)!r}], start_new_session=True)\n"
        "time.sleep(300)\n",
        encoding="utf-8",
    )
    proc = _popen([sys.executable, str(child)])
    escapee_pid = None
    try:
        # Readiness gate: the escapee must be up (and holding the inherited pipe)
        # before the teardown, or the drain would have nothing to survive. Parse-then-read
        # closes the create-then-write pidfile race (CodeRabbit MINOR-5).
        try:
            escapee_pid = _wait_for_pid(marker)
        except OSError:
            pytest.fail("escapee never started")
        with pytest.raises(subprocess.TimeoutExpired):
            proc.communicate(timeout=0.5)
        started = time.monotonic()
        rc, _out, _err = collect_after_terminate(proc, drain_grace=1.0)
        elapsed = time.monotonic() - started
        # No exception: the runner reports the killed direct child like any failed job.
        assert rc is not None and rc != 0
        assert elapsed < 20, f"drain was not bounded: {elapsed:.1f}s"
    finally:
        # The escapee survived by design (it left the group); the test must not leak it.
        if escapee_pid is None and marker.exists():
            escapee_pid = int(marker.read_text())
        if escapee_pid is not None and not _pid_gone(escapee_pid):
            try:
                os.kill(escapee_pid, signal.SIGKILL)
            except OSError:
                pass
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)


@requires_posix
def test_term_ignoring_group_is_escalated_to_sigkill(tmp_path):
    ready = tmp_path / "ready"
    child = tmp_path / "child.py"
    child.write_text(
        "import signal, sys, time\n"
        "signal.signal(signal.SIGTERM, lambda *_a: None)\n"
        f"open({str(ready)!r}, 'w').write('ready')\n"
        "time.sleep(300)\n",
        encoding="utf-8",
    )
    proc = _popen([sys.executable, str(child)])
    try:
        # Readiness gate: the handler must be installed before the SIGTERM, or the
        # child dies by default disposition and the escalation is never exercised.
        assert _wait_for_file(ready), "child never installed its SIGTERM handler"
        started = time.monotonic()
        terminate_process_group(proc, term_grace=0.3, kill_grace=2.0)
        elapsed = time.monotonic() - started
        assert proc.returncode == -getattr(signal, "SIGKILL", 9)
        assert elapsed < 10, f"SIGKILL escalation was not bounded: {elapsed:.1f}s"
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)


@requires_posix
def test_wait_leader_exit_unreaped_pins_pgid_by_not_reaping(tmp_path):
    """The PGID-reuse guard: the leader-exit wait must NOT reap the leader.

    ``terminate_process_group``'s SIGKILL sweep signals the group by its NUMERIC pgid. If
    the leader were reaped and the group emptied first, the kernel could recycle that pgid
    for an unrelated successor group and the sweep would signal strangers.
    ``_wait_leader_exit_unreaped`` therefore waits for the leader to exit while leaving it
    an unreaped zombie, whose still-allocated pid pins the pgid for the sweep (verified on
    Linux: a zombie alone pins an otherwise-empty group's pgid; a reaped empty group frees
    it). This test pins that contract directly.
    """
    child = tmp_path / "child.py"
    _write_fixture(child, "import os\nos._exit(0)\n")  # exits immediately -> zombie
    proc = _popen([sys.executable, str(child)])
    try:
        process_group._wait_leader_exit_unreaped(proc, grace=5.0)
        # Contract: the helper returns once the leader has exited but has NOT reaped it, so
        # returncode stays None and the pid remains allocated as a zombie (pgid pinned). Our
        # own child cannot be reaped by anyone else, so "returncode None + pid exited" is
        # necessarily zombie, not gone.
        assert proc.returncode is None, "the leader-exit wait must not reap the leader"
        assert _pid_gone(proc.pid), "the child should have exited (a zombie counts as gone)"
    finally:
        if proc.poll() is None:  # reap the zombie (or kill it if somehow still alive)
            proc.kill()
        proc.wait(timeout=10)


# --- bounded teardown internals (fakes: deterministic, no real processes) --------------------


@requires_posix
def test_final_reap_timeout_does_not_escape_teardown(monkeypatch):
    """The escalation's last ``proc.wait`` must swallow TimeoutExpired, not raise it.

    An uninterruptible (D-state) child makes the post-SIGKILL wait time out; the
    pre-fix code caught only OSError there, so the exception escaped
    ``_kill_process_group`` and crashed the runner.
    """
    signalled: list[tuple[int, int]] = []

    class _FakeProc:
        pid = 1234
        returncode = -9

        def wait(self, timeout=None):
            raise subprocess.TimeoutExpired(cmd="x", timeout=0.1)

    # The reuse guard reads the leader's start-time identity; pin it so the fake never
    # touches whatever real process happens to own pid 1234 on the host.
    monkeypatch.setattr(process_group, "_start_time_fingerprint", lambda pid: 1.0)
    monkeypatch.setattr(process_group.os, "getpgid", lambda pid: 1234)
    monkeypatch.setattr(process_group.os, "killpg", lambda pgid, sig: signalled.append((pgid, sig)))
    # ty: ignore below — the fake stands in for a Popen.
    terminate_process_group(_FakeProc(), term_grace=0.1, kill_grace=0.1)  # ty: ignore[invalid-argument-type] -- must not raise
    assert signalled == [(1234, signal.SIGTERM), (1234, getattr(signal, "SIGKILL", 9))]


@requires_posix
def test_recycled_group_leader_is_never_signalled(monkeypatch):
    """A pgid whose leader was recycled into a different process is never signalled.

    Mirrors terminal_backends/local.py #43044: only a LIVE leader with a different start-time
    fingerprint proves the pid was recycled; once proven, the group belongs to someone else and
    no signal may reach it.
    """
    signalled: list[int] = []
    fingerprints = iter([100.0, 200.0])  # entry baseline, then the liveness re-read
    monkeypatch.setattr(process_group, "_start_time_fingerprint", lambda pid: next(fingerprints))
    monkeypatch.setattr(process_group.os, "getpgid", lambda pid: 1234)
    monkeypatch.setattr(process_group.os, "killpg", lambda pgid, sig: signalled.append(pgid))

    class _FakeProc:
        pid = 1234
        returncode = None

        def wait(self, timeout=None):
            raise AssertionError("a recycled group must be abandoned before any wait")

        def terminate(self):
            raise AssertionError("a recycled group must never be signalled")

    terminate_process_group(_FakeProc())  # ty: ignore[invalid-argument-type] -- fake stands in for a Popen
    assert signalled == []


@requires_posix
def test_non_leader_target_is_signalled_directly(monkeypatch):
    """pgid != pid means the target does not lead its group: never killpg it."""
    terminated: list[int] = []
    signalled: list[tuple[int, int]] = []

    class _FakeProc:
        pid = 1234
        returncode = -15

        def wait(self, timeout=None):
            return self.returncode

        def terminate(self):
            terminated.append(self.pid)

    monkeypatch.setattr(process_group, "_start_time_fingerprint", lambda pid: 1.0)
    monkeypatch.setattr(process_group.os, "getpgid", lambda pid: 999)  # some other group
    monkeypatch.setattr(process_group.os, "killpg", lambda pgid, sig: signalled.append((pgid, sig)))
    terminate_process_group(_FakeProc(), term_grace=0.1, kill_grace=0.1)  # ty: ignore[invalid-argument-type] -- fake stands in for a Popen
    assert terminated == [1234]
    assert signalled == []  # the caller's own group was never signalled


def test_win32_branch_force_kills_the_whole_tree(monkeypatch):
    calls: list[list[str]] = []

    def fake_run(argv, **kwargs):
        calls.append(list(argv))
        # A realistic CompletedProcess: production checks the return code (CodeRabbit MINOR-3).
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    monkeypatch.setattr(process_group, "sys", type("S", (), {"platform": "win32"})())
    monkeypatch.setattr(process_group.subprocess, "run", fake_run)

    class _FakeProc:
        pid = 4321

        def kill(self):
            raise AssertionError("taskkill succeeded: must not fall back to proc.kill()")

    terminate_process_group(_FakeProc())  # ty: ignore[invalid-argument-type] -- fake stands in for a Popen
    assert calls and calls[0][:4] == ["taskkill", "/T", "/F", "/PID"]
    assert calls[0][4] == "4321"


def test_win32_taskkill_failure_falls_back_to_direct_kill(monkeypatch):
    """A refused or missing taskkill must not leave the job behind: fall back to the
    direct child (CodeRabbit MINOR-3)."""
    calls: list[list[str]] = []
    killed: list[int] = []

    def fake_run(argv, **kwargs):
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 1, b"", b"access is denied")

    class _FakeProc:
        pid = 4321

        def kill(self):
            killed.append(self.pid)

    monkeypatch.setattr(process_group, "sys", type("S", (), {"platform": "win32"})())
    monkeypatch.setattr(process_group.subprocess, "run", fake_run)
    terminate_process_group(_FakeProc())  # ty: ignore[invalid-argument-type] -- fake stands in for a Popen
    assert calls, "taskkill was not attempted"
    assert killed == [4321], "a failed taskkill must fall back to killing the direct child"


@requires_posix
def test_drain_timeout_recovers_partial_output_and_closes_pipes(monkeypatch):
    class _FakePipe:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    class _FakeProc:
        pid = 1234
        returncode = -15
        stdout = _FakePipe()
        stderr = _FakePipe()

        def communicate(self, timeout=None):
            raise subprocess.TimeoutExpired(
                cmd="x", timeout=0.1, output=b"partial-out", stderr=b"partial-err"
            )

    monkeypatch.setattr(process_group.os, "getpgid",
                        lambda pid: (_ for _ in ()).throw(OSError("already gone")))
    proc = _FakeProc()
    rc, out, err = collect_after_terminate(proc, drain_grace=0.1)  # ty: ignore[invalid-argument-type] -- fake stands in for a Popen
    # Timeout truthfulness: the killed job's non-zero code is what callers report.
    assert rc == -15 and rc != 0
    assert out == "partial-out" and err == "partial-err"
    # The test promises pipe cleanup: both fake ends must actually be closed
    # (CodeRabbit MINOR-6 — the promise was previously asserted by nothing).
    assert proc.stdout.closed and proc.stderr.closed, (
        "the drain-timeout path must close both pipe ends"
    )


def test_drain_text_coerces_all_buffer_shapes():
    """_drain_text must never crash on any payload CPython can park in a reader buffer.

    Windows reader buffers with ``text=True`` hold strings; without it, bytes. CPython may
    also park an exception object in a buffer. All shapes must coerce to text safely.
    """
    from scripts.process_group import _drain_text

    assert _drain_text(None) == ""
    assert _drain_text(b"diagnostic") == "diagnostic"
    assert _drain_text("diagnostic") == "diagnostic"
    assert _drain_text(b"") == ""
    assert _drain_text("") == ""
    # Byte chunks (binary mode buffer).
    assert _drain_text([b"part-one", b"part-two"]) == "part-onepart-two"
    assert _drain_text((b"a", b"b", b"c")) == "abc"
    assert _drain_text([]) == ""
    assert _drain_text(()) == ""
    # String chunks (text-mode Windows buffer).
    assert _drain_text(["part-one", "part-two"]) == "part-onepart-two"
    assert _drain_text([""]) == ""
    # Mixed chunks normalize to text first.
    assert _drain_text([b"bytes", "str", b"more"]) == "bytesstrmore"
    # Exception objects are rendered as text, never joined.
    exc = OSError("pipe broken")
    assert _drain_text([exc]) == str(exc)
    assert _drain_text([b"ok", exc, "tail"]) == "ok" + str(exc) + "tail"


# --- caller integration: both runners route through the shared teardown ----------------------


def _load_check_module():
    """Load the extension-less scripts/check the way the git hooks run it."""
    from importlib.machinery import SourceFileLoader

    name = "scripts_check_under_test"
    loader = SourceFileLoader(name, str(REPO / "scripts" / "check"))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    # Python 3.14 dataclasses + postponed annotations require sys.modules registration first
    # (same reason as scripts/code_health/guard_runner.py::_load_script).
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return mod


class _TimeoutPopen:
    """A Popen stand-in whose first drain always times out (pipe held open)."""

    def __init__(self, *args, **kwargs):
        self.returncode = -15
        self.communicate_calls = 0

    def communicate(self, timeout=None):
        self.communicate_calls += 1
        raise subprocess.TimeoutExpired(cmd="job", timeout=0.1)


def test_check_run_reports_timeout_through_shared_teardown(monkeypatch):
    mod = _load_check_module()
    collected: list[object] = []

    def fake_collect(proc, **kwargs):
        collected.append(proc)
        return -15, "partial out", "partial err"

    monkeypatch.setattr(mod, "collect_after_terminate", fake_collect)
    monkeypatch.setattr(mod.subprocess, "Popen", _TimeoutPopen)
    rc, output = mod._run(mod._Job(argv=["job"], cwd=Path("/tmp"), env=None))
    assert rc == -15 and rc != 0  # a timeout is reported as a failed job, not a crash
    assert output == "partial outpartial err"  # combined and stripped, as before
    assert len(collected) == 1


def test_lint_baseline_runners_route_timeout_through_shared_teardown(monkeypatch, tmp_path):
    from scripts.ci import lint_baseline

    collected: list[object] = []

    def fake_collect(proc, **kwargs):
        collected.append(proc)
        return -15, "", "boom"

    monkeypatch.setattr(lint_baseline, "collect_after_terminate", fake_collect)
    monkeypatch.setattr(lint_baseline.subprocess, "Popen", _TimeoutPopen)

    with pytest.raises(RuntimeError, match=r"ty failed \(exit -15\): boom"):
        lint_baseline._run_ty(tmp_path, None, "ty")
    with pytest.raises(RuntimeError, match=r"ruff failed \(exit -15\): boom"):
        lint_baseline._run_ruff(tmp_path, None, "ruff")
    assert len(collected) == 2  # both runners, both through the shared teardown


# --- real-process regression tests for the confirmed defect fixes (D1/D2) -------------------
# These exercise the REAL runners (scripts/check::_run, lint_baseline._run_ty) against REAL
# subprocesses with the production deadlines compressed to test scale — the scenarios the
# fakes above cannot prove: a leader that traps SIGTERM and exits 0 must never turn a deadline
# hit into success (D1 / CodeRabbit MAJOR-1), and a same-group SIGTERM-ignoring descendant
# must not survive the job's teardown (D2 / CodeRabbit MAJOR-2).


def _write_fixture(path: Path, source: str) -> None:
    """Write a fixture script and verify it parses before anything runs it.

    A SyntaxError'd fixture can make a test pass vacuously — the child dies at startup, the
    timeout path never runs, and an early non-zero return looks like a pass. Compiling first
    turns that class of mistake into an immediate, obvious failure.
    """
    compile(source, str(path), "exec")
    path.write_text(source, encoding="utf-8")


def _compress_production_deadlines(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shrink the runners' hardcoded production deadlines to test scale.

    Only the clock changes — job deadline 900s/300s → 3s, the 10s post-kill drain → 2s,
    kill-path child waits >5s → 1s — so the real ``TimeoutExpired``/``Popen.wait`` machinery
    still fires against real processes. Call from the test body (not a fixture): the
    live-system guard may have swapped in ``_GuardedPopen`` by fixture time, and patching the
    ``Popen`` class here lands on whatever ``Popen`` is live then.
    """
    real_communicate = subprocess.Popen.communicate
    real_wait = subprocess.Popen.wait

    def communicate(self, input=None, timeout=None, *args, **kwargs):
        if isinstance(timeout, (int, float)) and timeout > 2:
            timeout = 3 if timeout > 60 else 2
        return real_communicate(self, input, timeout, *args, **kwargs)

    def wait(self, timeout=None, *args, **kwargs):
        if isinstance(timeout, (int, float)) and timeout > 5:
            timeout = 1
        return real_wait(self, timeout, *args, **kwargs)

    monkeypatch.setattr(subprocess.Popen, "communicate", communicate)
    monkeypatch.setattr(subprocess.Popen, "wait", wait)


@requires_posix
def test_timed_out_job_with_sigterm_trapping_child_never_reports_success(
    tmp_path, monkeypatch,
):
    """A deadline hit is never reported as success even when the child traps SIGTERM
    and exits 0 (defect D1 / CodeRabbit MAJOR-1) — through the real ``scripts/check::_run``.

    Pre-fix reproduction: ``_run`` returned the leader's post-kill returncode, so a
    timed-out job printed ``ok`` (Mission 2 probe S1; failed at PR head 546b9b05 with
    ``assert (None is not None or 0 != 0)``).
    """
    _compress_production_deadlines(monkeypatch)
    pidfile = tmp_path / "job.pid"
    child = tmp_path / "child.py"
    _write_fixture(
        child,
        "import os, signal, time\n"
        "signal.signal(signal.SIGALRM, lambda *_: os._exit(99))\n"
        "signal.alarm(30)\n"
        # Readiness is published ONLY after the SIGTERM handler is installed: a gate that
        # opens before the handler exists lets the child die by default disposition and
        # the trap is never exercised (CodeRabbit readiness finding).
        "signal.signal(signal.SIGTERM, lambda *_: os._exit(0))\n"
        f"open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
        "while True:\n"
        "    time.sleep(0.2)\n",
    )
    mod = _load_check_module()
    job = mod._Job([sys.executable, str(child)], cwd=REPO, env={"PATH": "/usr/bin:/bin"})
    started = time.monotonic()
    rc, _output = mod._run(job)
    elapsed = time.monotonic() - started
    # Vacuous-pass guard: the compressed 3s deadline must actually have elapsed — a child
    # that crashed at startup would return early and prove nothing about the timeout path.
    assert elapsed >= 2.5, (
        f"the job never reached its deadline ({elapsed:.1f}s) — the fixture crashed; "
        "this run proves nothing about the timeout path"
    )
    assert rc != 0, (
        "a timed-out job was reported as success: the SIGTERM-trapping child's exit "
        "code masked the deadline"
    )
    assert elapsed < 30, f"timeout path was not bounded: {elapsed:.1f}s"
    assert _wait_gone(int(_wait_for_pid(pidfile))), "the timed-out job's child survived"


@requires_posix
def test_run_ty_never_reports_sigterm_trapping_child_success(tmp_path, monkeypatch):
    """The ``lint_baseline._run_ty`` twin of D1 (same shared drain): a trapped-SIGTERM
    child that emitted ``[]`` before the deadline must not make the timed-out ty gate
    return ``[]`` — a silent success (Mission 2 test 2; failed at PR head 546b9b05)."""
    _compress_production_deadlines(monkeypatch)
    pidfile = tmp_path / "ty.pid"
    child = tmp_path / "child.py"
    _write_fixture(
        child,
        "import os, signal, time\n"
        "signal.signal(signal.SIGALRM, lambda *_: os._exit(99))\n"
        "signal.alarm(30)\n"
        "print('[]', flush=True)\n"
        "signal.signal(signal.SIGTERM, lambda *_: os._exit(0))\n"
        # Readiness last, after the handler is installed (see the D1 fixture above).
        f"open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
        "while True:\n"
        "    time.sleep(0.2)\n",
    )
    from scripts.ci import lint_baseline

    started = time.monotonic()
    with pytest.raises(RuntimeError, match=r"ty failed \(exit -15\)"):
        lint_baseline._run_ty(tmp_path, None, [sys.executable, str(child)])
    elapsed = time.monotonic() - started
    assert elapsed >= 2.5, (
        f"the ty job never reached its deadline ({elapsed:.1f}s) — the fixture crashed; "
        "this run proves nothing about the timeout path"
    )
    assert _wait_gone(int(_wait_for_pid(pidfile))), "the timed-out ty child survived"


@requires_posix
def test_sigterm_ignoring_grandchild_does_not_survive_teardown(tmp_path, monkeypatch):
    """A same-group grandchild that ignores SIGTERM must not survive the job's teardown
    even when the leader traps SIGTERM and exits promptly (defect D2 / CodeRabbit
    MAJOR-2) — through the real ``scripts/check::_run``.

    Pre-fix reproduction: ``terminate_process_group`` returned as soon as the direct child
    exited, so the SIGTERM-ignoring grandchild kept running (Mission 2 test 5; failed at
    PR head 546b9b05 with ``timed out after 10.0s waiting for SIGTERM-ignoring grandchild``).
    """
    _compress_production_deadlines(monkeypatch)
    child_pidfile = tmp_path / "child.pid"
    gc_pidfile = tmp_path / "gc.pid"
    gc_script = tmp_path / "gc.py"
    child = tmp_path / "child.py"
    _write_fixture(
        gc_script,
        "import os, signal, time\n"
        "signal.signal(signal.SIGALRM, lambda *_: os._exit(99))\n"
        "signal.alarm(30)\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        "devnull = os.open(os.devnull, os.O_RDWR)\n"
        "os.dup2(devnull, 1)\n"
        "os.dup2(devnull, 2)\n"
        # The grandchild's OWN readiness acknowledgement, published only after SIG_IGN is
        # installed: a later reader then knows the ignore disposition is in effect, which
        # a pid the parent merely observed via Popen() can never prove.
        f"open({str(gc_pidfile)!r}, 'w').write(str(os.getpid()))\n"
        "while True:\n"
        "    time.sleep(0.2)\n",
    )
    _write_fixture(
        child,
        "import os, signal, subprocess, sys, time\n"
        "signal.signal(signal.SIGALRM, lambda *_: os._exit(99))\n"
        "signal.alarm(30)\n"
        f"gc = subprocess.Popen([sys.executable, {str(gc_script)!r}])\n"
        # Gate on the grandchild's OWN readiness ack — written only after its SIG_IGN is
        # installed — never on Popen() returning: the parent observing a pid says nothing
        # about the grandchild's signal state. Bounded (10s) so a crashed grandchild fails
        # the fixture loudly via the test's pidfile wait instead of wedging silently. The
        # job's compressed deadline runs during the job's own lifetime; this gate completes
        # inside it, so teardown can never race the grandchild's startup.
        f"gc_ack = {str(gc_pidfile)!r}\n"
        "for _ in range(200):\n"
        "    if os.path.exists(gc_ack):\n"
        "        break\n"
        "    time.sleep(0.05)\n"
        # The leader's own readiness is published last: SIGTERM handler installed, then
        # the pidfile, so any gate that opens on this file sees a trap-ready leader.
        "signal.signal(signal.SIGTERM, lambda *_: os._exit(0))\n"
        f"open({str(child_pidfile)!r}, 'w').write(str(os.getpid()))\n"
        "while True:\n"
        "    time.sleep(0.2)\n",
    )
    mod = _load_check_module()
    job = mod._Job([sys.executable, str(child)], cwd=REPO, env={"PATH": "/usr/bin:/bin"})
    started = time.monotonic()
    rc, _output = mod._run(job)
    elapsed = time.monotonic() - started
    assert elapsed >= 2.5, (
        f"the job never reached its deadline ({elapsed:.1f}s) — the fixture crashed; "
        "this run proves nothing about the timeout path"
    )
    assert rc != 0, "the trapping leader's exit code masked the deadline"
    # The grandchild named itself while the job ran; the teardown must have killed it
    # before _run returned, so this passes in milliseconds on a fixed implementation.
    gc_pid = int(_wait_for_pid(gc_pidfile))
    assert _wait_gone(gc_pid), (
        f"SIGTERM-ignoring grandchild {gc_pid} survived the group teardown"
    )