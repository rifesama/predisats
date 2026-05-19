from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from bot.utils.decorators import require_user
from bot.utils.formatters import fmt_bet_history_row
from services.bet_service import get_user_bets
from services.event_service import get_or_create_user


@require_user
async def history_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _show_history(update, context, from_callback=False)


async def menu_history_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await _show_history(update, context, from_callback=True)


async def _show_history(update: Update, context: ContextTypes.DEFAULT_TYPE, from_callback: bool):
    tg_user = update.effective_user
    user = get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)

    bets = get_user_bets(user.id, limit=10)

    if not bets:
        text = "📋 Todavía no tienes predicciones registradas."
    else:
        rows = [fmt_bet_history_row(b) for b in bets]
        text = "📋 *Tu historial de predicciones:*\n\n" + "\n\n".join(rows)

    keyboard = [[InlineKeyboardButton("« Menú", callback_data="menu_main")]]
    if from_callback:
        await update.callback_query.edit_message_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )
    else:
        await update.message.reply_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )
