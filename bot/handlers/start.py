from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import ContextTypes
from bot.utils.decorators import require_user

MAIN_MENU_KEYBOARD = ReplyKeyboardMarkup(
    [
        [KeyboardButton("🏦 Eventos"), KeyboardButton("👤 Mis predicciones")],
        [KeyboardButton("📋 Ranking"), KeyboardButton("📊 Reclamar")],
    ],
    resize_keyboard=True,
)


@require_user
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await update.message.reply_text(
        f"¡Hola, *{user.first_name}*! 👋\n\n"
        "Bienvenido a *Predisats* — predicciones pagadas con ⚡ Bitcoin.\n\n"
        "Elige un evento, realiza tu predicción con sats y gana parte del bote si aciertas.",
        reply_markup=MAIN_MENU_KEYBOARD,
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
