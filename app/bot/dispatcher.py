from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from typing import Optional

_bot: Optional[Bot] = None
_dispatcher: Optional[Dispatcher] = None


async def setup_bot(token: str) -> tuple[Bot, Dispatcher]:
    """Initialize bot and dispatcher."""
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = Dispatcher()

    global _bot, _dispatcher
    _bot = bot
    _dispatcher = dispatcher

    return bot, dispatcher


def get_bot() -> Optional[Bot]:
    """Get bot instance."""
    return _bot


def get_dispatcher() -> Optional[Dispatcher]:
    """Get dispatcher instance."""
    return _dispatcher
