import logging
from functools import wraps
from telegram import Update
from telegram.ext import ContextTypes
from config.settings import settings
from services.event_service import get_or_create_user

logger = logging.getLogger(__name__)


def require_user(func):
    """Registers the user in DB and blocks banned users."""
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        tg_user = update.effective_user
        if not tg_user:
            return
        user = get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)
        if user.is_banned:
            if update.message:
                await update.message.reply_text("❌ Tu cuenta ha sido suspendida.")
            elif update.callback_query:
                await update.callback_query.answer("❌ Cuenta suspendida.", show_alert=True)
            return
        context.user_data["_db_user"] = user
        return await func(update, context, *args, **kwargs)
    return wrapper


def require_admin(func):
    """Allows only admin users (by telegram_id from settings)."""
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        tg_user = update.effective_user
        if not tg_user or tg_user.id not in settings.ADMIN_TELEGRAM_IDS:
            if update.message:
                await update.message.reply_text("❌ No tienes permiso para usar este comando.")
            elif update.callback_query:
                await update.callback_query.answer("❌ Sin permisos.", show_alert=True)
            return
        return await func(update, context, *args, **kwargs)
    return wrapper
