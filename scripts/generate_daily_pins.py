#!/usr/bin/env python3
"""Create 10 Pinterest pins a day from the product photos already in the repo.

Pillow draws a 1000x1500 pin for each chosen product. The photo comes from
that product's landing page (an Etsy mockup URL, or a file under this repo).
The feed link stays on https://go.zibblyshop.com/p/<slug>. That page's only
checkout button is the Etsy Share & Save /ca/ listing already in the page.

Run: python3 scripts/generate_daily_pins.py

The script is safe to run twice on the same UTC date: the second run adds
nothing. pins.xml still keeps the newest 60 items.

Christmas Planner and Holiday Bundle are retired. New pins are framed for
2027: "get ready for 2027" before 1 January 2027, then "start 2027" or
"January reset". The Mini Planner is weighted first.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import urllib.request
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://go.zibblyshop.com"
DAILY_COUNT = 10
PIN_W = 1000
PIN_H = 1500
# Spaced from 08:00Z through 12:30Z so the 13:17Z publish sees all 10 as ready.
PUB_SLOTS = tuple(8 * 60 + 30 * i for i in range(DAILY_COUNT))

H1_RE = re.compile(r"<h1>(.*?)</h1>", re.S)
IMG_RE = re.compile(r'<img src="([^"]+)"')
ETSY_RE = re.compile(r'href="(https://zibblystore\.etsy\.com/ca/listing/[^"]+)"')

PALETTES = (
    {"bg": (20, 14, 34), "ink": (244, 239, 230), "accent": (240, 197, 106), "muted": (196, 184, 214)},
    {"bg": (244, 239, 230), "ink": (36, 19, 71), "accent": (59, 31, 110), "muted": (92, 83, 72)},
    {"bg": (59, 31, 110), "ink": (255, 253, 249), "accent": (240, 197, 106), "muted": (220, 210, 235)},
    {"bg": (255, 253, 249), "ink": (20, 14, 34), "accent": (109, 74, 18), "muted": (92, 83, 72)},
    {"bg": (28, 52, 44), "ink": (244, 239, 230), "accent": (240, 197, 106), "muted": (186, 204, 190)},
    {"bg": (92, 36, 48), "ink": (255, 248, 240), "accent": (240, 197, 106), "muted": (230, 196, 196)},
)

RETIRED_SLUGS = frozenset({"christmas", "holiday-bundle"})
PRIORITY_SLUGS = ("mini-planner", "reset-bundle", "2027-planner", "budget")
# Three Mini Planner pins, then two each of the next three lead products.
DAILY_MIX = (
    "mini-planner",
    "mini-planner",
    "mini-planner",
    "reset-bundle",
    "reset-bundle",
    "2027-planner",
    "2027-planner",
    "budget",
    "budget",
)
SALE_LAST_DAY = date(2027, 2, 7)
BANNED_PIN_WORDS = ("christmas", "holiday", "festive", "xmas", "50%")

HEADLINES = (
    "{phrase}: {name}",
    "{phrase}",
    "{name}, {phrase}",
    "Printable {name}, {phrase}",
)

TITLE_TEMPLATES = (
    "{phrase} | {name} printable planner",
    "{name} printable | {phrase}",
    "Printable {name} | {phrase}",
    "{phrase}: printable {name}",
)

EXTRAS = {
    "adhd": "ADHD planner pages for daily focus, tasks, and a calmer routine.",
    "fitness": "Fitness planner pages for workouts and the week ahead.",
    "meal": "Meal planner pages for dinners, groceries, and the week.",
    "budget": "Budget planner pages for bills, savings, and the month.",
    "cleaning": "Cleaning planner pages for chores and a reset routine.",
    "moving": "Moving planner pages for boxes, dates, and the new place.",
    "wedding": "Wedding planner pages for guests, budget, and the day.",
    "travel": "Travel planner pages for the itinerary and packing list.",
    "reading-journal": "Reading journal pages for books, notes, and a log.",
    "small-business": "Small business planner pages for offers, tasks, and money.",
    "2027-planner": "2027 planner pages for goals, months, and the year ahead.",
    "mini-planner": "Mini planner pages for the week and a monthly view.",
    "reset-bundle": "Reset bundle with fitness, meals, and a 2027 planner.",
}

DESC_TEMPLATES = (
    "{phrase}. {name} printable. A digital planner you download and print at home. {extra} 25% of every sale goes to charity.",
    "{phrase}. Printable {name}. Digital planner pages, instant download, nothing to ship. {extra} 25% of every sale goes to charity.",
    "{phrase}. {name}: printable digital planner. Print at home the same day. {extra} 25% of every sale goes to charity.",
)

SUBLINES = (
    "{phrase}. Print at home.",
    "{phrase}. Instant download.",
    "{phrase}. Nothing to ship.",
    "{phrase}. 25% of every sale goes to charity.",
)

LAYOUTS = 4
FONT_BOLD = ("DejaVuSans-Bold.ttf", "NotoSans-Bold.ttf", "Inter-Bold.ttf")
FONT_REGULAR = ("DejaVuSans.ttf", "NotoSans-Regular.ttf", "Inter-Regular.ttf")


class DailyPinError(ValueError):
    """The day's pins cannot be built."""


def load_builder():
    path = Path(__file__).resolve().parent / "build_pins_rss.py"
    spec = importlib.util.spec_from_file_location("build_pins_rss", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def find_font(names: tuple[str, ...]) -> Path:
    roots = (Path("/usr/share/fonts"), Path("/usr/local/share/fonts"))
    for root in roots:
        if not root.is_dir():
            continue
        for name in names:
            match = next(root.rglob(name), None)
            if match is not None:
                return match
    raise DailyPinError("no TrueType font found for pin text")


def load_products(pages_dir: Path) -> list[dict]:
    products = []
    if not pages_dir.is_dir():
        raise DailyPinError(f"missing product pages: {pages_dir}")
    for page in sorted(pages_dir.glob("*/index.html")):
        html = page.read_text(encoding="utf-8")
        name_match = H1_RE.search(html)
        image_match = IMG_RE.search(html)
        etsy_match = ETSY_RE.search(html)
        if name_match is None or image_match is None or etsy_match is None:
            raise DailyPinError(f"{page.parent.name}: page needs a title, photo, and /ca/ listing link")
        slug = page.parent.name
        products.append(
            {
                "slug": slug,
                "name": re.sub(r"\s+", " ", name_match.group(1)).strip(),
                "image_src": image_match.group(1),
                "etsy": etsy_match.group(1),
            }
        )
    if not products:
        raise DailyPinError("no product pages found")
    return products


def active_products(products: list[dict]) -> list[dict]:
    return [product for product in products if product["slug"] not in RETIRED_SLUGS]


def season_phrase(day: date, index: int = 0) -> str:
    if day < date(2027, 1, 1):
        return "get ready for 2027"
    return "start 2027" if index % 2 == 0 else "January reset"


def select_products(products: list[dict], day: date, count: int) -> list[dict]:
    if count < 1:
        raise DailyPinError("count must be positive")
    by_slug = {product["slug"]: product for product in active_products(products)}
    if not by_slug:
        raise DailyPinError("no products to rotate")
    missing = [slug for slug in PRIORITY_SLUGS if slug not in by_slug]
    if missing:
        raise DailyPinError("missing lead products: " + ", ".join(missing))
    secondary = sorted(slug for slug in by_slug if slug not in PRIORITY_SLUGS)
    mix = list(DAILY_MIX)
    if secondary:
        mix.append(secondary[day.toordinal() % len(secondary)])
    chosen = []
    for index in range(count):
        slug = mix[index % len(mix)]
        if index >= len(mix):
            slug = "mini-planner"
        chosen.append(by_slug[slug])
    return chosen


def retired_item(item: dict) -> bool:
    slug = str(item.get("slug", ""))
    blob = " ".join(str(item.get(key, "")) for key in ("guid", "slug", "image")).lower()
    return slug in RETIRED_SLUGS or "christmas" in blob or "holiday-bundle" in blob


def assert_pin_copy(pin: dict) -> None:
    blob = " ".join(
        str(pin.get(key, ""))
        for key in ("guid", "title", "description", "headline", "subline", "image")
    ).lower()
    for word in BANNED_PIN_WORDS:
        if word in blob:
            raise DailyPinError(f"{pin.get('guid')}: pin copy contains {word}")


def _fill(template: str, name: str, extra: str = "", phrase: str = "") -> str:
    text = template.format(name=name, extra=extra, phrase=phrase)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def plan_pins(products: list[dict], day: date, count: int = DAILY_COUNT) -> list[dict]:
    """Return `count` new pin records for `day`, rotated across products."""
    chosen = select_products(products, day, count)
    ordinal = day.toordinal()
    planned = []
    for index, product in enumerate(chosen):
        name = product["name"]
        phrase = season_phrase(day, index)
        extra = EXTRAS.get(product["slug"], f"{name} printable pages.")
        headline = _fill(HEADLINES[(ordinal + index) % len(HEADLINES)], name, phrase=phrase)
        title = _fill(TITLE_TEMPLATES[(ordinal + index) % len(TITLE_TEMPLATES)], name, phrase=phrase)
        if len(title) > 100:
            title = title[:97].rstrip() + "..."
        description = _fill(
            DESC_TEMPLATES[(ordinal * 2 + index) % len(DESC_TEMPLATES)],
            name,
            extra,
            phrase,
        )
        if day <= SALE_LAST_DAY and index % 2 == 0:
            description = description.rstrip(".") + ". 30% off the whole shop on Etsy."
        if len(description) > 500:
            description = description[:497].rstrip() + "..."
        minutes = PUB_SLOTS[index % len(PUB_SLOTS)]
        published = datetime(day.year, day.month, day.day, minutes // 60, minutes % 60, tzinfo=timezone.utc)
        guid = f"{day.isoformat()}-daily-{index + 1:02d}-{product['slug']}"
        planned.append(
            {
                "guid": guid,
                "slug": product["slug"],
                "title": title,
                "description": description,
                "pubDate": published.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "image": f"{guid}.png",
                "headline": headline,
                "subline": _fill(SUBLINES[(ordinal + index) % len(SUBLINES)], name, phrase=phrase),
                "layout": (ordinal + index) % LAYOUTS,
                "palette": (ordinal * 3 + index) % len(PALETTES),
                "etsy": product["etsy"],
                "image_src": product["image_src"],
            }
        )
        assert_pin_copy(planned[-1])
    return planned


def as_rgb(image: Image.Image) -> Image.Image:
    if image.mode == "RGBA":
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.getchannel("A"))
        return background
    return image.convert("RGB")


def contain(image: Image.Image, width: int, height: int, background: tuple[int, int, int]) -> Image.Image:
    """Fit the whole mockup inside the box. Landscape product photos stay readable."""
    image = as_rgb(image)
    scale = min(width / image.width, height / image.height)
    resized = image.resize(
        (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
        Image.Resampling.LANCZOS,
    )
    framed = Image.new("RGB", (width, height), background)
    framed.paste(resized, ((width - resized.width) // 2, (height - resized.height) // 2))
    return framed


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def fit_text(draw, text, font_file, max_width, max_height, start, fill):
    size = start
    while size >= 28:
        font = ImageFont.truetype(str(font_file), size)
        lines = wrap_text(draw, text, font, max_width)
        line_height = int(size * 1.18)
        too_wide = any(draw.textlength(line, font=font) > max_width for line in lines)
        if lines and not too_wide and len(lines) * line_height <= max_height:
            return font, lines, line_height
        size -= 2
    font = ImageFont.truetype(str(font_file), 28)
    lines = wrap_text(draw, text, font, max_width)
    return font, lines, int(28 * 1.18)


def draw_lines(draw, lines, font, line_height, box, fill, align="center"):
    left, top, right, bottom = box
    block_height = len(lines) * line_height
    y = top + max(0, (bottom - top - block_height) // 2)
    for line in lines:
        width = draw.textlength(line, font=font)
        if align == "left":
            x = left
        else:
            x = left + max(0, (right - left - width) / 2)
        draw.text((x, y), line, font=font, fill=fill)
        y += line_height


def _paste(canvas, mockup, box, background):
    left, top, right, bottom = box
    photo = contain(mockup, right - left, bottom - top, background)
    canvas.paste(photo, (left, top))


def render_pin(mockup, headline, subline, layout, palette, font_bold, font_regular) -> Image.Image:
    canvas = Image.new("RGB", (PIN_W, PIN_H), palette["bg"])
    draw = ImageDraw.Draw(canvas)
    brand_font = ImageFont.truetype(str(font_bold), 28)
    sub_font = ImageFont.truetype(str(font_regular), 32)
    if layout == 0:
        draw.rectangle((0, 0, PIN_W, 340), fill=palette["bg"])
        draw.rectangle((0, 340, PIN_W, 352), fill=palette["accent"])
        draw.text((64, 48), "Zibbly", font=brand_font, fill=palette["accent"])
        font, lines, line_height = fit_text(draw, headline, font_bold, 860, 200, 68, palette["ink"])
        draw_lines(draw, lines, font, line_height, (64, 100, 936, 310), palette["ink"], align="left")
        _paste(canvas, mockup, (48, 388, 952, 1288), palette["bg"])
        draw.rectangle((0, 1320, PIN_W, PIN_H), fill=palette["bg"])
        draw.text((64, 1380), subline, font=sub_font, fill=palette["muted"])
    elif layout == 1:
        _paste(canvas, mockup, (0, 0, PIN_W, 980), palette["bg"])
        draw.rectangle((0, 980, PIN_W, PIN_H), fill=palette["bg"])
        draw.rectangle((0, 980, PIN_W, 992), fill=palette["accent"])
        draw.text((64, 1024), "Zibbly", font=brand_font, fill=palette["accent"])
        font, lines, line_height = fit_text(draw, headline, font_bold, 872, 280, 72, palette["ink"])
        draw_lines(draw, lines, font, line_height, (64, 1080, 936, 1380), palette["ink"], align="left")
        draw.text((64, 1410), subline, font=sub_font, fill=palette["muted"])
    elif layout == 2:
        draw.rectangle((0, 0, 420, PIN_H), fill=palette["bg"])
        draw.rectangle((420, 0, 436, PIN_H), fill=palette["accent"])
        draw.text((40, 64), "Zibbly", font=brand_font, fill=palette["accent"])
        font, lines, line_height = fit_text(draw, headline, font_bold, 340, 900, 60, palette["ink"])
        y = 180
        for line in lines:
            draw.text((40, y), line, font=font, fill=palette["ink"])
            y += line_height
        sub_lines = wrap_text(draw, subline, sub_font, 340)
        y = PIN_H - 80 - len(sub_lines) * 40
        for line in sub_lines:
            draw.text((40, y), line, font=sub_font, fill=palette["muted"])
            y += 40
        _paste(canvas, mockup, (436, 0, PIN_W, PIN_H), palette["bg"])
    else:
        draw.rectangle((0, 0, PIN_W, 16), fill=palette["accent"])
        draw.text((64, 48), "Zibbly", font=brand_font, fill=palette["accent"])
        font, lines, line_height = fit_text(draw, headline, font_bold, 872, 220, 64, palette["ink"])
        draw_lines(draw, lines, font, line_height, (64, 110, 936, 340), palette["ink"], align="center")
        _paste(canvas, mockup, (72, 380, 928, 1320), palette["bg"])
        draw.text((64, 1388), subline, font=sub_font, fill=palette["muted"])
    return canvas


def default_opener(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "ZibblyShopPinBot/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def open_mockup(src: str, root: Path, opener=default_opener) -> Image.Image:
    if src.startswith("/"):
        path = root / src.lstrip("/")
        if not path.is_file():
            raise DailyPinError(f"missing mockup {path}")
        return Image.open(path)
    if src.startswith("https://") or src.startswith("http://"):
        try:
            data = opener(src)
        except Exception as exc:
            raise DailyPinError(f"could not fetch mockup {src}") from exc
        return Image.open(BytesIO(data))
    raise DailyPinError(f"unsupported image source {src}")


def _manifest_path(root: Path) -> Path:
    return root / "pins" / "manifest.json"


def load_manifest(root: Path) -> dict:
    path = _manifest_path(root)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise DailyPinError(f"missing manifest: {path}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise DailyPinError("manifest items must be a list")
    return data


def daily_items(items: list[dict], day: date) -> list[dict]:
    prefix = f"{day.isoformat()}-daily-"
    return [item for item in items if str(item.get("guid", "")).startswith(prefix)]


def _drop_retired(manifest: dict, root: Path) -> int:
    kept = []
    removed = 0
    image_dir = root / "pins" / "img"
    for item in manifest["items"]:
        if not retired_item(item):
            kept.append(item)
            continue
        removed += 1
        image_name = str(item.get("image", ""))
        image_path = image_dir / image_name
        if image_name and image_path.is_file() and image_path.parent == image_dir:
            image_path.unlink()
    manifest["items"] = kept
    return removed


def _unused_guid(day: date, slug: str, known: set[str]) -> str:
    index = 1
    while True:
        guid = f"{day.isoformat()}-daily-{index:02d}-{slug}"
        if guid not in known and not any(existing.startswith(f"{day.isoformat()}-daily-{index:02d}-") for existing in known):
            return guid
        index += 1


def publish_day(root: Path, day: date, count: int = DAILY_COUNT, opener=default_opener) -> int:
    """Append pins until `day` has `count`, drop retired items, and rebuild pins.xml."""
    manifest = load_manifest(root)
    removed = _drop_retired(manifest, root)
    already = daily_items(manifest["items"], day)
    if len(already) >= count and removed == 0:
        return 0

    products = load_products(root / "p")
    planned = []
    if len(already) < count:
        fresh = plan_pins(products, day, count)
        known = {item.get("guid") for item in manifest["items"]}
        used_slots = {
            item["pubDate"]
            for item in already
            if isinstance(item.get("pubDate"), str)
        }
        for pin in fresh:
            if len(already) + len(planned) >= count:
                break
            if pin["pubDate"] in used_slots:
                continue
            guid = _unused_guid(day, pin["slug"], known)
            pin = dict(pin)
            pin["guid"] = guid
            pin["image"] = f"{guid}.png"
            assert_pin_copy(pin)
            planned.append(pin)
            known.add(guid)
            used_slots.add(pin["pubDate"])
        if len(already) + len(planned) < count:
            raise DailyPinError(f"{day.isoformat()} could not be filled to {count} pins")
    if not planned and removed == 0:
        return 0

    font_bold = find_font(FONT_BOLD)
    font_regular = find_font(FONT_REGULAR)
    cache: dict[str, Image.Image] = {}
    rendered: list[tuple[dict, bytes]] = []
    for pin in planned:
        src = pin["image_src"]
        if src not in cache:
            cache[src] = open_mockup(src, root, opener)
        image = render_pin(
            cache[src],
            pin["headline"],
            pin["subline"],
            pin["layout"],
            PALETTES[pin["palette"]],
            font_bold,
            font_regular,
        )
        if image.size != (PIN_W, PIN_H):
            raise DailyPinError(f"{pin['guid']}: pin must be {PIN_W}x{PIN_H}")
        buffer = BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        rendered.append((pin, buffer.getvalue()))

    image_dir = root / "pins" / "img"
    image_dir.mkdir(parents=True, exist_ok=True)
    for pin, payload in rendered:
        (image_dir / pin["image"]).write_bytes(payload)
    manifest["items"].extend(
        {
            "guid": pin["guid"],
            "slug": pin["slug"],
            "title": pin["title"],
            "description": pin["description"],
            "pubDate": pin["pubDate"],
            "image": pin["image"],
        }
        for pin in planned
    )
    _manifest_path(root).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    builder = load_builder()
    xml = builder.render_feed(root=root)
    (root / "pins.xml").write_text(xml, encoding="utf-8")
    return len(planned)


def main() -> int:
    now = datetime.now(timezone.utc)
    try:
        added = publish_day(ROOT, now.date())
    except DailyPinError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if added == 0:
        print(f"{now.date().isoformat()} already has {DAILY_COUNT} pins")
    else:
        print(f"added {added} pins for {now.date().isoformat()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
