"""The /update card must carry the question itself, not only its header."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from gateway.config import PlatformConfig
from plugins.platforms.telegram.adapter import TelegramAdapter


@pytest.mark.asyncio
@pytest.mark.parametrize("liaq, icon", [("1", "𝕷"), ("0", "☤")])
async def test_update_prompt_message_contains_question_and_default(monkeypatch, liaq, icon):
    monkeypatch.setenv("_LIAQ_COMMAND", liaq)
    adapter = TelegramAdapter(PlatformConfig(enabled=True, token="1:fake", extra={}))
    bot = MagicMock()
    bot.send_message = AsyncMock(return_value=MagicMock(message_id=7))
    adapter._bot = bot

    result = await adapter.send_update_prompt("123", "Restore stashed changes now", default="yes")

    assert result.success
    text = bot.send_message.await_args.kwargs["text"]
    assert icon in text
    assert "Update needs your input" in text
    assert "Restore stashed changes now" in text
    assert "default: yes" in text
