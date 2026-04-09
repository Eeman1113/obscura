#!/usr/bin/env python3
"""
Vintage & Film Camera Price Scraper — India Focus (Mumbai priority)
Research Paper: "The Re-Coming of Vintage Cameras into the Modern World"

Scrapes 27+ Indian websites for cameras under ₹3,000.
Uses OpenRouter LLM for intelligent data extraction from unstructured pages.
"""

import csv
import json
import logging
import os
import re
import sys
import time
import traceback
from datetime import datetime
from urllib.parse import urljoin, quote_plus, urlparse

import requests
from bs4 import BeautifulSoup

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Configuration
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
LLM_MODEL = "google/gemini-2.0-flash-001"
MAX_PRICE_INR = 3000
REQUEST_DELAY = 2.5  # polite delay between requests (seconds)
LLM_DELAY = 1.0
REQUEST_TIMEOUT = 20
CSV_FILE = "vintage_cameras_india.csv"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("camera_scraper")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8,hi;q=0.7",
}

session = requests.Session()
session.headers.update(HEADERS)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Target Sites — 27 Indian sources
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SITES = [
    # ── Shopify-based stores (use JSON API) ──────────────────────
    {
        "id": 1,
        "name": "FilmCam.in — Digicams",
        "type": "shopify",
        "base": "https://filmcam.in",
        "collection": "digicams",
        "location": "India (Online)",
    },
    {
        "id": 2,
        "name": "FilmCam.in — Film Cameras",
        "type": "shopify",
        "base": "https://filmcam.in",
        "collection": "film-cameras",
        "location": "India (Online)",
    },
    {
        "id": 3,
        "name": "FilmCam.in — Instant Cameras",
        "type": "shopify",
        "base": "https://filmcam.in",
        "collection": "instant-cameras",
        "location": "India (Online)",
    },
    {
        "id": 4,
        "name": "FilmCam.in — Point & Shoot",
        "type": "shopify",
        "base": "https://filmcam.in",
        "collection": "point-and-shoot",
        "location": "India (Online)",
    },
    {
        "id": 5,
        "name": "FilmCam.in — All Products",
        "type": "shopify",
        "base": "https://filmcam.in",
        "collection": "all",
        "location": "India (Online)",
    },
    # ── Generic / LLM-assisted scraping ──────────────────────────
    {
        "id": 6,
        "name": "Amazon India — Film Camera",
        "type": "generic",
        "urls": [
            "https://www.amazon.in/s?k=film+camera&rh=p_36%3A-300000",
            "https://www.amazon.in/s?k=vintage+camera&rh=p_36%3A-300000",
            "https://www.amazon.in/s?k=analog+camera&rh=p_36%3A-300000",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 7,
        "name": "Amazon India — Disposable Camera",
        "type": "generic",
        "urls": [
            "https://www.amazon.in/s?k=disposable+camera&rh=p_36%3A-300000",
            "https://www.amazon.in/s?k=instant+camera&rh=p_36%3A-300000",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 8,
        "name": "Flipkart — Film Camera",
        "type": "generic",
        "urls": [
            "https://www.flipkart.com/search?q=film+camera&sort=price_asc",
            "https://www.flipkart.com/search?q=vintage+camera&sort=price_asc",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 9,
        "name": "Flipkart — Analog Camera",
        "type": "generic",
        "urls": [
            "https://www.flipkart.com/search?q=analog+camera&sort=price_asc",
            "https://www.flipkart.com/search?q=instant+camera&sort=price_asc",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 10,
        "name": "IndiaMart — Film Camera",
        "type": "generic",
        "urls": [
            "https://dir.indiamart.com/search.mp?ss=film+camera&price_range=0-3000",
            "https://dir.indiamart.com/search.mp?ss=vintage+camera&price_range=0-3000",
        ],
        "location": "India (B2B/Wholesale)",
    },
    {
        "id": 11,
        "name": "Snapdeal — Film Camera",
        "type": "generic",
        "urls": [
            "https://www.snapdeal.com/search?keyword=film+camera&sort=plth",
            "https://www.snapdeal.com/search?keyword=vintage+camera&sort=plth",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 12,
        "name": "Meesho — Film Camera",
        "type": "generic",
        "urls": [
            "https://www.meesho.com/search?q=film+camera&sort=price_asc",
            "https://www.meesho.com/search?q=vintage+camera&sort=price_asc",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 13,
        "name": "ShopClues — Film Camera",
        "type": "generic",
        "urls": [
            "https://www.shopclues.com/search?q=film+camera&sort_by=sort_price&sort_order=asc",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 14,
        "name": "OLX India — Film Camera Mumbai",
        "type": "generic",
        "urls": [
            "https://www.olx.in/mumbai_g4058997/q-film-camera",
            "https://www.olx.in/mumbai_g4058997/q-vintage-camera",
            "https://www.olx.in/mumbai_g4058997/q-analog-camera",
        ],
        "location": "Mumbai",
    },
    {
        "id": 15,
        "name": "OLX India — Camera All India",
        "type": "generic",
        "urls": [
            "https://www.olx.in/q-film-camera",
            "https://www.olx.in/q-vintage-camera",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 16,
        "name": "Quikr Mumbai — Cameras",
        "type": "generic",
        "urls": [
            "https://mumbai.quikr.com/film-camera/w0?ref=search_page",
            "https://mumbai.quikr.com/vintage-camera/w0?ref=search_page",
        ],
        "location": "Mumbai",
    },
    {
        "id": 17,
        "name": "JJ Mehta — Mumbai Camera Dealer",
        "type": "generic",
        "urls": [
            "https://www.jjmehta.com/cameras.html",
            "https://www.jjmehta.com/digital-cameras.html",
            "https://www.jjmehta.com/film-cameras.html",
        ],
        "location": "Mumbai (Crawford Market)",
    },
    {
        "id": 18,
        "name": "Lomography India",
        "type": "generic",
        "urls": [
            "https://shop.lomography.com/en/cameras?country=IN",
            "https://shop.lomography.com/en/cameras/simple-use-cameras",
        ],
        "location": "International (Ships to India)",
    },
    {
        "id": 19,
        "name": "Cashify — Used Cameras",
        "type": "generic",
        "urls": [
            "https://www.cashify.in/buy/cameras",
            "https://www.cashify.in/buy/digital-cameras",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 20,
        "name": "2GUD (Flipkart Refurbished)",
        "type": "generic",
        "urls": [
            "https://www.2gud.com/search?q=camera&sort=price_asc",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 21,
        "name": "ShootFilmCo",
        "type": "generic",
        "urls": [
            "https://www.shootfilmco.com/collections/cameras",
            "https://www.shootfilmco.com/collections/film-cameras",
        ],
        "location": "International (Ships to India)",
    },
    {
        "id": 22,
        "name": "Retrographica",
        "type": "generic",
        "urls": [
            "https://retrographica.in/collections/cameras",
            "https://retrographica.in/collections/all",
        ],
        "location": "India (Online)",
    },
    {
        "id": 23,
        "name": "CameraJi",
        "type": "generic",
        "urls": [
            "https://www.cameraji.in/cameras",
            "https://www.cameraji.in/film-cameras",
        ],
        "location": "India (Online)",
    },
    {
        "id": 24,
        "name": "Camera Land India",
        "type": "generic",
        "urls": [
            "https://cameraland.in/product-category/cameras/",
            "https://cameraland.in/product-category/film-cameras/",
        ],
        "location": "India (Online)",
    },
    {
        "id": 25,
        "name": "FotoGenix",
        "type": "generic",
        "urls": [
            "https://fotogenix.in/product-category/cameras/",
        ],
        "location": "India (Online)",
    },
    {
        "id": 26,
        "name": "Tata CLiQ — Cameras",
        "type": "generic",
        "urls": [
            "https://www.tatacliq.com/search/?searchCategory=all&text=film+camera",
            "https://www.tatacliq.com/search/?searchCategory=all&text=vintage+camera",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 27,
        "name": "Reliance Digital — Cameras",
        "type": "generic",
        "urls": [
            "https://www.reliancedigital.in/search?q=film+camera:price-asc",
            "https://www.reliancedigital.in/search?q=instant+camera:price-asc",
        ],
        "location": "India (Pan-India)",
    },
    {
        "id": 28,
        "name": "Croma — Cameras",
        "type": "generic",
        "urls": [
            "https://www.croma.com/searchB?q=film+camera%3Arelevance&text=film+camera",
            "https://www.croma.com/searchB?q=instant+camera%3Arelevance&text=instant+camera",
        ],
        "location": "India (Pan-India / Mumbai HQ)",
    },
    {
        "id": 29,
        "name": "Paytm Mall — Cameras",
        "type": "generic",
        "urls": [
            "https://paytmmall.com/shop/search?q=film+camera&from=organic&child_site_id=6",
        ],
        "location": "India (Pan-India)",
    },
]


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# HTTP helpers
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def fetch(url, accept_json=False):
    """Fetch a URL with polite rate-limiting and error handling."""
    time.sleep(REQUEST_DELAY)
    headers = dict(session.headers)
    if accept_json:
        headers["Accept"] = "application/json"
    try:
        r = session.get(url, timeout=REQUEST_TIMEOUT, headers=headers, allow_redirects=True)
        r.raise_for_status()
        log.info(f"  ✓ {r.status_code} — {url[:90]}")
        return r
    except requests.exceptions.HTTPError as e:
        log.warning(f"  ✗ HTTP {e.response.status_code} — {url[:90]}")
    except requests.exceptions.ConnectionError:
        log.warning(f"  ✗ Connection failed — {url[:90]}")
    except requests.exceptions.Timeout:
        log.warning(f"  ✗ Timeout — {url[:90]}")
    except Exception as e:
        log.warning(f"  ✗ {type(e).__name__}: {e} — {url[:90]}")
    return None


def clean_html_for_llm(html, max_chars=12000):
    """Strip scripts/styles/nav and truncate for LLM consumption."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg", "iframe", "link", "meta"]):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    # collapse whitespace
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r" {2,}", " ", text)
    return text[:max_chars]


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# LLM-based extraction via OpenRouter
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LLM_SYSTEM_PROMPT = """You are a data extraction assistant for an academic research project on vintage cameras in India.
Given text content scraped from an Indian e-commerce or camera listing website, extract ALL camera product listings.

For EACH camera listing found, return a JSON object with these fields:
- "name": Full camera model name (e.g., "Canon AE-1 Program")
- "price": Price as a number in INR (just the number, no currency symbol). If price is not in INR, convert roughly or set null.
- "condition": One of: "New", "Like New", "Excellent", "Good", "Fair", "For Parts", "Unknown"
- "camera_type": One of: "Film SLR", "Film Point & Shoot", "Film Rangefinder", "Digital Compact", "Instant", "Disposable", "Medium Format", "TLR", "Other"
- "brand": Camera manufacturer (e.g., "Canon", "Nikon", "Kodak", "Fujifilm")
- "description": Brief 1-2 sentence description (from listing)

Rules:
- Only include actual camera listings (not accessories, bags, film rolls, lenses, etc.)
- If a price is shown as a range, use the lower value
- If you find no cameras, return an empty array []
- Return ONLY valid JSON — an array of objects. No markdown, no explanation.
"""


def extract_with_llm(page_text, source_name, source_url):
    """Send cleaned page text to OpenRouter for structured extraction."""
    if not page_text or len(page_text.strip()) < 50:
        return []

    time.sleep(LLM_DELAY)

    user_msg = (
        f"Source: {source_name}\n"
        f"URL: {source_url}\n\n"
        f"Page content:\n{page_text}"
    )

    try:
        r = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/vintage-camera-research",
            },
            json={
                "model": LLM_MODEL,
                "messages": [
                    {"role": "system", "content": LLM_SYSTEM_PROMPT},
                    {"role": "user", "content": user_msg},
                ],
                "temperature": 0.1,
                "max_tokens": 4000,
            },
            timeout=60,
        )
        r.raise_for_status()
        data = r.json()

        content = data["choices"][0]["message"]["content"]
        # Strip markdown code fences if present
        content = re.sub(r"^```(?:json)?\s*", "", content.strip())
        content = re.sub(r"\s*```$", "", content.strip())

        listings = json.loads(content)
        if not isinstance(listings, list):
            listings = [listings]

        log.info(f"    LLM extracted {len(listings)} camera(s)")
        return listings

    except json.JSONDecodeError as e:
        log.warning(f"    LLM returned invalid JSON: {e}")
        return []
    except requests.exceptions.RequestException as e:
        log.warning(f"    LLM API error: {e}")
        return []
    except (KeyError, IndexError) as e:
        log.warning(f"    Unexpected LLM response format: {e}")
        return []


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Shopify Scraper (structured JSON API)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def scrape_shopify(site):
    """Scrape Shopify stores using their products.json API — no LLM needed."""
    results = []
    collection = site["collection"]
    base = site["base"].rstrip("/")

    for page in range(1, 6):  # up to 5 pages
        url = f"{base}/collections/{collection}/products.json?limit=250&page={page}"
        r = fetch(url, accept_json=True)
        if not r:
            break

        try:
            data = r.json()
        except json.JSONDecodeError:
            log.warning(f"    Non-JSON response from {url}")
            break

        products = data.get("products", [])
        if not products:
            break

        for p in products:
            variants = p.get("variants", [{}])
            price_str = variants[0].get("price", "0") if variants else "0"
            try:
                price = float(price_str)
            except (ValueError, TypeError):
                price = 0.0

            # Clean description
            body_html = p.get("body_html", "") or ""
            desc = BeautifulSoup(body_html, "lxml").get_text(separator=" ", strip=True)[:300]

            # Determine camera type from tags/title
            tags = [t.lower() for t in p.get("tags", [])]
            title_lower = p.get("title", "").lower()
            cam_type = guess_camera_type(title_lower, " ".join(tags), desc.lower())

            # Determine condition from description/tags
            condition = guess_condition(desc, " ".join(tags))

            available = any(v.get("available", False) for v in variants)

            results.append({
                "name": p.get("title", "Unknown"),
                "price": price,
                "condition": condition,
                "camera_type": cam_type,
                "brand": p.get("vendor", "Unknown"),
                "source": site["name"],
                "url": f"{base}/products/{p.get('handle', '')}",
                "description": desc[:200],
                "location": site.get("location", "India"),
                "available": "Yes" if available else "Sold Out",
                "scraped_at": datetime.now().isoformat(),
            })

        log.info(f"    Page {page}: {len(products)} products")

    return results


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Generic Scraper (HTML + LLM)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def scrape_generic(site):
    """Scrape any website by fetching HTML, cleaning it, and using the LLM to extract data."""
    results = []
    for url in site.get("urls", []):
        r = fetch(url)
        if not r:
            continue

        html = r.text
        # First try HTML-based extraction for known structures
        html_results = try_html_extraction(html, url, site["name"])
        if html_results:
            for item in html_results:
                item.setdefault("source", site["name"])
                item.setdefault("url", url)
                item.setdefault("location", site.get("location", "India"))
                item.setdefault("available", "Unknown")
                item.setdefault("scraped_at", datetime.now().isoformat())
            results.extend(html_results)
            continue

        # Fall back to LLM extraction
        cleaned = clean_html_for_llm(html)
        if len(cleaned.strip()) < 100:
            log.info(f"    Page too short/empty, skipping LLM")
            continue

        llm_results = extract_with_llm(cleaned, site["name"], url)
        for item in llm_results:
            item.setdefault("source", site["name"])
            item.setdefault("url", url)
            item.setdefault("location", site.get("location", "India"))
            item.setdefault("available", "Unknown")
            item.setdefault("scraped_at", datetime.now().isoformat())
        results.extend(llm_results)

    return results


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# HTML-based extraction for known site structures
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def try_html_extraction(html, url, source_name):
    """Try to extract camera listings using known HTML patterns."""
    soup = BeautifulSoup(html, "lxml")
    domain = urlparse(url).netloc.lower()
    results = []

    # ── Shopify-themed HTML pages (not JSON) ──
    if _is_shopify_html(soup):
        products = soup.select(".product-card, .grid-product, .product-item, .card--product")
        for card in products:
            name_el = card.select_one(".product-card__title, .grid-product__title, .product-item__title, .card__heading a, h3 a, h2 a")
            price_el = card.select_one(".price, .product-price, .money, .price__regular .price-item")
            name = name_el.get_text(strip=True) if name_el else None
            price = parse_price(price_el.get_text(strip=True)) if price_el else None
            if name:
                link = name_el.get("href") if name_el and name_el.name == "a" else None
                if not link:
                    a_tag = card.select_one("a[href]")
                    link = a_tag["href"] if a_tag else None
                full_url = urljoin(url, link) if link else url
                results.append({
                    "name": name,
                    "price": price,
                    "condition": "Unknown",
                    "camera_type": guess_camera_type(name.lower(), "", ""),
                    "brand": guess_brand(name),
                    "description": "",
                    "url": full_url,
                })
        if results:
            log.info(f"    HTML (Shopify): extracted {len(results)} items")
            return results

    # ── Generic product cards ──
    product_selectors = [
        ".product", ".product-card", ".s-result-item", ".product-tuple",
        "[data-component-type='s-search-result']", ".search-result",
        ".listing-card", ".item-card", "._2kHMtA", ".product-base",
    ]
    for sel in product_selectors:
        cards = soup.select(sel)
        if len(cards) >= 2:  # at least 2 products to be confident
            for card in cards:
                name = _extract_product_name(card)
                price = _extract_product_price(card)
                if name:
                    link_el = card.select_one("a[href]")
                    link = urljoin(url, link_el["href"]) if link_el else url
                    results.append({
                        "name": name,
                        "price": price,
                        "condition": "Unknown",
                        "camera_type": guess_camera_type(name.lower(), "", ""),
                        "brand": guess_brand(name),
                        "description": "",
                        "url": link,
                    })
            if results:
                log.info(f"    HTML (generic): extracted {len(results)} items")
                return results

    return []  # couldn't extract — will fall back to LLM


def _is_shopify_html(soup):
    """Check if page is Shopify-based."""
    for meta in soup.select("meta[name], meta[content]"):
        if "shopify" in str(meta).lower():
            return True
    for script in soup.select("script[src]"):
        if "shopify" in (script.get("src", "") or "").lower():
            return True
    return False


def _extract_product_name(card):
    """Extract product name from a card element."""
    for sel in ["h2", "h3", "h4", ".title", ".name", ".product-name",
                ".product-title", "a.product-link", "[data-name]"]:
        el = card.select_one(sel)
        if el:
            text = el.get_text(strip=True)
            if 5 < len(text) < 200:
                return text
    return None


def _extract_product_price(card):
    """Extract price from a card element."""
    for sel in [".price", ".money", ".product-price", "span[class*='price']",
                ".a-price-whole", "._30jeq3", ".price-current"]:
        el = card.select_one(sel)
        if el:
            return parse_price(el.get_text(strip=True))
    # Fallback: look for ₹ or Rs pattern
    text = card.get_text()
    match = re.search(r"[₹Rs.INR\s]*([\d,]+(?:\.\d{2})?)", text)
    if match:
        return parse_price(match.group(1))
    return None


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Utility Functions
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def parse_price(text):
    """Extract numeric price from text like '₹2,499.00' or 'Rs. 1500'."""
    if not text:
        return None
    cleaned = re.sub(r"[^\d.]", "", text.replace(",", ""))
    try:
        return float(cleaned)
    except ValueError:
        return None


CAMERA_BRANDS = [
    "canon", "nikon", "sony", "fujifilm", "fuji", "kodak", "olympus",
    "pentax", "minolta", "konica", "leica", "contax", "yashica", "mamiya",
    "hasselblad", "rolleiflex", "rollei", "polaroid", "lomography", "lomo",
    "ricoh", "panasonic", "samsung", "agfa", "praktica", "zenit", "kiev",
    "holga", "diana", "vivitar", "chinon", "cosina", "petri", "miranda",
    "topcon", "voigtlander", "bronica", "instax",
]


def guess_brand(name):
    """Guess camera brand from product name."""
    name_lower = name.lower()
    for brand in CAMERA_BRANDS:
        if brand in name_lower:
            return brand.title()
    return "Unknown"


def guess_camera_type(title, tags, description):
    """Guess camera type from text."""
    combined = f"{title} {tags} {description}".lower()
    if any(w in combined for w in ["instant", "instax", "polaroid"]):
        return "Instant"
    if any(w in combined for w in ["disposable", "single use", "single-use"]):
        return "Disposable"
    if any(w in combined for w in ["slr", "reflex"]) and "digital" not in combined:
        return "Film SLR"
    if any(w in combined for w in ["rangefinder"]):
        return "Film Rangefinder"
    if any(w in combined for w in ["point and shoot", "point-and-shoot", "compact", "p&s"]):
        return "Film Point & Shoot"
    if any(w in combined for w in ["medium format", "120 film", "6x6", "6x7", "6x4.5"]):
        return "Medium Format"
    if any(w in combined for w in ["tlr", "twin lens"]):
        return "TLR"
    if any(w in combined for w in ["digital", "digicam", "digi"]):
        return "Digital Compact"
    if any(w in combined for w in ["film", "analog", "analogue", "35mm", "vintage"]):
        return "Film (General)"
    return "Other"


def guess_condition(description, tags):
    """Guess condition from description text."""
    combined = f"{description} {tags}".lower()
    if any(w in combined for w in ["mint", "brand new", "sealed", "unused"]):
        return "Mint"
    if any(w in combined for w in ["like new", "barely used"]):
        return "Like New"
    if any(w in combined for w in ["excellent", "great condition"]):
        return "Excellent"
    if any(w in combined for w in ["good", "working", "tested"]):
        return "Good"
    if any(w in combined for w in ["fair", "signs of use", "wear"]):
        return "Fair"
    if any(w in combined for w in ["parts", "as-is", "for parts", "not working", "broken"]):
        return "For Parts"
    return "Unknown"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# CSV Writer
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CSV_COLUMNS = [
    "name", "price", "price_bucket", "condition", "camera_type", "brand",
    "source", "url", "location", "available", "description", "scraped_at",
]


def add_price_bucket(item):
    """Add a price bucket column for analysis."""
    price = item.get("price")
    if price is None:
        item["price_bucket"] = "Unknown"
    elif price <= 500:
        item["price_bucket"] = "Under ₹500"
    elif price <= 1000:
        item["price_bucket"] = "₹500–1,000"
    elif price <= 2000:
        item["price_bucket"] = "₹1,000–2,000"
    elif price <= 3000:
        item["price_bucket"] = "₹2,000–3,000"
    else:
        item["price_bucket"] = "Above ₹3,000"


def normalize_result(item):
    """Normalize a result dict to ensure all CSV columns exist."""
    normalized = {}
    for col in CSV_COLUMNS:
        val = item.get(col, "")
        if val is None:
            val = ""
        if isinstance(val, float):
            val = round(val, 2)
        normalized[col] = val
    return normalized


def deduplicate(results):
    """Remove duplicate listings based on name + source."""
    seen = set()
    unique = []
    for item in results:
        key = (
            re.sub(r"\s+", " ", item.get("name", "").lower().strip()),
            item.get("source", "").lower(),
        )
        if key not in seen:
            seen.add(key)
            unique.append(item)
    log.info(f"Deduplicated: {len(results)} → {len(unique)} listings")
    return unique


def save_csv(results, filepath):
    """Save results to CSV file."""
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for item in results:
            add_price_bucket(item)
            writer.writerow(normalize_result(item))
    log.info(f"Saved {len(results)} listings to {filepath}")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Main Pipeline
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def main():
    log.info("=" * 60)
    log.info("Vintage Camera Scraper — India Focus")
    log.info(f"Max price: ₹{MAX_PRICE_INR:,}")
    log.info(f"Target sites: {len(SITES)}")
    log.info("=" * 60)

    all_results = []
    site_stats = []

    for site in SITES:
        site_name = site["name"]
        log.info(f"\n[{site['id']}/{len(SITES)}] {site_name}")
        log.info("-" * 50)

        try:
            if site["type"] == "shopify":
                results = scrape_shopify(site)
            else:
                results = scrape_generic(site)
        except Exception as e:
            log.error(f"  FAILED: {type(e).__name__}: {e}")
            traceback.print_exc()
            results = []

        site_stats.append({"name": site_name, "found": len(results)})
        all_results.extend(results)
        log.info(f"  → {len(results)} cameras found")

    # ── Post-processing ──────────────────────────────────────────
    log.info("\n" + "=" * 60)
    log.info("Post-processing...")

    # Deduplicate
    all_results = deduplicate(all_results)

    # Separate into under and over budget
    under_budget = [r for r in all_results if r.get("price") is not None and r["price"] <= MAX_PRICE_INR]
    over_budget = [r for r in all_results if r.get("price") is not None and r["price"] > MAX_PRICE_INR]
    unknown_price = [r for r in all_results if r.get("price") is None or r["price"] == ""]

    # Sort by price
    under_budget.sort(key=lambda x: x.get("price") or 0)
    over_budget.sort(key=lambda x: x.get("price") or 0)

    # Save all results (with price bucket indicator)
    all_sorted = under_budget + unknown_price + over_budget
    save_csv(all_sorted, CSV_FILE)

    # Also save under-budget only
    under_budget_file = CSV_FILE.replace(".csv", "_under_3k.csv")
    save_csv(under_budget, under_budget_file)

    # ── Summary ──────────────────────────────────────────────────
    log.info("\n" + "=" * 60)
    log.info("SCRAPING SUMMARY")
    log.info("=" * 60)
    for stat in site_stats:
        status = f"{stat['found']} cameras" if stat["found"] > 0 else "no data"
        log.info(f"  {stat['name']:<45} {status}")
    log.info("-" * 60)
    log.info(f"  Total listings found:     {len(all_results)}")
    log.info(f"  Under ₹{MAX_PRICE_INR:,}:              {len(under_budget)}")
    log.info(f"  Over ₹{MAX_PRICE_INR:,}:               {len(over_budget)}")
    log.info(f"  Unknown price:            {len(unknown_price)}")
    log.info(f"  Output: {CSV_FILE}")
    log.info(f"  Filtered output: {under_budget_file}")
    log.info("=" * 60)

    # ── Print preview of cheapest cameras ────────────────────────
    if under_budget:
        log.info("\nTOP 10 CHEAPEST CAMERAS:")
        for i, cam in enumerate(under_budget[:10], 1):
            price_str = f"₹{cam['price']:,.0f}" if cam.get("price") else "N/A"
            log.info(f"  {i:2d}. {cam['name'][:50]:<50} {price_str:>10}  [{cam.get('source', '')}]")

    return all_results


if __name__ == "__main__":
    results = main()
