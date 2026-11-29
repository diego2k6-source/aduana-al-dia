"""Bilingual policy and contact pages (Terms, Privacy, Refunds & Cancellation, Contact).

Plain-language starting points for a small subscription publication, written to match
how this system actually works. Not legal advice: have them reviewed before scaling.
"""

from __future__ import annotations

from html import escape

UPDATED_EN = "Last updated: November 29, 2026"
UPDATED_ES = "Última actualización: 29 de noviembre de 2026"


def _contact_html(email: str) -> tuple[str, str]:
    if email:
        link = f'<a href="mailto:{escape(email)}">{escape(email)}</a>'
        return link, link
    return "(contact address coming soon)", "(dirección de contacto próximamente)"


def pages(brand: dict, price_en: str, price_es: str, contact_email: str, portal_url: str) -> dict[str, tuple[str, str]]:
    """{slug: (title, body_html)} with both languages in each body."""
    name = escape(brand["name"])
    c_en, c_es = _contact_html(contact_email)
    portal_en = f'<a href="{escape(portal_url)}">customer portal</a>' if portal_url else "customer portal (link in every email)"
    portal_es = f'<a href="{escape(portal_url)}">portal de cliente</a>' if portal_url else "portal de cliente (enlace en cada correo)"

    terms = f"""
<section class="item"><div class="en"><h2>Terms of Service</h2><p class="note">{UPDATED_EN}</p>
<p>{name} is an independent publication based in Laredo, Texas. It publishes facts about U.S. and Mexican trade-rule changes taken from official sources (the Federal Register, Mexico's Diario Oficial de la Federación and the USITC Harmonized Tariff Schedule), with links to each official record.</p>
<h3>Not advice</h3><p>Everything we publish is informational only. It is not legal, tax or customs advice and does not replace a licensed customs broker or attorney. Always verify at the official source before acting. Titles may be machine-translated; translations are checked for numbers and codes but can still contain errors. The official text controls.</p>
<h3>Paid subscription</h3><p>{escape(price_en)}, billed monthly in U.S. dollars through Stripe until you cancel. The subscription gives you a daily email digest on days with new changes. Free updates on our website and social channels may continue alongside it.</p>
<h3>Availability</h3><p>We aim to send the digest every weekday morning (Central time) when there are changes, but sources can be delayed or unavailable and we do not guarantee completeness or timeliness.</p>
<h3>Liability</h3><p>To the extent permitted by law, our total liability for any claim related to the service is limited to the amount you paid in the last 3 months. We are not liable for decisions made based on the content.</p>
<h3>Changes and law</h3><p>We may update these terms; material changes will be announced by email at least 14 days in advance. These terms are governed by the laws of the State of Texas.</p>
<p>Questions: {c_en}</p></div>
<div class="es"><h2>Términos del servicio</h2><p class="note">{UPDATED_ES}</p>
<p>{name} es una publicación independiente con sede en Laredo, Texas. Publica hechos sobre cambios en reglas de comercio de EE. UU. y México tomados de fuentes oficiales (Federal Register, Diario Oficial de la Federación y la Tarifa Arancelaria Armonizada de la USITC), con enlace a cada registro oficial.</p>
<h3>No es asesoría</h3><p>Todo lo que publicamos es solo informativo. No es asesoría legal, fiscal ni aduanal y no sustituye a un agente aduanal o abogado con licencia. Verifique siempre en la fuente oficial antes de actuar. Los títulos pueden traducirse automáticamente; revisamos que números y códigos coincidan, pero pueden contener errores. Prevalece el texto oficial.</p>
<h3>Suscripción de pago</h3><p>{escape(price_es)}, cobrado mensualmente en dólares a través de Stripe hasta que cancele. La suscripción incluye un resumen diario por correo los días con cambios nuevos. Las actualizaciones gratuitas en el sitio y redes sociales pueden continuar.</p>
<h3>Disponibilidad</h3><p>Buscamos enviar el resumen cada mañana hábil (hora del Centro) cuando hay cambios, pero las fuentes pueden retrasarse o no estar disponibles y no garantizamos que la información sea completa u oportuna.</p>
<h3>Responsabilidad</h3><p>En la medida permitida por la ley, nuestra responsabilidad total por cualquier reclamo relacionado con el servicio se limita a lo que pagó en los últimos 3 meses. No somos responsables por decisiones tomadas con base en el contenido.</p>
<h3>Cambios y ley aplicable</h3><p>Podemos actualizar estos términos; los cambios importantes se avisarán por correo con al menos 14 días de anticipación. Se rigen por las leyes del Estado de Texas.</p>
<p>Preguntas: {c_es}</p></div></section>"""

    privacy = f"""
<section class="item"><div class="en"><h2>Privacy Policy</h2><p class="note">{UPDATED_EN}</p>
<h3>What we collect</h3><p>For subscribers: your email address, your language preference, your subscription status, and the Stripe customer and subscription IDs. We do not see or store your card number; payments are processed by Stripe.</p>
<h3>How we use it</h3><p>Only to deliver the daily digest, manage your subscription and answer your messages. We do not sell, rent or share your data for advertising.</p>
<h3>Service providers</h3><p>Stripe (payments), Brevo (email delivery) and Cloudflare (website and subscriber database) process data on our behalf. Visitors to the website are not tracked with cookies or analytics.</p>
<h3>Your choices</h3><p>Every email has a one-click unsubscribe link. You can cancel or update billing in the {portal_en}. To get a copy of your data or have it deleted, write to {c_en}; we respond within 30 days. We keep subscriber records while your subscription is active and for up to 24 months after for accounting, unless you ask us to delete them sooner where the law allows.</p></div>
<div class="es"><h2>Aviso de privacidad</h2><p class="note">{UPDATED_ES}</p>
<h3>Qué recopilamos</h3><p>De los suscriptores: correo electrónico, idioma preferido, estado de la suscripción y los identificadores de cliente y suscripción de Stripe. No vemos ni guardamos su número de tarjeta; los pagos los procesa Stripe.</p>
<h3>Para qué lo usamos</h3><p>Solo para enviar el resumen diario, administrar su suscripción y responder sus mensajes. No vendemos, rentamos ni compartimos sus datos con fines publicitarios.</p>
<h3>Proveedores</h3><p>Stripe (pagos), Brevo (envío de correos) y Cloudflare (sitio web y base de suscriptores) procesan datos por cuenta nuestra. El sitio no usa cookies de rastreo ni analítica.</p>
<h3>Sus opciones</h3><p>Cada correo incluye un enlace para darse de baja con un clic. Puede cancelar o actualizar su pago en el {portal_es}. Para obtener una copia de sus datos o solicitar su eliminación, escriba a {c_es}; respondemos en un plazo de 30 días. Conservamos los registros mientras la suscripción esté activa y hasta 24 meses después por motivos contables, salvo que solicite eliminarlos antes cuando la ley lo permita.</p></div></section>"""

    refunds = f"""
<section class="item"><div class="en"><h2>Refunds &amp; Cancellation</h2><p class="note">{UPDATED_EN}</p>
<p><strong>Cancel anytime</strong> in the {portal_en}, using the email you subscribed with. Cancellation takes effect at the end of the current billing month; you keep receiving the digest until then and will not be charged again.</p>
<p><strong>Refunds:</strong> monthly payments are not refunded for partially used months. If you were charged by mistake (for example, a duplicate charge, or a charge after you cancelled), write to {c_en} within 30 days and we will refund it in full.</p>
<p>If the digest is not delivered for 3 or more consecutive business days because of a problem on our side, ask us for a credit or refund for that month.</p></div>
<div class="es"><h2>Reembolsos y cancelación</h2><p class="note">{UPDATED_ES}</p>
<p><strong>Cancele cuando quiera</strong> en el {portal_es}, con el correo con el que se suscribió. La cancelación aplica al final del mes de facturación en curso; seguirá recibiendo el resumen hasta entonces y no se le volverá a cobrar.</p>
<p><strong>Reembolsos:</strong> los pagos mensuales no se reembolsan por meses parcialmente usados. Si se le cobró por error (por ejemplo, un cargo duplicado o un cargo después de cancelar), escriba a {c_es} dentro de los 30 días siguientes y le reembolsaremos el total.</p>
<p>Si el resumen no se entrega durante 3 o más días hábiles seguidos por un problema de nuestra parte, solicite un crédito o reembolso de ese mes.</p></div></section>"""

    contact = f"""
<section class="item"><div class="en"><h2>Contact</h2>
<p>Email: {c_en}</p>
<p>{name} · Laredo, Texas, USA</p>
<p>We answer in English or Spanish, usually within 2 business days. For billing changes or cancellation, the {portal_en} is the fastest route.</p></div>
<div class="es"><h2>Contacto</h2>
<p>Correo: {c_es}</p>
<p>{name} · Laredo, Texas, EE. UU.</p>
<p>Respondemos en inglés o español, normalmente en 2 días hábiles. Para cambios de pago o cancelación, el {portal_es} es la vía más rápida.</p></div></section>"""

    return {
        "terms": ("Terms of Service · Términos del servicio", terms),
        "privacy": ("Privacy Policy · Aviso de privacidad", privacy),
        "refunds": ("Refunds & Cancellation · Reembolsos y cancelación", refunds),
        "contact": ("Contact · Contacto", contact),
    }
