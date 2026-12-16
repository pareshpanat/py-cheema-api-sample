-- Undo for V002. DROP COLUMN needs SQLite 3.35 or newer (Python 3.11+ ships with a newer one).
ALTER TABLE orders DROP COLUMN shipping;
