from sqlalchemy import Column, Integer, BigInteger, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime
from models.base import Base


class Payout(Base):
    __tablename__ = "payouts"

    id = Column(Integer, primary_key=True)
    bet_id = Column(Integer, ForeignKey("bets.id"), unique=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    event_id = Column(Integer, ForeignKey("events.id"), nullable=False, index=True)
    amount_sats = Column(BigInteger, nullable=False)
    status = Column(String(16), nullable=False, default="pending", index=True)
    payment_request = Column(Text, nullable=True)
    payment_hash = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)
    error_message = Column(String(512), nullable=True)

    bet = relationship("Bet", back_populates="payout")
    user = relationship("User", back_populates="payouts")
