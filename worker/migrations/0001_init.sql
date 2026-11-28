-- Subscribers for the paid daily digest. Personal data lives only here (Cloudflare D1),
-- never in the GitHub repository.
CREATE TABLE IF NOT EXISTS subscribers (
  email                  TEXT PRIMARY KEY,
  stripe_customer_id     TEXT,
  stripe_subscription_id TEXT,
  plan                   TEXT,
  lang                   TEXT NOT NULL DEFAULT 'both',   -- en | es | both
  status                 TEXT NOT NULL,                  -- Stripe subscription status
  email_opt_out          INTEGER NOT NULL DEFAULT 0,
  created_at             TEXT NOT NULL,
  updated_at             TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_subscribers_customer ON subscribers (stripe_customer_id);
