#!/usr/bin/env python3
"""Daily zero-credit iPad Air M4 (11-inch, 128GB/256GB) deal checker.

Polls public RSS feeds for the US (Slickdeals) and Germany (mydealz.de),
filters out accessories and expired posts, and sends a daily digest to Telegram.

Environment variables (set as GitHub Actions secrets):
  TELEGRAM_BOT_TOKEN  Bot token from @BotFather
  TELEGRAM_CHAT_ID    Your Telegram chat/user ID

Optional environment variables:
  US_TARGET_128       Default: 599
  US_TARGET_256       Default: 650
  DE_TARGET_128       Default: 649
  DE_TARGET_256       Default: 749
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

USER_AGENT = "Mozilla/5.0 (compatible; iPadAirM4DailyTracker/1.0)"

# Public search RSS feeds (zero credits, no API key required)
FEEDS = [
    {
        "region": "US",
        "source": "Slickdeals",
        "url": (
            "https://slickdeals.net/newsearch.php"
            "?mode=frontpage&searcharea=deals&searchin=first"
            "&q=iPad+Air+M4&rss=1"
        ),
        "currency": "$",
    },
    {
        "region": "US",
        "source": "Slickdeals (All Deals)",
        "url": (
            "https://slickdeals.net/newsearch.php"
            "?searcharea=deals&searchin=first&q=iPad+Air+M4&rss=1"
        ),
        "currency": "$",
    },
    {
        "region": "DE",
        "source": "mydealz.de",
        "url": "https://www.mydealz.de/rss/gruppe/ipad",
        "currency": "€",
    },
]

ACCESSORY_KEYWORDS = (
    "case",
    "cover",
    "folio",
    "keyboard",
    "screen protector",
    "tempered glass",
    "stylus",
    "pencil",
    "charger",
    "charging cable",
    "cable",
    "adapter",
    "hub",
    "dongle",
    "sleeve",
    "stand",
    "hülle",
    "tasche",
    "schutzfolie",
    "panzerglas",
    "tastatur",
    "ladegerät",
    "netzteil",
    "kabel",
    "stift",
)

PRICE_USD_RE = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)")
PRICE_EUR_RE = re.compile(r"(\d{1,3}(?:\.\d{3})*(?:,\d{2})?)\s?€")
TAG_RE = re.compile(r"<[^>]+>")
PEPPER_NS = "{http://www.pepper.com/rss}"


@dataclass
class Deal:
    region: str
    source: str
    title: str
    link: str
    price: Optional[float]
    currency: str
    storage: str
    published: str


def strip_html(text: str) -> str:
    return html.unescape(TAG_RE.sub(" ", text or "")).strip()


def fetch_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace")


def parse_price(text: str, currency: str) -> Optional[float]:
    if currency == "$":
        matches = PRICE_USD_RE.findall(text)
        vals = []
        for m in matches:
            try:
                v = float(m.replace(",", ""))
                if v >= 200:  # Ignore shipping thresholds / small discounts
                    vals.append(v)
            except ValueError:
                pass
        return vals[0] if vals else None
    else:
        matches = PRICE_EUR_RE.findall(text)
        vals = []
        for m in matches:
            try:
                v = float(m.replace(".", "").replace(",", "."))
                if v >= 200:
                    vals.append(v)
            except ValueError:
                pass
        return vals[0] if vals else None


def detect_storage(text: str) -> Optional[str]:
    low = text.lower()
    has_128 = "128gb" in low or "128 gb" in low
    has_256 = "256gb" in low or "256 gb" in low
    if has_128 and has_256:
        return "128/256GB"
    if has_128:
        return "128GB"
    if has_256:
        return "256GB"
    return None


def is_matching_deal(title: str, desc: str) -> bool:
    combined = f"{title} {desc}".lower()
    if "expired" in combined or "abgelaufen" in combined:
        return False
    if "ipad air" not in combined:
        return False
    # 2026 / 8th Gen iPad Air is the M4 model (DE titles sometimes omit "M4")
    is_m4 = "m4" in combined or "2026" in combined or "8. gen" in combined or "8.gen" in combined
    if not is_m4:
        return False
    # Exclude older generations explicitly named in the title
    t_low = title.lower()
    if any(old in t_low for old in ("(m2", "(m3", " m2 ", " m3 ", "m2,", "m3,")):
        return False
    if any(kw in t_low for kw in ACCESSORY_KEYWORDS):
        return False
    # Exclude mobile carrier contract bundles
    if any(kw in t_low for kw in ("allnet", "/monat", "vertrag", "wechselbonus")):
        return False
    # Exclude explicitly 13-inch only deals
    if ("13\"" in combined or "13-inch" in combined or "13 zoll" in combined) and not (
        "11\"" in combined or "11-inch" in combined or "11 zoll" in combined
    ):
        return False
    # Exclude explicitly 512GB / 1TB only deals
    if ("512gb" in combined or "512 gb" in combined or "1tb" in combined or "1 tb" in combined) and not detect_storage(combined):
        return False
    return True


def parse_rss(xml_text: str, region: str, source: str, currency: str) -> List[Deal]:
    deals: List[Deal] = []
    root = ET.fromstring(xml_text)
    for item in root.findall(".//item"):
        title = strip_html(item.findtext("title") or "")
        desc = strip_html(item.findtext("description") or "")
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()

        if not is_matching_deal(title, desc):
            continue

        merchant_el = item.find(f"{PEPPER_NS}merchant")
        merchant_price_str = merchant_el.attrib.get("price", "") if merchant_el is not None else ""
        merchant_name = merchant_el.attrib.get("name", "") if merchant_el is not None else ""

        storage = detect_storage(f"{title} {desc}") or "check size"
        price = (
            parse_price(merchant_price_str, currency)
            or parse_price(title, currency)
            or parse_price(desc, currency)
        )
        display_title = f"{title} ({merchant_name})" if merchant_name and merchant_name.lower() not in title.lower() else title
        deals.append(
            Deal(
                region=region,
                source=source,
                title=display_title,
                link=link,
                price=price,
                currency=currency,
                storage=storage,
                published=pub,
            )
        )
    return deals


def deduplicate(deals: List[Deal]) -> List[Deal]:
    seen = set()
    out = []
    for d in deals:
        key = (d.region, d.link.split("?")[0], d.title.lower())
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def format_message(deals: List[Deal], errors: List[str]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    us_t128 = float(os.getenv("US_TARGET_128", "599"))
    us_t256 = float(os.getenv("US_TARGET_256", "650"))
    de_t128 = float(os.getenv("DE_TARGET_128", "649"))
    de_t256 = float(os.getenv("DE_TARGET_256", "749"))

    lines = [
        "<b>📱 Daily iPad Air M4 (11\") Price Check</b>",
        f"<i>{html.escape(now)} · 128GB &amp; 256GB · US &amp; Germany</i>",
        "",
    ]

    for region, heading, t128, t256 in (
        ("US", "🇺🇸 US (Slickdeals: Amazon, Costco, Walmart, Best Buy, B&amp;H)", us_t128, us_t256),
        ("DE", "🇩🇪 Germany (mydealz.de)", de_t128, de_t256),
    ):
        cur = "$" if region == "US" else "€"
        r_deals = [d for d in deals if d.region == region]
        r_deals.sort(key=lambda x: (x.price is None, x.price or 99999.0))
        lines.append(f"<b>{heading}</b>")
        lines.append(f"Targets: 128GB ≤ {cur}{t128:.0f} | 256GB ≤ {cur}{t256:.0f}")
        if not r_deals:
            lines.append("• No matching live 11\" M4 (128/256GB) deals in RSS today.")
        else:
            for d in r_deals[:6]:
                price_str = f"<b>{d.currency}{d.price:,.2f}</b>" if d.price is not None else "Price in post"
                hit = ""
                if d.price is not None:
                    if d.storage == "128GB" and d.price <= t128:
                        hit = " 🎯"
                    elif d.storage == "256GB" and d.price <= t256:
                        hit = " 🎯"
                title_esc = html.escape(d.title[:120])
                link_esc = html.escape(d.link, quote=True)
                lines.append(f"• {price_str}{hit} [{d.storage}] — <a href=\"{link_esc}\">{title_esc}</a>")
        lines.append("")

    if errors:
        lines.append("<b>Feed warnings:</b>")
        for err in errors:
            lines.append(f"• {html.escape(err)}")
        lines.append("")

    lines.append(
        "<i>Quick compare: "
        "<a href=\"https://www.idealo.de/\">Idealo (DE)</a> · "
        "<a href=\"https://geizhals.de/\">Geizhals (DE)</a> · "
        "<a href=\"https://camelcamelcamel.com/\">CamelCamelCamel (US)</a></i>"
    )
    return "\n".join(lines)


def send_telegram(token: str, chat_id: str, message: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode(
        {
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        if not body.get("ok"):
            raise RuntimeError(f"Telegram API error: {body}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Print digest instead of sending to Telegram")
    args = parser.parse_args()

    all_deals: List[Deal] = []
    errors: List[str] = []

    for feed in FEEDS:
        try:
            xml_text = fetch_text(feed["url"])
            parsed = parse_rss(xml_text, feed["region"], feed["source"], feed["currency"])
            all_deals.extend(parsed)
        except Exception as exc:
            errors.append(f"{feed['source']}: {exc}")

    deals = deduplicate(all_deals)
    message = format_message(deals, errors)

    if args.dry_run:
        print(message)
        return 0

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID environment variable.", file=sys.stderr)
        print(message)
        return 1

    send_telegram(token, chat_id, message)
    print(f"Sent Telegram digest with {len(deals)} deal(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
