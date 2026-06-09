import logging
import sys
import os
import warnings
from telegram.warnings import PTBUserWarning

warnings.filterwarnings("ignore", category=PTBUserWarning)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from config.settings import settings
from monitoring.payment_monitor import check_pending_payments

# Handlers — user
from bot.handlers.start import start_command, help_command, MAIN_MENU_KEYBOARD
from bot.handlers.events import (
    events_command, menu_events_callback, event_detail_callback,
    bet_option_callback, bet_confirm_callback,
    build_sports_bet_handler, user_event_stats_callback,
)
from bot.handlers.history import history_command, menu_history_callback
from bot.handlers.terms import terms_command
from bot.handlers.ranking import ranking_command, menu_ranking_callback
from bot.handlers.claim import build_claim_handler, claim_entry

# Handlers — admin
from bot.handlers.admin.create_event import build_create_event_handler
from bot.handlers.admin.manage_events import (
    admin_events_command,
    admin_list_callback, admin_panel_callback,
    admin_view_event_callback,
    admin_close_event_callback, admin_close_confirm_callback,
    admin_setwinner_callback, admin_setwinner_confirm_callback,
    admin_cancel_event_callback, admin_cancel_confirm_callback,
    admin_list_stats_callback, admin_stats_status_callback, admin_stats_event_callback,
    build_admin_sports_resolve_handler,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("predisats.log"),
    ],
)
logger = logging.getLogger(__name__)


async def error_handler(update: object, context) -> None:
    logger.error("Unhandled exception:", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text(
            "❌ Ocurrió un error interno. Los detalles fueron registrados en el log."
        )


async def menu_main_callback(update: Update, context):
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("🎯 Ver Eventos", callback_data="menu_events")],
        [InlineKeyboardButton("📋 Mi Historial", callback_data="menu_history"),
         InlineKeyboardButton("🏆 Ranking", callback_data="menu_ranking")],
        [InlineKeyboardButton("🎁 Reclamar Premio", callback_data="menu_claim")],
    ]
    await query.edit_message_text(
        "¿Qué quieres hacer?",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


_KEYBOARD_ROUTES = {
    "🏦 Eventos": events_command,
    "👤 Mis predicciones": history_command,
    "📋 Ranking": ranking_command,
    "📊 Reclamar": claim_entry,
}


async def menu_keyboard_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    handler = _KEYBOARD_ROUTES.get(update.message.text)
    if handler:
        await handler(update, context)


def build_application() -> Application:
    app = Application.builder().token(settings.TELEGRAM_BOT_TOKEN).build()

    # ── ConversationHandlers (prioridad máxima, van primero)
    app.add_handler(build_claim_handler())
    app.add_handler(build_create_event_handler())
    app.add_handler(build_sports_bet_handler())
    app.add_handler(build_admin_sports_resolve_handler())

    # ── Comandos de usuario
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("events", events_command))
    app.add_handler(CommandHandler("history", history_command))
    app.add_handler(CommandHandler("ranking", ranking_command))
    app.add_handler(CommandHandler("term", terms_command))

    # ── Comandos de admin
    app.add_handler(CommandHandler("adminevents", admin_events_command))

    # ── Menú principal
    app.add_handler(CallbackQueryHandler(menu_main_callback, pattern="^menu_main$"))
    app.add_handler(CallbackQueryHandler(menu_events_callback, pattern="^menu_events$"))
    app.add_handler(CallbackQueryHandler(menu_history_callback, pattern="^menu_history$"))
    app.add_handler(CallbackQueryHandler(menu_ranking_callback, pattern="^menu_ranking$"))

    # ── Eventos (standard)
    app.add_handler(CallbackQueryHandler(event_detail_callback, pattern=r"^event_\d+$"))
    app.add_handler(CallbackQueryHandler(bet_option_callback, pattern=r"^bet_option_\d+_\d+$"))
    app.add_handler(CallbackQueryHandler(bet_confirm_callback, pattern=r"^bet_confirm_\d+_\d+$"))
    app.add_handler(CallbackQueryHandler(user_event_stats_callback, pattern=r"^user_stats_\d+$"))

    # ── Admin panel y acciones
    app.add_handler(CallbackQueryHandler(admin_panel_callback, pattern="^admin_panel$"))
    app.add_handler(CallbackQueryHandler(admin_list_callback, pattern=r"^admin_list_(open|close|result|cancel)$"))
    app.add_handler(CallbackQueryHandler(admin_list_stats_callback, pattern="^admin_list_stats$"))
    app.add_handler(CallbackQueryHandler(admin_stats_status_callback, pattern=r"^admin_stats_status_(open|closed|resolved|cancelled)$"))
    app.add_handler(CallbackQueryHandler(admin_stats_event_callback, pattern=r"^admin_stats_\d+$"))
    app.add_handler(CallbackQueryHandler(admin_view_event_callback, pattern=r"^admin_view_\d+$"))
    app.add_handler(CallbackQueryHandler(admin_close_event_callback, pattern=r"^admin_close_\d+$"))
    app.add_handler(CallbackQueryHandler(admin_close_confirm_callback, pattern=r"^admin_close_confirm_\d+$"))
    app.add_handler(CallbackQueryHandler(admin_setwinner_callback, pattern=r"^admin_setwinner_\d+_\d+$"))
    app.add_handler(CallbackQueryHandler(admin_setwinner_confirm_callback, pattern=r"^admin_setwinner_confirm_\d+_\d+$"))
    app.add_handler(CallbackQueryHandler(admin_cancel_event_callback, pattern=r"^admin_cancel_ev_\d+$"))
    app.add_handler(CallbackQueryHandler(admin_cancel_confirm_callback, pattern=r"^admin_cancel_confirm_\d+$"))

    # ── Menú de teclado persistente (ReplyKeyboardMarkup)
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.Regex(r"^(🏦 Eventos|👤 Mis predicciones|📋 Ranking|📊 Reclamar)$"),
        menu_keyboard_handler,
    ))

    # ── Monitor de pagos
    app.job_queue.run_repeating(
        check_pending_payments,
        interval=settings.PAYMENT_POLL_INTERVAL_SECONDS,
        first=10,
        name="payment_monitor",
    )

    app.add_error_handler(error_handler)
    return app


def main():
    logger.info("Starting Predisats bot...")
    app = build_application()
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
