import logging
from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import joinedload

from models.base import SessionLocal
from models.bet import Bet
from models.event import Event
from models.option import Option
from models.payout import Payout
from models.user import User
from config.constants import BetStatus, EventStatus, PayoutStatus
from infrastructure.lnbits.client import LNbitsClient, LNbitsError
from config.settings import settings

logger = logging.getLogger(__name__)

_lnbits = LNbitsClient(
    url=settings.LNBITS_URL,
    invoice_key=settings.LNBITS_INVOICE_KEY,
    admin_key=settings.LNBITS_ADMIN_KEY,
)


def resolve_event(event_id: int, winning_option_id: int) -> dict:
    """
    Resolves an event: marks bets won/lost and creates Payout records for winners.
    If no one bet on the winning option, the pool goes to the house (no payouts created).
    Returns a summary dict.
    """
    db = SessionLocal()
    try:
        event = db.query(Event).filter(Event.id == event_id).first()
        if not event or event.status != EventStatus.CLOSED:
            raise ValueError("El evento debe estar cerrado antes de resolverlo.")

        winning_option = db.query(Option).filter(
            Option.id == winning_option_id, Option.event_id == event_id
        ).first()
        if not winning_option:
            raise ValueError("Opción ganadora inválida.")

        paid_bets = (
            db.query(Bet)
            .filter(Bet.event_id == event_id, Bet.status == BetStatus.PAID)
            .all()
        )

        total_pool = sum(b.amount_sats for b in paid_bets)
        commission = int(total_pool * event.commission_pct / 100)
        prize_pool = total_pool - commission

        winning_bets = [b for b in paid_bets if b.option_id == winning_option_id]
        total_winning_sats = sum(b.amount_sats for b in winning_bets)

        winner_notifications = []

        for bet in paid_bets:
            if bet.option_id == winning_option_id and total_winning_sats > 0:
                payout_sats = int(prize_pool * bet.amount_sats / total_winning_sats)
                bet.status = BetStatus.WON

                user = db.query(User).filter(User.id == bet.user_id).first()
                user.total_wins += 1
                user.total_sats_won += payout_sats

                payout = Payout(
                    bet_id=bet.id,
                    user_id=bet.user_id,
                    event_id=event_id,
                    amount_sats=payout_sats,
                    status=PayoutStatus.PENDING,
                )
                db.add(payout)

                winner_notifications.append({
                    "telegram_id": user.telegram_id,
                    "username": user.username,
                    "first_name": user.first_name,
                    "payout_sats": payout_sats,
                    "option_title": winning_option.title,
                })
            else:
                bet.status = BetStatus.LOST

        event.status = EventStatus.RESOLVED
        event.winning_option_id = winning_option_id
        event.resolved_at = datetime.utcnow()

        db.commit()

        return {
            "total_bets": len(paid_bets),
            "total_pool": total_pool,
            "commission": commission,
            "prize_pool": prize_pool,
            "winners": len(winning_bets),
            "winning_option": winning_option.title,
            "pool_to_house": total_winning_sats == 0,
            "winner_notifications": winner_notifications,
        }
    finally:
        db.close()


def resolve_sports_event(event_id: int, score_a: int, score_b: int) -> dict:
    """
    Resuelve un evento deportivo por marcador exacto.
    Reparte prize_pool en partes iguales entre los acertantes.
    Si nadie acierta, el pool queda en la casa.
    """
    actual = f"{score_a}-{score_b}"
    db = SessionLocal()
    try:
        event = db.query(Event).filter(Event.id == event_id).first()
        if not event or event.status != EventStatus.CLOSED:
            raise ValueError("El evento debe estar cerrado antes de resolverlo.")

        options = (
            db.query(Option)
            .filter(Option.event_id == event_id)
            .order_by(Option.id)
            .all()
        )
        team_a = options[0].title if len(options) > 0 else "Equipo A"
        team_b = options[1].title if len(options) > 1 else "Equipo B"

        paid_bets = (
            db.query(Bet)
            .filter(Bet.event_id == event_id, Bet.status == BetStatus.PAID)
            .all()
        )

        total_pool = sum(b.amount_sats for b in paid_bets)
        commission = int(total_pool * event.commission_pct / 100)
        prize_pool = total_pool - commission

        winning_bets = [b for b in paid_bets if b.prediction == actual]
        payout_per_winner = (prize_pool // len(winning_bets)) if winning_bets else 0

        winner_notifications = []

        for bet in paid_bets:
            if bet.prediction == actual:
                bet.status = BetStatus.WON
                user = db.query(User).filter(User.id == bet.user_id).first()
                user.total_wins += 1
                user.total_sats_won += payout_per_winner

                payout = Payout(
                    bet_id=bet.id,
                    user_id=bet.user_id,
                    event_id=event_id,
                    amount_sats=payout_per_winner,
                    status=PayoutStatus.PENDING,
                )
                db.add(payout)

                winner_notifications.append({
                    "telegram_id": user.telegram_id,
                    "username": user.username,
                    "first_name": user.first_name,
                    "payout_sats": payout_per_winner,
                    "prediction": actual,
                })
            else:
                bet.status = BetStatus.LOST

        event.status = EventStatus.RESOLVED
        event.resolved_at = datetime.utcnow()

        db.commit()

        return {
            "total_bets": len(paid_bets),
            "total_pool": total_pool,
            "commission": commission,
            "prize_pool": prize_pool,
            "winners": len(winning_bets),
            "actual_score": actual,
            "score_a": score_a,
            "score_b": score_b,
            "team_a": team_a,
            "team_b": team_b,
            "event_title": event.title,
            "pool_to_house": len(winning_bets) == 0,
            "winner_notifications": winner_notifications,
        }
    finally:
        db.close()


def get_pending_payouts(user_db_id: int) -> List[Payout]:
    db = SessionLocal()
    try:
        payouts = (
            db.query(Payout)
            .options(joinedload(Payout.bet).joinedload(Bet.event))
            .filter(Payout.user_id == user_db_id, Payout.status == PayoutStatus.PENDING)
            .order_by(Payout.created_at.asc())
            .all()
        )
        db.expunge_all()
        return payouts
    finally:
        db.close()


async def process_claim(payout_id: int, bolt11: str) -> dict:
    """
    Validates the invoice amount and pays it via LNbits.
    Returns result dict with 'success' bool and 'message'.
    """
    db = SessionLocal()
    try:
        payout = db.query(Payout).filter(
            Payout.id == payout_id, Payout.status == PayoutStatus.PENDING
        ).with_for_update().first()
        if not payout:
            return {"success": False, "message": "Premio no encontrado o ya procesado."}

        # Decode invoice to validate amount
        try:
            decoded = await _lnbits.decode_invoice(bolt11)
            invoice_sats = decoded.get("amount_msat", 0) // 1000
            if invoice_sats != payout.amount_sats:
                return {
                    "success": False,
                    "message": (
                        f"El monto de la factura ({invoice_sats:,} sats) no coincide "
                        f"con tu premio ({payout.amount_sats:,} sats).\n"
                        f"Genera una factura por exactamente *{payout.amount_sats:,} sats*."
                    ),
                }
        except LNbitsError as e:
            logger.warning(f"Could not decode invoice for payout {payout_id}: {e}")
            return {"success": False, "message": "No se pudo verificar la factura. Intenta de nuevo."}

        payout.status = PayoutStatus.PROCESSING
        payout.payment_request = bolt11
        db.commit()

        try:
            payment_hash = await _lnbits.pay_invoice(bolt11)
            payout.status = PayoutStatus.COMPLETED
            payout.payment_hash = payment_hash
            payout.completed_at = datetime.utcnow()
            db.commit()
            return {
                "success": True,
                "payment_hash": payment_hash,
                "amount_sats": payout.amount_sats,
            }
        except LNbitsError as e:
            payout.status = PayoutStatus.FAILED
            payout.error_message = str(e)[:512]
            db.commit()
            logger.error(f"LNbits payment failed for payout {payout_id}: {e}")
            return {"success": False, "message": "Error al enviar el pago. Contacta al administrador."}
    finally:
        db.close()


def refund_event_bets(event_id: int) -> List[dict]:
    """
    Marks all PAID bets of a cancelled event as REFUNDED and creates Payout records.
    Returns list of notification dicts for each user to refund.
    """
    db = SessionLocal()
    try:
        paid_bets = (
            db.query(Bet)
            .filter(Bet.event_id == event_id, Bet.status == BetStatus.PAID)
            .all()
        )
        notifications = []
        for bet in paid_bets:
            bet.status = BetStatus.REFUNDED
            user = db.query(User).filter(User.id == bet.user_id).first()
            payout = Payout(
                bet_id=bet.id,
                user_id=bet.user_id,
                event_id=event_id,
                amount_sats=bet.amount_sats,
                status=PayoutStatus.PENDING,
            )
            db.add(payout)
            notifications.append({
                "telegram_id": user.telegram_id,
                "amount_sats": bet.amount_sats,
            })
        db.commit()
        return notifications
    finally:
        db.close()


def get_ranking(limit: int = 10) -> List[User]:
    db = SessionLocal()
    try:
        return (
            db.query(User)
            .filter(User.total_wins > 0)
            .order_by(User.total_sats_won.desc())
            .limit(limit)
            .all()
        )
    finally:
        db.close()
