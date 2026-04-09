#!/usr/bin/env python3
"""Final pass: scrape remaining discovered sites and append to dataset."""

import csv, json, logging, os, re, time
from datetime import datetime
import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("final_pass")

OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
LLM_MODEL = "google/gemini-2.0-flash-001"
DELAY = 2.5
TIMEOUT = 20

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
}
session = requests.Session()
session.headers.update(HEADERS)

SITES = [
    # Shopify-based
    {"name": "Tanotis Film Cameras", "type": "shopify", "base": "https://www.tanotis.com",
     "collections": ["film-cameras", "cameras"], "location": "India (Online)"},
    {"name": "Detec.in — Vintage Cameras", "type": "shopify", "base": "https://detec.in",
     "collections": ["used-camera-lenes", "vintage-camera"], "location": "India (Online)"},
    {"name": "Sharp Imaging — Film Cameras", "type": "shopify", "base": "https://sharpi.in",
     "collections": ["film-camera", "camera"], "location": "Ahmednagar, India"},
    # Generic
    {"name": "CameraBecho (Mumbai)", "type": "generic",
     "urls": ["https://www.camerabecho.com/", "https://www.camerabecho.com/used-cameras"],
     "location": "Mumbai"},
    {"name": "Foto Centre India", "type": "generic",
     "urls": ["https://fotocentreindia.com/"], "location": "India (Online)"},
    {"name": "IndiaMART — Antique Cameras", "type": "generic",
     "urls": ["https://dir.indiamart.com/impcat/antique-camera.html"], "location": "India (B2B)"},
]


def fetch(url, accept_json=False):
    time.sleep(DELAY)
    h = dict(session.headers)
    if accept_json: h["Accept"] = "application/json"
    try:
        r = session.get(url, timeout=TIMEOUT, headers=h, allow_redirects=True)
        r.raise_for_status()
        log.info(f"  OK {r.status_code} — {url[:90]}")
        return r
    except Exception as e:
        log.warning(f"  FAIL — {url[:80]} — {e}")
        return None


def scrape_shopify(site):
    results = []
    base = site["base"].rstrip("/")
    for coll in site["collections"]:
        for page in range(1, 4):
            url = f"{base}/collections/{coll}/products.json?limit=250&page={page}"
            r = fetch(url, accept_json=True)
            if not r: break
            try: data = r.json()
            except: break
            products = data.get("products", [])
            if not products: break
            for p in products:
                variants = p.get("variants", [{}])
                price = float(variants[0].get("price", "0") or "0") if variants else 0
                body = p.get("body_html", "") or ""
                desc = BeautifulSoup(body, "lxml").get_text(separator=" ", strip=True)[:200]
                available = any(v.get("available", False) for v in variants)
                results.append({
                    "name": p.get("title", "Unknown"), "price": price,
                    "brand": p.get("vendor", "Unknown"),
                    "source": site["name"], "url": f"{base}/products/{p.get('handle','')}",
                    "description": desc, "location": site.get("location", "India"),
                    "available": "Yes" if available else "Sold Out",
                    "scraped_at": datetime.now().isoformat(),
                })
            log.info(f"    Page {page}: {len(products)} products")
    return results


def scrape_generic(site):
    results = []
    for url in site.get("urls", []):
        r = fetch(url)
        if not r: continue
        soup = BeautifulSoup(r.text, "lxml")
        for tag in soup(["script","style","nav","footer","header","noscript","svg","iframe"]):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
        text = re.sub(r"\n{3,}", "\n\n", text)[:12000]
        if len(text.strip()) < 100:
            log.info("    Page too short"); continue
        # LLM extraction
        time.sleep(1)
        try:
            resp = requests.post("https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
                json={"model": LLM_MODEL, "temperature": 0.1, "max_tokens": 4000,
                      "messages": [{"role": "user", "content":
                          f"Extract camera listings from this Indian website. Return JSON array with name, price (INR), brand, condition, camera_type, description. Only cameras, not accessories/film. If none, return [].\n\nSource: {site['name']}\nURL: {url}\n\nContent:\n{text}"}]},
                timeout=60)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            content = re.sub(r"^```(?:json)?\s*","",content.strip())
            content = re.sub(r"\s*```$","",content.strip())
            items = json.loads(content)
            if not isinstance(items, list): items = [items]
            for item in items:
                item["source"] = site["name"]
                item["url"] = url
                item["location"] = site.get("location", "India")
                item["scraped_at"] = datetime.now().isoformat()
            results.extend(items)
            log.info(f"    LLM: {len(items)} cameras")
        except Exception as e:
            log.warning(f"    LLM error: {e}")
    return results


def main():
    log.info("Final pass — remaining sites")
    all_results = []
    for i, site in enumerate(SITES, 1):
        log.info(f"\n[{i}/{len(SITES)}] {site['name']}")
        try:
            results = scrape_shopify(site) if site["type"] == "shopify" else scrape_generic(site)
        except Exception as e:
            log.error(f"  ERROR: {e}"); results = []
        log.info(f"  -> {len(results)} items")
        all_results.extend(results)

    # Save
    csv_file = "vintage_cameras_final_pass.csv"
    cols = ["name","price","brand","source","url","location","available","description","condition","camera_type","scraped_at"]
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in all_results:
            w.writerow({c: r.get(c,"") for c in cols})
    log.info(f"\nSaved {len(all_results)} items to {csv_file}")

if __name__ == "__main__":
    main()
