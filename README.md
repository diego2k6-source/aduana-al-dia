# Aduana al Día

Facts-only, bilingual (English/Spanish) alerts on U.S. and Mexico trade-rule changes for the Laredo corridor. Every alert is a fact copied from an official record (title, document number, effective date, comment deadline, HTS line, old vs. new duty text) with a link to that record. Nothing is interpreted, so the system can run unattended.

It costs $0/month: GitHub Actions, Cloudflare Workers (static site + API) + D1, free LLM tiers (only for translating titles), Stripe (fees per sale, no monthly fee), Brevo free email, and free social APIs.

## How it works

```
Federal Register API ─┐
SIDOF (DOF) JSON ─────┼─► filter ─► dedupe ─► translate title ─► validator ─► status
USITC HTS REST diff ──┘   keywords            (Groq → Gemini →    (numbers     ready / review
                                               OpenRouter →        must match)
                                               Workers AI)
                                    │
           ┌────────────────────────┴───────────────────────┐
           ▼                        ▼                       ▼
  static site + JPEG cards   Telegram · Facebook ·   paid daily email digest
  (Cloudflare Workers)       Instagram · Threads ·   (Brevo; subscribers from
                             Bluesky                  Worker + D1 via Stripe)
```

| Source | What it catches | Notes |
|---|---|---|
| Federal Register | USTR, CBP, ITA, USITC and BIS documents about Mexico, USMCA, Section 301/232 and tariffs | Public domain. Structured effective and comment dates |
| DOF via SIDOF | SE, SHCP, ANAM and SAT notes on aranceles, comercio exterior, IMMEX, cuotas compensatorias, Carta Porte | Titles and links only. SIDOF's legal notice reportedly limits commercial reproduction, so DOF body text is never republished |
| USITC HTS | Any change to Chapter 99 lines `9903.05.*` (the Section 301 lines for Mexico) | The first run records a baseline. After that, each alert quotes the old and new values verbatim |

**Why it stays factual:** an LLM only translates titles. The validator (`aduana/facts.py`) rejects any translation that drops, changes or adds a number or code, and dates and tariff lines come from structured fields. HTS changes and anything that looks like an API glitch are held for review.

## Publish modes: from 80% to 100% automated

| Mode | Behavior | When |
|---|---|---|
| `review` | Everything waits for approval | Optional: first few days |
| `hold-failures` (default) | Validated items publish on their own. Failed translations and HTS removals wait for review | **Launch (Month 1–2)** |
| `auto` | Everything publishes. Untranslated titles show once, labeled "English only · título solo en inglés" | **Month 3 onward** |

Items waiting for review trigger a Telegram message to you. To approve them, open **Actions → daily → Run workflow** (the GitHub mobile app works) and enter the ids, or `all`, in `approve_ids`. Use `reject_ids` to skip items.

Switch modes with the repo variable `PUBLISH_MODE`.

## Setup checklist

### 1. GitHub
1. Create a **public** repo (Actions minutes are unlimited for public repos; secrets stay private) and push this folder.
2. Under **Settings → Actions → General → Workflow permissions**, select "Read and write" so the bot can commit `data/`.

### 2. Cloudflare (free plan)
1. **Site:** the static site deploys as a Worker with static assets (`wrangler deploy --assets site`), which is free. Set repo variables `CF_SITE_NAME=aduana-al-dia` and `SITE_URL=https://aduana-al-dia.<your-subdomain>.workers.dev`, or your custom domain.
2. **API token:** create one from the *Edit Cloudflare Workers* template plus *D1: Edit*. Save it as secret `CLOUDFLARE_API_TOKEN`, and your account id as secret `CLOUDFLARE_ACCOUNT_ID`.
3. **D1:** `npx wrangler d1 create aduana-al-dia`, then paste the id into `worker/wrangler.toml`.
4. **Worker secrets** (run in `worker/`):
   - `npx wrangler secret put STRIPE_WEBHOOK_SECRET`
   - `npx wrangler secret put INTERNAL_API_TOKEN` (a long random string, also saved as GitHub secret `INTERNAL_API_TOKEN`)
   - `npx wrangler secret put UNSUB_SECRET` (another long random string)
5. Set `PUBLIC_URL` in `wrangler.toml` to the Worker's URL. Pushing changes under `worker/` deploys it through `.github/workflows/worker.yml` and applies migrations. Then set the repo variable `WORKER_URL`.

### 3. Stripe (no monthly fee)
1. Create a product "Aduana al Día, daily digest" with a monthly price (suggested $49), then a **Payment Link** for it.
2. On the Payment Link, add a **custom field**: dropdown, key `idioma`, options `en`, `es`, `both`.
3. Create a **webhook** to `https://<worker>/stripe/webhook` with these events: `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted`. Its signing secret goes in `STRIPE_WEBHOOK_SECRET`.
4. Turn on the **Customer portal** and save its link as repo variable `CUSTOMER_PORTAL_URL` (and in `wrangler.toml`).
5. Save the Payment Link as repo variable `PAYMENT_LINK_URL`. A subscribe box then appears on the site.

### 4. Email (Brevo free tier: 300/day)
1. Verify your sender domain. Then save secret `BREVO_API_KEY` and variables `DIGEST_FROM_EMAIL` and `DIGEST_FROM_NAME`.
2. Save secret `BUSINESS_POSTAL_ADDRESS`. CAN-SPAM requires a postal address in commercial email, so the digest won't send without it.

### 5. Translation (free tiers; set at least one)
Save any of these as secrets: `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, or the pair `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_AI_TOKEN` (Workers AI).
- Override models with variables `GROQ_MODEL`, `GEMINI_MODEL` and `OPENROUTER_MODEL` if a default is retired.
- Only public document titles are sent. Gemini's free tier may use inputs to improve Google's products.

### 6. Social (each one switches on when its secrets exist)
| Platform | Secrets | Notes |
|---|---|---|
| Telegram channel | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNEL_ID` (e.g. `@aduanaaldia`), `OWNER_TELEGRAM_CHAT_ID` | Make the bot an admin of the channel. The owner chat receives review and failure alerts |
| Facebook Page | `FB_PAGE_ID`, `FB_PAGE_TOKEN` | Use a long-lived Page token from a Meta app in development mode; posting to your own Page needs no App Review |
| Instagram | `IG_USER_ID` (+ `FB_PAGE_TOKEN`) | Requires a professional account linked to the Page. Posts the card with "Link:" in the caption |
| Threads | `THREADS_USER_ID`, `THREADS_TOKEN` | Tokens last 60 days. The `weekly` workflow refreshes it and messages you if Meta issues a new one |
| Bluesky | `BSKY_HANDLE`, `BSKY_APP_PASSWORD` | Use an app password, never the account password |

Set the variable `GRAPH_API_VERSION` (default `v23.0`) when Meta retires it.

**Left out on purpose because they aren't free to automate:**
- TikTok: posts from unaudited apps are private-only.
- X: charged per post.
- Pinterest: trial pins are sandbox-only.
- WhatsApp broadcasts: charged per message.

## Schedule
- `daily`: runs around 7:17 am and 5:47 pm Laredo time. Steps: approve/reject → ingest → build site and cards → deploy site → email digest (morning window, once a day) → post (up to `max_posts_per_run` per platform) → commit `data/`. The commit also keeps scheduled workflows from being auto-disabled after 60 days. Any failure messages the owner on Telegram.
- `weekly`: Threads token upkeep.
- `tests`: unit tests plus a Worker syntax check on every push.
- `worker`: deploys the Worker and applies D1 migrations when `worker/` changes.

## Local use
Python 3.12; only the cards need Pillow.

```powershell
pip install -r requirements.txt
```
```powershell
copy .env.example .env
```
```powershell
python -m aduana run
```
```powershell
python -m unittest discover -s tests -v
```

With `DRY_RUN=1` (the default in `.env.example`), posts and emails print instead of sending. `python -m aduana status` shows the queue.

## Settings
`config/settings.json` holds the brand text, keywords, agencies, DOF keywords, watched HTS prefixes, the lookback window and the per-run caps. Personal data never goes in the repo: subscriber emails live only in Cloudflare D1.

## Roadmap
- **Month 2:** a white-label weekly advisory for brokers (~$149/month, their logo, PDF rendered in Actions). Inbound CBP CSMS parsing (GovDelivery blocks automated feed reads, so it needs an email-forwarding route). YouTube Shorts (FFmpeg + free TTS; YouTube now allows public uploads from unverified projects).
- **Month 3:** switch `PUBLISH_MODE=auto`. Store the Threads token in Worker KV so its refresh is fully hands-free.
