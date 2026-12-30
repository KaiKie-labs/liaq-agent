"""Regression tests for streaming reply flush at turn end and message.complete.

Covers the upstream v1.1.1 CLI flush fixes: a per-CLI flush lock, nonblocking
flush only for abandoned turns, and flushing a streamed reply when
``message.complete`` arrives (or an owned turn exits non-completely).
"""

import queue
import threading
from types import SimpleNamespace

import pytest

from hermes_cli.cli_chat_turn_mixin import CLIChatTurnMixin
from hermes_cli.cli_stream_mixin import CLIStreamMixin
from hermes_cli.gateway_agent import GatewayAgent


class _FlushHost(CLIStreamMixin):
    def __init__(self):
        self.called = 0
        self._stream_flush_lock = threading.Lock()

    def _flush_stream_locked(self):
        self.called += 1


def test_flush_stream_nonblocking_skips_when_lock_held():
    host = _FlushHost()
    host._stream_flush_lock.acquire()
    host._flush_stream(blocking=False)
    assert host.called == 0

    host._stream_flush_lock.release()
    host._flush_stream(blocking=False)
    assert host.called == 1


class _SettleHost(CLIChatTurnMixin):
    def __init__(self, abandoned):
        self._abandoned_turn = abandoned
        self._prompt_start_time = None
        self._last_turn_finished_at = 0.0
        self._last_turn_result = None
        self.agent = object()
        self.blocking = None

    def _flush_stream(self, *, blocking=True):
        self.blocking = blocking


def _turn():
    return SimpleNamespace(use_streaming_tts=False, text_queue=None, result={})


@pytest.mark.parametrize(
    "abandoned,expected",
    [
        (None, True),
        (SimpleNamespace(turn="other"), True),
        (SimpleNamespace(turn="current"), False),
    ],
)
def test_chat_settle_turn_uses_nonblocking_only_for_abandoned_turn(
    monkeypatch,
    abandoned,
    expected,
):
    host = _SettleHost(abandoned)
    turn = _turn()
    if abandoned is not None and abandoned.turn == "current":
        abandoned.turn = turn

    monkeypatch.setattr(
        "agent.auxiliary_client.cleanup_stale_async_clients", lambda: None
    )
    monkeypatch.setattr(
        "hermes_cli.cli_chat_turn_mixin.adopt_turn_state", lambda *a, **k: None
    )

    CLIChatTurnMixin._chat_settle_turn(host, turn)
    assert host.blocking is expected


def test_flush_streamed_reply_swallows_paint_errors():
    agent = object.__new__(GatewayAgent)
    agent.stream_delta_callback = object()
    agent.reply_before_card_callback = lambda: (_ for _ in ()).throw(
        RuntimeError("paint failed")
    )

    # A paint error must not discard the completed turn result.
    GatewayAgent._flush_streamed_reply(agent)


def test_flush_streamed_reply_noop_without_stream_callback():
    agent = object.__new__(GatewayAgent)
    agent.stream_delta_callback = None
    called = []
    agent.reply_before_card_callback = lambda: called.append(True)

    GatewayAgent._flush_streamed_reply(agent)
    assert called == []


def test_pump_message_complete_flushes_unless_gapped():
    class _Connection:
        def __init__(self, frame):
            self.events = queue.Queue()
            self.events.put(frame)

    class _Host:
        def __init__(self, gapped):
            self.session_id = "sid"
            self._epoch = None
            self._admission = None
            self._generation = None
            self.turn = SimpleNamespace(gapped=gapped)
            self.flushed = 0
            self.connection = _Connection(
                {
                    "params": {
                        "session_id": "sid",
                        "type": "message.complete",
                        "payload": {"ok": True},
                    }
                }
            )

        def _owns(self, turn):
            return True

        def _expired(self):
            return False

        def _flush_streamed_reply(self):
            self.flushed += 1

    host = _Host(gapped=False)
    assert GatewayAgent._pump(host, None, {}, host.turn) == {"ok": True}
    assert host.flushed == 1

    gapped_host = _Host(gapped=True)
    assert GatewayAgent._pump(gapped_host, None, {}, gapped_host.turn) == {"ok": True}
    assert gapped_host.flushed == 0
