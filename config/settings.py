from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    TELEGRAM_BOT_TOKEN: str

    DATABASE_URL: str

    LNBITS_URL: str
    LNBITS_INVOICE_KEY: str
    LNBITS_ADMIN_KEY: str

    ADMIN_TELEGRAM_IDS: List[int] = []

    DEFAULT_COMMISSION_PCT: float = 5.0
    PAYMENT_POLL_INTERVAL_SECONDS: int = 30
    INVOICE_EXPIRY_SECONDS: int = 3600

    class Config:
        env_file = ".env"


settings = Settings()
