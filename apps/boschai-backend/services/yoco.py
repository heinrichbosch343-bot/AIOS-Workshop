"""
Yoco payment links for invoices.

One link per invoice, for the exact total, with the invoice number on the payment
page. Used by the monthly job (services/invoicing.py) and by scripts/invoice.py.

The rule both callers follow: an invoice is never held back because of a link.
With no YOCO_API_KEY the invoice simply goes out with bank details only; if Yoco
refuses or is down, create_link raises and the caller carries on and says so.

YOCO_API_KEY is a personal application key from developer.yoco.com with the
scopes business/orders:read and business/orders:write.
"""
import os
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlparse

import httpx

API_URL = "https://api.yoco.com/v1/payment_links/"
MINIMUM_CENTS = 200


class YocoError(RuntimeError):
    """Yoco would not give us a usable link."""


def configured() -> bool:
    return bool(os.environ.get("YOCO_API_KEY", "").strip())


def create_link(invoice_number: str, amount, client_name: str, currency: str = "ZAR") -> str | None:
    """The link's address, or None when a link does not apply to this invoice."""
    if not configured() or currency != "ZAR":
        return None
    cents = int((Decimal(str(amount)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if cents < MINIMUM_CENTS:
        return None

    try:
        reply = httpx.post(
            API_URL,
            headers={"Authorization": f"Bearer {os.environ['YOCO_API_KEY'].strip()}"},
            json={
                "amount": {"amount": cents, "currency": currency},
                "customer_reference": invoice_number[:100],
                "customer_description": f"Invoice {invoice_number} for {client_name}"[:255],
            },
            timeout=20,
        )
    except httpx.HTTPError as exc:
        raise YocoError(f"could not reach Yoco ({type(exc).__name__})") from exc

    if reply.status_code not in (200, 201):
        raise YocoError(f"Yoco answered {reply.status_code}")
    try:
        url = reply.json().get("url", "")
    except ValueError as exc:
        raise YocoError("Yoco's answer was not readable") from exc

    parts = urlparse(url)
    host = parts.hostname or ""
    if parts.scheme != "https" or not (host == "yoco.com" or host.endswith(".yoco.com")):
        raise YocoError("Yoco's answer held no payment address")
    return url


def pay_block(url: str | None) -> str:
    """The 'pay online' box on the invoice. Empty when there is no link."""
    if not url:
        return ""
    return (
        '<div style="margin-top:5mm;border:0.5pt solid #999;padding:4mm 7mm;font-size:9.5pt">'
        "<b>Pay online by card or Apple Pay:</b> "
        f'<a href="{url}">{url}</a></div>'
    )
