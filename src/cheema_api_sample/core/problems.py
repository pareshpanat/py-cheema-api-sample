"""Problem type URIs for RFC 9457 problem-details errors.

A problem type identifies the kind of error for clients (``"type"`` in the response body).
Point these at your own documentation; ``about:blank`` is used when no type is given.
"""

PROBLEM_BASE_URL = "https://example.com/problems"

FORBIDDEN_ITEM_NAME = f"{PROBLEM_BASE_URL}/forbidden-item-name"
ITEM_NOT_FOUND = f"{PROBLEM_BASE_URL}/item-not-found"
ORDER_NOT_FOUND = f"{PROBLEM_BASE_URL}/order-not-found"
ORDER_NOT_CANCELLABLE = f"{PROBLEM_BASE_URL}/order-not-cancellable"
EXPRESS_NOT_AVAILABLE = f"{PROBLEM_BASE_URL}/express-not-available"
RECEIPT_NOT_SENT = f"{PROBLEM_BASE_URL}/receipt-not-sent"
FILE_NOT_FOUND = f"{PROBLEM_BASE_URL}/file-not-found"
FILE_TYPE_NOT_ALLOWED = f"{PROBLEM_BASE_URL}/file-type-not-allowed"
