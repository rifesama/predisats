import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, ConversationHandler, CommandHandler, CallbackQueryHandler, MessageHandler, filters
from bot.utils.decorators import require_user
from bot.utils.formatters import fmt_sats, fmt_payout_row
from services.payout_service import get_pending_payouts, process_claim
from services.event_service import get_or_create_user, get_admin_telegram_ids
from config.constants import ConvStates

logger = logging.getLogger(__name__)


@require_user
async def claim_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _show_payouts(update, context, from_callback=False)


async def menu_claim_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    return await _show_payouts(update, context, from_callback=True)


async def _show_payouts(update: Update, context: ContextTypes.DEFAULT_TYPE, from_callback: bool) -> int:
    tg_user = update.effective_user
    user = get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)

    payouts = get_pending_payouts(user.id)

    if not payouts:
        text = "🎁 No tienes premios pendientes de cobro.\n¡Participa en los eventos abiertos!"
        keyboard = [[InlineKeyboardButton("« Menú", callback_data="menu_main")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        if from_callback:
            await update.callback_query.edit_message_text(text, reply_markup=reply_markup)
        else:
            await update.message.reply_text(text, reply_markup=reply_markup)
        return ConversationHandler.END

    if len(payouts) == 1:
        payout = payouts[0]
        context.user_data["claim_payout_id"] = payout.id
        text = (
            f"🎁 *¡Tienes un premio pendiente!*\n\n"
            f"{fmt_payout_row(payout)}\n\n"
            f"Para cobrarlo, envíame una factura Lightning por exactamente "
            f"*{fmt_sats(payout.amount_sats)}*.\n\n"
            f"Pega la factura (bolt11) aquí:"
        )
        keyboard = [[InlineKeyboardButton("❌ Cancelar", callback_data="claim_cancel")]]
        if from_callback:
            await update.callback_query.edit_message_text(
                text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
            )
        else:
            await update.message.reply_text(
                text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
            )
        return ConvStates.AWAITING_INVOICE

    keyboard = [
        [InlineKeyboardButton(fmt_payout_row(p), callback_data=f"claim_select_{p.id}")]
        for p in payouts
    ]
    keyboard.append([InlineKeyboardButton("❌ Cancelar", callback_data="claim_cancel")])
    text = "🎁 *Tienes varios premios pendientes.*\nElige cuál cobrar primero:"
    if from_callback:
        await update.callback_query.edit_message_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )
    else:
        await update.message.reply_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown"
        )
    return ConvStates.SELECT_PAYOUT


async def select_payout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    payout_id = int(query.data.split("_")[2])
    context.user_data["claim_payout_id"] = payout_id

    tg_user = query.from_user
    user = get_or_create_user(tg_user.id, tg_user.username, tg_user.first_name)
    payouts = get_pending_payouts(user.id)
    payout = next((p for p in payouts if p.id == payout_id), None)
    if not payout:
        await query.edit_message_text("❌ Premio no encontrado.")
        return ConversationHandler.END

    keyboard = [[InlineKeyboardButton("❌ Cancelar", callback_data="claim_cancel")]]
    await query.edit_message_text(
        f"🎁 *Premio seleccionado:* {fmt_payout_row(payout)}\n\n"
        f"Envíame una factura Lightning por exactamente *{fmt_sats(payout.amount_sats)}*.\n\n"
        f"Pega la factura (bolt11) aquí:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown",
    )
    return ConvStates.AWAITING_INVOICE


async def receive_invoice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    bolt11 = update.message.text.strip()
    payout_id = context.user_data.get("claim_payout_id")

    if not payout_id:
        await update.message.reply_text("❌ Sesión expirada. Usa /claim de nuevo.")
        return ConversationHandler.END

    if not bolt11.lower().startswith("lnbc"):
        await update.message.reply_text(
            "❌ Eso no parece una factura Lightning válida.\n"
            "Debe comenzar con `lnbc...`\n\nIntenta de nuevo o usa /cancel.",
            parse_mode="Markdown",
        )
        return ConvStates.AWAITING_INVOICE

    await update.message.reply_text("⏳ Procesando pago...")

    result = await process_claim(payout_id, bolt11)

    if result["success"]:
        context.user_data.pop("claim_payout_id", None)
        tg_user = update.effective_user
        amount_sats = result["amount_sats"]
        payment_hash = result["payment_hash"]
        short_hash = payment_hash[:32] + "..."

        # Mensaje al ganador
        await update.message.reply_text(
            f"✅ *Pago ejecutado*\n\n"
            f"Tu pago es de:\n\n"
            f"⚡️ *{amount_sats:,} sats* enviados automáticamente\n\n"
            f"🔑 Payment hash: `{short_hash}`",
            parse_mode="Markdown",
        )

        # Notificación a admins
        uname = f"@{tg_user.username}" if tg_user.username else tg_user.first_name or "Usuario"
        admin_msg = (
            f"✅ *Pago ejecutado*\n\n"
            f"👤 *{uname}* (ID: `{tg_user.id}`)\n\n"
            f"⚡️ *{amount_sats:,} sats* enviados automáticamente\n\n"
            f"🔑 Payment hash: `{short_hash}`"
        )
        for admin_tid in get_admin_telegram_ids():
            try:
                await context.bot.send_message(
                    chat_id=admin_tid,
                    text=admin_msg,
                    parse_mode="Markdown",
                )
            except Exception as e:
                logger.warning(f"Could not notify admin {admin_tid}: {e}")

        return ConversationHandler.END
    else:
        await update.message.reply_text(
            f"❌ {result['message']}\n\nIntenta de nuevo o usa /cancel.",
            parse_mode="Markdown",
        )
        return ConvStates.AWAITING_INVOICE


async def claim_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("claim_payout_id", None)
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text("❌ Operación cancelada.")
    else:
        await update.message.reply_text("❌ Operación cancelada.")
    return ConversationHandler.END


def build_claim_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler("claim", claim_entry),
            CallbackQueryHandler(menu_claim_callback, pattern="^menu_claim$"),
        ],
        states={
            ConvStates.SELECT_PAYOUT: [
                CallbackQueryHandler(select_payout_callback, pattern=r"^claim_select_\d+$"),
                CallbackQueryHandler(claim_cancel, pattern="^claim_cancel$"),
            ],
            ConvStates.AWAITING_INVOICE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_invoice),
                CallbackQueryHandler(claim_cancel, pattern="^claim_cancel$"),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", claim_cancel),
        ],
        allow_reentry=True,
    )
