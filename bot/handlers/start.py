from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from bot.utils.decorators import require_user


@require_user
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    keyboard = [
        [InlineKeyboardButton("🎯 Ver Eventos", callback_data="menu_events")],
        [InlineKeyboardButton("📋 Mi Historial", callback_data="menu_history"),
         InlineKeyboardButton("🏆 Ranking", callback_data="menu_ranking")],
        [InlineKeyboardButton("🎁 Reclamar Premio", callback_data="menu_claim")],
    ]
    await update.message.reply_text(
        f"¡Hola, *{user.first_name}*! 👋\n\n"
        "Bienvenido a *Predisats* — predicciones pagadas con ⚡ Bitcoin.\n\n"
        "Elige un evento, realiza tu predicción con sats y gana parte del bote si aciertas.\n\n"
        "¿Qué quieres hacer?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


@require_user
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "*Comandos disponibles:*\n\n"
        "/start — Menú principal\n"
        "/events — Ver eventos abiertos\n"
        "/history — Mi historial de predicciones\n"
        "/ranking — Top ganadores\n"
        "/claim — Reclamar premio pendiente\n"
        "/help — Esta ayuda",
        parse_mode="Markdown",
    )
