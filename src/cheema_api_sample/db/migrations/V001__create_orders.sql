-- Orders placed through POST /api/v2/orders. Applied once at startup and recorded in schema_migrations.
CREATE TABLE orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer TEXT NOT NULL,
    item_name TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price REAL NOT NULL CHECK (unit_price >= 0),
    status TEXT NOT NULL DEFAULT 'placed',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX idx_orders_status ON orders (status);

-- cheema:down
DROP INDEX idx_orders_status;
DROP TABLE orders;
