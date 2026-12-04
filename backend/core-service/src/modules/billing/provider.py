from dataclasses import dataclass
from typing import Protocol

from .constants import PAYMENT_PROVIDER_MOCK


@dataclass(frozen=True)
class Charge:
    provider: str
    qr_payload: str


class PaymentProvider(Protocol):
    """Payment provider behind which QRIS charges are created. The result arrives later at
    POST /payments/webhook, signed with HMAC."""

    def create_charge(self, transaction_id: str, amount: int, currency: str) -> Charge: ...


class MockQrisProvider:
    """QRIS tiruan: a QR payload that names the transaction and amount but cannot be paid
    with a banking app. Payment is simulated by sending a signed webhook."""

    def create_charge(self, transaction_id: str, amount: int, currency: str) -> Charge:
        return Charge(PAYMENT_PROVIDER_MOCK, f"RUAS-QRIS-TIRUAN|{transaction_id}|{currency}|{amount}")
