"""1080x1350 JPEG cards (Instagram requires JPEG). Text is drawn exactly as stored:
no generated imagery, so the numbers on the card are the numbers in the record."""

from __future__ import annotations

from pathlib import Path

from .compose import compact_fact_lines, slug, title_lines

W, H = 1080, 1350
NAVY = (14, 30, 54)
PANEL = (23, 45, 78)
AMBER = (245, 176, 65)
WHITE = (245, 247, 250)
MUTED = (170, 185, 205)

FONT_CANDIDATES = {
    "bold": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ],
    "regular": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ],
}
SOURCE_BADGE = {"federal_register": "FEDERAL REGISTER", "dof": "DOF · MÉXICO", "hts": "HTS · USITC"}


def _font(kind: str, size: int):
    from PIL import ImageFont

    for path in FONT_CANDIDATES[kind]:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def _wrap(draw, text: str, font, width: int, max_lines: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width:
            line = trial
            continue
        if line:
            lines.append(line)
        line = word
        if len(lines) == max_lines:
            break
    if line and len(lines) < max_lines:
        lines.append(line)
    consumed = " ".join(lines)
    if len(consumed) < len(" ".join(words)) and lines:
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"
    return lines


def _strip_emoji(line: str) -> str:
    return "".join(ch for ch in line if ord(ch) < 0x2190 or 0x2190 <= ord(ch) <= 0x21FF).strip()


def render(item: dict, brand: dict, site_host: str, out_dir: Path) -> Path:
    from PIL import Image, ImageDraw

    out_dir.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    pad = 72
    inner = W - 2 * pad

    d.rectangle([0, 0, W, 14], fill=AMBER)
    d.text((pad, 60), brand["name"].upper(), font=_font("bold", 40), fill=AMBER)
    badge = SOURCE_BADGE.get(item["source"], item["source"].upper())
    bf = _font("bold", 28)
    bw = d.textlength(badge, font=bf)
    d.rounded_rectangle([W - pad - bw - 36, 54, W - pad, 106], radius=26, fill=PANEL)
    d.text((W - pad - bw - 18, 62), badge, font=bf, fill=WHITE)

    # Facts panel is anchored to the bottom; titles get whatever space is left above it.
    ff = _font("regular", 32)
    fact_rows = []
    for raw_line in compact_fact_lines(item, value_limit=70):
        fact_rows.append(_wrap(d, _strip_emoji(raw_line), ff, inner - 8, 2))
    fact_rows = fact_rows[:7]
    facts_h = sum(len(r) * 44 + 8 for r in fact_rows)
    panel_bottom = H - 190
    panel_top = panel_bottom - facts_h - 48

    labels = {"🇺🇸": "EN", "🇲🇽": "ES", "🇺🇸🇲🇽": "EN · ES"}
    blocks = title_lines(item)
    title_top, title_limit = 160, panel_top - 28
    for size in (46, 42, 38, 34, 31, 28):
        tf = _font("bold", size)
        step = int(size * 1.26)
        wrapped = [_wrap(d, text, tf, inner, 99) for _, text in blocks]
        height = sum(46 + len(w) * step + 26 for w in wrapped)
        if title_top + height <= title_limit:
            break
    else:  # still too long at the smallest size: truncate each block evenly
        per_block = max(2, ((title_limit - title_top) // len(blocks) - 72) // step)
        wrapped = [_wrap(d, text, tf, inner, per_block) for _, text in blocks]

    y = title_top
    for (flag, _), lines in zip(blocks, wrapped):
        d.text((pad, y), labels[flag], font=_font("bold", 30), fill=AMBER)
        y += 46
        for line in lines:
            d.text((pad, y), line, font=tf, fill=WHITE)
            y += step
        y += 26

    d.rounded_rectangle([pad - 24, panel_top, W - pad + 24, panel_bottom], radius=24, fill=PANEL)
    y = panel_top + 24
    for rows in fact_rows:
        for line in rows:
            d.text((pad, y), line, font=ff, fill=WHITE)
            y += 44
        y += 8

    d.text((pad, H - 160), "Facts only · Solo hechos", font=_font("bold", 32), fill=AMBER)
    d.text((pad, H - 112), "Verify at the official source · Verifique en la fuente oficial",
           font=_font("regular", 26), fill=MUTED)
    if site_host:
        d.text((pad, H - 70), site_host, font=_font("regular", 26), fill=MUTED)

    path = out_dir / f"{slug(item['id'])}.jpg"
    img.save(path, "JPEG", quality=86, optimize=True, progressive=True)
    return path


def available() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False
