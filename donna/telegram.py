"""aiogram adapter: translates Telegram updates into controller events and implements the
`Transport` protocol. All interaction logic lives in `donna.controller`, `donna.cards` and
`donna.reminders` (transport-neutral and offline-tested); this module is deliberately thin.

Not covered by the offline test-suite: this file talks to the real aiogram classes, so its
behaviour against the live Bot API is unverified until a private test chat run."""
from __future__ import annotations
import asyncio, hashlib, io, logging
from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, ReplyParameters, Update)
from openai import AsyncOpenAI
from .config import parse_allowed_ids, telegram_startup_problems
from .controller import Controller, InboundCallback, InboundMessage
from .notice_store import NoticeStore
from .policy import BatchPolicy, ReminderPolicy
from .reminders import ReminderNotifier
from .store import PollerLock, TelegramStore
from .transport import (DeleteUnavailable, EditUnavailable, Forbidden, Keyboard, NotModified, RetryAfter, TransportError)
from .ui import approval_keyboard

log = logging.getLogger('donna.telegram')

class BoundedMediaBuffer(io.BytesIO):
    def write(self, data):
        if self.tell() + len(data) > 8_000_000:
            raise ValueError('Media exceeds download limit')
        return super().write(data)



def to_markup(kb: Keyboard | None, *, clear: bool = False):
    """clear=True gives an explicit EMPTY keyboard, which removes the buttons when editing."""
    if kb is None:
        return InlineKeyboardMarkup(inline_keyboard=[]) if clear else None
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=b.text, callback_data=b.data) for b in row] for row in kb.rows])


def buttons(pid, confirm=False):
    """Kept for backward compatibility: the approval keyboard as an aiogram markup."""
    return to_markup(approval_keyboard(pid, confirm))


def map_error(e: TelegramAPIError, op: str) -> TransportError:
    """Translate aiogram errors into the transport taxonomy. Only fixed strings are used so that
    nothing from the request (and certainly no token) can leak into logs."""
    if isinstance(e, TelegramRetryAfter):
        return RetryAfter(float(e.retry_after))
    if isinstance(e, TelegramForbiddenError):
        return Forbidden('forbidden')
    if isinstance(e, TelegramBadRequest):
        if 'not modified' in str(e).lower():
            return NotModified('not modified')
        if op == 'edit':
            return EditUnavailable('edit unavailable')
        if op == 'delete':
            return DeleteUnavailable('delete unavailable')
    return TransportError(type(e).__name__)


class AiogramTransport:
    def __init__(self, bot: Bot):
        self.bot = bot

    async def send_message(self, chat_id, text, *, reply_to=None, keyboard=None):
        try:
            # allow_sending_without_reply: a vanished anchor must not make the answer fail.
            m = await self.bot.send_message(chat_id, text, reply_markup=to_markup(keyboard),
                                            reply_parameters=ReplyParameters(message_id=reply_to, allow_sending_without_reply=True) if reply_to else None)
            return m.message_id
        except TelegramAPIError as e:
            raise map_error(e, 'send') from None

    async def edit_message(self, chat_id, message_id, text, keyboard=None):
        try:
            await self.bot.edit_message_text(text, chat_id=chat_id, message_id=message_id, reply_markup=to_markup(keyboard, clear=True))
        except TelegramAPIError as e:
            raise map_error(e, 'edit') from None

    async def delete_message(self, chat_id, message_id):
        try:
            await self.bot.delete_message(chat_id, message_id)
        except TelegramAPIError as e:
            raise map_error(e, 'delete') from None

    async def answer_callback(self, callback_id, text=None, alert=False):
        try:
            await self.bot.answer_callback_query(callback_id, text=text, show_alert=alert)
        except TelegramAPIError as e:
            raise map_error(e, 'answer') from None

    async def send_typing(self, chat_id):
        try:
            await self.bot.send_chat_action(chat_id, ChatAction.TYPING)
        except TelegramAPIError as e:
            raise map_error(e, 'typing') from None


def build_router(controller: Controller, settings):
    router = Router()
    speech = None
    if getattr(settings,'donna_enable_voice',False) and getattr(settings,'donna_transcription_backend','openai') == 'whisper_cpp':
        from .speech import WhisperSpeech
        speech = WhisperSpeech(model_path=settings.donna_whisper_model_path, language=settings.donna_whisper_language)
    ocr_lock = asyncio.Lock()
    registry = None
    if getattr(settings,'donna_enable_mcpvault',False):
        from .connectors import build_registry
        registry = build_registry(settings)

    def inbound(m: Message, update: Update, text: str) -> InboundMessage:
        return InboundMessage(m.chat.id, m.from_user.id, m.chat.type, m.message_id, text,
                              m.reply_to_message.message_id if m.reply_to_message else None, update.update_id)

    @router.message(F.text)
    async def handle_text(m: Message, event_update: Update):
        if not m.from_user:
            return
        if (m.text.split(maxsplit=1) or [''])[0].split('@',1)[0] == '/vaultstatus':
            if not controller.is_authorised(m.from_user.id, m.chat.type):
                return
            if registry is None:
                await m.answer('Vault status connector is not enabled.')
                return
            parts=m.text.split(maxsplit=1)
            if len(parts)!=2:
                await m.answer('Usage: /vaultstatus example.com')
                return
            from .types import Scope
            try:
                result=await registry.lookup(Scope(owner=str(m.from_user.id),chat=str(m.chat.id)), 'mcpvault', parts[1].strip())
                status=result.get('status','unknown')
                descriptions={'present':'Credential entry exists.', 'absent':'No matching credential entry.', 'unknown':'Credential status could not be verified.', 'not_available':'Vault status not available for that request.'}
                await m.answer(descriptions.get(status,descriptions['unknown']))
            except Exception:
                await m.answer('Vault status unavailable.')
            return
        await controller.on_message(inbound(m, event_update, m.text))

    @router.message(F.voice)
    async def handle_voice(m: Message, event_update: Update):
        if not m.from_user or not controller.is_authorised(m.from_user.id, m.chat.type):
            return
        if not settings.donna_enable_voice:
            await m.answer('Voice transcription is disabled. Please send text.')
            return
        if m.voice.duration > 120 or (m.voice.file_size or 0) > 8_000_000:
            await m.answer('Please send a voice note shorter than two minutes.')
            return
        try:  # only transcription failures are reported as such
            stream = BoundedMediaBuffer()
            await m.bot.download(m.voice, destination=stream)
            data = stream.getvalue()
            if not data or len(data) > 8_000_000:
                raise ValueError("audio size")
            if speech is not None:
                transcript_text = await speech.transcribe(data)
            else:
                await asyncio.to_thread(controller.service.repo.reserve_budget, settings.donna_voice_reserve_usd, settings.donna_api_daily_budget_usd, settings.donna_timezone)
                async with AsyncOpenAI(api_key=settings.openai_api_key, max_retries=0) as client:
                    transcript = await client.audio.transcriptions.create(model=settings.donna_transcription_model, file=('note.ogg', data, 'audio/ogg'))
                transcript_text = transcript.text
        except Exception:
            await m.answer('Transcription unavailable. Please send text.')
            return
        if not (transcript_text or '').strip():
            await m.answer('I could not make out anything in that voice note.')
            return
        await controller.on_message(inbound(m, event_update, transcript_text))

    @router.message(F.photo)
    async def handle_photo(m: Message, event_update: Update):
        if not m.from_user or not controller.is_authorised(m.from_user.id, m.chat.type):
            return
        if not getattr(settings,'donna_enable_ocr',False):
            await m.answer('Image reading is disabled.')
            return
        if not m.photo or (m.photo[-1].file_size or 0) > 8_000_000:
            await m.answer('Please send a smaller image.')
            return
        try:
            from .image_reader import read_image, format_image_evidence
            async with ocr_lock:
                stream = BoundedMediaBuffer()
                await m.bot.download(m.photo[-1], destination=stream)
                evidence = await asyncio.to_thread(read_image, stream.getvalue(), languages=settings.donna_ocr_languages)
            rendered = format_image_evidence(evidence)
            for i in range(0,len(rendered),3900):
                await m.answer(rendered[i:i+3900])
            await m.answer('This is extracted image text only. Send an explicit message if you want me to act on it.')
        except Exception:
            await m.answer('Image reading unavailable. Please send text.')

    @router.callback_query()
    async def handle_callback(q: CallbackQuery, event_update: Update):
        if not q.message or not q.from_user:
            await q.answer()
            return
        await controller.on_callback(InboundCallback(q.id, q.from_user.id, q.message.chat.id, q.message.chat.type,
                                                     q.message.message_id, q.data, event_update.update_id))

    return router


async def maintenance_loop(controller: Controller, notifier, stop: asyncio.Event, poll_seconds: int):
    """Reminder notifications and question expiry. Each pass is isolated: one failure never kills the loop."""
    while not stop.is_set():
        try:
            if notifier is not None:
                await notifier.tick()
            await controller.sweep()
        except Exception as e:
            log.warning('Maintenance pass failed (%s)', type(e).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
        except TimeoutError:
            pass


async def run(service, settings):
    problems = telegram_startup_problems(settings)
    if problems:
        raise SystemExit('Telegram not started: ' + '; '.join(problems))
    allowed = parse_allowed_ids(settings.telegram_user_ids)
    # One poller per bot across processes (Telegram would also answer a second getUpdates with a 409).
    lock = PollerLock(settings.database_url, 'donna-poller:' + hashlib.sha256(settings.telegram_bot_token.encode()).hexdigest()[:16])
    if not await asyncio.to_thread(lock.acquire):
        raise SystemExit('Another Donna poller already holds the lock for this bot.')
    bot = Bot(settings.telegram_bot_token)
    try:
        transport = AiogramTransport(bot)
        store, notices = TelegramStore(service.repo), NoticeStore(service.repo)
        policy = ReminderPolicy.from_settings(settings)
        notifier = ReminderNotifier(notices, store, transport, policy, settings.donna_timezone, owners=[str(i) for i in allowed])
        controller = Controller(service, store, notices, transport, allowed=allowed, batch=BatchPolicy.from_settings(settings),
                                reminder=policy, timezone=settings.donna_timezone, notifier=notifier)
        dp = Dispatcher()
        dp.include_router(build_router(controller, settings))
        stop = asyncio.Event()
        worker = asyncio.create_task(maintenance_loop(controller, notifier if settings.donna_reminder_worker_enabled else None, stop, policy.poll_seconds))
        try:
            await dp.start_polling(bot, close_bot_session=False)
        finally:
            stop.set()
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
            await controller.shutdown()
    finally:
        await bot.session.close()
        await asyncio.to_thread(lock.release)
