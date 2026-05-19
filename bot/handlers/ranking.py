from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from bot.utils.decorators import require_user
from bot.utils.formatters import fmt_sats
from services.payout_service import get_ranking


@require_user
async def ranking_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _show_ranking(update, context, from_callback=False)


async def menu_ranking_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await _show_ranking(update, context, from_callback=True)


async def _show_ranking(update: Update, context: ContextTypes.DEFAULT_TYPE, from_callback: bool):
    users = get_ranking(limit=10)

    if not users:
        text = "🏆 Todavía no hay ganadores registrados.\n¡Sé el primero!"
    else:
        medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
        rows = []
        for i, user in enumerate(users):
            name = user.username and f"@{user.username}" or user.first_name or "Anónimo"
            rows.append(
                f"{medals[i]} {name} — {fmt_sats(user.total_sats_won)} "
                f"({user.total_wins} victoria(s))"
            )
        text = "🏆 *Top Ganadores*\n\n" + "\n".join(rows)

    keyboard = [[InlineKeyboardButton("« Menú", callback_data="menu_main")]]
    if from_callback:
        await update.callback_query.edit_message_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )
    else:
        await update.message.reply_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )
