-- 1 = subscribed through live-mode Stripe (a paying customer), 0 = test mode.
ALTER TABLE subscribers ADD COLUMN livemode INTEGER NOT NULL DEFAULT 0;
