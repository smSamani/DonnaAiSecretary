"""Offline checks of the thin aiogram adapter (donna.telegram): real aiogram classes, a fake Bot object,
no network and no token. This does NOT prove behaviour against the live Bot API."""
from types import SimpleNamespace
import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.methods import GetMe
from donna import telegram as tg
from donna.transport import (DeleteUnavailable, EditUnavailable, Forbidden, Keyboard, Button, NotModified, RetryAfter, TransportError)
from donna.ui import approval_keyboard


def test_error_mapping_covers_the_taxonomy():
    m = GetMe()
    assert isinstance(tg.map_error(TelegramBadRequest(m, 'Bad Request: message is not modified: specified new message content'), 'edit'), NotModified)
    assert isinstance(tg.map_error(TelegramBadRequest(m, 'Bad Request: message to edit not found'), 'edit'), EditUnavailable)
    assert isinstance(tg.map_error(TelegramBadRequest(m, "Bad Request: message can't be deleted for everyone"), 'delete'), DeleteUnavailable)
    assert isinstance(tg.map_error(TelegramForbiddenError(m, 'Forbidden: bot was blocked by the user'), 'send'), Forbidden)
    r = tg.map_error(TelegramRetryAfter(m, 'Too Many Requests: retry after 7', 7), 'send')
    assert isinstance(r, RetryAfter) and r.seconds == 7
    other = tg.map_error(TelegramBadRequest(m, 'Bad Request: chat not found'), 'send')
    assert type(other) is TransportError and 'chat not found' not in str(other)


def test_markup_conversion_and_explicit_keyboard_clearing():
    assert tg.to_markup(None) is None
    assert tg.to_markup(None, clear=True).inline_keyboard == []
    mk = tg.to_markup(approval_keyboard('11111111-1111-1111-1111-111111111111'))
    assert [b.text for b in mk.inline_keyboard[0]] == ['Approve', 'Cancel']
    assert mk.inline_keyboard[0][0].callback_data == 'a:11111111-1111-1111-1111-111111111111'
    assert tg.buttons('11111111-1111-1111-1111-111111111111', True).inline_keyboard[0][0].callback_data.startswith('d:')


class FakeBot:
    def __init__(self):
        self.calls = []
        self.error = None

    async def _do(self, name, **kw):
        self.calls.append((name, kw))
        if self.error:
            raise self.error
        return SimpleNamespace(message_id=42)

    async def send_message(self, chat_id, text, **kw):
        return await self._do('send', chat_id=chat_id, text=text, **kw)

    async def edit_message_text(self, text, **kw):
        return await self._do('edit', text=text, **kw)

    async def delete_message(self, chat_id, message_id):
        return await self._do('delete', chat_id=chat_id, message_id=message_id)

    async def answer_callback_query(self, callback_id, **kw):
        return await self._do('answer', callback_id=callback_id, **kw)

    async def send_chat_action(self, chat_id, action):
        return await self._do('typing', chat_id=chat_id)


async def test_transport_sends_reply_parameters_and_clears_keyboards_on_edit():
    bot = FakeBot()
    t = tg.AiogramTransport(bot)
    assert await t.send_message(5, 'hi', reply_to=9, keyboard=Keyboard(((Button('A', 'x:1'),),))) == 42
    kw = bot.calls[0][1]
    assert kw['reply_parameters'].message_id == 9 and kw['reply_parameters'].allow_sending_without_reply is True
    assert kw['reply_markup'].inline_keyboard[0][0].callback_data == 'x:1'
    await t.send_message(5, 'plain')
    assert bot.calls[1][1]['reply_parameters'] is None and bot.calls[1][1]['reply_markup'] is None
    await t.edit_message(5, 7, 'edited')                                  # no keyboard given -> an explicit empty keyboard removes the buttons
    assert bot.calls[2][1]['reply_markup'].inline_keyboard == [] and bot.calls[2][1]['message_id'] == 7
    await t.answer_callback('cb', 'text', True)
    assert bot.calls[3][1]['show_alert'] is True and bot.calls[3][1]['text'] == 'text'
    await t.delete_message(5, 7)
    await t.send_typing(5)


async def test_transport_translates_api_errors():
    bot = FakeBot()
    t = tg.AiogramTransport(bot)
    bot.error = TelegramBadRequest(GetMe(), 'Bad Request: message to edit not found')
    with pytest.raises(EditUnavailable):
        await t.edit_message(5, 7, 'x')
    bot.error = TelegramBadRequest(GetMe(), "Bad Request: message can't be deleted")
    with pytest.raises(DeleteUnavailable):
        await t.delete_message(5, 7)
    bot.error = TelegramRetryAfter(GetMe(), 'Too Many Requests', 3)
    with pytest.raises(RetryAfter):
        await t.send_message(5, 'x')
    bot.error = TelegramForbiddenError(GetMe(), 'Forbidden: bot was blocked by the user')
    with pytest.raises(Forbidden):
        await t.answer_callback('cb')


def test_router_registers_text_voice_and_callback_handlers():
    router = tg.build_router(SimpleNamespace(), SimpleNamespace())
    assert len(router.message.handlers) == 2 and len(router.callback_query.handlers) == 1
