import logging
from infrastructure.lnbits.client import LNbitsClient, LNbitsError
from services.bet_service import get_pending_bets_hashes, confirm_bet_payment, expire_old_bets
from config.settings import settings

logger = logging.getLogger(__name__)

_lnbits = LNbitsClient(
    url=settings.LNBITS_URL,
    invoice_key=settings.LNBITS_INVOICE_KEY,
    admin_key=settings.LNBITS_ADMIN_KEY,
)


async def check_pending_payments(context) -> None:
    """
    APScheduler job: polls LNbits for each PENDING bet invoice.
    Sends Telegram confirmation to user when payment is detected.
    """
    hashes = get_pending_bets_hashes()
    if not hashes:
        return

    for payment_hash in hashes:
        try:
            paid = await _lnbits.check_invoice(payment_hash)
            if not paid:
                continue

            info = confirm_bet_payment(payment_hash)
            if info is None:
                continue

            try:
                if info.get("prediction") and info.get("team_a"):
                    pa, pb = info["prediction"].split("-", 1)
                    pred_display = f"*{info['team_a']} {pa} | {info['team_b']} {pb}*"
                    detail_block = f"Tu predicción:\n{pred_display}"
                elif info.get("prediction"):
                    detail_block = f"Tu predicción:\n*{info['prediction']}*"
                else:
                    detail_block = f"Opción elegida:\n*{info['option_title']}*"

                await context.bot.send_message(
                    chat_id=info["telegram_id"],
                    text=(
                        f"✅ *¡Pago confirmado!*\n\n"
                        f"Tu apuesta en:\n\n"
                        f"*{info['event_title']}*\n"
                        f"ha sido registrada correctamente\n\n"
                        f"{detail_block}\n"
                        f"Monto: *{info['amount_sats']:,} sats*\n\n"
                        f"¡Buena suerte! Recibirás una notificación cuando el evento sea resuelto."
                    ),
                    parse_mode="Markdown",
                )
            except Exception as notify_err:
                logger.warning(f"Could not notify user {info['telegram_id']}: {notify_err}")

        except LNbitsError as e:
            logger.warning(f"LNbits error checking {payment_hash}: {e}")
        except Exception as e:
            logger.error(f"Unexpected error checking payment {payment_hash}: {e}", exc_info=True)

    expired = expire_old_bets()
    if expired:
        logger.info(f"Expired {expired} stale pending bet(s).")
