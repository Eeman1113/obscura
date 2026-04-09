#!/usr/bin/env python3
"""
Second-pass scraper for newly discovered Indian vintage camera websites.
Appends results to the main CSV.
"""

import csv
import json
import logging
import os
import re
import time
from datetime import datetime
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("extra_scraper")

OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
LLM_MODEL = "google/gemini-2.0-flash-001"
DELAY = 2.5
TIMEOUT = 20
CSV_FILE = "vintage_cameras_extra.csv"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
}

session = requests.Session()
session.headers.update(HEADERS)


# ── New sites from research ──────────────────────────────────────
EXTRA_SITES = [
    # Shopify stores (JSON API)
    {
        "name": "Camera Club India",
        "type": "shopify",
        "base": "https://cameraclub.in",
        "collections": ["film-cameras", "cameras", "all"],
        "location": "India (Online)",
    },
    {
        "name": "Srishti Digilife",
        "type": "shopify",
        "base": "https://www.srishtidigilife.co.in",
        "collections": ["film-camera", "cameras", "all"],
        "location": "India (Online)",
    },
    {
        "name": "Vintage Cameras India",
        "type": "shopify",
        "base": "https://vintagecameras.in",
        "collections": ["cameras", "film-cameras", "vintage-cameras", "all"],
        "location": "India (Online)",
    },
    {
        "name": "Film Foto Store (Bangalore)",
        "type": "shopify",
        "base": "https://filmfotostore.com",
        "collections": ["cameras", "film-cameras", "vintage-cameras", "all"],
        "location": "Bangalore, India",
    },
    {
        "name": "Panchrome Project (Mumbai)",
        "type": "shopify",
        "base": "https://www.panchromeproject.com",
        "collections": ["cameras", "film-cameras", "all"],
        "location": "Mumbai, India",
    },
    {
        "name": "Sharp Imaging",
        "type": "shopify",
        "base": "https://sharpi.in",
        "collections": ["cameras", "film-cameras", "all"],
        "location": "Ahmednagar, India",
    },
    # Generic sites (LLM extraction)
    {
        "name": "JJ Mehta (Mumbai - Films/Cameras)",
        "type": "generic",
        "urls": [
            "https://www.jjmehta.com/category/820408/roll-films-camera/",
            "https://www.jjmehta.com/",
        ],
        "location": "Mumbai (Dadar West)",
    },
    {
        "name": "Etsy India — Vintage Film Cameras",
        "type": "generic",
        "urls": [
            "https://www.etsy.com/in-en/market/vintage_film_camera?explicit=1&ship_to=IN",
            "https://www.etsy.com/in-en/market/film_camera_india",
        ],
        "location": "International (Ships to India)",
    },
]


def fetch(url, accept_json=False):
    time.sleep(DELAY)
    headers = dict(session.headers)
    if accept_json:
        headers["Accept"] = "application/json"
    try:
        r = session.get(url, timeout=TIMEOUT, headers=headers, allow_redirects=True)
        r.raise_for_status()
        log.info(f"  OK {r.status_code} — {url[:90]}")
        return r
    except requests.exceptions.HTTPError as e:
        log.warning(f"  HTTP {e.response.status_code} — {url[:90]}")
    except requests.exceptions.ConnectionError:
        log.warning(f"  Connection failed — {url[:90]}")
    except requests.exceptions.Timeout:
        log.warning(f"  Timeout — {url[:90]}")
    except Exception as e:
        log.warning(f"  {type(e).__name__} — {url[:90]}")
    return None


def clean_html(html, max_chars=12000):
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg", "iframe", "link", "meta"]):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text[:max_chars]


def extract_with_llm(text, source, url):
    if not text or len(text.strip()) < 80:
        return []
    time.sleep(1)
    prompt = f"""Extract ALL camera product listings from this Indian camera website.
For each camera return JSON with: name, price (INR number), condition, camera_type, brand, description (1 sentence).
Only include actual cameras. Return a JSON array. If none found, return [].

Source: {source}
URL: {url}

Content:
{text}"""
    try:
        r = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
            json={"model": LLM_MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1, "max_tokens": 4000},
            timeout=60,
        )
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        content = re.sub(r"^```(?:json)?\s*", "", content.strip())
        content = re.sub(r"\s*```$", "", content.strip())
        items = json.loads(content)
        if not isinstance(items, list):
            items = [items]
        log.info(f"    LLM: {len(items)} cameras")
        return items
    except Exception as e:
        log.warning(f"    LLM error: {e}")
        return []


CAMERA_BRANDS = [
    "canon", "nikon", "sony", "fujifilm", "fuji", "kodak", "olympus",
    "pentax", "minolta", "konica", "leica", "contax", "yashica", "mamiya",
    "hasselblad", "rollei", "polaroid", "lomography", "lomo", "ricoh",
    "panasonic", "agfa", "praktica", "zenit", "holga", "diana", "vivitar",
    "chinon", "cosina", "voigtlander",
]


def guess_brand(name):
    for b in CAMERA_BRANDS:
        if b in name.lower():
            return b.title()
    return "Unknown"


def guess_type(name, desc=""):
    combined = f"{name} {desc}".lower()
    if any(w in combined for w in ["instant", "instax", "polaroid"]): return "Instant"
    if any(w in combined for w in ["slr"]) and "digital" not in combined: return "Film SLR"
    if any(w in combined for w in ["rangefinder"]): return "Film Rangefinder"
    if any(w in combined for w in ["point and shoot", "point-and-shoot", "compact"]): return "Film Point & Shoot"
    if any(w in combined for w in ["medium format", "120", "6x"]): return "Medium Format"
    if any(w in combined for w in ["digital", "digicam"]): return "Digital Compact"
    if any(w in combined for w in ["film", "analog", "35mm", "vintage"]): return "Film (General)"
    return "Other"


def guess_condition(desc):
    d = desc.lower()
    if any(w in d for w in ["mint", "brand new", "sealed"]): return "Mint"
    if any(w in d for w in ["like new"]): return "Like New"
    if any(w in d for w in ["excellent"]): return "Excellent"
    if any(w in d for w in ["good", "working", "tested"]): return "Good"
    if any(w in d for w in ["fair", "wear"]): return "Fair"
    if any(w in d for w in ["parts", "as-is", "not working"]): return "For Parts"
    return "Unknown"


def scrape_shopify(site):
    results = []
    base = site["base"].rstrip("/")
    for coll in site["collections"]:
        for page in range(1, 4):
            url = f"{base}/collections/{coll}/products.json?limit=250&page={page}"
            r = fetch(url, accept_json=True)
            if not r:
                break
            try:
                data = r.json()
            except json.JSONDecodeError:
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
                    price = 0
                body = p.get("body_html", "") or ""
                desc = BeautifulSoup(body, "lxml").get_text(separator=" ", strip=True)[:300]
                title = p.get("title", "Unknown")
                available = any(v.get("available", False) for v in variants)
                results.append({
                    "name": title,
                    "price": price,
                    "condition": guess_condition(desc),
                    "camera_type": guess_type(title, desc),
                    "brand": p.get("vendor", "") or guess_brand(title),
                    "source": site["name"],
                    "url": f"{base}/products/{p.get('handle', '')}",
                    "description": desc[:200],
                    "location": site.get("location", "India"),
                    "available": "Yes" if available else "Sold Out",
                    "scraped_at": datetime.now().isoformat(),
                })
            log.info(f"    Page {page}: {len(products)} products")
    return results


def scrape_generic(site):
    results = []
    for url in site.get("urls", []):
        r = fetch(url)
        if not r:
            continue
        cleaned = clean_html(r.text)
        if len(cleaned.strip()) < 100:
            log.info(f"    Too short, skipping")
            continue
        items = extract_with_llm(cleaned, site["name"], url)
        for item in items:
            item.setdefault("source", site["name"])
            item.setdefault("url", url)
            item.setdefault("location", site.get("location", "India"))
            item.setdefault("available", "Unknown")
            item.setdefault("scraped_at", datetime.now().isoformat())
            if not item.get("brand"):
                item["brand"] = guess_brand(item.get("name", ""))
            if not item.get("camera_type"):
                item["camera_type"] = guess_type(item.get("name", ""), item.get("description", ""))
        results.extend(items)
    return results


CSV_COLUMNS = [
    "name", "price", "condition", "camera_type", "brand",
    "source", "url", "location", "available", "description", "scraped_at",
]


def main():
    log.info("=" * 60)
    log.info("Extra Sites Scraper — Newly Discovered Indian Camera Stores")
    log.info("=" * 60)

    all_results = []
    for i, site in enumerate(EXTRA_SITES, 1):
        log.info(f"\n[{i}/{len(EXTRA_SITES)}] {site['name']}")
        log.info("-" * 50)
        try:
            if site["type"] == "shopify":
                results = scrape_shopify(site)
            else:
                results = scrape_generic(site)
        except Exception as e:
            log.error(f"  FAILED: {e}")
            results = []
        log.info(f"  -> {len(results)} items found")
        all_results.extend(results)

    # Deduplicate
    seen = set()
    unique = []
    for r in all_results:
        key = re.sub(r"\s+", " ", r.get("name", "").lower().strip())
        if key not in seen and len(key) > 3:
            seen.add(key)
            unique.append(r)

    log.info(f"\nTotal: {len(unique)} unique items (from {len(all_results)} raw)")

    # Save
    with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for item in unique:
            row = {col: item.get(col, "") for col in CSV_COLUMNS}
            if row["price"] and isinstance(row["price"], float):
                row["price"] = round(row["price"], 2)
            writer.writerow(row)

    log.info(f"Saved to {CSV_FILE}")

    # Summary
    cameras_under_3k = [r for r in unique if r.get("price") and float(r.get("price", 0) or 0) <= 3000 and float(r.get("price", 0) or 0) > 0]
    log.info(f"Cameras under Rs 3,000: {len(cameras_under_3k)}")
    for cam in sorted(cameras_under_3k, key=lambda x: float(x.get("price", 0) or 0))[:15]:
        price = float(cam.get("price", 0) or 0)
        log.info(f"  {cam['name'][:55]:<55} Rs.{price:>8,.0f}  [{cam.get('source', '')}]")


if __name__ == "__main__":
    main()
