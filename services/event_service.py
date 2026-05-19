import logging
from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import joinedload

from models.base import SessionLocal
from models.event import Event
from models.option import Option
from models.user import User
from config.constants import EventStatus

logger = logging.getLogger(__name__)


def get_or_create_user(telegram_id: int, username: Optional[str], first_name: Optional[str]) -> User:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_id == telegram_id).first()
        if not user:
            user = User(
                telegram_id=telegram_id,
                username=username,
                first_name=first_name,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        else:
            updated = False
            if username and user.username != username:
                user.username = username
                updated = True
            if first_name and user.first_name != first_name:
                user.first_name = first_name
                updated = True
            if updated:
                db.commit()
                db.refresh(user)
        return user
    finally:
        db.close()


def get_admin_telegram_ids() -> List[int]:
    db = SessionLocal()
    try:
        rows = db.query(User.telegram_id).filter(User.is_admin == True).all()
        return [r[0] for r in rows]
    finally:
        db.close()


def create_event(
    creator_id: int,
    title: str,
    description: Optional[str],
    bet_amount_sats: int,
    commission_pct: float,
    option_titles: List[str],
    event_type: str = "standard",
    event_date: Optional[datetime] = None,
    closes_at: Optional[datetime] = None,
) -> Event:
    db = SessionLocal()
    try:
        event = Event(
            title=title,
            description=description,
            bet_amount_sats=bet_amount_sats,
            commission_pct=commission_pct,
            event_type=event_type,
            status=EventStatus.OPEN,
            created_by=creator_id,
            event_date=event_date,
            closes_at=closes_at,
        )
        db.add(event)
        db.flush()

        for title_opt in option_titles:
            option = Option(event_id=event.id, title=title_opt)
            db.add(option)

        db.commit()
        db.refresh(event)
        return event
    finally:
        db.close()


def get_open_events() -> List[Event]:
    db = SessionLocal()
    try:
        events = (
            db.query(Event)
            .options(joinedload(Event.options))
            .filter(Event.status == EventStatus.OPEN)
            .order_by(Event.created_at.desc())
            .all()
        )
        db.expunge_all()
        return events
    finally:
        db.close()


def get_event_with_options(event_id: int) -> Optional[Event]:
    db = SessionLocal()
    try:
        event = (
            db.query(Event)
            .options(joinedload(Event.options))
            .filter(Event.id == event_id)
            .first()
        )
        if event:
            db.expunge(event)
        return event
    finally:
        db.close()


def close_event(event_id: int) -> Event:
    db = SessionLocal()
    try:
        event = db.query(Event).filter(
            Event.id == event_id,
            Event.status == EventStatus.OPEN
        ).first()
        if not event:
            raise ValueError("Evento no encontrado o ya cerrado.")
        event.status = EventStatus.CLOSED
        db.commit()
        db.refresh(event)
        return event
    finally:
        db.close()


def cancel_event(event_id: int) -> Event:
    db = SessionLocal()
    try:
        event = db.query(Event).filter(
            Event.id == event_id,
            Event.status.in_([EventStatus.OPEN, EventStatus.CLOSED])
        ).first()
        if not event:
            raise ValueError("Evento no encontrado o ya resuelto/cancelado.")
        event.status = EventStatus.CANCELLED
        db.commit()
        db.refresh(event)
        return event
    finally:
        db.close()


def get_events_by_status(status: str) -> List[Event]:
    db = SessionLocal()
    try:
        return (
            db.query(Event)
            .filter(Event.status == status)
            .order_by(Event.created_at.desc())
            .all()
        )
    finally:
        db.close()
