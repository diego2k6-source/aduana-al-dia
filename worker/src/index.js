// Aduana al Día — Cloudflare Worker (free plan) + D1.
//
// Routes
//   POST /stripe/webhook        Stripe events -> subscribers table (signature verified)
//   GET  /internal/subscribers  Active, opted-in subscribers for the digest job (Bearer token)
//   GET  /unsubscribe?e=&t=     Signed one-click email opt-out
//   GET  /health                Liveness
//
// Secrets (wrangler secret put ...): STRIPE_WEBHOOK_SECRET, INTERNAL_API_TOKEN, UNSUB_SECRET
// Vars (wrangler.toml): PUBLIC_URL, CUSTOMER_PORTAL_URL

const enc = new TextEncoder();

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    try {
      if (url.pathname === "/health") return json({ ok: true });
      if (url.pathname === "/stripe/webhook" && request.method === "POST") return stripeWebhook(request, env);
      if (url.pathname === "/internal/subscribers" && request.method === "GET") return listSubscribers(request, env);
      if (url.pathname === "/unsubscribe") return unsubscribe(url, env);
      return new Response("Not found", { status: 404 });
    } catch (err) {
      console.error(err && err.stack ? err.stack : String(err));
      return new Response("Internal error", { status: 500 });
    }
  },
};

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

async function hmacHex(secret, message) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, enc.encode(message));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function safeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

// Stripe signs `${timestamp}.${rawBody}` with HMAC-SHA256; header: t=...,v1=...[,v1=...]
export async function verifyStripeSignature(rawBody, header, secret, toleranceSec = 300, nowSec = Math.floor(Date.now() / 1000)) {
  if (!header || !secret) return false;
  const parts = header.split(",").map((p) => p.trim().split("="));
  const t = parts.find(([k]) => k === "t")?.[1];
  const sigs = parts.filter(([k]) => k === "v1").map(([, v]) => v);
  if (!t || sigs.length === 0) return false;
  if (Math.abs(nowSec - Number(t)) > toleranceSec) return false;
  const expected = await hmacHex(secret, `${t}.${rawBody}`);
  return sigs.some((s) => safeEqual(s, expected));
}

// Maps a dropdown value to en | es | both. The Stripe dashboard derives option values
// from their labels (e.g. "English", "Español", "Both / Ambos"), so be lenient.
export function normalizeLang(value) {
  const s = String(value || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").trim();
  if (!s) return null;
  if (/both|ambos|bilingu/.test(s)) return "both";
  if (/^(es|esp|spanish|espanol)/.test(s)) return "es";
  if (/^(en|eng|english|ingles)/.test(s)) return "en";
  return null;
}

export function languageFrom(session) {
  const fields = session.custom_fields || [];
  const named = fields.filter((f) => /idioma|lang/i.test(String(f.key || "")));
  for (const f of [...named, ...fields]) {
    const lang = normalizeLang(f.dropdown?.value);
    if (lang) return lang;
  }
  return normalizeLang(session.metadata?.lang) || "both";
}

async function stripeWebhook(request, env) {
  const raw = await request.text();
  const header = request.headers.get("stripe-signature");
  // Test-mode and live-mode endpoints each have their own signing secret.
  let ok = false;
  for (const secret of [env.STRIPE_WEBHOOK_SECRET, env.STRIPE_WEBHOOK_SECRET_LIVE].filter(Boolean)) {
    if (await verifyStripeSignature(raw, header, secret.trim())) { ok = true; break; }
  }
  if (!ok) return new Response("Bad signature", { status: 400 });
  const event = JSON.parse(raw);
  const obj = event.data?.object || {};
  const now = new Date().toISOString();

  if (event.type === "checkout.session.completed") {
    const email = (obj.customer_details?.email || obj.customer_email || "").toLowerCase().trim();
    if (!email) return json({ received: true, note: "no email" });
    const plan = obj.metadata?.plan || obj.payment_link || "digest";
    await env.DB.prepare(
      `INSERT INTO subscribers (email, stripe_customer_id, stripe_subscription_id, plan, lang, status, email_opt_out, created_at, updated_at, livemode)
       VALUES (?1, ?2, ?3, ?4, ?5, 'active', 0, ?6, ?6, ?7)
       ON CONFLICT(email) DO UPDATE SET stripe_customer_id=?2, stripe_subscription_id=?3, plan=?4, lang=?5,
         status='active', email_opt_out=0, updated_at=?6, livemode=?7`
    ).bind(email, obj.customer || null, obj.subscription || null, plan, languageFrom(obj), now, event.livemode ? 1 : 0).run();
  } else if (event.type === "customer.subscription.updated" || event.type === "customer.subscription.deleted") {
    const status = event.type === "customer.subscription.deleted" ? "canceled" : obj.status;
    await env.DB.prepare(
      `UPDATE subscribers SET status=?1, stripe_subscription_id=?2, updated_at=?3 WHERE stripe_customer_id=?4`
    ).bind(status, obj.id, now, obj.customer).run();
  }
  return json({ received: true });
}

async function listSubscribers(request, env) {
  const auth = request.headers.get("authorization") || "";
  if (!env.INTERNAL_API_TOKEN || !safeEqual(auth, `Bearer ${env.INTERNAL_API_TOKEN}`)) {
    return new Response("Unauthorized", { status: 401 });
  }
  const { results } = await env.DB.prepare(
    `SELECT email, lang FROM subscribers WHERE status IN ('active','trialing') AND email_opt_out=0 ORDER BY created_at`
  ).all();
  const base = (env.PUBLIC_URL || new URL(request.url).origin).replace(/\/$/, "");
  const subscribers = [];
  for (const row of results) {
    const t = await hmacHex(env.UNSUB_SECRET, row.email);
    subscribers.push({
      email: row.email,
      lang: row.lang || "both",
      unsubscribe_url: `${base}/unsubscribe?e=${encodeURIComponent(row.email)}&t=${t}`,
    });
  }
  return json({ subscribers });
}

async function unsubscribe(url, env) {
  const email = (url.searchParams.get("e") || "").toLowerCase().trim();
  const token = url.searchParams.get("t") || "";
  const expected = email ? await hmacHex(env.UNSUB_SECRET, email) : "";
  if (!email || !safeEqual(token, expected)) return page("Invalid link / Enlace no válido", "", 400);
  await env.DB.prepare(`UPDATE subscribers SET email_opt_out=1, updated_at=?1 WHERE email=?2`)
    .bind(new Date().toISOString(), email).run();
  const portal = env.CUSTOMER_PORTAL_URL
    ? `<p>To cancel billing, use the <a href="${env.CUSTOMER_PORTAL_URL}">customer portal</a>. /
       Para cancelar el cobro, use el <a href="${env.CUSTOMER_PORTAL_URL}">portal de cliente</a>.</p>`
    : "";
  return page("You're unsubscribed / Se canceló su suscripción a correos",
    `<p>You will no longer receive the daily email. / Ya no recibirá el correo diario.</p>${portal}`);
}

function page(title, body, status = 200) {
  return new Response(
    `<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Aduana al Día</title></head><body style="font-family:system-ui;max-width:560px;margin:40px auto;padding:0 20px">
<h1 style="font-size:22px">${title}</h1>${body}</body></html>`,
    { status, headers: { "content-type": "text/html; charset=utf-8" } }
  );
}
