from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from app.crud.telegram_user import create_telegram_user, update_last_interaction
from app.database import getDbSession
from app.schemas.telegram_user import TelegramUserCreate

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message):
    """Handle /start command."""
    if not message.from_user:
        await message.answer("Error: Unable to identify user.")
        return

    user_data = TelegramUserCreate(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name,
        language_code=message.from_user.language_code,
        is_bot=message.from_user.is_bot,
    )

    async for session in getDbSession():
        if session is None:
            await message.answer("Error: Unable to connect to database.")
            return
        await create_telegram_user(session, user_data)
        await update_last_interaction(session, message.from_user.id)
        await session.commit()

    await message.answer(
        f"Hello, {message.from_user.first_name}! 👋\n\n"
        "I'm a bot integrated with the application. "
        "Your account has been registered in the system."
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    """Handle /help command."""
    await message.answer(
        "Available commands:\n"
        "/start - Register and start using the bot\n"
        "/help - Show this help message\n"
        "/status - Check your account status"
    )


@router.message(Command("status"))
async def cmd_status(message: Message):
    """Handle /status command."""
    if not message.from_user:
        await message.answer("Error: Unable to identify user.")
        return

    from app.crud.telegram_user import get_telegram_user

    async for session in getDbSession():
        if session is None:
            await message.answer("Error: Unable to connect to database.")
            return

        user = await get_telegram_user(session, message.from_user.id)

        if user:
            await update_last_interaction(session, message.from_user.id)
            await session.commit()

            status_text = "✅ Active" if user.is_active else "❌ Inactive"
            await message.answer(
                f"📊 Your account status:\n"
                f"ID: {user.telegram_id}\n"
                f"Username: @{user.username or 'N/A'}\n"
                f"Status: {status_text}\n"
                f"Registered: {user.created_at.strftime('%Y-%m-%d %H:%M') if user.created_at else 'N/A'}\n"
                f"Last interaction: {user.last_interaction_at.strftime('%Y-%m-%d %H:%M') if user.last_interaction_at else 'Never'}"
            )
        else:
            await message.answer("Account not found. Please use /start to register.")


@router.message()
async def echo_message(message: Message):
    """Echo all other messages."""
    if not message.from_user:
        await message.answer("Error: Unable to identify user.")
        return

    from app.crud.telegram_user import get_telegram_user

    async for session in getDbSession():
        if session is None:
            await message.answer("Error: Unable to connect to database.")
            return

        user = await get_telegram_user(session, message.from_user.id)
        if user:
            await update_last_interaction(session, message.from_user.id)
            await session.commit()

    await message.answer(f"You said: {message.text}")
