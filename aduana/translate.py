"""Title translation through a chain of free LLM tiers, each output checked by the validator.

Only public document titles are ever sent to a provider (Gemini's free tier may use
inputs to improve Google products). Order: Groq -> Gemini -> OpenRouter -> Workers AI.
"""

from __future__ import annotations

from . import http
from .facts import clean_llm_output, validate_translation

LANG_NAME = {"en": "English", "es": "Mexican Spanish"}
M2M_LANG = {"en": "english", "es": "spanish"}


# Customs terms where a literal translation changes the legal meaning.
GLOSSARY = {
    ("es", "en"): [
        ("país de procedencia", "country of shipment"),
        ("país de origen", "country of origin"),
        ("originarias de", "originating in"),
        ("cuotas compensatorias", "countervailing duties (cuotas compensatorias)"),
        ("aceros planos recubiertos", "coated flat steel"),
        ("pedimento", "customs entry (pedimento)"),
        ("agente aduanal", "customs broker (agente aduanal)"),
        ("Reglas Generales de Comercio Exterior", "General Foreign Trade Rules (RGCE)"),
        ("T-MEC", "USMCA (T-MEC)"),
    ],
    ("en", "es"): [
        ("USMCA", "T-MEC"),
        ("country of origin", "país de origen"),
        ("antidumping duty", "cuota compensatoria (antidumping)"),
        ("countervailing duty", "cuota compensatoria (subvenciones)"),
        ("customs broker", "agente aduanal"),
    ],
}


def _system_prompt(src: str, tgt: str) -> str:
    glossary = "; ".join(f'"{a}" -> "{b}"' for a, b in GLOSSARY.get((src, tgt), []))
    return (
        f"You translate official government document titles from {LANG_NAME[src]} to {LANG_NAME[tgt]} "
        "for customs brokers and importers. Use standard customs and trade-law terminology. "
        f"Mandatory glossary: {glossary}. "
        "Output only the translated title on one line. Keep every number, date, tariff code, "
        "document number, acronym and law name exactly as written. Do not add, explain or summarize."
    )


def _openai_compatible(url: str, key: str, model: str, text: str, src: str, tgt: str, extra_headers=None) -> str:
    body = {
        "model": model,
        "temperature": 0,
        "max_tokens": 400,
        "messages": [
            {"role": "system", "content": _system_prompt(src, tgt)},
            {"role": "user", "content": text},
        ],
    }
    headers = {"Authorization": f"Bearer {key}"}
    headers.update(extra_headers or {})
    data = http.post_json(url, body, headers=headers, timeout=60)
    return data["choices"][0]["message"]["content"]


def _groq(secrets, text, src, tgt):
    return _openai_compatible(
        "https://api.groq.com/openai/v1/chat/completions",
        secrets["GROQ_API_KEY"], secrets.get("GROQ_MODEL") or "llama-3.3-70b-versatile", text, src, tgt,
    )


def _openrouter(secrets, text, src, tgt):
    return _openai_compatible(
        "https://openrouter.ai/api/v1/chat/completions",
        secrets["OPENROUTER_API_KEY"],
        secrets.get("OPENROUTER_MODEL") or "meta-llama/llama-3.3-70b-instruct:free",
        text, src, tgt,
        extra_headers={"X-Title": "Aduana al Dia"},
    )


def _gemini(secrets, text, src, tgt):
    model = secrets.get("GEMINI_MODEL") or "gemini-flash-lite-latest"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "systemInstruction": {"parts": [{"text": _system_prompt(src, tgt)}]},
        "contents": [{"role": "user", "parts": [{"text": text}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 400},
    }
    data = http.post_json(url, body, headers={"x-goog-api-key": secrets["GEMINI_API_KEY"]}, timeout=60)
    return data["candidates"][0]["content"]["parts"][0]["text"]


def _cloudflare(secrets, text, src, tgt):
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{secrets['CLOUDFLARE_ACCOUNT_ID']}"
        "/ai/run/@cf/meta/m2m100-1.2b"
    )
    body = {"text": text, "source_lang": M2M_LANG[src], "target_lang": M2M_LANG[tgt]}
    data = http.post_json(url, body, headers={"Authorization": f"Bearer {secrets['CLOUDFLARE_AI_TOKEN']}"}, timeout=60)
    return data["result"]["translated_text"]


PROVIDERS = [
    ("groq", ("GROQ_API_KEY",), _groq),
    ("gemini", ("GEMINI_API_KEY",), _gemini),
    ("openrouter", ("OPENROUTER_API_KEY",), _openrouter),
    ("cloudflare", ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_AI_TOKEN"), _cloudflare),
]


def available_providers(secrets: dict) -> list[str]:
    return [name for name, keys, _ in PROVIDERS if all(secrets.get(k) for k in keys)]


def translate(text: str, src: str, tgt: str, secrets: dict, log=print) -> tuple[str | None, dict]:
    """Return (translation, meta). translation is None if no provider produced a valid one."""
    attempts = []
    for name, keys, fn in PROVIDERS:
        if not all(secrets.get(k) for k in keys):
            continue
        try:
            output = clean_llm_output(fn(secrets, text, src, tgt))
        except Exception as exc:  # provider down, quota hit, bad response shape
            attempts.append({"provider": name, "error": str(exc)[:200]})
            log(f"  translate[{name}] error: {str(exc)[:160]}")
            continue
        ok, reason = validate_translation(text, output)
        attempts.append({"provider": name, "ok": ok, "reason": reason})
        if ok:
            return output, {"provider": name, "validated": True, "attempts": attempts}
        log(f"  translate[{name}] rejected: {reason}")
    return None, {"provider": None, "validated": False, "attempts": attempts}
