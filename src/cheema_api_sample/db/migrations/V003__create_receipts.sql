-- One receipt per order, written by the send_receipt background job (core/jobs.py).
-- The undo is in U003__create_receipts.sql.
CREATE TABLE receipts (
    order_id INTEGER PRIMARY KEY,
    customer TEXT NOT NULL,
    total REAL NOT NULL,
    attempts INTEGER NOT NULL,
    sent_at TEXT NOT NULL
);
