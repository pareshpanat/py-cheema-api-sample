-- How the order ships: "standard" or "express". The undo is in U002__add_shipping_method.sql.
ALTER TABLE orders ADD COLUMN shipping TEXT NOT NULL DEFAULT 'standard';
