import logging
from datetime import datetime
from typing import List

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, ConversationHandler, CommandHandler,
    MessageHandler, CallbackQueryHandler, filters,
)
from bot.utils.decorators import require_admin
from bot.utils.formatters import fmt_sats
from services.event_service import create_event, get_or_create_user
from config.constants import ConvStates, EventType
from config.settings import settings

logger = logging.getLogger(__name__)

_KEY = "new_event"


# ──────────────────────────────────────────────
# Paso 0: tipo de evento
# ──────────────────────────────────────────────

@require_admin
async def new_event_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data[_KEY] = {"options": []}
    keyboard = [
        [InlineKeyboardButton("⚽ Deportes", callback_data="event_type_sports")],
        [InlineKeyboardButton("🎯 Otros", callback_data="event_type_other")],
    ]
    await update.message.reply_text(
        "🆕 *Crear nuevo evento*\n\n¿Qué tipo de evento es?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )
    return ConvStates.EVENT_TYPE


async def receive_event_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    event_type = query.data.split("_")[2]  # "sports" o "other"
    context.user_data[_KEY]["event_type"] = EventType.SPORTS if event_type == "sports" else EventType.STANDARD
    await query.edit_message_text(
        "📝 Paso 1 — Envía el *título* del evento:\n\n"
        "_Ejemplo: Final Champions League 2025_\n\n"
        "Usa /cancel para cancelar.",
        parse_mode="Markdown",
    )
    return ConvStates.TITLE


# ──────────────────────────────────────────────
# Pasos comunes: título, descripción, monto, comisión
# ──────────────────────────────────────────────

async def receive_title(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    title = update.message.text.strip()
    if len(title) < 3 or len(title) > 200:
        await update.message.reply_text("❌ El título debe tener entre 3 y 200 caracteres. Intenta de nuevo:")
        return ConvStates.TITLE
    context.user_data[_KEY]["title"] = title
    await update.message.reply_text(
        "✅ Título guardado.\n\n"
        "Paso 2 — Envía una *descripción* del evento (opcional).\n"
        "Escribe `/skip` para omitirla.",
        parse_mode="Markdown",
    )
    return ConvStates.DESCRIPTION


async def receive_description(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    context.user_data[_KEY]["description"] = None if text.lower() == "/skip" else text
    await update.message.reply_text(
        "✅ Descripción guardada.\n\n"
        "Paso 3 — ¿Cuándo se realizará el evento?\n\n"
        "Envía la fecha y hora en formato *DD/MM/YYYY HH:MM*\n"
        "_Ejemplo: 15/06/2026 18:30_\n\n"
        "Escribe `/skip` para omitirla.",
        parse_mode="Markdown",
    )
    return ConvStates.EVENT_DATE


async def receive_event_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text.lower() == "/skip":
        context.user_data[_KEY]["event_date"] = None
    else:
        try:
            event_date = datetime.strptime(text, "%d/%m/%Y %H:%M")
            context.user_data[_KEY]["event_date"] = event_date
        except ValueError:
            await update.message.reply_text(
                "❌ Formato inválido. Usa *DD/MM/YYYY HH:MM*\n"
                "_Ejemplo: 15/06/2026 18:30_\n\nIntenta de nuevo:",
                parse_mode="Markdown",
            )
            return ConvStates.EVENT_DATE

    await update.message.reply_text(
        "✅ Fecha guardada.\n\n"
        "Paso 4 — ¿Cuántos *sats* cuesta apostar?\n\n"
        "_Ejemplo: 1000_",
        parse_mode="Markdown",
    )
    return ConvStates.BET_AMOUNT


async def receive_bet_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        amount = int(update.message.text.strip().replace(",", "").replace(".", ""))
        if amount < 1:
            raise ValueError
    except ValueError:
        await update.message.reply_text("❌ Ingresa un número entero positivo de sats:")
        return ConvStates.BET_AMOUNT
    context.user_data[_KEY]["bet_amount_sats"] = amount
    default = settings.DEFAULT_COMMISSION_PCT
    await update.message.reply_text(
        f"✅ Apuesta: {fmt_sats(amount)}.\n\n"
        f"Paso 4 — *Comisión* del bote (%).\n"
        f"Por defecto: {default:.0f}%\n\n"
        f"Envía un número (ej: `5`) o `/skip` para usar el valor por defecto.",
        parse_mode="Markdown",
    )
    return ConvStates.COMMISSION


async def receive_commission(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text.lower() == "/skip":
        commission = settings.DEFAULT_COMMISSION_PCT
    else:
        try:
            commission = float(text.replace(",", "."))
            if not 0 <= commission <= 50:
                raise ValueError
        except ValueError:
            await update.message.reply_text("❌ Ingresa un número entre 0 y 50:")
            return ConvStates.COMMISSION
    context.user_data[_KEY]["commission_pct"] = commission

    event_type = context.user_data[_KEY].get("event_type", EventType.STANDARD)

    if event_type == EventType.SPORTS:
        await update.message.reply_text(
            f"✅ Comisión: {commission:.1f}%.\n\n"
            "Paso 5 — Envía el nombre del *Equipo A*:\n\n"
            "_Ejemplo: Barcelona_",
            parse_mode="Markdown",
        )
        return ConvStates.TEAM_A_NAME
    else:
        await update.message.reply_text(
            f"✅ Comisión: {commission:.1f}%.\n\n"
            "Paso 5 — Agrega las *opciones* del evento, una por mensaje.\n"
            "Cuando termines, escribe `/done`.\n\n"
            "_Ejemplo: Real Madrid / Barcelona_",
            parse_mode="Markdown",
        )
        return ConvStates.ADD_OPTION


# ──────────────────────────────────────────────
# Opciones para eventos STANDARD
# ──────────────────────────────────────────────

async def receive_option(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    option_title = update.message.text.strip()
    options: List[str] = context.user_data[_KEY].setdefault("options", [])

    if option_title.lower() == "/done":
        if len(options) < 2:
            await update.message.reply_text("❌ Debes agregar al menos 2 opciones. Sigue enviando:")
            return ConvStates.ADD_OPTION
        return await _confirm_event(update, context)

    if len(option_title) < 1 or len(option_title) > 100:
        await update.message.reply_text("❌ La opción debe tener entre 1 y 100 caracteres:")
        return ConvStates.ADD_OPTION

    if option_title in options:
        await update.message.reply_text("❌ Ya agregaste esa opción. Ingresa una diferente:")
        return ConvStates.ADD_OPTION

    options.append(option_title)
    await update.message.reply_text(
        f"✅ Opción *{option_title}* agregada. ({len(options)} en total)\n\n"
        f"Envía otra opción o `/done` para terminar.",
        parse_mode="Markdown",
    )
    return ConvStates.ADD_OPTION


# ──────────────────────────────────────────────
# Equipos para eventos SPORTS
# ──────────────────────────────────────────────

async def receive_team_a(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    name = update.message.text.strip()
    if len(name) < 1 or len(name) > 60:
        await update.message.reply_text("❌ El nombre debe tener entre 1 y 60 caracteres:")
        return ConvStates.TEAM_A_NAME
    context.user_data[_KEY]["options"] = [name]
    await update.message.reply_text(
        f"✅ Equipo A: *{name}*\n\n"
        "Paso 6 — Envía el nombre del *Equipo B*:\n\n"
        "_Ejemplo: Real Madrid_",
        parse_mode="Markdown",
    )
    return ConvStates.TEAM_B_NAME


async def receive_team_b(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    name = update.message.text.strip()
    if len(name) < 1 or len(name) > 60:
        await update.message.reply_text("❌ El nombre debe tener entre 1 y 60 caracteres:")
        return ConvStates.TEAM_B_NAME
    context.user_data[_KEY]["options"].append(name)
    return await _confirm_event(update, context)


# ──────────────────────────────────────────────
# Confirmación y creación
# ──────────────────────────────────────────────

async def _confirm_event(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    data = context.user_data[_KEY]
    event_type = data.get("event_type", EventType.STANDARD)
    options = data["options"]

    if event_type == EventType.SPORTS:
        options_label = f"⚽ Deporte — {options[0]} vs {options[1]}"
    else:
        options_label = "Opciones:\n" + "\n".join(f"  • {o}" for o in options)

    keyboard = [
        [InlineKeyboardButton("✅ Crear evento", callback_data="new_event_confirm")],
        [InlineKeyboardButton("❌ Cancelar", callback_data="new_event_cancel")],
    ]
    type_label = "⚽ Deportes" if event_type == EventType.SPORTS else "🎯 Otros"
    event_date = data.get("event_date")
    date_str = event_date.strftime("%d/%m/%Y %H:%M") if event_date else "—"
    await update.message.reply_text(
        f"📋 *Resumen del evento:*\n\n"
        f"Tipo: {type_label}\n"
        f"Título: *{data['title']}*\n"
        f"Descripción: {data.get('description') or '—'}\n"
        f"📅 Fecha: *{date_str}*\n"
        f"Apuesta: *{fmt_sats(data['bet_amount_sats'])}*\n"
        f"Comisión: *{data['commission_pct']:.1f}%*\n\n"
        f"{options_label}\n\n"
        f"¿Confirmas?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )
    return ConvStates.CONFIRM_EVENT


async def confirm_event_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "new_event_cancel":
        context.user_data.pop(_KEY, None)
        await query.edit_message_text("❌ Creación de evento cancelada.")
        return ConversationHandler.END

    data = context.user_data.get(_KEY)
    if not data:
        await query.edit_message_text("❌ Sesión expirada. Usa /newevent para empezar de nuevo.")
        return ConversationHandler.END

    tg_user = query.from_user
    user = get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)

    try:
        event = create_event(
            creator_id=user.id,
            title=data["title"],
            description=data.get("description"),
            bet_amount_sats=data["bet_amount_sats"],
            commission_pct=data["commission_pct"],
            option_titles=data["options"],
            event_type=data.get("event_type", EventType.STANDARD),
            event_date=data.get("event_date"),
        )
    except Exception as e:
        logger.error(f"create_event error: {e}", exc_info=True)
        await query.edit_message_text(f"❌ Error creando el evento: {e}")
        return ConversationHandler.END

    num_options = len(data["options"])
    type_label = "⚽ Deportes" if data.get("event_type") == EventType.SPORTS else "🎯 Otros"
    context.user_data.pop(_KEY, None)
    await query.edit_message_text(
        f"✅ *Evento creado exitosamente!*\n\n"
        f"ID: `{event.id}`\n"
        f"Tipo: {type_label}\n"
        f"Título: *{event.title}*\n"
        f"Opciones: {num_options}\n\n"
        f"El evento ya está abierto para apuestas.",
        parse_mode="Markdown",
    )
    return ConversationHandler.END


async def cancel_wizard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_KEY, None)
    if update.message:
        await update.message.reply_text("❌ Creación de evento cancelada.")
    elif update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text("❌ Creación de evento cancelada.")
    return ConversationHandler.END


def build_create_event_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[CommandHandler("newevent", new_event_command)],
        states={
            ConvStates.EVENT_TYPE: [
                CallbackQueryHandler(receive_event_type, pattern="^event_type_(sports|other)$"),
            ],
            ConvStates.TITLE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_title),
            ],
            ConvStates.DESCRIPTION: [
                MessageHandler(filters.TEXT, receive_description),
            ],
            ConvStates.EVENT_DATE: [
                MessageHandler(filters.TEXT, receive_event_date),
            ],
            ConvStates.BET_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_bet_amount),
            ],
            ConvStates.COMMISSION: [
                MessageHandler(filters.TEXT, receive_commission),
            ],
            # Standard: opciones libres
            ConvStates.ADD_OPTION: [
                MessageHandler(filters.TEXT, receive_option),
            ],
            # Sports: dos equipos
            ConvStates.TEAM_A_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_team_a),
            ],
            ConvStates.TEAM_B_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_team_b),
            ],
            ConvStates.CONFIRM_EVENT: [
                CallbackQueryHandler(confirm_event_callback, pattern="^new_event_(confirm|cancel)$"),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_wizard)],
        allow_reentry=True,
    )
