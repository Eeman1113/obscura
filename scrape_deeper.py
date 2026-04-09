#!/usr/bin/env python3
"""
Deeper scrape: More pages, more queries from sites we know work.
Also tries new approaches for sites that failed before.
"""

import csv, json, logging, os, re, time
from datetime import datetime
from urllib.parse import quote_plus
import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("deep")

OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
LLM_MODEL = "google/gemini-2.0-flash-001"
DELAY = 2.0
TIMEOUT = 20

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
}
session = requests.Session()
session.headers.update(HEADERS)

all_results = []


def fetch(url, accept_json=False):
    time.sleep(DELAY)
    h = dict(session.headers)
    if accept_json:
        h["Accept"] = "application/json"
    try:
        r = session.get(url, timeout=TIMEOUT, headers=h, allow_redirects=True)
        r.raise_for_status()
        log.info(f"  OK {r.status_code} — {url[:100]}")
        return r
    except Exception as e:
        log.warning(f"  FAIL — {url[:80]} — {type(e).__name__}")
        return None


def extract_llm(text, source, url):
    if not text or len(text.strip()) < 80:
        return []
    time.sleep(0.8)
    try:
        r = requests.post("https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
            json={"model": LLM_MODEL, "temperature": 0.1, "max_tokens": 4000,
                  "messages": [{"role": "user", "content":
                      f"Extract ALL camera listings from this Indian website page. Return JSON array with: name, price (INR number), brand, condition, camera_type (Film SLR/Film Point & Shoot/Film Rangefinder/Digital/Instant/Medium Format/Other), description (1 line). Only actual cameras, not accessories or film rolls. Return [] if none.\n\nSource: {source}\nURL: {url}\n\n{text[:10000]}"}]},
            timeout=60)
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        content = re.sub(r"^```(?:json)?\s*", "", content.strip())
        content = re.sub(r"\s*```$", "", content.strip())
        items = json.loads(content)
        if not isinstance(items, list): items = [items]
        log.info(f"    LLM: {len(items)} cameras")
        return items
    except Exception as e:
        log.warning(f"    LLM: {e}")
        return []


def clean_html(html):
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script","style","nav","footer","header","noscript","svg","iframe","link","meta"]):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    return re.sub(r"\n{3,}", "\n\n", text)[:12000]


def add_result(item, source, url, location):
    item["source"] = source
    item["url"] = item.get("url") or url
    item["location"] = location
    item["scraped_at"] = datetime.now().isoformat()
    all_results.append(item)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 1. Amazon India — More queries and pages
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def scrape_amazon_deep():
    log.info("\n=== AMAZON INDIA — Deep Scrape ===")
    queries = [
        "35mm film camera", "point and shoot film camera",
        "vintage SLR camera", "analog camera retro",
        "Kodak camera", "Yashica camera", "Canon film camera",
        "Nikon film camera", "Olympus film camera", "Minolta camera",
        "Pentax film camera", "Fujifilm instant camera",
        "polaroid camera", "lomography camera",
        "reusable film camera", "toy camera film",
        "medium format camera", "rangefinder camera",
        "second hand camera", "refurbished camera",
    ]
    for q in queries:
        for page in range(1, 3):  # 2 pages each
            url = f"https://www.amazon.in/s?k={quote_plus(q)}&page={page}"
            r = fetch(url)
            if not r:
                continue
            soup = BeautifulSoup(r.text, "lxml")
            cards = soup.select("[data-component-type='s-search-result']")
            if not cards:
                cards = soup.select(".s-result-item")
            for card in cards:
                name_el = card.select_one("h2 a span, h2 span")
                price_el = card.select_one(".a-price-whole")
                name = name_el.get_text(strip=True) if name_el else None
                if not name or len(name) < 5:
                    continue
                price = None
                if price_el:
                    price_text = price_el.get_text(strip=True).replace(",", "")
                    try:
                        price = float(price_text)
                    except ValueError:
                        pass
                link_el = card.select_one("h2 a")
                link = f"https://www.amazon.in{link_el['href']}" if link_el and link_el.get("href") else url
                add_result({
                    "name": name, "price": price,
                    "brand": "Unknown", "condition": "New",
                    "camera_type": "Other",
                }, f"Amazon India — {q}", link, "India (Pan-India)")
            if cards:
                log.info(f"    {q} p{page}: {len(cards)} items")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 2. Flipkart — More queries
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def scrape_flipkart_deep():
    log.info("\n=== FLIPKART — Deep Scrape ===")
    queries = [
        "film camera", "vintage camera", "instant camera fujifilm",
        "polaroid camera", "disposable camera", "35mm camera",
        "kodak camera", "lomography", "retro camera",
        "point and shoot camera film",
    ]
    for q in queries:
        url = f"https://www.flipkart.com/search?q={quote_plus(q)}&sort=price_asc"
        r = fetch(url)
        if not r:
            continue
        cleaned = clean_html(r.text)
        if len(cleaned) < 150:
            continue
        items = extract_llm(cleaned, f"Flipkart — {q}", url)
        for item in items:
            add_result(item, f"Flipkart — {q}", url, "India (Pan-India)")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 3. OLX — Try their API directly
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def scrape_olx_api():
    log.info("\n=== OLX INDIA — API Approach ===")
    # OLX uses a REST API internally
    api_patterns = [
        "https://www.olx.in/api/relevance/v4/search?location=4058997&category=1517&query=film+camera&size=40",
        "https://www.olx.in/api/relevance/v4/search?location=4058997&category=1517&query=vintage+camera&size=40",
        "https://www.olx.in/api/relevance/v4/search?location=4058997&query=camera&size=40&filter=price_between_0_3000",
        "https://www.olx.in/api/relevance/v4/search?query=film+camera&size=40",
        "https://www.olx.in/api/relevance/v4/search?query=vintage+camera&size=40",
        # Try v2 API
        "https://www.olx.in/api/relevance/v2/search?query=film+camera&location=4058997&size=40",
    ]
    for url in api_patterns:
        r = fetch(url, accept_json=True)
        if not r:
            continue
        try:
            data = r.json()
            ads = data.get("data", [])
            if not ads:
                ads = data.get("ads", [])
            if not ads:
                log.info(f"    No ads in response, keys: {list(data.keys())[:5]}")
                continue
            for ad in ads:
                title = ad.get("title", "")
                price_obj = ad.get("price", {})
                price = price_obj.get("value", {}).get("raw") if isinstance(price_obj, dict) else None
                location_name = ad.get("locations_resolved", {}).get("ADMIN_LEVEL_3_name", "India")
                add_result({
                    "name": title,
                    "price": price,
                    "brand": "Unknown",
                    "condition": "Used",
                    "camera_type": "Other",
                    "description": ad.get("description", "")[:200],
                }, "OLX India", ad.get("url", url), f"India ({location_name})")
            log.info(f"    OLX API: {len(ads)} listings")
        except Exception as e:
            log.warning(f"    Parse error: {e}")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 4. Snapdeal — Different approach
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def scrape_snapdeal_deep():
    log.info("\n=== SNAPDEAL — Deep Scrape ===")
    queries = ["film camera", "instant camera", "vintage camera", "kodak camera", "disposable camera"]
    for q in queries:
        url = f"https://www.snapdeal.com/search?keyword={quote_plus(q)}&sort=plth"
        r = fetch(url)
        if not r:
            continue
        cleaned = clean_html(r.text)
        if len(cleaned) < 150:
            continue
        items = extract_llm(cleaned, f"Snapdeal — {q}", url)
        for item in items:
            add_result(item, f"Snapdeal — {q}", url, "India (Pan-India)")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 5. Try new sites directly
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def scrape_new_sites():
    log.info("\n=== NEW SITES — Direct Attempts ===")
    sites = [
        # These might be Shopify - try JSON first
        ("FilmFotoStore", "https://filmfotostore.com/products.json?limit=250", "shopify", "Bangalore"),
        ("FilmFotoStore collections", "https://filmfotostore.com/collections/all/products.json?limit=250", "shopify", "Bangalore"),
        ("Panchrome Project", "https://www.panchromeproject.com/products.json?limit=250", "shopify", "Mumbai"),
        ("Panchrome collections", "https://www.panchromeproject.com/collections/all/products.json?limit=250", "shopify", "Mumbai"),
        ("Sharp Imaging", "https://sharpi.in/products.json?limit=250", "shopify", "Ahmednagar"),
        ("VintageCameras.in", "https://vintagecameras.in/products.json?limit=250", "shopify", "India"),
        ("VintageCameras.in alt", "https://www.vintagecameras.in/products.json?limit=250", "shopify", "India"),
        # Try WooCommerce REST API pattern
        ("CameraBecho", "https://www.camerabecho.com/wp-json/wc/v3/products?per_page=100", "woo", "Mumbai"),
        ("CameraBecho store", "https://www.camerabecho.com/wp-json/wc/store/products?per_page=100", "woo", "Mumbai"),
        # Shopclues API
        ("ShopClues", "https://www.shopclues.com/search?q=film+camera&sort_by=sort_price&sort_order=asc&page=1", "generic", "India"),
        # IndiaMART deeper
        ("IndiaMART film", "https://dir.indiamart.com/impcat/film-camera.html", "generic", "India"),
        ("IndiaMART vintage", "https://dir.indiamart.com/impcat/vintage-camera.html", "generic", "India"),
        ("IndiaMART analog", "https://dir.indiamart.com/search.mp?ss=analog+camera", "generic", "India"),
        ("IndiaMART disposable", "https://dir.indiamart.com/search.mp?ss=disposable+camera", "generic", "India"),
        # JustDial
        ("JustDial Mumbai cameras", "https://www.justdial.com/Mumbai/Camera-Dealers/nct-10152400", "generic", "Mumbai"),
        ("JustDial Mumbai vintage", "https://www.justdial.com/Mumbai/Vintage-Camera-Shops/nct-11767802", "generic", "Mumbai"),
    ]

    for name, url, stype, location in sites:
        r = fetch(url, accept_json=(stype in ("shopify", "woo")))
        if not r:
            continue

        if stype == "shopify":
            try:
                data = r.json()
                products = data.get("products", [])
                if not products:
                    log.info(f"    No products in JSON")
                    continue
                for p in products:
                    variants = p.get("variants", [{}])
                    price = float(variants[0].get("price", "0") or "0") if variants else 0
                    body = p.get("body_html", "") or ""
                    desc = BeautifulSoup(body, "lxml").get_text(separator=" ", strip=True)[:200]
                    available = any(v.get("available", False) for v in variants)
                    base_url = "/".join(url.split("/")[:3])
                    add_result({
                        "name": p.get("title", "Unknown"),
                        "price": price,
                        "brand": p.get("vendor", "Unknown"),
                        "condition": "Unknown",
                        "camera_type": "Other",
                        "description": desc,
                        "available": "Yes" if available else "Sold Out",
                    }, name, f"{base_url}/products/{p.get('handle','')}", location)
                log.info(f"    Shopify: {len(products)} products")
            except json.JSONDecodeError:
                log.info(f"    Not JSON, trying as HTML...")
                cleaned = clean_html(r.text)
                if len(cleaned) > 150:
                    items = extract_llm(cleaned, name, url)
                    for item in items:
                        add_result(item, name, url, location)

        elif stype == "woo":
            try:
                data = r.json()
                if isinstance(data, list):
                    for p in data:
                        add_result({
                            "name": p.get("name", "Unknown"),
                            "price": float(p.get("price", 0) or 0),
                            "brand": "Unknown",
                            "condition": "Used",
                            "camera_type": "Other",
                            "description": BeautifulSoup(p.get("description",""), "lxml").get_text()[:200],
                        }, name, p.get("permalink", url), location)
                    log.info(f"    WooCommerce: {len(data)} products")
                else:
                    log.info(f"    WooCommerce: unexpected format")
            except:
                log.info(f"    Not WooCommerce JSON")

        else:  # generic
            cleaned = clean_html(r.text)
            if len(cleaned) > 150:
                items = extract_llm(cleaned, name, url)
                for item in items:
                    add_result(item, name, url, location)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 6. Google Shopping India (via regular Google search)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def scrape_google_shopping():
    log.info("\n=== GOOGLE SHOPPING — India ===")
    queries = [
        "buy film camera India under 3000",
        "vintage camera buy India online",
        "35mm camera buy India cheap",
        "kodak disposable camera buy India",
        "instant film camera India price",
    ]
    for q in queries:
        url = f"https://www.google.com/search?q={quote_plus(q)}&tbm=shop&gl=in"
        r = fetch(url)
        if not r:
            continue
        cleaned = clean_html(r.text)
        if len(cleaned) > 200:
            items = extract_llm(cleaned, "Google Shopping India", url)
            for item in items:
                add_result(item, f"Google Shopping — {q[:30]}", item.get("url", url), "India")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Main
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def main():
    log.info("=" * 65)
    log.info("DEEP SCRAPE — Getting More Cameras")
    log.info("=" * 65)

    scrape_amazon_deep()
    scrape_flipkart_deep()
    scrape_olx_api()
    scrape_snapdeal_deep()
    scrape_new_sites()
    scrape_google_shopping()

    # Deduplicate
    seen = set()
    unique = []
    for r in all_results:
        key = re.sub(r"\s+", " ", (r.get("name") or "").lower().strip())
        if key not in seen and len(key) > 4:
            seen.add(key)
            unique.append(r)

    log.info(f"\n{'='*65}")
    log.info(f"DEEP SCRAPE RESULTS: {len(unique)} unique cameras (from {len(all_results)} raw)")
    log.info(f"{'='*65}")

    # Save
    csv_file = "vintage_cameras_deep.csv"
    cols = ["name","price","brand","condition","camera_type","source","url","location","description","available","scraped_at"]
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in unique:
            w.writerow({c: r.get(c, "") for c in cols})
    log.info(f"Saved to {csv_file}")

    # Count by source
    from collections import Counter
    sources = Counter(r.get("source","").split(" — ")[0] for r in unique)
    log.info("\nBy source:")
    for s, n in sources.most_common(20):
        log.info(f"  {s:<40} {n:>4}")


if __name__ == "__main__":
    main()
