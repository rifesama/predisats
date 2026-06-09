import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, ConversationHandler, CommandHandler,
    CallbackQueryHandler, MessageHandler, filters,
)
from bot.utils.decorators import require_admin
from bot.utils.formatters import fmt_sats, fmt_event_summary
from services.event_service import get_events_by_status, get_event_with_options, close_event, cancel_event
from services.payout_service import resolve_event, resolve_sports_event, refund_event_bets
from services.bet_service import get_event_detailed_stats
from config.constants import EventStatus, EventType, ConvStates

logger = logging.getLogger(__name__)

_SCORE_KEY = "admin_score"


# ──────────────────────────────────────────────
# /adminevents — panel general
# ──────────────────────────────────────────────

@require_admin
async def admin_events_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🟢 Ver eventos abiertos", callback_data="admin_list_open")],
        [InlineKeyboardButton("🔒 Cerrar evento", callback_data="admin_list_close")],
        [InlineKeyboardButton("🏆 Definir resultado", callback_data="admin_list_result")],
        [InlineKeyboardButton("❌ Cancelar evento", callback_data="admin_list_cancel")],
        [InlineKeyboardButton("📊 Estadísticas", callback_data="admin_list_stats")],
    ]
    await update.message.reply_text(
        "🛠 *Panel de administración*\n\n¿Qué quieres hacer?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


# ──────────────────────────────────────────────
# Listar eventos por status
# ──────────────────────────────────────────────

async def admin_list_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    action = query.data.split("_")[2]

    action_labels = {
        "open": "Eventos abiertos",
        "close": "Selecciona evento para cerrar",
        "result": "Selecciona evento para definir resultado",
        "cancel": "Selecciona evento para cancelar",
    }
    cb_prefix = {
        "open": "admin_view",
        "close": "admin_close",
        "result": "admin_result",
        "cancel": "admin_cancel_ev",
    }

    if action == "cancel":
        from models.base import SessionLocal
        from models.event import Event
        db = SessionLocal()
        events = db.query(Event).filter(
            Event.status.in_([EventStatus.OPEN, EventStatus.CLOSED])
        ).order_by(Event.created_at.desc()).all()
        db.close()
    else:
        status_map = {
            "open": EventStatus.OPEN,
            "close": EventStatus.OPEN,
            "result": EventStatus.CLOSED,
        }
        events = get_events_by_status(status_map[action])

    if not events:
        await query.edit_message_text("😔 No hay eventos en esa categoría.")
        return

    def event_label(e):
        icon = "⚽" if e.event_type == EventType.SPORTS else "🎯"
        return f"{icon} {e.title} (#{e.id})"

    keyboard = [
        [InlineKeyboardButton(event_label(e), callback_data=f"{cb_prefix[action]}_{e.id}")]
        for e in events
    ]
    keyboard.append([InlineKeyboardButton("« Atrás", callback_data="admin_panel")])
    await query.edit_message_text(
        f"📋 *{action_labels[action]}:*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def admin_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("🟢 Ver eventos abiertos", callback_data="admin_list_open")],
        [InlineKeyboardButton("🔒 Cerrar evento", callback_data="admin_list_close")],
        [InlineKeyboardButton("🏆 Definir resultado", callback_data="admin_list_result")],
        [InlineKeyboardButton("❌ Cancelar evento", callback_data="admin_list_cancel")],
        [InlineKeyboardButton("📊 Estadísticas", callback_data="admin_list_stats")],
    ]
    await query.edit_message_text(
        "🛠 *Panel de administración*\n\n¿Qué quieres hacer?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


# ──────────────────────────────────────────────
# Ver detalle de evento
# ──────────────────────────────────────────────

async def admin_view_event_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    event_id = int(query.data.split("_")[2])
    event = get_event_with_options(event_id)
    if not event:
        await query.edit_message_text("❌ Evento no encontrado.")
        return

    from models.base import SessionLocal
    from models.bet import Bet
    from config.constants import BetStatus
    db = SessionLocal()
    paid_count = db.query(Bet).filter(
        Bet.event_id == event_id, Bet.status == BetStatus.PAID
    ).count()
    db.close()

    total_pool = sum(o.total_sats for o in event.options)
    lines = [fmt_event_summary(event), f"\n📊 Apuestas activas: {paid_count}", f"🏦 Bote: {fmt_sats(total_pool)}\n"]
    for opt in event.options:
        lines.append(f"  • {opt.title}: {opt.total_bets_count} apuesta(s) | {fmt_sats(opt.total_sats)}")

    keyboard = [[InlineKeyboardButton("« Atrás", callback_data="admin_list_open")]]
    await query.edit_message_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


# ──────────────────────────────────────────────
# Cerrar evento
# ──────────────────────────────────────────────

async def admin_close_event_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    event_id = int(query.data.split("_")[2])
    event = get_event_with_options(event_id)
    keyboard = [
        [InlineKeyboardButton("✅ Sí, cerrar", callback_data=f"admin_close_confirm_{event_id}")],
        [InlineKeyboardButton("« Cancelar", callback_data="admin_list_close")],
    ]
    await query.edit_message_text(
        f"🔒 ¿Cerrar el evento *{event.title}*?\n\nYa no se aceptarán nuevas apuestas.",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def admin_close_confirm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    event_id = int(query.data.split("_")[3])
    try:
        event = close_event(event_id)
        await query.edit_message_text(
            f"✅ Evento *{event.title}* cerrado.\n\nYa puedes definir el resultado con /adminevents.",
            parse_mode="Markdown",
        )
    except ValueError as e:
        await query.edit_message_text(f"❌ {e}")


# ──────────────────────────────────────────────
# Definir resultado — ramifica por tipo de evento
# ──────────────────────────────────────────────

async def admin_result_event_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    event_id = int(query.data.split("_")[2])
    event = get_event_with_options(event_id)
    if not event:
        await query.edit_message_text("❌ Evento no encontrado.")
        return

    if event.event_type == EventType.SPORTS:
        # Deportes: pedir marcador por texto
        opts = event.options
        team_a = opts[0].title if opts else "Equipo A"
        team_b = opts[1].title if len(opts) > 1 else "Equipo B"
        context.user_data[_SCORE_KEY] = {"event_id": event_id, "team_a": team_a, "team_b": team_b}
        keyboard = [[InlineKeyboardButton("« Cancelar", callback_data="admin_score_cancel")]]
        await query.edit_message_text(
            f"⚽ *{event.title}*\n\n"
            f"🆚 {team_a} vs {team_b}\n\n"
            f"Ingresa el marcador final en formato *A-B*\n"
            f"_Ejemplo: 3-1_",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
        )
        return ConvStates.ENTER_FINAL_SCORE
    else:
        # Standard: seleccionar opción ganadora
        keyboard = [
            [InlineKeyboardButton(opt.title, callback_data=f"admin_setwinner_{event_id}_{opt.id}")]
            for opt in event.options
        ]
        keyboard.append([InlineKeyboardButton("« Cancelar", callback_data="admin_list_result")])
        await query.edit_message_text(
            f"🏆 *{event.title}*\n\nSelecciona la opción ganadora:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
        )


# ──────────────────────────────────────────────
# Resultado STANDARD
# ──────────────────────────────────────────────

async def admin_setwinner_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    parts = query.data.split("_")
    event_id, option_id = int(parts[2]), int(parts[3])
    event = get_event_with_options(event_id)
    option = next((o for o in event.options if o.id == option_id), None)

    keyboard = [
        [InlineKeyboardButton(
            f"✅ Confirmar: {option.title}",
            callback_data=f"admin_setwinner_confirm_{event_id}_{option_id}"
        )],
        [InlineKeyboardButton("« Cambiar opción", callback_data=f"admin_result_{event_id}")],
    ]
    await query.edit_message_text(
        f"¿Confirmas que *{option.title}* es la opción ganadora del evento *{event.title}*?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def admin_setwinner_confirm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer("Resolviendo...")

    parts = query.data.split("_")
    event_id, option_id = int(parts[3]), int(parts[4])

    try:
        summary = resolve_event(event_id, option_id)
    except ValueError as e:
        await query.edit_message_text(f"❌ {e}")
        return
    except Exception as e:
        logger.error(f"resolve_event error: {e}", exc_info=True)
        await query.edit_message_text("❌ Error resolviendo el evento.")
        return

    await _notify_and_report(context, query, summary, score_label=summary["winning_option"])


# ──────────────────────────────────────────────
# Resultado SPORTS — ConversationHandler
# ──────────────────────────────────────────────

async def receive_final_score(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    data = context.user_data.get(_SCORE_KEY)
    if not data:
        await update.message.reply_text("❌ Sesión expirada. Usa /adminevents de nuevo.")
        return ConversationHandler.END

    text = update.message.text.strip()
    parts = text.split("-")
    try:
        if len(parts) != 2:
            raise ValueError
        score_a, score_b = int(parts[0]), int(parts[1])
        if not (0 <= score_a <= 21 and 0 <= score_b <= 21):
            raise ValueError
    except ValueError:
        await update.message.reply_text(
            "❌ Formato inválido. Usa el formato *A-B* con números del 0 al 21.\n"
            "_Ejemplo: 3-1_\n\nIntenta de nuevo:",
            parse_mode="Markdown",
        )
        return ConvStates.ENTER_FINAL_SCORE

    data["score_a"] = score_a
    data["score_b"] = score_b

    keyboard = [
        [InlineKeyboardButton(
            f"✅ Confirmar: {data['team_a']} {score_a} — {score_b} {data['team_b']}",
            callback_data=f"admin_sports_confirm_{data['event_id']}_{score_a}_{score_b}"
        )],
        [InlineKeyboardButton("« Cambiar marcador", callback_data="admin_score_cancel")],
    ]
    await update.message.reply_text(
        f"¿Confirmas el marcador final?\n\n"
        f"*{data['team_a']} {score_a} — {score_b} {data['team_b']}*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )
    return ConvStates.CONFIRM_SPORTS_RESULT


async def confirm_sports_result_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer("Resolviendo...")

    parts = query.data.split("_")
    event_id, score_a, score_b = int(parts[3]), int(parts[4]), int(parts[5])

    try:
        summary = resolve_sports_event(event_id, score_a, score_b)
    except ValueError as e:
        await query.edit_message_text(f"❌ {e}")
        return ConversationHandler.END
    except Exception as e:
        logger.error(f"resolve_sports_event error: {e}", exc_info=True)
        await query.edit_message_text("❌ Error resolviendo el evento.")
        return ConversationHandler.END

    context.user_data.pop(_SCORE_KEY, None)
    await _notify_and_report(context, query, summary, score_label=summary["actual_score"])
    return ConversationHandler.END


async def admin_score_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_SCORE_KEY, None)
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text("❌ Resolución cancelada.")
    else:
        await update.message.reply_text("❌ Resolución cancelada.")
    return ConversationHandler.END


async def _notify_and_report(context, query, summary: dict, score_label: str):
    is_sports = "team_a" in summary
    team_a = summary.get("team_a", "")
    team_b = summary.get("team_b", "")
    score_a = summary.get("score_a")
    score_b = summary.get("score_b")
    event_title = summary.get("event_title", "")

    for notif in summary.get("winner_notifications", []):
        try:
            if is_sports:
                pred = notif.get("prediction", "")
                pa, pb = pred.split("-", 1) if "-" in pred else (pred, "")
                pred_display = f"{team_a} {pa} | {team_b} {pb}"
                winner_text = (
                    f"🎉 *¡Ganaste!*\n\n"
                    f"🎯 Resultado: *{pred_display}*\n"
                    f"💰 Premio: *{fmt_sats(notif['payout_sats'])}*\n\n"
                    f"Usa /claim para cobrar tu premio."
                )
            else:
                winner_text = (
                    f"🎉 *¡Ganaste!*\n\n"
                    f"Resultado: *{score_label}*\n"
                    f"Premio: *{fmt_sats(notif['payout_sats'])}*\n\n"
                    f"Usa /claim para cobrar tu premio."
                )
            await context.bot.send_message(
                chat_id=notif["telegram_id"],
                text=winner_text,
                parse_mode="Markdown",
            )
        except Exception as e:
            logger.warning(f"Could not notify winner {notif['telegram_id']}: {e}")

    pool_msg = "\n\n⚠️ *Nadie acertó. El bote va a la casa.*" if summary.get("pool_to_house") else ""

    if is_sports:
        result_line = f"*{team_a} {score_a} | {team_b} {score_b}*"
        header = f"✅ *Evento resuelto*\n\n*{event_title}*\n\n*Resultado:*\n{result_line}\n\n"
    else:
        header = f"✅ *Evento resuelto*\n\n*Resultado: {score_label}*\n\n"

    stats = (
        f"Total de apuestas: {summary['total_bets']}\n"
        f"Bote total: {fmt_sats(summary['total_pool'])}\n"
        f"Comisión: {fmt_sats(summary['commission'])}\n"
        f"Bote neto: {fmt_sats(summary['prize_pool'])}\n"
        f"Total Ganadores: {summary['winners']}"
    )

    winners_detail = ""
    if summary.get("winner_notifications"):
        lines = []
        for notif in summary["winner_notifications"]:
            uname = f"@{notif['username']}" if notif.get("username") else notif.get("first_name") or "Usuario"
            if is_sports:
                pred = notif.get("prediction", "")
                pa, pb = pred.split("-", 1) if "-" in pred else (pred, "")
                pred_display = f"{team_a} {pa} | {team_b} {pb}"
                lines.append(
                    f"\n👤 *{uname}* (ID: `{notif['telegram_id']}`)\n"
                    f"💰 {fmt_sats(notif['payout_sats'])} a pagar\n"
                    f"🎯 {pred_display}"
                )
            else:
                lines.append(
                    f"\n👤 *{uname}* (ID: `{notif['telegram_id']}`)\n"
                    f"✅ Opción: {notif.get('option_title', '')}\n"
                    f"💰 {fmt_sats(notif['payout_sats'])} a pagar"
                )
        winners_detail = "\n" + "\n".join(lines)

    await query.edit_message_text(
        header + stats + winners_detail + pool_msg,
        parse_mode="Markdown",
    )


def build_admin_sports_resolve_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(admin_result_event_callback, pattern=r"^admin_result_\d+$"),
        ],
        states={
            ConvStates.ENTER_FINAL_SCORE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_final_score),
                CallbackQueryHandler(admin_score_cancel, pattern="^admin_score_cancel$"),
            ],
            ConvStates.CONFIRM_SPORTS_RESULT: [
                CallbackQueryHandler(
                    confirm_sports_result_callback,
                    pattern=r"^admin_sports_confirm_\d+_\d+_\d+$"
                ),
                CallbackQueryHandler(admin_score_cancel, pattern="^admin_score_cancel$"),
            ],
        },
        fallbacks=[CommandHandler("cancel", admin_score_cancel)],
        allow_reentry=True,
    )


# ──────────────────────────────────────────────
# Estadísticas de evento
# ──────────────────────────────────────────────

async def admin_list_stats_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    keyboard = [
        [InlineKeyboardButton("🟢 Eventos abiertos", callback_data="admin_stats_status_open")],
        [InlineKeyboardButton("🔒 Eventos cerrados", callback_data="admin_stats_status_closed")],
        [InlineKeyboardButton("✅ Eventos resueltos", callback_data="admin_stats_status_resolved")],
        [InlineKeyboardButton("❌ Eventos cancelados", callback_data="admin_stats_status_cancelled")],
        [InlineKeyboardButton("« Atrás", callback_data="admin_panel")],
    ]
    await query.edit_message_text(
        "📊 *Estadísticas — selecciona un estado:*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def admin_stats_status_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    status = query.data.split("_")[3]

    from models.base import SessionLocal
    from models.event import Event

    db = SessionLocal()
    events = db.query(Event).filter(Event.status == status).order_by(Event.created_at.desc()).all()
    db.close()

    status_label = {
        "open": "🟢 Eventos abiertos",
        "closed": "🔒 Eventos cerrados",
        "resolved": "✅ Eventos resueltos",
        "cancelled": "❌ Eventos cancelados",
    }.get(status, status)

    if not events:
        keyboard = [[InlineKeyboardButton("« Atrás", callback_data="admin_list_stats")]]
        await query.edit_message_text(
            f"😔 No hay eventos en *{status_label}*.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown",
        )
        return

    keyboard = [
        [InlineKeyboardButton(
            f"{'⚽' if e.event_type == EventType.SPORTS else '🎯'} {e.title} (#{e.id})",
            callback_data=f"admin_stats_{e.id}",
        )]
        for e in events
    ]
    keyboard.append([InlineKeyboardButton("« Atrás", callback_data="admin_list_stats")])
    await query.edit_message_text(
        f"📊 *{status_label} — selecciona un evento:*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def admin_stats_event_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    event_id = int(query.data.split("_")[2])
    event = get_event_with_options(event_id)
    if not event:
        await query.edit_message_text("❌ Evento no encontrado.")
        return

    stats = get_event_detailed_stats(event_id)
    total_sats = stats["total_sats"]
    commission = int(total_sats * event.commission_pct / 100)
    prize_pool = total_sats - commission
    date_src = event.event_date if event.event_date else event.created_at
    date_str = date_src.strftime("%-d/%-m/%Y a las %H:%M:%S")
    back_kb = [[InlineKeyboardButton("« Atrás", callback_data="admin_list_stats")]]

    if event.event_type == EventType.SPORTS:
        opts = event.options
        team_a = opts[0].title if opts else "Equipo A"
        team_b = opts[1].title if len(opts) > 1 else "Equipo B"

        if stats["prediction_counts"]:
            pred_lines = "\n".join(
                f"*{score}* : {count} predicción(es)"
                for score, count in stats["prediction_counts"]
            )
        else:
            pred_lines = "_Sin predicciones aún_"

        msg1 = (
            f"📊 *Estadísticas — {event.title}*\n\n"
            f"📅 Fecha: {date_str}\n\n"
            f"💰 Precio: {fmt_sats(event.bet_amount_sats)}\n"
            f"💼 Comisión admin: {event.commission_pct:.0f}%\n\n"
            f"✅ Predicciones: {stats['total_bets']}\n"
            f"💵 Recaudado: {fmt_sats(total_sats)}\n\n"
            f"🏆 *Premio total: {fmt_sats(total_sats)}*\n"
            f"└ Para ganador/bote: {fmt_sats(prize_pool)} ({100 - event.commission_pct:.0f}%)\n"
            f"└ Comisión admin: {fmt_sats(commission)} ({event.commission_pct:.0f}%)\n\n"
            f"🎯 *Predicciones por resultado:*\n\n"
            f"*{team_a} vs {team_b}*\n\n"
            f"{pred_lines}"
        )
        await query.edit_message_text(msg1, reply_markup=InlineKeyboardMarkup(back_kb), parse_mode="Markdown")

        if stats["detailed"]:
            lines = []
            for entry in stats["detailed"]:
                uname = f"@{entry['username']}" if entry["username"] else entry["first_name"] or "Usuario"
                date = entry["paid_at"].strftime("%-d/%-m/%Y, %-I:%M:%S %p") if entry["paid_at"] else "—"
                pred = entry["prediction"] or ""
                if "-" in pred:
                    pa, pb = pred.split("-", 1)
                    pred_display = f"{team_a} {pa} | {team_b} {pb}"
                else:
                    pred_display = pred
                lines.append(
                    f"👤 *{uname}* (ID: `{entry['telegram_id']}`)\n"
                    f"📅 {date}\n"
                    f"💰 {fmt_sats(entry['amount_sats'])}\n"
                    f"🎯 {pred_display}"
                )
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text="📋 *Compras detalladas:*\n\n" + "\n\n".join(lines),
                parse_mode="Markdown",
            )
    else:
        # Evento estándar
        option_map = {o.id: o.title for o in event.options}
        if stats["option_counts"]:
            opt_lines = "\n".join(
                f"• *{option_map.get(oid, f'Opción {oid}')}*: {cnt} apuesta(s)"
                for oid, cnt in stats["option_counts"].items()
            )
        else:
            opt_lines = "_Sin apuestas aún_"

        msg = (
            f"📊 *Estadísticas — {event.title}*\n\n"
            f"📅 Fecha: {date_str}\n\n"
            f"💰 Precio: {fmt_sats(event.bet_amount_sats)}\n"
            f"💼 Comisión admin: {event.commission_pct:.0f}%\n\n"
            f"✅ Apuestas: {stats['total_bets']}\n"
            f"💵 Recaudado: {fmt_sats(total_sats)}\n\n"
            f"🏆 *Premio total: {fmt_sats(total_sats)}*\n"
            f"└ Para ganadores: {fmt_sats(prize_pool)} ({100 - event.commission_pct:.0f}%)\n"
            f"└ Comisión admin: {fmt_sats(commission)} ({event.commission_pct:.0f}%)\n\n"
            f"🎯 *Distribución por opción:*\n\n"
            f"{opt_lines}"
        )
        await query.edit_message_text(msg, reply_markup=InlineKeyboardMarkup(back_kb), parse_mode="Markdown")

        if stats["detailed"]:
            lines = []
            for entry in stats["detailed"]:
                uname = f"@{entry['username']}" if entry["username"] else entry["first_name"] or "Usuario"
                date = entry["paid_at"].strftime("%-d/%-m/%Y, %-I:%M:%S %p") if entry["paid_at"] else "—"
                opt_title = option_map.get(entry["option_id"], "—")
                lines.append(
                    f"👤 *{uname}* (ID: `{entry['telegram_id']}`)\n"
                    f"📅 {date}\n"
                    f"💰 {fmt_sats(entry['amount_sats'])}\n"
                    f"🎯 {opt_title}"
                )
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text="📋 *Compras detalladas:*\n\n" + "\n\n".join(lines),
                parse_mode="Markdown",
            )


# ──────────────────────────────────────────────
# Cancelar evento
# ──────────────────────────────────────────────

async def admin_cancel_event_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    event_id = int(query.data.split("_")[3])
    event = get_event_with_options(event_id)
    keyboard = [
        [InlineKeyboardButton("⚠️ Sí, cancelar y reembolsar", callback_data=f"admin_cancel_confirm_{event_id}")],
        [InlineKeyboardButton("« Atrás", callback_data="admin_list_cancel")],
    ]
    await query.edit_message_text(
        f"⚠️ ¿Cancelar el evento *{event.title}*?\n\n"
        f"Todos los apostadores activos recibirán reembolso (deberán usar /claim).",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )


async def admin_cancel_confirm_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer("Cancelando...")

    event_id = int(query.data.split("_")[3])

    try:
        event = cancel_event(event_id)
        notifications = refund_event_bets(event_id)
    except ValueError as e:
        await query.edit_message_text(f"❌ {e}")
        return

    for notif in notifications:
        try:
            await context.bot.send_message(
                chat_id=notif["telegram_id"],
                text=(
                    f"↩️ *Evento cancelado*\n\n"
                    f"El evento *{event.title}* fue cancelado.\n"
                    f"Tu reembolso de *{fmt_sats(notif['amount_sats'])}* está disponible.\n\n"
                    f"Usa /claim para cobrarlo."
                ),
                parse_mode="Markdown",
            )
        except Exception as e:
            logger.warning(f"Could not notify refund user {notif['telegram_id']}: {e}")

    await query.edit_message_text(
        f"✅ Evento *{event.title}* cancelado.\n"
        f"{len(notifications)} usuario(s) notificados para reembolso.",
        parse_mode="Markdown",
    )
