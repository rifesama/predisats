from sqlalchemy import Column, Integer, String, BigInteger, ForeignKey
from sqlalchemy.orm import relationship
from models.base import Base


class Option(Base):
    __tablename__ = "options"

    id = Column(Integer, primary_key=True)
    event_id = Column(Integer, ForeignKey("events.id"), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    total_bets_count = Column(Integer, default=0, nullable=False)
    total_sats = Column(BigInteger, default=0, nullable=False)

    event = relationship("Event", back_populates="options", foreign_keys=[event_id])
    bets = relationship("Bet", back_populates="option")
