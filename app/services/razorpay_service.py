"""
Razorpay integration — dependency-free.

We talk to Razorpay's REST API with urllib (Basic-auth using the key id/secret)
and verify the Checkout callback signature with the stdlib `hmac`, rather than
pulling in the `razorpay` SDK — mirroring how member_auth_service verifies Google
tokens without a JWT dependency.

Two things happen here:
  • create_order()      — server-side order creation (amount is fixed here, so a
                          client can never pay a tampered amount).
  • verify_signature()  — HMAC-SHA256 of "order_id|payment_id" keyed by the
                          secret; equals razorpay_signature iff the payment is
                          genuine and captured. This is the automatic
                          verification that replaces the manual admin step.
"""
import base64
import hashlib
import hmac
import json
import ssl
import urllib.error
import urllib.request

from flask import current_app

_ORDERS_URL = 'https://api.razorpay.com/v1/orders'


class RazorpayError(RuntimeError):
    pass


def is_enabled():
    return bool(current_app.config.get('RAZORPAY_ENABLED'))


def _keys():
    key_id = current_app.config.get('RAZORPAY_KEY_ID')
    key_secret = current_app.config.get('RAZORPAY_KEY_SECRET')
    if not (key_id and key_secret):
        raise RazorpayError('Razorpay is not configured on this server')
    return key_id, key_secret


def create_order(amount_rupees, receipt, notes=None):
    """Create a Razorpay order for `amount_rupees` (INR). Returns the order dict
    (including its `id`). Amount is sent in paise, as Razorpay requires."""
    key_id, key_secret = _keys()
    payload = {
        'amount': int(round(float(amount_rupees) * 100)),  # paise
        'currency': 'INR',
        'receipt': str(receipt),
        'payment_capture': 1,   # auto-capture on success
    }
    if notes:
        payload['notes'] = notes

    data = json.dumps(payload).encode()
    auth = base64.b64encode(f'{key_id}:{key_secret}'.encode()).decode()
    req = urllib.request.Request(
        _ORDERS_URL, data=data, method='POST',
        headers={'Content-Type': 'application/json', 'Authorization': f'Basic {auth}'}
    )
    try:
        with urllib.request.urlopen(req, timeout=10, context=ssl.create_default_context()) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        detail = ''
        try:
            detail = json.loads(e.read()).get('error', {}).get('description', '')
        except Exception:
            pass
        raise RazorpayError(f'Could not create payment order. {detail}'.strip())
    except Exception:
        raise RazorpayError('Could not reach Razorpay, please try again')


def verify_signature(order_id, payment_id, signature):
    """True iff `signature` is Razorpay's HMAC-SHA256 of "order_id|payment_id"
    keyed by the secret — i.e. the payment is authentic. Constant-time compare."""
    if not (order_id and payment_id and signature):
        return False
    _, key_secret = _keys()
    expected = hmac.new(
        key_secret.encode(), f'{order_id}|{payment_id}'.encode(), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
