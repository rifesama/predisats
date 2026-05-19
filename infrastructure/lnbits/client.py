import httpx
import logging
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


class LNbitsError(Exception):
    pass


class LNbitsClient:
    def __init__(self, url: str, invoice_key: str, admin_key: str):
        self.url = url.rstrip("/")
        self.invoice_key = invoice_key
        self.admin_key = admin_key

    async def create_invoice(
        self, amount_sats: int, memo: str, expiry: int = 3600
    ) -> Tuple[str, str]:
        """Returns (payment_hash, payment_request / bolt11)."""
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self.url}/api/v1/payments",
                headers={"X-Api-Key": self.invoice_key},
                json={"out": False, "amount": amount_sats, "memo": memo, "expiry": expiry},
            )
            if not resp.is_success:
                raise LNbitsError(f"create_invoice failed: {resp.status_code} {resp.text}")
            data = resp.json()
            return data["payment_hash"], data["payment_request"]

    async def check_invoice(self, payment_hash: str) -> bool:
        """Returns True if the invoice has been paid."""
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(
                f"{self.url}/api/v1/payments/{payment_hash}",
                headers={"X-Api-Key": self.invoice_key},
            )
            if not resp.is_success:
                raise LNbitsError(f"check_invoice failed: {resp.status_code} {resp.text}")
            return resp.json().get("paid", False)

    async def pay_invoice(self, bolt11: str) -> str:
        """Pays a bolt11 invoice. Returns payment_hash."""
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                f"{self.url}/api/v1/payments",
                headers={"X-Api-Key": self.admin_key},
                json={"out": True, "bolt11": bolt11},
            )
            if not resp.is_success:
                raise LNbitsError(f"pay_invoice failed: {resp.status_code} {resp.text}")
            data = resp.json()
            return data["payment_hash"]

    async def decode_invoice(self, bolt11: str) -> dict:
        """Decodes a bolt11 invoice. Returns dict with 'amount_msat' etc."""
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{self.url}/api/v1/payments/decode",
                headers={"X-Api-Key": self.invoice_key},
                json={"data": bolt11},
            )
            if not resp.is_success:
                raise LNbitsError(f"decode_invoice failed: {resp.status_code} {resp.text}")
            return resp.json()

    async def get_balance_sats(self) -> int:
        """Returns wallet balance in sats."""
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{self.url}/api/v1/wallet",
                headers={"X-Api-Key": self.admin_key},
            )
            if not resp.is_success:
                raise LNbitsError(f"get_balance failed: {resp.status_code} {resp.text}")
            msat = resp.json().get("balance", 0)
            return msat // 1000
