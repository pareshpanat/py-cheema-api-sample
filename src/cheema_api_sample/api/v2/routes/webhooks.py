"""Signed webhooks from the shipping carrier (py-cheema-api 1.2.1, ``cheema.webhooks``).

``verify_webhook(secret, scheme="hmac-sha256")`` is a dependency that reads the raw body and checks
the carrier's ``X-Signature`` (the HMAC-SHA256 of ``"<X-Timestamp>.<body>"``) in constant time
before the handler runs:

- missing headers answer 400, a wrong signature or a timestamp more than 5 minutes off answers 401;
- the same delivery sent again within those 5 minutes answers 409, so a captured request can't be
  replayed;
- ``WEBHOOK_SECRET`` can hold two secrets separated by a comma while you rotate.

The same dependency checks Stripe (``scheme="stripe"``), GitHub, Slack and Standard Webhooks
(Svix, Resend, Clerk and others). Carriers sign with a shared secret, not a cookie, so the path is
exempt from CSRF in ``main.py``. A test or your own sender signs with ``sign_webhook()``.
"""

from __future__ import annotations

import json

from cheema import APIRouter, Depends, HTTPError, Request, status
from cheema.webhooks import verify_webhook

from cheema_api_sample.core.config import settings
from cheema_api_sample.db.database import Tx
from cheema_api_sample.services import order_service

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

carrier_signature = verify_webhook([s.strip() for s in settings.WEBHOOK_SECRET.split(",") if s.strip()])


@router.post(
    "/carrier",
    summary="Shipping updates from the carrier (signed)",
    responses={400: {"description": "Missing signature headers"}, 401: {}, 409: {"description": "Replayed"}},
)
async def carrier_update(req: Request, conn: Tx, body: bytes = Depends(carrier_signature)):
    try:
        event = json.loads(body)
        order_id, shipment = int(event["order_id"]), str(event["status"])
    except (ValueError, KeyError, TypeError):
        raise HTTPError(status.HTTP_400_BAD_REQUEST, "Expected JSON with order_id and status") from None
    order = await order_service.get_order(conn, order_id)
    if order is None:
        raise HTTPError(status.HTTP_404_NOT_FOUND, "Order not found", {"order_id": order_id})
    req.app.log_event("carrier.update", order_id=order_id, shipment=shipment)
    req.app.audit("carrier.update", actor="carrier", target=order_id, details={"status": shipment}, request=req)
    return {"received": True, "order_id": order_id, "status": shipment}
