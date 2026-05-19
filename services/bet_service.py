import logging
from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import joinedload

from models.base import SessionLocal
from models.bet import Bet
from models.event import Event
from models.option import Option
from models.user import User
from config.constants import BetStatus, EventStatus
from infrastructure.lnbits.client import LNbitsClient
from config.settings import settings

logger = logging.getLogger(__name__)

_lnbits = LNbitsClient(
    url=settings.LNBITS_URL,
    invoice_key=settings.LNBITS_INVOICE_KEY,
    admin_key=settings.LNBITS_ADMIN_KEY,
)


async def place_bet(
    user_db_id: int,
    event_id: int,
    option_id: Optional[int] = None,
    prediction: Optional[str] = None,
) -> Bet:
    """
    Creates a pending Bet with a fresh LNbits invoice.
    For standard events: option_id required.
    For sports events: prediction required, option_id is None.
    Raises ValueError for business-rule violations.
    """
    db = SessionLocal()
    try:
        event = db.query(Event).filter(Event.id == event_id).first()
        if not event or event.status != EventStatus.OPEN:
            raise ValueError("El evento no está disponible para apuestas.")

        if option_id is not None:
            option = db.query(Option).filter(
                Option.id == option_id, Option.event_id == event_id
            ).first()
            if not option:
                raise ValueError("Opción inválida.")
            memo = f"Predisats | {event.title[:40]} | {option.title[:20]}"
        else:
            memo = f"Predisats | {event.title[:40]} | {prediction}"

        existing = db.query(Bet).filter(
            Bet.user_id == user_db_id,
            Bet.event_id == event_id,
            Bet.status.in_([BetStatus.PENDING, BetStatus.PAID]),
        ).first()
        if existing:
            raise ValueError("Ya tienes una apuesta activa en este evento.")

        payment_hash, payment_request = await _lnbits.create_invoice(
            amount_sats=event.bet_amount_sats,
            memo=memo,
            expiry=settings.INVOICE_EXPIRY_SECONDS,
        )

        bet = Bet(
            user_id=user_db_id,
            event_id=event_id,
            option_id=option_id,
            amount_sats=event.bet_amount_sats,
            payment_hash=payment_hash,
            payment_request=payment_request,
            prediction=prediction,
            status=BetStatus.PENDING,
        )
        db.add(bet)
        db.commit()
        db.refresh(bet)
        return bet
    finally:
        db.close()


def confirm_bet_payment(payment_hash: str) -> Optional[dict]:
    """
    Marks bet as PAID and updates option counters.
    Returns dict with user telegram_id and event info for notification, or None.
    """
    db = SessionLocal()
    try:
        bet = db.query(Bet).filter(
            Bet.payment_hash == payment_hash,
            Bet.status == BetStatus.PENDING,
        ).with_for_update().first()
        if not bet:
            return None

        bet.status = BetStatus.PAID
        bet.paid_at = datetime.utcnow()

        option_title = None
        team_a = None
        team_b = None
        if bet.option_id is not None:
            option = db.query(Option).filter(Option.id == bet.option_id).first()
            option.total_bets_count += 1
            option.total_sats += bet.amount_sats
            option_title = option.title
        else:
            opts = (
                db.query(Option)
                .filter(Option.event_id == bet.event_id)
                .order_by(Option.id)
                .all()
            )
            if len(opts) >= 2:
                team_a = opts[0].title
                team_b = opts[1].title

        user = db.query(User).filter(User.id == bet.user_id).first()
        user.total_bets += 1

        event = db.query(Event).filter(Event.id == bet.event_id).first()

        db.commit()

        return {
            "bet_id": bet.id,
            "telegram_id": user.telegram_id,
            "event_title": event.title,
            "option_title": option_title,
            "prediction": bet.prediction,
            "team_a": team_a,
            "team_b": team_b,
            "amount_sats": bet.amount_sats,
        }
    finally:
        db.close()


def expire_old_bets() -> int:
    """Marks PENDING bets past expiry as EXPIRED. Returns count."""
    from datetime import timedelta
    db = SessionLocal()
    try:
        threshold = datetime.utcnow() - timedelta(seconds=settings.INVOICE_EXPIRY_SECONDS)
        expired = (
            db.query(Bet)
            .filter(Bet.status == BetStatus.PENDING, Bet.created_at <= threshold)
            .all()
        )
        for bet in expired:
            bet.status = BetStatus.EXPIRED
        if expired:
            db.commit()
        return len(expired)
    finally:
        db.close()


def get_user_bets(user_db_id: int, limit: int = 10) -> List[Bet]:
    db = SessionLocal()
    try:
        bets = (
            db.query(Bet)
            .options(
                joinedload(Bet.event).joinedload(Event.options),
                joinedload(Bet.option),
            )
            .filter(Bet.user_id == user_db_id, Bet.status != BetStatus.EXPIRED)
            .order_by(Bet.created_at.desc())
            .limit(limit)
            .all()
        )
        db.expunge_all()
        return bets
    finally:
        db.close()


def get_event_detailed_stats(event_id: int) -> dict:
    """
    Returns full stats for an event: paid bets with their users, total sats, prediction distribution.
    Works for both sports and standard events.
    """
    from collections import Counter
    db = SessionLocal()
    try:
        rows = (
            db.query(Bet, User)
            .join(User, Bet.user_id == User.id)
            .filter(Bet.event_id == event_id, Bet.status == BetStatus.PAID)
            .order_by(Bet.paid_at.desc())
            .all()
        )
        total_bets = len(rows)
        total_sats = sum(b.amount_sats for b, _ in rows)
        prediction_counts = Counter(
            b.prediction for b, _ in rows if b.prediction is not None
        )
        option_counts: dict = {}
        for b, _ in rows:
            if b.option_id is not None:
                option_counts[b.option_id] = option_counts.get(b.option_id, 0) + 1

        detailed = [
            {
                "username": u.username,
                "first_name": u.first_name,
                "telegram_id": u.telegram_id,
                "paid_at": b.paid_at or b.created_at,
                "amount_sats": b.amount_sats,
                "prediction": b.prediction,
                "option_id": b.option_id,
            }
            for b, u in rows[:20]
        ]
        return {
            "total_bets": total_bets,
            "total_sats": total_sats,
            "prediction_counts": prediction_counts.most_common(),
            "option_counts": option_counts,
            "detailed": detailed,
        }
    finally:
        db.close()


def get_event_pool_stats(event_id: int) -> dict:
    """Returns total paid bets count and sats for an event (works for sports and standard)."""
    from sqlalchemy import func
    db = SessionLocal()
    try:
        result = db.query(
            func.count(Bet.id),
            func.coalesce(func.sum(Bet.amount_sats), 0),
        ).filter(
            Bet.event_id == event_id,
            Bet.status == BetStatus.PAID,
        ).first()
        return {"total_bets": result[0], "total_sats": int(result[1])}
    finally:
        db.close()


def get_pending_bets_hashes() -> List[str]:
    """Returns payment_hash of all PENDING bets (for polling)."""
    db = SessionLocal()
    try:
        rows = db.query(Bet.payment_hash).filter(Bet.status == BetStatus.PENDING).all()
        return [r[0] for r in rows]
    finally:
        db.close()
