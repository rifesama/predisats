import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, ConversationHandler, CommandHandler,
    CallbackQueryHandler, MessageHandler, filters,
)
from bot.utils.decorators import require_user
from bot.utils.formatters import fmt_event_detail, fmt_sats
from bot.utils.qr import generate_invoice_qr
from services.event_service import get_open_events, get_event_with_options, get_or_create_user
from services.bet_service import place_bet, get_event_pool_stats, get_event_detailed_stats
from config.constants import ConvStates, EventType

logger = logging.getLogger(__name__)

_SPORTS_KEY = "sports_bet"


# ──────────────────────────────────────────────
# Listado de eventos
# ──────────────────────────────────────────────

@require_user
async def events_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _show_events_list(update, context, from_callback=False)


async def menu_events_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await _show_events_list(update, context, from_callback=True)


async def _show_events_list(update: Update, context: ContextTypes.DEFAULT_TYPE, from_callback: bool):
    events = get_open_events()
    if not events:
        text = "😔 No hay eventos abiertos en este momento.\n¡Vuelve pronto!"
        if from_callback:
            await update.callback_query.edit_message_text(text)
        else:
            await update.message.reply_text(text)
        return

    def event_button_label(e):
        if e.event_type == EventType.SPORTS and len(e.options) >= 2:
            return f"⚽️ {e.options[0].title} 🆚 {e.options[1].title}"
        return f"🎯 {e.title}"

    keyboard = [
        [InlineKeyboardButton(event_button_label(e), callback_data=f"event_{e.id}")]
        for e in events
    ]
    text = "🎯 *Eventos abiertos*\n\nElige un evento para predecir👇"
    if from_callback:
        await update.callback_query.edit_message_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )
    else:
        await update.message.reply_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )


# ──────────────────────────────────────────────
# Detalle de evento (ramifica por tipo)
# ──────────────────────────────────────────────

async def event_detail_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    tg_user = query.from_user
    get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)

    event_id = int(query.data.split("_")[1])
    event = get_event_with_options(event_id)

    if not event or event.status != "open":
        await query.edit_message_text("❌ Este evento ya no está disponible.")
        return

    if event.event_type == EventType.SPORTS:
        await _show_sports_event(query, event)
    else:
        await _show_standard_event(query, event)


async def _show_standard_event(query, event):
    keyboard = [
        [InlineKeyboardButton(f"✅ {opt.title}", callback_data=f"bet_option_{event.id}_{opt.id}")]
        for opt in event.options
    ]
    keyboard.append([InlineKeyboardButton("« Volver", callback_data="menu_events")])
    await query.edit_message_text(
        fmt_event_detail(event) + "\n\nSelecciona una opción 👇",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def _show_sports_event(query, event):
    opts = event.options
    team_a = opts[0].title if len(opts) > 0 else "Equipo A"
    team_b = opts[1].title if len(opts) > 1 else "Equipo B"

    stats = get_event_pool_stats(event.id)
    total_pool = stats["total_sats"]
    total_bets = stats["total_bets"]

    inicio_line = f"📅 Inicio: {event.created_at.strftime('%d/%m/%Y %H:%M')}\n"
    cierre_line = f"📅 Cierre: {event.event_date.strftime('%d/%m/%Y %H:%M')}\n" if event.event_date else ""
    desc = f"\n\n{event.description}\n" if event.description else "\n"

    keyboard = [
        [InlineKeyboardButton("⚽ Hacer predicción", callback_data=f"bet_sports_{event.id}")],
        [InlineKeyboardButton("📊 Estadísticas", callback_data=f"user_stats_{event.id}")],
        [InlineKeyboardButton("« Volver", callback_data="menu_events")],
    ]
    text = (
        f"⚽️ *{event.title}*\n\n"
        f"{inicio_line}"
        f"{cierre_line}"
        f"💰 Apuesta: {fmt_sats(event.bet_amount_sats)}"
        f"{desc}\n"
        f"*{team_a}* vs *{team_b}*\n\n"
        f"🏦 Bote total: {fmt_sats(total_pool)} ({total_bets} predicción(es))\n"
        f"💸 Comisión: {event.commission_pct:.0f}%\n\n"
        f"Predice el marcador exacto para ganar 👇"
    )
    await query.edit_message_text(
        text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
    )


# ──────────────────────────────────────────────
# Apuesta STANDARD
# ──────────────────────────────────────────────

async def bet_option_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    parts = query.data.split("_")
    event_id, option_id = int(parts[2]), int(parts[3])

    event = get_event_with_options(event_id)
    if not event or event.status != "open":
        await query.edit_message_text("❌ Este evento ya no está disponible.")
        return

    option = next((o for o in event.options if o.id == option_id), None)
    if not option:
        await query.edit_message_text("❌ Opción inválida.")
        return

    keyboard = [
        [InlineKeyboardButton(
            f"✅ Confirmar — {fmt_sats(event.bet_amount_sats)}",
            callback_data=f"bet_confirm_{event_id}_{option_id}"
        )],
        [InlineKeyboardButton("« Cancelar", callback_data=f"event_{event_id}")],
    ]
    await query.edit_message_text(
        f"🎯 *Confirma tu predicción*\n\n"
        f"Evento: *{event.title}*\n"
        f"Opción: *{option.title}*\n"
        f"Monto: *{fmt_sats(event.bet_amount_sats)}*\n\n"
        f"Se generará una factura Lightning. ¿Confirmas?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def bet_confirm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer("Generando factura...")

    tg_user = query.from_user
    user = get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)

    parts = query.data.split("_")
    event_id, option_id = int(parts[2]), int(parts[3])

    try:
        bet = await place_bet(user.id, event_id, option_id=option_id)
    except ValueError as e:
        await query.edit_message_text(f"❌ {e}")
        return
    except Exception as e:
        logger.error(f"place_bet error: {e}", exc_info=True)
        await query.edit_message_text("❌ Error generando la factura. Intenta de nuevo.")
        return

    event = get_event_with_options(event_id)
    option = next((o for o in event.options if o.id == option_id), None)

    await query.edit_message_text(
        f"⚡ *Factura lista — paga en tu billetera Lightning*\n\n"
        f"Evento: *{event.title}*\n"
        f"Opción: *{option.title}*\n"
        f"Monto: *{fmt_sats(bet.amount_sats)}*",
        parse_mode="Markdown",
    )
    qr_buf = generate_invoice_qr(bet.payment_request)
    await context.bot.send_photo(
        chat_id=query.message.chat_id,
        photo=qr_buf,
        caption=f"```\n{bet.payment_request}\n```\n\n⏳ Expira en 1 hora. El bot confirmará tu pago automáticamente.",
        parse_mode="Markdown",
    )


# ──────────────────────────────────────────────
# Estadísticas de evento (usuario)
# ──────────────────────────────────────────────

async def user_event_stats_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    event_id = int(query.data.split("_")[2])
    event = get_event_with_options(event_id)
    if not event:
        await query.edit_message_text("❌ Evento no disponible.")
        return

    opts = event.options
    team_a = opts[0].title if len(opts) > 0 else "Equipo A"
    team_b = opts[1].title if len(opts) > 1 else "Equipo B"

    stats = get_event_detailed_stats(event_id)
    predictions = stats.get("prediction_counts", [])

    if predictions:
        pred_lines = []
        for pred, count in predictions:
            parts = pred.split("-", 1)
            score_a = parts[0] if parts else "?"
            score_b = parts[1] if len(parts) > 1 else "?"
            pred_lines.append(f"{score_a}-{score_b} : {count} predicción(es)")
        pred_text = "\n".join(pred_lines)
    else:
        pred_text = "Aún no hay predicciones registradas."

    text = (
        f"🎯 *Predicciones por resultado:*\n\n"
        f"*{team_a}* vs *{team_b}*\n\n"
        f"{pred_text}"
    )
    keyboard = [
        [InlineKeyboardButton("⚽️ Hacer predicción", callback_data=f"bet_sports_{event_id}")],
        [InlineKeyboardButton("« Atrás", callback_data=f"event_{event_id}")],
    ]
    await query.edit_message_text(
        text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
    )


# ──────────────────────────────────────────────
# Apuesta SPORTS — ConversationHandler
# ──────────────────────────────────────────────

async def start_sports_bet(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    event_id = int(query.data.split("_")[2])
    event = get_event_with_options(event_id)
    if not event or event.status != "open":
        await query.edit_message_text("❌ Este evento ya no está disponible.")
        return ConversationHandler.END

    tg_user = query.from_user
    get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)

    opts = event.options
    team_a = opts[0].title if opts else "Equipo A"
    team_b = opts[1].title if len(opts) > 1 else "Equipo B"

    context.user_data[_SPORTS_KEY] = {
        "event_id": event_id,
        "team_a": team_a,
        "team_b": team_b,
    }

    await query.edit_message_text(
        f"⚽️ *{event.title}*\n\n"
        f"🆚 *{team_a}* vs *{team_b}*\n\n"
        f"/exit para salir del asistente.\n\n"
        f"Paso 1/2 — ¿Cuántos goles mete *{team_a}*?\n"
        f"Ingresa un número del 0 al 21 👇",
        parse_mode="Markdown",
    )
    return ConvStates.SCORE_TEAM_A


async def receive_score_a(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    data = context.user_data.get(_SPORTS_KEY)
    if not data:
        await update.message.reply_text("❌ Sesión expirada. Vuelve a seleccionar el evento.")
        return ConversationHandler.END

    try:
        score = int(update.message.text.strip())
        if not 0 <= score <= 21:
            raise ValueError
    except ValueError:
        await update.message.reply_text("❌ Ingresa un número entero entre 0 y 21:")
        return ConvStates.SCORE_TEAM_A

    data["score_a"] = score
    await update.message.reply_text(
        f"✅ *{data['team_a']}*: {score} gol(es)\n\n"
        f"/exit para salir del asistente.\n\n"
        f"Paso 2/2 — ¿Cuántos goles mete *{data['team_b']}*?\n"
        f"Ingresa un número del 0 al 21 👇",
        parse_mode="Markdown",
    )
    return ConvStates.SCORE_TEAM_B


async def receive_score_b(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    data = context.user_data.get(_SPORTS_KEY)
    if not data:
        await update.message.reply_text("❌ Sesión expirada.")
        return ConversationHandler.END

    try:
        score = int(update.message.text.strip())
        if not 0 <= score <= 21:
            raise ValueError
    except ValueError:
        await update.message.reply_text("❌ Ingresa un número entero entre 0 y 21:")
        return ConvStates.SCORE_TEAM_B

    data["score_b"] = score
    prediction = f"{data['score_a']}-{score}"

    event = get_event_with_options(data["event_id"])

    keyboard = [
        [InlineKeyboardButton(
            f"✅ Confirmar — {fmt_sats(event.bet_amount_sats)}",
            callback_data="sports_confirm"
        )],
        [InlineKeyboardButton("« Cambiar predicción", callback_data=f"bet_sports_{data['event_id']}")],
    ]
    await update.message.reply_text(
        f"⚽️ *Tu predicción:*\n\n"
        f"*{data['team_a']}:* {data['score_a']}\n\n"
        f"*{data['team_b']}:* {score}\n\n"
        f"*Monto:* {fmt_sats(event.bet_amount_sats)}\n\n"
        f"¿Confirmas y generas la factura Lightning?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )
    return ConvStates.SPORTS_CONFIRM


async def sports_confirm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer("Generando factura...")

    data = context.user_data.get(_SPORTS_KEY)
    if not data:
        await query.edit_message_text("❌ Sesión expirada. Vuelve a seleccionar el evento.")
        return ConversationHandler.END

    tg_user = query.from_user
    user = get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)

    prediction = f"{data['score_a']}-{data['score_b']}"

    try:
        bet = await place_bet(user.id, data["event_id"], option_id=None, prediction=prediction)
    except ValueError as e:
        await query.edit_message_text(f"❌ {e}")
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"place_sports_bet error: {e}", exc_info=True)
        await query.edit_message_text("❌ Error generando la factura. Intenta de nuevo.")
        return ConversationHandler.END

    event = get_event_with_options(data["event_id"])
    team_a = data["team_a"]
    team_b = data["team_b"]
    score_a = data["score_a"]
    score_b = data["score_b"]
    context.user_data.pop(_SPORTS_KEY, None)

    await query.edit_message_text(
        f"⚡ *Factura lista — paga en tu billetera Lightning*\n\n"
        f"Evento: *{event.title}*\n"
        f"Predicción: *{team_a} {score_a} — {score_b} {team_b}*\n"
        f"Monto: *{fmt_sats(bet.amount_sats)}*",
        parse_mode="Markdown",
    )
    qr_buf = generate_invoice_qr(bet.payment_request)
    await context.bot.send_photo(
        chat_id=query.message.chat_id,
        photo=qr_buf,
        caption=f"```\n{bet.payment_request}\n```\n\n⏳ Expira en 1 hora. El bot confirmará tu pago automáticamente.",
        parse_mode="Markdown",
    )
    return ConversationHandler.END


async def sports_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_SPORTS_KEY, None)
    await update.message.reply_text("❌ Predicción cancelada.")
    return ConversationHandler.END


def build_sports_bet_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(start_sports_bet, pattern=r"^bet_sports_\d+$"),
        ],
        states={
            ConvStates.SCORE_TEAM_A: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_score_a),
            ],
            ConvStates.SCORE_TEAM_B: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_score_b),
            ],
            ConvStates.SPORTS_CONFIRM: [
                CallbackQueryHandler(sports_confirm_callback, pattern="^sports_confirm$"),
            ],
        },
        fallbacks=[
            CommandHandler("exit", sports_cancel_callback),
            CommandHandler("cancel", sports_cancel_callback),
        ],
        allow_reentry=True,
    )
