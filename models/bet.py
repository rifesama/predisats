from sqlalchemy import Column, Integer, BigInteger, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from models.base import Base


class Bet(Base):
    __tablename__ = "bets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    event_id = Column(Integer, ForeignKey("events.id"), nullable=False, index=True)
    option_id = Column(Integer, ForeignKey("options.id"), nullable=True)
    amount_sats = Column(BigInteger, nullable=False)
    prediction = Column(String(16), nullable=True)
    payment_hash = Column(String(64), unique=True, nullable=False, index=True)
    payment_request = Column(String(2048), nullable=False)
    status = Column(String(16), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    paid_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="bets")
    event = relationship("Event", back_populates="bets")
    option = relationship("Option", back_populates="bets")
    payout = relationship("Payout", back_populates="bet", uselist=False)
