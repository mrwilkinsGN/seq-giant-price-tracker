#!/usr/bin/env python3
"""
SEQ Giant & Liv Retailer Price Scraper & Normalizer
Fetches daily bike & frameset pricing, RRP, % discount, and per-size stock availability
across all 8 core South East Queensland Giant retailers:
  1. Giant Noosa (Home / Reference Store) - giantnoosa.com.au
  2. Giant Sunshine Coast (Mooloolaba)    - giantsunshinecoast.com.au
  3. Giant North Lakes                    - giantnorthlakes.com.au
  4. Giant Brisbane (City)                - giantbrisbane.com.au
  5. Giant Indooroopilly                  - giantindooroopilly.com.au
  6. Giant Lutwyche / Bikeline            - bikeline.com.au
  7. Giant Bayside (Tingalpa)             - giantbayside.com.au
  8. Giant Gold Coast / Nerang (Ashmore)  - giantgoldcoast.com.au

Uses Python 3 standard library only (zero external dependencies).
"""

from __future__ import annotations

import html as html_lib
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_FILE = ROOT_DIR / "public" / "data" / "bikes.json"

AEST = timezone(timedelta(hours=10))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json,text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en-AU,en;q=0.9",
}

STORES = [
    {
        "id": "noosa",
        "name": "Giant Noosa",
        "shortName": "Noosa",
        "region": "Sunshine Coast",
        "suburb": "Noosaville",
        "isHome": True,
        "platform": "giant_microsite",
        "baseUrl": "https://www.giantnoosa.com.au",
    },
    {
        "id": "sunshine_coast",
        "name": "Giant Sunshine Coast",
        "shortName": "Sunshine Coast",
        "region": "Sunshine Coast",
        "suburb": "Mooloolaba",
        "isHome": False,
        "platform": "shopify",
        "baseUrl": "https://giantsunshinecoast.com.au",
        "collections": ["bikes", "giant", "liv", "sale"],
    },
    {
        "id": "north_lakes",
        "name": "Giant North Lakes",
        "shortName": "North Lakes",
        "region": "Moreton Bay / Northside",
        "suburb": "North Lakes",
        "isHome": False,
        "platform": "shopify",
        "baseUrl": "https://www.giantnorthlakes.com.au",
        "collections": ["bikes", "giant", "liv"],
    },
    {
        "id": "lutwyche_bikeline",
        "name": "Giant Lutwyche (Bikeline)",
        "shortName": "Lutwyche / Bikeline",
        "region": "Brisbane North / Ipswich",
        "suburb": "Lutwyche",
        "isHome": False,
        "platform": "shopify",
        "baseUrl": "https://www.bikeline.com.au",
        "collections": [
            "giant",
            "giant-road-bikes",
            "giant-mtb",
            "giant-e-bikes",
            "giant-kids-bikes",
            "sale",
            "clearance",
        ],
    },
    {
        "id": "brisbane",
        "name": "Giant Brisbane",
        "shortName": "Brisbane City",
        "region": "Brisbane Central",
        "suburb": "North Quay",
        "isHome": False,
        "platform": "shopify",
        "baseUrl": "https://giantbrisbane.com.au",
        "collections": ["bikes", "giant", "liv", "last-sizes-sale"],
    },
    {
        "id": "indooroopilly",
        "name": "Giant Indooroopilly",
        "shortName": "Indooroopilly",
        "region": "Brisbane West",
        "suburb": "Indooroopilly",
        "isHome": False,
        "platform": "shopify",
        "baseUrl": "https://www.giantindooroopilly.com.au",
        "collections": ["giant", "liv", "in-stock-bikes", "electric-bikes"],
    },
    {
        "id": "bayside",
        "name": "Giant Bayside",
        "shortName": "Bayside",
        "region": "Brisbane East",
        "suburb": "Tingalpa",
        "isHome": False,
        "platform": "giant_microsite",
        "baseUrl": "https://www.giantbayside.com.au",
    },
    {
        "id": "gold_coast",
        "name": "Giant Gold Coast / Nerang",
        "shortName": "Gold Coast",
        "region": "Gold Coast",
        "suburb": "Ashmore",
        "isHome": False,
        "platform": "shopify",
        "baseUrl": "https://www.giantgoldcoast.com.au",
        "collections": ["bikes", "sale-bikes", "mid-year-sale"],
    },
]

GIANT_MICROSITE_CATEGORIES = [
    "/au/bikes/road-bikes",
    "/au/bikes/mountain-bikes",
    "/au/bikes/cross-and-gravel-bikes",
    "/au/bikes/e-bikes",
    "/au/bikes/fitness-and-city-bikes",
    "/au/bikes/kids-bikes",
]

# Known Giant & Liv bike model families for reliable bike/frameset identification
KNOWN_FAMILIES = [
    # Giant Road / Gravel / CX / Tri
    "propel", "tcr", "defy", "contend", "trinity", "revolt", "tcx", "fastroad", "escape",
    "speeder", "cross city", "pacer",
    # Giant MTB / Gravity / XC / Trail
    "anthem", "xtc", "trance", "reign", "glory", "stance", "fathom", "talon", "yukon",
    "stp", "faith", "atx",
    # Giant Hybrid / Commuter / E-Bike
    "roam", "cypress", "sedona", "via", "explore", "stormguard", "road e+", "road-e+",
    "fastroad e+", "revolt e+", "trance x advanced e+", "trance x e+", "trance e+",
    "stance e+", "reign e+", "talon e+", "fathom e+", "expression", "anya", "entour",
    "daily tour", "dailytour",
    # Giant Kids
    "arx", "animator", "pre ", "pre-", "xtc jr", "xtc sl jr", "bella", " Veer",
    # Liv Road / Gravel / Tri
    "enviliv", "langma", "avail", "beliv", "avow", "devote", "brava", "thrive", "alight",
    # Liv MTB / Trail
    "pique", "intrigue", "Lurra", "lurra", "embolden", "tempt", "cate", "bliss",
    # Liv Hybrid / City / E-Bike / Kids
    "rove", "flourish", "amiti", "allant", "adore", "enchant",
]

# Strictly exclude Parts, Accessories, Apparel, Servicing, and Hire items
NON_BIKE_PATTERNS = re.compile(
    r"\b("
    r"helmet|mips|shoe|cleat|jersey|knicks|bib|shorts?|tights|pants|gloves?|mitts?|"
    r"socks?|jacket|vest|gilet|arm\s*warmer|leg\s*warmer|cap|hat|beanie|eyewear|sunglass|goggle|"
    r"bottle|bidon|cage|pump|co2|inflator|computer|dash\s+[lm]\d+|garmin|wahoo|"
    r"headlight|taillight|head\s*light|tail\s*light|front\s+light|rear\s+light|recon\b|numen|radar|"
    r"pre-?loved|second\s*hand|ex-?rental|\bsold\s*[–\-]|"
    r"lock|chain\s+lock|u-lock|cable\s+lock|"
    r"saddle\s*bag|frame\s*bag|handlebar\s*bag|top\s*tube\s*bag|pannier|trunk\s*bag|backpack|gear\s*bag|travel\s*bag|bike\s*bag|"
    r"car\s*rack|bike\s*rack|carrier|fender|mudguard|kickstand|display\s*stand|work\s*stand|storage\s*hook|"
    r"pedals?|saddle|seatpost|dropper\s*post|contact\s+switch|handlebar|aerobar|extension|stem|grips?|bar\s*tape|bar\s*end|"
    r"tyres?|tires?|tubes?|inner\s*tube|sealant|tubeless\s*tape|rim\s*tape|valves?|"
    r"wheelset|front\s+wheel|rear\s+wheel|wheels?\s+system|rims?|spokes?|freehub|hub\s+service|"
    r"cassette|chainring|chain\s+guide|derailleur|hanger|dropout|brake\s*pads?|rotors?|caliper|lever|shifter|"
    r"charger|energy\s*pak|energypak|range\s*extender|ridecontrol|ride\s*control|display\s*unit|wiring| harness|speed\s*sensor|magnet|"
    r"multi-?tool|torque\s*wrench|chain\s*whip|lube|lubricant|degreaser|bike\s*wash|cleaner|brush|sponge|"
    r"touch\s*up\s*paint|frame\s*protection|downtube\s*protector|chainstay\s*protector|motor\s*cover|battery\s*cover|"
    r"bolt\s*kit|hardware\s*kit|bearing\s*kit|grommet|plug|spacer|headset|bottom\s*bracket|crankset|crank\s*arm|"
    r"bell|mirror|basket|training\s*wheels?|tow\s*bar|trailer|indoor\s*trainer|"
    r"gift\s*card|voucher|bike\s*hire|rental|service\s*package|bike\s*fit"
    r")\b",
    re.IGNORECASE,
)

NON_BIKE_TYPE_PATTERNS = re.compile(
    r"\b("
    r"accessories|accessory|apparel|clothing|footwear|shoes|helmets|parts|components|"
    r"tools|maintenance|cleaning|nutrition|hydration|lights|locks|bags|racks|storage|"
    r"computers|electronics|tyres|tires|tubes|wheels|saddles|pedals|grips|service\s+parts|"
    r"hire|rental|gift"
    r")\b",
    re.IGNORECASE,
)

CANONICAL_SIZE_ORDER = [
    "XXS", "XS", "S", "S/M", "M", "M/L", "L", "L/XL", "XL", "XXL",
    '12"', '14"', '16"', '20"', '24"', '26"',
    "One Size",
]
SIZE_SORT_RANK = {s: i for i, s in enumerate(CANONICAL_SIZE_ORDER)}


def fetch_text(url: str, method: str = "GET", data: bytes | None = None, retries: int = 3, timeout: int = 18) -> str:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers=HEADERS, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return raw.decode("utf-8-sig", errors="replace")
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 404:
                raise
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(1.2 * (attempt + 1))
                continue
            raise
        except Exception as e:
            last_err = e
            time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"Failed fetching {url}: {last_err}")


def fetch_json(url: str, retries: int = 3, timeout: int = 18) -> Any:
    txt = fetch_text(url, retries=retries, timeout=timeout)
    return json.loads(txt)


def normalize_size(raw_size: str | None, fallback_title: str = "") -> str:
    """Normalize frame/wheel size strings across all SEQ stores into canonical tokens."""
    s = (raw_size or "").strip()
    s_up = s.upper().strip()
    s_up = re.sub(r"\s+", " ", s_up)

    # Strip leading "SIZE:" or parenthetical metric specs like "M (54cm)"
    s_up = re.sub(r"^SIZE\s*[:\-]?\s*", "", s_up)
    s_clean = re.sub(r"\([^)]*\)", "", s_up).strip()

    direct_map = {
        "XXS": "XXS", "2XS": "XXS", "XX-SMALL": "XXS", "EXTRA EXTRA SMALL": "XXS",
        "XS": "XS", "X-SMALL": "XS", "XSMALL": "XS", "EXTRA SMALL": "XS", "X SMALL": "XS",
        "S": "S", "SM": "S", "SMALL": "S", "SML": "S",
        "S/M": "S/M", "SM/MD": "S/M", "SMALL/MEDIUM": "S/M",
        "M": "M", "MD": "M", "MED": "M", "MEDIUM": "M",
        "ML": "M/L", "M/L": "M/L", "M-L": "M/L", "MED/LRG": "M/L", "MED/LARGE": "M/L",
        "MEDIUM/LARGE": "M/L", "MEDIUM / LARGE": "M/L", "M / L": "M/L",
        "L": "L", "LG": "L", "LRG": "L", "LARGE": "L",
        "L/XL": "L/XL", "LARGE/X-LARGE": "L/XL",
        "XL": "XL", "X-LARGE": "XL", "XLARGE": "XL", "EXTRA LARGE": "XL", "X LARGE": "XL",
        "XXL": "XXL", "2XL": "XXL", "XX-LARGE": "XXL",
        "ONE SIZE": "One Size", "ONESIZE": "One Size", "OS": "One Size", "OSFM": "One Size",
        "REGULAR": "One Size", "REG": "One Size", "STANDARD": "One Size", "STD": "One Size",
        "DEFAULT TITLE": "", "UNI": "One Size", "UNISEX": "",
    }
    if s_clean in direct_map and direct_map[s_clean]:
        return direct_map[s_clean]

    # Check wheel size in raw_size (e.g. '20"', '20 inch', '24')
    m_wheel = re.match(r"^(12|14|16|20|24|26)\s*(?:\"|''|IN|INCH|INCHES)?$", s_clean)
    if m_wheel:
        return f'{m_wheel.group(1)}"'

    # Check if s_clean starts with a valid frame size token like "M/L 56CM" or "LARGE - 29"
    m_tok = re.match(
        r"^(XXS|2XS|XS|X-SMALL|S/M|SM|SMALL|S|M/L|ML|M-L|MEDIUM/LARGE|MED|MEDIUM|M|L/XL|LRG|LARGE|LG|L|XXL|2XL|X-LARGE|XL|ONE SIZE|REGULAR)\b",
        s_clean,
    )
    if m_tok:
        tok = m_tok.group(1)
        if tok in direct_map and direct_map[tok]:
            return direct_map[tok]

    # Fallback: inspect product title for trailing/embedded size or kids wheel size
    if fallback_title:
        t_up = fallback_title.upper()
        # Check explicit "ONE SIZE" or trailing frame size like "Frameset M/L" or "- XL"
        if "ONE SIZE" in t_up:
            return "One Size"
        m_trail = re.search(
            r"(?:[\s\-/]|FRAMESET\s+)(XXS|XS|X-SMALL|S/M|SMALL|M/L|ML|MEDIUM|LARGE|X-LARGE|XL|XXL)\s*(?:\*.*)?$",
            t_up,
        )
        if m_trail and m_trail.group(1) in direct_map:
            return direct_map[m_trail.group(1)]
        # Kids wheel sizes in title (e.g. "Talon 24", "Adore 20\"", "Animator C/B 16", "ARX 20", "STP 26")
        m_kids = re.search(
            r"\b(?:ANIMATOR|ADORE|PRE|ARX|ENCHANT|STP|TALON|TEMPT|XTC\s+JR|XTC\s+SL\s+JR|FAITH\s+24|BELLA|BLISS|VEER)[^0-9]*(12|14|16|20|24|26)(?:\"|''|\b)",
            t_up,
        )
        if m_kids:
            return f'{m_kids.group(1)}"'
        m_inch = re.search(r"\b(12|14|16|20|24)\s*(?:\"|INCH)\b", t_up)
        if m_inch:
            return f'{m_inch.group(1)}"'

    return "One Size"


def parse_brand(vendor: str, title: str) -> str | None:
    v = (vendor or "").strip().lower()
    t = (title or "").strip().lower()
    if "liv" in v or t.startswith("liv ") or " liv " in f" {t} ":
        # Make sure Liv families map to Liv even when vendor says Giant
        return "Liv"
    # Check Liv-exclusive model families even if vendor says "Giant"
    liv_only = (
        "enviliv", "langma", "avail", "beliv", "avow", "devote", "brava",
        "pique", "intrigue", "lurra", "embolden", "tempt", "rove", "alight",
        "thrive", "flourish", "amiti", "adore", "enchant",
    )
    for fam in liv_only:
        if re.search(rf"\b{re.escape(fam)}\b", t):
            return "Liv"
    if "giant" in v or t.startswith("giant ") or " giant " in f" {t} ":
        if "momentum" in v or "momentum" in t:
            return None
        return "Giant"
    # Check Giant-exclusive model families if vendor was blank
    giant_only = (
        "propel", "tcr", "defy", "contend", "trinity", "revolt", "tcx", "fastroad",
        "escape", "anthem", "xtc", "trance", "reign", "glory", "stance", "fathom",
        "talon", "stp", "roam", "cypress", "explore", "stormguard", "expression",
        "anya", "arx", "animator",
    )
    for fam in giant_only:
        if re.search(rf"\b{re.escape(fam)}\b", t):
            return "Giant"
    return None


def is_bike_or_frameset(title: str, product_type: str, tags: list[str], max_price: float) -> bool:
    if max_price < 180:
        return False
    t = (title or "").strip()
    pt = (product_type or "").strip()
    tags_join = " ".join(tags or [])

    # Exclude obvious P&A / apparel / service items
    # Allow "frameset" even if something else appears, unless it's "frame bag" / "frame protection"
    is_frameset = bool(re.search(r"\bframeset\b", t, re.I))
    if not is_frameset:
        if NON_BIKE_PATTERNS.search(t):
            return False
        if pt and NON_BIKE_TYPE_PATTERNS.search(pt) and not re.search(r"\bbikes?\b", pt, re.I):
            return False

    # Positive confirmation: product_type, tags, or known bike family in title
    if "bike:Yes" in (tags or []) or "categoryTree1:Bikes" in (tags or []):
        return True
    if re.search(r"\b(bikes?|framesets?|mtb|road|gravel|hardtail|dual\s+suspension|full\s+suspension|juvenile|kids|triathlon|e-bikes?)\b", pt, re.I):
        return True
    if is_frameset:
        return True

    t_low = t.lower()
    for fam in KNOWN_FAMILIES:
        if re.search(rf"\b{re.escape(fam.strip().lower())}\b", t_low):
            return True

    return False


def extract_year(title: str, tags: list[str], url_slug: str = "") -> int | None:
    """Extract 4-digit model year (2020..2028) from title, MYxx token, URL slug, or tags."""
    # 1. Title explicit 4-digit year (2020..2028)
    m4 = re.search(r"\b(202[0-8])\b", title or "")
    if m4:
        return int(m4.group(1))
    # 2. Title MY24 / MY25 / MY26 / MY27
    m_my = re.search(r"\bMY\s*(2[0-8])\b", title or "", re.I)
    if m_my:
        return 2000 + int(m_my.group(1))
    # 3. URL slug trailing year e.g. -2026 or -2027 or my26-
    if url_slug:
        m_u = re.search(r"(?:^|[\-/])(?:my)?(202[0-8])(?:[\-/]|$)", url_slug, re.I)
        if m_u:
            return int(m_u.group(1))
        m_u2 = re.search(r"(?:^|[\-/])my(2[0-8])(?:[\-/]|$)", url_slug, re.I)
        if m_u2:
            return 2000 + int(m_u2.group(1))
    # 4. Tags (pick highest year tag if multiple like ['year:2026', 'year:2027']? Wait: check title first, else max tag year)
    tag_years = []
    for tg in tags or []:
        m_t = re.search(r"(?:^|year:|my)(202[0-8])$", tg.strip(), re.I)
        if m_t:
            tag_years.append(int(m_t.group(1)))
    if tag_years:
        return max(tag_years)
    return None


# Common Giant/Liv paint color names that Indooroopilly/others sometimes append to single-color product titles
TRAILING_COLOR_WORDS = re.compile(
    r"\s+(?:-\s*)?(?:"
    r"ocean\s+flux|ocean\s+wave|dusted\s+peri|kelp\s+forest|ember\s+violet|cosmic\s+dust|stardust\s+grey|tactical\s+grey|"
    r"carbon\s+smoke|iron\s+rouge|golden\s+shimmer|metallic\s+blue|metallic\s+black|metallic|matte\s+black|"
    r"gloss\s+black|charcoal|gunmetal\s+black|hematite|helios\s+orange|mars\s+dust|mirage|"
    r"panther|raw\s+carbon|superspeed\s+blue|aurora\s+noise|cold\s+iron|cold\s+night|"
    r"asphalt\s+green|sage|sandstone|terracotta|terra\s+roza|blue\s+ashes|smoke\s+metal|"
    r"cobalt|plum|purple|orange|yellow|white|black|blue|silver|grey|gray|green|pink|aqua|teal"
    r")\s*$",
    re.IGNORECASE,
)


def clean_model_name(raw_title: str, brand: str, single_variant_default: bool = False) -> tuple[str, str]:
    """
    Produce (display_model_name, normalized_match_key) from a store's raw product title.
    Strips brand prefix/suffix, year tokens, promo text (*PRE-ORDER...*), and trailing color/size suffixes.
    """
    s = html_lib.unescape(raw_title or "").strip()

    # Remove asterisk promo blocks like *PRE-ORDER FOR XMAS* or [CLEARANCE]
    s = re.sub(r"\*[^*]+\*", " ", s)
    s = re.sub(r"\[[^\]]+\]", " ", s)

    # Remove parenthetical year like (2027) or (MY26)
    s = re.sub(r"\(\s*(?:MY)?202[0-8]\s*\)", " ", s, flags=re.I)
    s = re.sub(r"\(\s*MY2[0-8]\s*\)", " ", s, flags=re.I)

    # Remove standalone 2020-2028 or MY20-MY28 tokens
    s = re.sub(r"\b202[0-8]\b", " ", s)
    s = re.sub(r"\bMY\s*2[0-8]\b", " ", s, flags=re.I)

    # Replace "-Giant" or "-Liv" or leading/trailing Brand tokens
    s = re.sub(r"[\-\s]+\b(Giant|Liv\s+Cycling|Liv)\b", " ", s, flags=re.I)
    s = re.sub(r"^\s*(Giant\s+Bicycles|Giant|Liv\s+Cycling|Liv)\b[\s\-:]*", "", s, flags=re.I)

    # Normalize E+ variations ("E Plus", "Eplus", "E +") -> "E+"
    s = re.sub(r"\bE\s*\+\s*", "E+ ", s, flags=re.I)
    s = re.sub(r"\bE-?Plus\b", "E+", s, flags=re.I)
    # Normalize "0-Red" / "0 - Red" (SRAM RED build) vs color: keep "0-Red" or "1-AXS" intact!
    # Fix common retailer typo: capital letter 'O' instead of digit '0' at end of build tier (e.g. "Pro O" -> "Pro 0")
    s = re.sub(r"\b(Pro|SL|Advanced|Elite|AR|X)\s+O\b", r"\1 0", s, flags=re.I)
    s = re.sub(r"\bEL\s+(\d)\b", r"Elite \1", s)  # North Lakes writes "Avail Advanced E+ EL 2" for "Avail Advanced E+ Elite 2"!

    # Normalize inch quotes on kids bikes: `Adore 20"` -> `Adore 20`
    s = re.sub(r"\b(12|14|16|20|24|26)\s*(?:\"|''|\binch\b|in\b)", r"\1", s, flags=re.I)
    # Normalize Giant Pre balance bike suffixes ("Pre Push Bike", "Pre Push", "Pre (boys)") -> "Pre"
    s = re.sub(r"^\s*Pre\s+(?:Push(?:\s+Bike)?|\(boys\)|\(girls\))\s*$", "Pre", s, flags=re.I)

    # Strip trailing " - <Color>" (when separated by hyphen with spaces, e.g. "Talon 29 4 - Black")
    s = re.sub(r"\s+-\s+(?!Red\b|AXS\b|Di2\b)[A-Za-z][A-Za-z\s/&]+$", "", s, flags=re.I)

    # If single-variant listing ("One Size Ocean Flux" or "... Frameset M/L" or "... Orange"), strip embedded size & trailing color
    s = re.sub(r"\bOne\s+Size\b.*$", "", s, flags=re.I)
    if single_variant_default:
        s = re.sub(r"\s+(?:Size\s+)?(XXS|XS|M/L|ML|XL|XXL)\s*$", "", s, flags=re.I)
        s = TRAILING_COLOR_WORDS.sub("", s)

    # Clean whitespace & stray punctuation
    s = re.sub(r"\s+", " ", s).strip(" -–—/|")

    # Title-case nicely if ALL CAPS (like Sunshine Coast "REVOLT X ADVANCED PRO 0")
    if s.isupper() or s.islower():
        words = []
        for w in s.split(" "):
            w_up = w.upper()
            if w_up in ("TCR", "TCX", "XTC", "STP", "ATX", "ARX", "AR", "SL", "SLR", "SE", "DD", "CB", "C/B", "JR", "TT", "DISC", "AXS", "E+", "EX", "PRO"):
                words.append("Pro" if w_up == "PRO" else ("Disc" if w_up == "DISC" else w_up))
            elif w_up == "DI2":
                words.append("Di2")
            elif w_up == "ENVILIV":
                words.append("EnviLiv")
            elif w_up == "BELIV":
                words.append("BeLiv")
            elif w_up == "FASTROAD":
                words.append("FastRoad")
            else:
                words.append(w.capitalize())
        s = " ".join(words)

    # Normalized key for matching across stores
    norm = s.lower()
    norm = norm.replace("e+", "eplus")
    norm = re.sub(r"\bdisc\b", "", norm)  # Often omitted by one store on kids/entry bikes ("Talon 24" vs "Talon 24 Disc") -> wait: keep or be careful? Let's keep 'disc' if needed or check! Wait: "Contend AR" vs "Talon 24 Disc" - Giant AU calls it "Talon 24" or "Talon 24 Disc". Let's NOT strip "disc" globally in case of Rim vs Disc on older bikes, instead handle exact norm!
    norm = s.lower().replace("e+", "eplus")
    norm = re.sub(r"c/b", "cb", norm)
    norm = re.sub(r"[^a-z0-9]+", " ", norm).strip()
    norm = re.sub(r"\s+", " ", norm)

    return s, norm


def infer_category(raw_cat: str, model_name: str) -> str:
    c = f"{raw_cat} {model_name}".lower()
    if re.search(r"\bframeset\b", model_name.lower()):
        return "Framesets"
    if re.search(r"\b(e\+|e-bike|ebike|electric|energypak|stormguard|explore\s+e|trance\s+x?\s*(?:advanced\s+)?e|reign\s+(?:advanced\s+)?e|stance\s+e|talon\s+e|fathom\s+e|tempt\s+e|intrigue\s+.*e|embolden\s+e|lurra\s+e|avail\s+.*e|defy\s+.*e|road\s+e|fastroad\s+e|revolt\s+e|amiti\s+e|roam\s+e|flourish\s+e|expression\s+e|anya\s+e|entour\s+e)\b", c):
        return "E-Bikes"
    if re.search(r"\b(kids|juvenile|youth|animator|adore|pre\b|arx|enchant|bella|xtc\s+(?:sl\s+)?jr|stp\s+20|stp\s+24|talon\s+20|talon\s+24|tempt\s+20|tempt\s+24|faith\s+24|12\"|16\"|20\"|24\")\b", c):
        return "Kids"
    if re.search(r"\b(gravel|cyclocross|cross\s*&\s*gravel|revolt|devote|tcx|brava)\b", c):
        return "Gravel & CX"
    if re.search(r"\b(mountain|mtb|hardtail|full\s+suspension|dual\s+suspension|trail|enduro|downhill|xc|cross-country|trance|reign|anthem|xtc|glory|stance|fathom|talon|pique|intrigue|lurra|embolden|tempt|faith|stp|yukon|atx|bliss)\b", c):
        return "Mountain"
    if re.search(r"\b(fitness|city|hybrid|commuter|leisure|fastroad|escape|cross\s+city|roam|cypress|alight|thrive|rove|flourish)\b", c):
        return "City & Hybrid"
    if re.search(r"\b(road|aero|endurance|triathlon|tt|propel|tcr|defy|contend|trinity|enviliv|langma|avail|beliv|avow)\b", c):
        return "Road"
    return "Other Bikes"


# ---------------------------------------------------------------------------
# 1. GIANT AUSTRALIA MICROSITE SCRAPER (Giant Noosa & Giant Bayside + AU Master RRP/SKU)
# ---------------------------------------------------------------------------

def parse_price_number(txt: str) -> float | None:
    if not txt:
        return None
    cleaned = re.sub(r"[^0-9.]", "", txt.split("(")[0].replace(",", ""))
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_sale_sizes(avail_text: str, model_title: str) -> list[str]:
    """Parse human-written 'Available sizes: Smoke Metal, Large' into canonical size list."""
    if not avail_text:
        return []
    txt = re.sub(r"^available\s+sizes\s*:\s*", "", avail_text.strip(), flags=re.I)
    parts = re.split(r"[,/&|]+|\band\b", txt, flags=re.I)
    found = []
    for p in parts:
        tok = p.strip()
        if not tok:
            continue
        # Test if token or sub-token is a size
        ns = normalize_size(tok, "")
        # Only accept if tok actually matched a real size (not default 'One Size' from a paint color name!)
        tok_up = tok.upper()
        if ns != "One Size" or any(k in tok_up for k in ("ONE SIZE", "REGULAR", "OS")):
            if ns not in found:
                found.append(ns)
        else:
            # Sometimes written "Smoke Metal Large" without comma
            for word in tok.split():
                ns2 = normalize_size(word, "")
                if ns2 != "One Size" and ns2 not in found:
                    found.append(ns2)
    return found


def fetch_giant_microsite_master_and_sales() -> tuple[dict[str, dict], dict[str, list[dict]], dict[str, dict]]:
    """
    1. Crawls Giant Noosa's /au/bikes/* category & series pages to discover all current Giant & Liv
       models in Australia (productId, slug, name, year, brand, RRP, image, category).
    2. Calls /au/shop/productselector/{pid}/1/true concurrently to map every 10-digit Giant SKU
       to (brand, year, model, size, color, official_rrp, warehouse_in_stock).
    3. Crawls /au/sale on both Giant Noosa and Giant Bayside to capture all store-specific
       discounted floor stock & available sizes.
    """
    base_noosa = "https://www.giantnoosa.com.au"
    print("[1/3] Discovering Giant & Liv Australia catalog via Giant Noosa microsite...")

    series_urls: set[str] = set()
    direct_models: dict[int, dict[str, Any]] = {}

    def extract_tiles_from_html(page_html: str, requested_path: str = "") -> None:
        # Check if this series page 302-redirected directly to a single ProductDetail page!
        m_detail_pid = re.search(r'data-guided-selling-page-type=["\']?ProductDetail["\']?[^>]*data-product-id=["\']?(\d+)["\']?', page_html, re.I)
        if m_detail_pid:
            pid = int(m_detail_pid.group(1))
            m_canon = re.search(r'<link\s+rel=["\']?canonical["\']?\s+href=["\']?https?://[^/]+(/au/[^"\'\s>]+)["\']?', page_html, re.I)
            href = m_canon.group(1) if m_canon else requested_path
            m_as_prod = re.search(r'\.asProductDetail\(\s*[\'"]bike[\'"]\s*,\s*(\{.*?\})\s*\)', page_html, re.S)
            it = {}
            if m_as_prod:
                try:
                    it = json.loads(m_as_prod.group(1))
                except Exception:
                    it = {}
            brand = parse_brand(str(it.get("item_brand", "")), str(it.get("item_name", "") or href))
            if brand in ("Giant", "Liv"):
                m_og_img = re.search(r'property=["\']?og:image["\']?\s+content=["\']?(https://images2\.giant-bicycles\.com/[^"\'\s>]+)["\']?', page_html, re.I)
                img_url = m_og_img.group(1) if m_og_img else ""
                year = extract_year("", [], href)
                price = float(it.get("price") or 0.0)
                cat2 = str(it.get("item_category2") or "")
                cat3 = str(it.get("item_category3") or "")
                prev = direct_models.get(pid, {})
                direct_models[pid] = {
                    "pid": pid,
                    "href": href,
                    "brand": brand,
                    "raw_name": str(it.get("item_name") or prev.get("raw_name") or ""),
                    "year": year or prev.get("year"),
                    "rrp": price if price > 0 else prev.get("rrp", 0.0),
                    "image": img_url or prev.get("image", ""),
                    "raw_cat": f"{cat2} {cat3}".strip(),
                }

        # Find series links (/au/bikes-...)
        for m in re.finditer(r'href=["\']?(/au/bikes-[a-z0-9\-]+)["\']?', page_html, re.I):
            series_urls.add(m.group(1))

        # Find direct bikemodel GA4 blocks + link + image
        # Pattern: <a href="/au/..." ... data-ga4_items="[...]">
        for m in re.finditer(
            r'<a\s+[^>]*href=["\']?(/au/[a-z0-9\-]+)["\']?[^>]*data-ga4_items=["\'](\[.*?\])["\'][^>]*>(.*?)</a>',
            page_html,
            re.S | re.I,
        ):
            href = m.group(1)
            if href.startswith("/au/bikes-") or href.startswith("/au/bikes/"):
                continue
            raw_json = html_lib.unescape(m.group(2))
            inner = m.group(3)
            try:
                items = json.loads(raw_json)
                if not items:
                    continue
                it = items[0]
            except Exception:
                continue
            item_id = str(it.get("item_id", ""))
            if not item_id.startswith("bikemodel-"):
                continue
            pid = int(item_id.split("-")[1])
            brand_raw = str(it.get("item_brand", "")).strip()
            brand = parse_brand(brand_raw, str(it.get("item_name", "")))
            if brand not in ("Giant", "Liv"):
                continue

            img_m = re.search(r'src=["\']?(https://images2\.giant-bicycles\.com/[^"\'\s>]+)["\']?', inner)
            img_url = img_m.group(1) if img_m else ""
            year = extract_year("", [], href)
            price = float(it.get("price") or 0.0)
            cat2 = str(it.get("item_category2") or "")
            cat3 = str(it.get("item_category3") or "")

            prev = direct_models.get(pid, {})
            direct_models[pid] = {
                "pid": pid,
                "href": href,
                "brand": brand,
                "raw_name": str(it.get("item_name") or prev.get("raw_name") or ""),
                "year": year or prev.get("year"),
                "rrp": price if price > 0 else prev.get("rrp", 0.0),
                "image": img_url or prev.get("image", ""),
                "raw_cat": f"{cat2} {cat3}".strip(),
            }

    # Fetch 6 top-level bike categories in parallel
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch_text, base_noosa + c) for c in GIANT_MICROSITE_CATEGORIES]
        for f in as_completed(futs):
            try:
                extract_tiles_from_html(f.result())
            except Exception as e:
                print(f"  Warning category fetch: {e}")

    print(f"  Found {len(series_urls)} bike series pages. Fetching models...")
    with ThreadPoolExecutor(max_workers=14) as ex:
        futs = {ex.submit(fetch_text, base_noosa + u): u for u in sorted(series_urls)}
        for f in as_completed(futs):
            u = futs[f]
            try:
                extract_tiles_from_html(f.result(), requested_path=u)
            except Exception:
                pass

    # Also parse /au/sale on Noosa and Bayside right now so their pids are included too!
    microsite_sales: dict[str, dict[int, dict[str, Any]]] = {"noosa": {}, "bayside": {}}
    for store_id, base_url in [("noosa", "https://www.giantnoosa.com.au"), ("bayside", "https://www.giantbayside.com.au")]:
        try:
            sale_html = fetch_text(base_url + "/au/sale")
            # Split into tile groups around data-ga4_items
            # Each tile has <div class=tile-inner> ... </div></div></div>
            tiles = re.split(r'<div[^>]+aria-label=["\']?product["\']?', sale_html)
            for tile in tiles[1:]:
                m_ga = re.search(r'data-ga4_items=["\'](\[.*?\])["\']', tile, re.S)
                if not m_ga:
                    continue
                try:
                    it = json.loads(html_lib.unescape(m_ga.group(1)))[0]
                except Exception:
                    continue
                item_id = str(it.get("item_id", ""))
                if not item_id.startswith("bikemodel-"):
                    continue
                pid = int(item_id.split("-")[1])
                brand = parse_brand(str(it.get("item_brand", "")), str(it.get("item_name", "")))
                if brand not in ("Giant", "Liv"):
                    continue

                href_m = re.search(r'href=["\']?(/au/[a-z0-9\-]+)["\']?', tile)
                href = href_m.group(1) if href_m else ""
                img_m = re.search(r'src=["\']?(https://images2\.giant-bicycles\.com/[^"\'\s>]+)["\']?', tile)
                img_url = img_m.group(1) if img_m else ""
                h3_m = re.search(r'<div\s+class=["\']?h3["\']?>(.*?)</div>', tile, re.S)
                h4_m = re.search(r'<div\s+class=["\']?h4["\']?>(.*?)</div>', tile, re.S)
                cur_m = re.search(r'<span\s+class=["\']?price["\']?>(.*?)</span>', tile, re.S)
                old_m = re.search(r'<span\s+class=["\']?oldprice["\']?>(.*?)</span>', tile, re.S)
                desc_m = re.search(r'<p\s+class=["\']?description["\']?>(.*?)</p>', tile, re.S)

                title_txt = html_lib.unescape(re.sub(r"<[^>]+>", "", h3_m.group(1)).strip()) if h3_m else str(it.get("item_name", ""))
                year_txt = re.sub(r"<[^>]+>", "", h4_m.group(1)).strip() if h4_m else ""
                year = int(year_txt) if year_txt.isdigit() else extract_year(title_txt, [], href)
                raw_price_str = html_lib.unescape(re.sub(r"<[^>]+>", "", cur_m.group(1)).strip()) if cur_m else ""
                raw_old_str = html_lib.unescape(re.sub(r"<[^>]+>", "", old_m.group(1)).strip()) if old_m else ""
                sale_price = parse_price_number(raw_price_str)
                old_price = parse_price_number(raw_old_str)

                desc_clean = ""
                if desc_m:
                    desc_clean = html_lib.unescape(re.sub(r"<br\s*/?>", " | ", desc_m.group(1), flags=re.I))
                    desc_clean = re.sub(r"<[^>]+>", "", desc_clean).strip()
                avail_line = ""
                for part in desc_clean.split("|"):
                    if "available size" in part.lower():
                        avail_line = part.strip()

                note = ""
                m_note = re.search(r"\(([^)]+)\)", raw_price_str)
                if m_note:
                    note = m_note.group(1).strip()

                if sale_price and sale_price > 150:
                    microsite_sales[store_id][pid] = {
                        "pid": pid,
                        "href": href,
                        "brand": brand,
                        "title": title_txt,
                        "year": year,
                        "sale_price": sale_price,
                        "rrp": old_price or sale_price,
                        "sizes": parse_sale_sizes(avail_line, title_txt),
                        "avail_raw": avail_line,
                        "note": note,
                        "image": img_url,
                        "raw_cat": f"{it.get('item_category2', '')} {it.get('item_category3', '')}".strip(),
                    }
                    if pid not in direct_models:
                        direct_models[pid] = {
                            "pid": pid,
                            "href": href,
                            "brand": brand,
                            "raw_name": title_txt,
                            "year": year,
                            "rrp": old_price or sale_price,
                            "image": img_url,
                            "raw_cat": f"{it.get('item_category2', '')} {it.get('item_category3', '')}".strip(),
                        }
        except Exception as e:
            print(f"  Warning fetching {store_id} /au/sale: {e}")

    print(
        f"  Discovered {len(direct_models)} unique Giant/Liv AU bike models "
        f"(Noosa sale bikes: {len(microsite_sales['noosa'])}, Bayside sale bikes: {len(microsite_sales['bayside'])})."
    )

    # Fetch /au/shop/productselector/{pid}/1/true for all discovered models to build 10-digit SKU dictionary & exact sizes!
    sku_to_master: dict[str, dict[str, Any]] = {}
    store_listings: dict[str, list[dict[str, Any]]] = defaultdict(list)

    def fetch_ps(pid: int) -> tuple[int, dict | None]:
        try:
            data = fetch_json(f"{base_noosa}/au/shop/productselector/{pid}/1/true", retries=2, timeout=12)
            return pid, data
        except Exception:
            return pid, None

    print(f"  Fetching SKU & size specs for {len(direct_models)} AU models...")
    ps_results: dict[int, dict] = {}
    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = [ex.submit(fetch_ps, pid) for pid in direct_models]
        for f in as_completed(futs):
            pid, data = f.result()
            if data:
                ps_results[pid] = data

    for pid, meta in direct_models.items():
        ps = ps_results.get(pid) or {}
        prod_info = ps.get("Product") or {}
        exact_name = prod_info.get("Name") or meta["raw_name"]
        brand = parse_brand(prod_info.get("BrandName") or meta["brand"], exact_name) or meta["brand"]
        if brand not in ("Giant", "Liv"):
            continue

        # Try extracting year from image filename (e.g. MY27Propel..., MY25Defy...) if href had no year!
        year = meta["year"]
        if not year and meta.get("image"):
            m_img_yr = re.search(r"/MY(2[0-8])[A-Za-z0-9_-]", meta["image"])
            if m_img_yr:
                year = 2000 + int(m_img_yr.group(1))

        disp_name, norm_name = clean_model_name(exact_name, brand, False)
        pns = ps.get("Partnumbers") or []

        # Official RRP from Partnumbers or meta
        rrp_candidates = [float(p.get("priceOriginal") or p.get("price") or 0) for p in pns if float(p.get("priceOriginal") or p.get("price") or 0) > 0]
        rrp = max(rrp_candidates) if rrp_candidates else float(meta.get("rrp") or 0)

        # Register every 10-digit Giant SKU into sku_to_master
        au_variants = []
        for p in pns:
            code = str(p.get("code") or "").strip()
            sz = normalize_size(p.get("size") or p.get("description"), disp_name)
            color = str(p.get("color") or "").strip()
            p_rrp = float(p.get("priceOriginal") or p.get("price") or rrp)
            stock_obj = p.get("stock") or {}
            # stock.Code > 0 means Giant AU warehouse / Click & Collect has stock available
            au_in_stock = bool(stock_obj.get("Code", 0) > 0 or stock_obj.get("ContainsLocalstock"))
            au_variants.append({
                "sku": code,
                "size": sz,
                "color": color,
                "rrp": p_rrp,
                "au_in_stock": au_in_stock,
            })
            if code:
                sku_to_master[code] = {
                    "brand": brand,
                    "year": year,
                    "display_name": disp_name,
                    "norm_name": norm_name,
                    "size": sz,
                    "color": color,
                    "rrp": p_rrp,
                    "image": meta.get("image", ""),
                    "category": infer_category(meta.get("raw_cat", ""), disp_name),
                }

        # Create listings for Giant Noosa & Giant Bayside:
        # - If pid is on that store's /au/sale, use the store's exact sale price & in-store sale sizes!
        # - Otherwise, if Giant AU has variants in stock (or current range), list at RRP so Noosa/Bayside appear for comparison.
        for store_id, base_url in [("noosa", "https://www.giantnoosa.com.au"), ("bayside", "https://www.giantbayside.com.au")]:
            sale_info = microsite_sales[store_id].get(pid)
            prod_url = base_url + (sale_info["href"] if sale_info and sale_info.get("href") else meta["href"])
            if sale_info:
                s_price = sale_info["sale_price"]
                s_rrp = max(rrp, sale_info["rrp"])
                sale_sizes = sale_info["sizes"]
                variants_out = []
                if au_variants:
                    matched_any = False
                    for av in au_variants:
                        is_sale_size = (not sale_sizes) or (av["size"] in sale_sizes)
                        if is_sale_size:
                            matched_any = True
                            variants_out.append({
                                "size": av["size"],
                                "color": av["color"],
                                "price": s_price,
                                "rrp": s_rrp,
                                "inStock": True,
                                "stockSource": "in_store_sale",
                                "sku": av["sku"],
                            })
                    if not matched_any:
                        for sz in (sale_sizes or ["One Size"]):
                            variants_out.append({
                                "size": sz,
                                "color": "",
                                "price": s_price,
                                "rrp": s_rrp,
                                "inStock": True,
                                "stockSource": "in_store_sale",
                                "sku": "",
                            })
                else:
                    for sz in (sale_sizes or ["One Size"]):
                        variants_out.append({
                            "size": sz,
                            "color": "",
                            "price": s_price,
                            "rrp": s_rrp,
                            "inStock": True,
                            "stockSource": "in_store_sale",
                            "sku": "",
                        })
                store_listings[store_id].append({
                    "storeId": store_id,
                    "brand": brand,
                    "year": sale_info["year"] or year,
                    "displayName": disp_name,
                    "normName": norm_name,
                    "rawTitle": sale_info["title"],
                    "category": infer_category(meta.get("raw_cat", ""), disp_name),
                    "image": meta.get("image") or sale_info.get("image", ""),
                    "url": prod_url,
                    "note": sale_info.get("note", ""),
                    "isStoreSale": True,
                    "officialRrp": s_rrp,
                    "variants": variants_out,
                })
            elif rrp >= 180 and au_variants:
                # Standard Giant AU RRP listing on Giant Noosa / Giant Bayside microsite
                variants_out = [
                    {
                        "size": av["size"],
                        "color": av["color"],
                        "price": av["rrp"],
                        "rrp": av["rrp"],
                        "inStock": av["au_in_stock"],
                        "stockSource": "giant_au_supplier",
                        "sku": av["sku"],
                    }
                    for av in au_variants
                ]
                store_listings[store_id].append({
                    "storeId": store_id,
                    "brand": brand,
                    "year": year,
                    "displayName": disp_name,
                    "normName": norm_name,
                    "rawTitle": exact_name,
                    "category": infer_category(meta.get("raw_cat", ""), disp_name),
                    "image": meta.get("image", ""),
                    "url": prod_url,
                    "note": "",
                    "isStoreSale": False,
                    "officialRrp": rrp,
                    "variants": variants_out,
                })

    print(f"  Mapped {len(sku_to_master)} official 10-digit Giant/Liv AU SKUs.")
    return direct_models, store_listings, sku_to_master


# ---------------------------------------------------------------------------
# 2. SHOPIFY STORES SCRAPER (6 SEQ Competitors)
# ---------------------------------------------------------------------------

def fetch_shopify_store(store: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    store_id = store["id"]
    base_url = store["baseUrl"].rstrip("/")
    collections = store.get("collections", ["bikes"])

    products_by_id: dict[int, dict[str, Any]] = {}

    for col in collections:
        page = 1
        while page <= 12:
            url = f"{base_url}/collections/{col}/products.json?limit=250&page={page}"
            try:
                data = fetch_json(url, retries=3, timeout=18)
                prods = data.get("products") or []
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    break
                break
            except Exception:
                break

            if not prods:
                break
            for p in prods:
                pid = p.get("id")
                if pid and pid not in products_by_id:
                    products_by_id[pid] = p
            if len(prods) < 250:
                break
            page += 1

    parsed_items: list[dict[str, Any]] = []
    for pid, p in products_by_id.items():
        title = str(p.get("title") or "").strip()
        vendor = str(p.get("vendor") or "").strip()
        product_type = str(p.get("product_type") or "").strip()
        handle = str(p.get("handle") or "").strip()
        tags_raw = p.get("tags") or []
        if isinstance(tags_raw, str):
            tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
        else:
            tags = [str(t).strip() for t in tags_raw]

        brand = parse_brand(vendor, title)
        if brand not in ("Giant", "Liv"):
            continue

        variants = p.get("variants") or []
        if not variants:
            continue

        prices = []
        for v in variants:
            try:
                pr = float(v.get("price") or 0)
                cmp_pr = float(v.get("compare_at_price") or 0)
                prices.append(max(pr, cmp_pr))
            except Exception:
                pass
        max_price = max(prices) if prices else 0.0

        if not is_bike_or_frameset(title, product_type, tags, max_price):
            continue

        # Extract MPN tags if present (North Lakes / Brisbane put MPN:9127017120 in tags!)
        mpn_skus = []
        for tg in tags:
            if tg.upper().startswith("MPN:"):
                val = tg.split(":", 1)[1].strip()
                if re.match(r"^\d{9,11}$", val):
                    mpn_skus.append(val)

        # Determine which option index is Size and which is Colour
        options = p.get("options") or []
        size_opt_idx: int | None = None
        color_opt_idx: int | None = None
        for idx, opt in enumerate(options):
            oname = str(opt.get("name") or "").lower()
            if "size" in oname:
                size_opt_idx = idx
            elif "col" in oname or "finish" in oname:
                color_opt_idx = idx

        single_default = (
            len(options) == 1
            and str(options[0].get("name") or "").lower() == "title"
            and len(variants) == 1
            and str(variants[0].get("title") or "").lower() in ("default title", "default")
        )

        year = extract_year(title, tags, handle)
        disp_name, norm_name = clean_model_name(title, brand, single_variant_default=single_default)

        images = p.get("images") or []
        image_url = str(images[0].get("src") or "") if images else ""

        parsed_variants = []
        for idx_v, v in enumerate(variants):
            try:
                price = float(v.get("price") or 0)
            except Exception:
                continue
            if price < 150:
                continue

            cmp_raw = v.get("compare_at_price")
            rrp = 0.0
            if cmp_raw:
                try:
                    cval = float(cmp_raw)
                    if cval >= price:
                        rrp = cval
                except Exception:
                    pass

            opt_vals = [v.get("option1"), v.get("option2"), v.get("option3")]
            raw_sz = ""
            raw_col = ""
            if size_opt_idx is not None and size_opt_idx < 3:
                raw_sz = str(opt_vals[size_opt_idx] or "")
            if color_opt_idx is not None and color_opt_idx < 3:
                raw_col = str(opt_vals[color_opt_idx] or "")

            # If options weren't labeled 'Size', try detecting size among option values
            if not raw_sz and not single_default:
                for ov in opt_vals:
                    if not ov:
                        continue
                    cand = normalize_size(str(ov), "")
                    if cand != "One Size" or str(ov).strip().upper() in ("ONE SIZE", "REGULAR", "OS"):
                        raw_sz = str(ov)
                        break

            sz = normalize_size(raw_sz, title)
            sku_raw = str(v.get("sku") or "").strip()
            sku_10 = sku_raw if re.match(r"^\d{9,11}$", sku_raw) else (mpn_skus[0] if len(mpn_skus) == 1 else "")

            parsed_variants.append({
                "size": sz,
                "color": raw_col.strip(),
                "price": price,
                "rrp": rrp,
                "inStock": bool(v.get("available", False)),
                "stockSource": "shopify",
                "sku": sku_10,
                "rawSku": sku_raw,
            })

        if not parsed_variants:
            continue

        parsed_items.append({
            "storeId": store_id,
            "brand": brand,
            "year": year,
            "displayName": disp_name,
            "normName": norm_name,
            "rawTitle": title,
            "category": infer_category(product_type, disp_name),
            "image": image_url,
            "url": f"{base_url}/products/{handle}",
            "note": "",
            "isStoreSale": any(v["rrp"] > v["price"] for v in parsed_variants),
            "officialRrp": 0.0,
            "mpnSkus": mpn_skus,
            "variants": parsed_variants,
        })

    return store_id, parsed_items


# ---------------------------------------------------------------------------
# 3. CROSS-STORE MODEL RESOLUTION, RRP CONSENSUS & DISCOUNT ENGINE
# ---------------------------------------------------------------------------

def build_unified_catalog(
    store_listings: dict[str, list[dict[str, Any]]],
    sku_to_master: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Unifies bike listings across all 8 SEQ stores into canonical (Brand, Year, Model) records:
      1. Enriches missing year / canonical model name / official RRP using 10-digit Giant SKUs
         (propagated from both Giant AU master AND cross-store Shopify SKUs).
      2. Resolves any remaining year-less listings (e.g. Bikeline) against known years of that
         exact `(brand, normName)` by closest matching RRP.
      3. Merges colour-split listings from the same store (e.g. Indooroopilly '- Black' & '- Blue')
         into one combined store entry per bike.
      4. Calculates authoritative RRP and exact % discount per store and per size.
    """
    all_items: list[dict[str, Any]] = []
    for sid, items in store_listings.items():
        all_items.extend(items)

    # Step A: Propagate 10-digit SKU metadata from Shopify items that DO have explicit years into sku_map
    sku_map = dict(sku_to_master)
    for item in all_items:
        if item.get("year"):
            all_skus = [v.get("sku") for v in item["variants"] if v.get("sku")] + item.get("mpnSkus", [])
            best_rrp = max([v.get("rrp") or v.get("price") or 0 for v in item["variants"]], default=0)
            for sk in all_skus:
                if sk and sk not in sku_map:
                    sku_map[sk] = {
                        "brand": item["brand"],
                        "year": item["year"],
                        "display_name": item["displayName"],
                        "norm_name": item["normName"],
                        "rrp": best_rrp,
                        "image": item.get("image", ""),
                        "category": item["category"],
                    }

    # Step B: Enrich items via 10-digit SKU lookup
    for item in all_items:
        item_skus = [v.get("sku") for v in item["variants"] if v.get("sku")] + item.get("mpnSkus", [])
        matched_master = None
        for sk in item_skus:
            if sk in sku_map:
                matched_master = sku_map[sk]
                break
        if matched_master:
            item["brand"] = matched_master["brand"]
            if not item.get("year") and matched_master.get("year"):
                item["year"] = matched_master["year"]
            # Use Giant AU canonical model spelling when matched by official 10-digit Giant SKU!
            if sk in sku_to_master:
                item["displayName"] = matched_master["display_name"]
                item["normName"] = matched_master["norm_name"]
                if matched_master.get("rrp", 0) > 0:
                    item["officialRrp"] = max(item.get("officialRrp", 0.0), matched_master["rrp"])
            if not item.get("image") and matched_master.get("image"):
                item["image"] = matched_master["image"]

        # Also enrich individual variant sizes from 10-digit SKU when variant had fallback One Size
        for v in item["variants"]:
            sk = v.get("sku")
            if sk and sk in sku_to_master:
                m_sz = sku_to_master[sk].get("size")
                if m_sz and (v["size"] == "One Size" or not v["size"]):
                    v["size"] = m_sz

    # Step C: Build index of known (brand, normName) -> {year: typical_rrp}
    known_years_by_model: dict[tuple[str, str], dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    # Also handle slight alias: "talon 24 disc" vs "talon 24"
    alias_norm_map: dict[tuple[str, str], str] = {}

    for item in all_items:
        yr = item.get("year")
        if yr:
            rrp_est = item.get("officialRrp") or max(
                [(v["rrp"] if v["rrp"] > 0 else v["price"]) for v in item["variants"]],
                default=0.0,
            )
            if rrp_est > 0:
                known_years_by_model[(item["brand"], item["normName"])][yr].append(rrp_est)

    # Map "X disc" -> "X" if "X" exists in Giant AU catalog and "X disc" does not
    known_norms = {k for k in known_years_by_model.keys()}
    for item in all_items:
        key = (item["brand"], item["normName"])
        if key not in known_norms and item["normName"].endswith(" disc"):
            stripped = item["normName"][:-5].strip()
            if (item["brand"], stripped) in known_norms:
                item["normName"] = stripped

    # Resolve missing years using RRP proximity (or latest known year for that exact model)
    for item in all_items:
        if not item.get("year"):
            key = (item["brand"], item["normName"])
            yr_dict = known_years_by_model.get(key)
            if yr_dict:
                item_rrp = max(
                    [(v["rrp"] if v["rrp"] > 0 else v["price"]) for v in item["variants"]],
                    default=0.0,
                )
                best_yr = None
                best_diff = float("inf")
                for cand_yr, rrp_list in yr_dict.items():
                    med_rrp = sorted(rrp_list)[len(rrp_list) // 2]
                    # Prefer year whose RRP is >= item's sale price and closest to item_rrp
                    diff = abs(med_rrp - item_rrp)
                    if med_rrp + 50 < min(v["price"] for v in item["variants"]):
                        diff += 5000
                    if diff < best_diff or (diff == best_diff and (best_yr is None or cand_yr > best_yr)):
                        best_diff = diff
                        best_yr = cand_yr
                item["year"] = best_yr

    # Step D: Group into canonical bike buckets: (brand, year or 0, normName)
    buckets: dict[tuple[str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for item in all_items:
        buckets[(item["brand"], int(item.get("year") or 0), item["normName"])].append(item)

    unified_bikes: list[dict[str, Any]] = []

    for (brand, year, norm_name), items in buckets.items():
        # Pick best display name (prefer Giant Noosa / official AU spelling, else most common)
        noosa_names = [it["displayName"] for it in items if it["storeId"] == "noosa"]
        if noosa_names:
            display_name = noosa_names[0]
        else:
            display_name = Counter(it["displayName"] for it in items).most_common(1)[0][0]

        # Pick best image (prefer official Giant CDN studio photo, else high-res Shopify image)
        giant_imgs = [it["image"] for it in items if "giant-bicycles.com" in (it.get("image") or "")]
        any_imgs = [it["image"] for it in items if it.get("image")]
        image_url = giant_imgs[0] if giant_imgs else (any_imgs[0] if any_imgs else "")

        # Pick category (prefer Framesets > E-Bikes > Kids > Gravel & CX > Road > Mountain > City & Hybrid)
        cats = [it["category"] for it in items if it.get("category") and it["category"] != "Other Bikes"]
        category = Counter(cats).most_common(1)[0][0] if cats else "Other Bikes"

        # Determine authoritative Australian RRP for this canonical model
        official_rrps = [it["officialRrp"] for it in items if it.get("officialRrp", 0) > 0]
        shopify_cmp_rrps = [
            v["rrp"]
            for it in items
            for v in it["variants"]
            if v.get("rrp", 0) > 0
        ]
        all_prices = [
            v["price"]
            for it in items
            for v in it["variants"]
            if v.get("price", 0) > 0
        ]

        if official_rrps:
            canonical_rrp = Counter(official_rrps).most_common(1)[0][0]
        elif shopify_cmp_rrps:
            # Mode of compare_at_price (or median if all distinct)
            cnt = Counter(round(x, 2) for x in shopify_cmp_rrps)
            most_val, most_freq = cnt.most_common(1)[0]
            if most_freq >= 2:
                canonical_rrp = most_val
            else:
                s_cmp = sorted(shopify_cmp_rrps)
                canonical_rrp = s_cmp[len(s_cmp) // 2]
        else:
            canonical_rrp = max(all_prices) if all_prices else 0.0

        # Ensure RRP is at least as high as standard undiscounted price if official RRP was somehow lower
        if not official_rrps and all_prices:
            # Don't let an inflated typo set RRP if no compare_at_price, max(all_prices) is already used
            pass

        if canonical_rrp < 180:
            continue

        # Merge listings per store (handles stores like Indooroopilly that split colours into 2 pages)
        by_store: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for it in items:
            by_store[it["storeId"]].append(it)

        stores_out: dict[str, dict[str, Any]] = {}
        all_sizes_set: set[str] = set()
        in_stock_sizes_any_store: set[str] = set()

        for sid, s_items in by_store.items():
            # Prefer in-store sale item URL if multiple, else first item with in-stock variant
            s_items_sorted = sorted(
                s_items,
                key=lambda x: (
                    not x.get("isStoreSale", False),
                    not any(v["inStock"] for v in x["variants"]),
                ),
            )
            primary = s_items_sorted[0]

            # Combine variants, keeping best in-stock / lowest price per (size, color) and summarizing per size
            per_size: dict[str, dict[str, Any]] = {}
            raw_variants_merged = []
            for it in s_items_sorted:
                for v in it["variants"]:
                    sz = v["size"]
                    all_sizes_set.add(sz)
                    v_price = round(float(v["price"]), 2)
                    v_rrp = canonical_rrp if canonical_rrp >= v_price else max(canonical_rrp, float(v.get("rrp") or v_price))
                    disc_amt = max(0.0, round(v_rrp - v_price, 2))
                    disc_pct = round((disc_amt / v_rrp) * 100.0, 1) if v_rrp > 0 and disc_amt > 0.5 else 0.0

                    if v["inStock"]:
                        in_stock_sizes_any_store.add(sz)

                    raw_variants_merged.append({
                        "size": sz,
                        "color": v.get("color", ""),
                        "price": v_price,
                        "discountPct": disc_pct,
                        "inStock": v["inStock"],
                        "stockSource": v.get("stockSource", ""),
                        "url": it["url"],
                    })

                    existing = per_size.get(sz)
                    # Prioritize IN-STOCK variants over sold-out variants when picking the active price for a size!
                    if existing is None:
                        per_size[sz] = {
                            "size": sz,
                            "price": v_price,
                            "minPriceAll": v_price,
                            "discountPct": disc_pct,
                            "inStock": v["inStock"],
                            "stockSource": v.get("stockSource", ""),
                            "colors": [v["color"]] if v.get("color") else [],
                            "inStockColors": [v["color"]] if (v["inStock"] and v.get("color")) else [],
                            "url": it["url"],
                        }
                    else:
                        existing["minPriceAll"] = min(existing["minPriceAll"], v_price)
                        if v.get("color") and v["color"] not in existing["colors"]:
                            existing["colors"].append(v["color"])
                        if v["inStock"] and v.get("color") and v["color"] not in existing["inStockColors"]:
                            existing["inStockColors"].append(v["color"])

                        # Replace representative price if new variant is inStock and old wasn't, OR same stock state & cheaper
                        if (v["inStock"] and not existing["inStock"]) or (
                            v["inStock"] == existing["inStock"] and v_price < existing["price"]
                        ):
                            existing["price"] = v_price
                            existing["discountPct"] = disc_pct
                            existing["inStock"] = v["inStock"]
                            existing["stockSource"] = v.get("stockSource", "")
                            existing["url"] = it["url"]

            sorted_sizes = sorted(per_size.keys(), key=lambda s: SIZE_SORT_RANK.get(s, 99))
            sizes_dict = {sz: per_size[sz] for sz in sorted_sizes}

            in_stock_entries = [per_size[sz] for sz in sorted_sizes if per_size[sz]["inStock"]]
            all_entries = [per_size[sz] for sz in sorted_sizes]

            # Store headline price: lowest IN-STOCK price if store has stock, else lowest listed price
            active_pool = in_stock_entries if in_stock_entries else all_entries
            best_entry = min(active_pool, key=lambda e: e["price"])
            max_price_in_pool = max(e["price"] for e in active_pool)

            stores_out[sid] = {
                "url": best_entry["url"] or primary["url"],
                "rawTitle": primary["rawTitle"],
                "note": primary.get("note", ""),
                "isStoreSale": any(it.get("isStoreSale") for it in s_items),
                "hasInStock": bool(in_stock_entries),
                "price": best_entry["price"],
                "maxPrice": max_price_in_pool,
                "priceVariesBySize": max_price_in_pool > best_entry["price"] + 1.0,
                "discountPct": best_entry["discountPct"],
                "savings": max(0.0, round(canonical_rrp - best_entry["price"], 2)),
                "inStockSizes": [sz for sz in sorted_sizes if per_size[sz]["inStock"]],
                "outOfStockSizes": [sz for sz in sorted_sizes if not per_size[sz]["inStock"]],
                "sizes": sizes_dict,
            }

        # Filter out pure Giant AU supplier mirror entries that have ZERO stock anywhere AND zero independent SEQ store listings
        non_microsite_stores = [sid for sid in stores_out if sid not in ("noosa", "bayside")]
        any_store_sale = any(st["isStoreSale"] for st in stores_out.values())
        any_in_stock = any(st["hasInStock"] for st in stores_out.values())
        if not non_microsite_stores and not any_store_sale and not any_in_stock:
            continue

        # Compute summary metrics across all 8 stores (prioritizing in-stock deals!)
        in_stock_store_prices = [
            (sid, st["price"], st["discountPct"])
            for sid, st in stores_out.items()
            if st["hasInStock"]
        ]
        all_store_prices = [
            (sid, st["price"], st["discountPct"])
            for sid, st in stores_out.items()
        ]
        price_pool = in_stock_store_prices if in_stock_store_prices else all_store_prices
        lowest_sid, lowest_price, max_discount_pct = min(price_pool, key=lambda x: x[1])

        noosa_entry = stores_out.get("noosa")
        noosa_price = noosa_entry["price"] if noosa_entry else None

        # Competitor lowest IN-STOCK price (excluding Noosa)
        comp_in_stock = [
            (sid, st["price"], st["discountPct"])
            for sid, st in stores_out.items()
            if sid != "noosa" and st["hasInStock"]
        ]
        best_comp_sid = comp_in_stock[0][0] if comp_in_stock else None
        best_comp_price = None
        best_comp_discount = 0.0
        if comp_in_stock:
            best_comp_sid, best_comp_price, best_comp_discount = min(comp_in_stock, key=lambda x: x[1])

        sorted_all_sizes = sorted(all_sizes_set, key=lambda s: SIZE_SORT_RANK.get(s, 99))
        sorted_instock_sizes = sorted(in_stock_sizes_any_store, key=lambda s: SIZE_SORT_RANK.get(s, 99))

        bike_id = re.sub(r"[^a-z0-9]+", "-", f"{brand}-{year or 'na'}-{norm_name}".lower()).strip("-")

        unified_bikes.append({
            "id": bike_id,
            "brand": brand,
            "year": year,
            "model": display_name,
            "fullName": f"{year} {brand} {display_name}".strip() if year else f"{brand} {display_name}",
            "category": category,
            "rrp": round(canonical_rrp, 2),
            "image": image_url,
            "sizes": sorted_all_sizes,
            "inStockSizes": sorted_instock_sizes,
            "storeCount": len(stores_out),
            "inStockStoreCount": sum(1 for st in stores_out.values() if st["hasInStock"]),
            "lowestPrice": lowest_price,
            "lowestStoreId": lowest_sid,
            "maxDiscountPct": max_discount_pct,
            "noosaPrice": noosa_price,
            "bestCompInStockPrice": best_comp_price,
            "bestCompInStockStoreId": best_comp_sid,
            "bestCompInStockDiscountPct": best_comp_discount,
            "undercutsNoosa": bool(
                best_comp_price is not None
                and (noosa_price is not None and best_comp_price < noosa_price - 1.0)
            ),
            "stores": stores_out,
        })

    # Sort default order: bikes with multiple stores & active competitor discounts first, then year desc, model asc
    unified_bikes.sort(
        key=lambda b: (
            -(1 if b["inStockStoreCount"] >= 2 else 0),
            -b["maxDiscountPct"],
            -(b["year"] or 0),
            b["brand"],
            b["model"],
        )
    )
    return unified_bikes


def main() -> int:
    t0 = time.time()
    print("=== SEQ Giant & Liv Daily Price Tracker Scraper ===")

    # 1. Giant Noosa & Giant Bayside + Official AU Catalog
    _, microsite_listings, sku_to_master = fetch_giant_microsite_master_and_sales()

    # 2. Fetch all 6 SEQ Shopify retailers in parallel
    print("[2/3] Fetching live bike pricing & per-size inventory from 6 SEQ Shopify stores...")
    shopify_stores = [s for s in STORES if s["platform"] == "shopify"]
    all_listings: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sid, items in microsite_listings.items():
        all_listings[sid].extend(items)

    store_stats: dict[str, dict[str, Any]] = {}

    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(fetch_shopify_store, s): s for s in shopify_stores}
        for f in as_completed(futs):
            s = futs[f]
            sid = s["id"]
            try:
                _, items = f.result()
                all_listings[sid].extend(items)
                in_stock_cnt = sum(1 for it in items if any(v["inStock"] for v in it["variants"]))
                disc_cnt = sum(1 for it in items if it["isStoreSale"])
                print(f"  - {s['name']:28s}: {len(items):4d} Giant/Liv bikes ({in_stock_cnt} in stock, {disc_cnt} discounted)")
                store_stats[sid] = {"status": "ok", "rawCount": len(items)}
            except Exception as e:
                print(f"  ! ERROR fetching {s['name']}: {e}")
                store_stats[sid] = {"status": "error", "error": str(e), "rawCount": 0}

    for s in STORES:
        if s["platform"] == "giant_microsite":
            sid = s["id"]
            items = all_listings[sid]
            sale_cnt = sum(1 for it in items if it.get("isStoreSale"))
            print(f"  - {s['name']:28s}: {len(items):4d} catalog bikes ({sale_cnt} in-store sale specials)")
            store_stats[sid] = {"status": "ok", "rawCount": len(items), "saleCount": sale_cnt}

    # 3. Unify, normalize models/sizes, compute RRP & % discounts
    print("[3/3] Normalizing models, frame sizes, RRPs, and computing SEQ discounts...")
    bikes = build_unified_catalog(all_listings, sku_to_master)

    # Summary stats per store across unified catalog
    store_summaries = []
    for s in STORES:
        sid = s["id"]
        listed = [b for b in bikes if sid in b["stores"]]
        instock = [b for b in listed if b["stores"][sid]["hasInStock"]]
        discounted_instock = [
            b["stores"][sid]["discountPct"]
            for b in instock
            if b["stores"][sid]["discountPct"] > 0
        ]
        avg_disc = round(sum(discounted_instock) / len(discounted_instock), 1) if discounted_instock else 0.0
        max_disc = max(discounted_instock) if discounted_instock else 0.0
        lowest_wins = sum(
            1
            for b in bikes
            if sid in b["stores"]
            and b["stores"][sid]["hasInStock"]
            and abs(b["stores"][sid]["price"] - b["lowestPrice"]) < 1.0
            and b["maxDiscountPct"] > 0
        )
        store_summaries.append({
            "id": sid,
            "name": s["name"],
            "shortName": s["shortName"],
            "region": s["region"],
            "suburb": s["suburb"],
            "isHome": s["isHome"],
            "platform": s["platform"],
            "baseUrl": s["baseUrl"],
            "status": store_stats.get(sid, {}).get("status", "ok"),
            "listedBikes": len(listed),
            "inStockBikes": len(instock),
            "discountedInStockBikes": len(discounted_instock),
            "avgDiscountPct": avg_disc,
            "maxDiscountPct": max_disc,
            "lowestPriceWins": lowest_wins,
        })

    now_aest = datetime.now(AEST)
    payload = {
        "generatedAt": now_aest.isoformat(timespec="seconds"),
        "generatedAtDisplay": now_aest.strftime("%a %d %b %Y, %I:%M %p AEST"),
        "elapsedSeconds": round(time.time() - t0, 1),
        "totalModels": len(bikes),
        "totalDiscountedModels": sum(1 for b in bikes if b["maxDiscountPct"] > 0),
        "totalUndercuttingNoosa": sum(1 for b in bikes if b["undercutsNoosa"]),
        "stores": store_summaries,
        "sizeOrder": CANONICAL_SIZE_ORDER,
        "bikes": bikes,
    }

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")

    size_kb = OUT_FILE.stat().st_size / 1024.0
    print(
        f"\nDone in {payload['elapsedSeconds']}s! Wrote {len(bikes)} canonical Giant & Liv models "
        f"({payload['totalDiscountedModels']} discounted, {payload['totalUndercuttingNoosa']} undercutting Noosa RRP/price) "
        f"to {OUT_FILE} ({size_kb:.1f} KB)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
