"""Billing provider boundary. Real checkout/webhook integration is intentionally disabled until launch credentials are configured."""
from jobradar.config import settings

def billing_status():
    return {"paystack_configured": bool(settings.paystack_secret_key), "stripe_configured": bool(settings.stripe_secret_key)}
