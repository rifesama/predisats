from sqlalchemy import Column, Integer, String, Text, BigInteger, Float, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from models.base import Base
from config.constants import EventStatus


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True)
    title = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    bet_amount_sats = Column(BigInteger, nullable=False)
    commission_pct = Column(Float, default=5.0, nullable=False)
    event_type = Column(String(16), default="standard", nullable=False)
    status = Column(String(16), default=EventStatus.OPEN, nullable=False, index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    event_date = Column(DateTime, nullable=True)
    closes_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    winning_option_id = Column(Integer, ForeignKey("options.id"), nullable=True)

    options = relationship(
        "Option", back_populates="event",
        foreign_keys="Option.event_id",
        order_by="Option.id"
    )
    bets = relationship("Bet", back_populates="event")
    winner_option = relationship("Option", foreign_keys=[winning_option_id])
    creator = relationship("User", foreign_keys=[created_by])
