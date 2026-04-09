#!/usr/bin/env python3
"""Wave 3: Scrape newly discovered Indian camera sites + missed collections."""

import csv, json, logging, os, re, time
from datetime import datetime
import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("wave3")

OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
LLM_MODEL = "google/gemini-2.0-flash-001"
DELAY = 2.0
TIMEOUT = 20

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "application/json",
}
session = requests.Session()
session.headers.update(HEADERS)
all_results = []


def fetch(url, json_mode=True):
    time.sleep(DELAY)
    h = dict(session.headers)
    if not json_mode:
        h["Accept"] = "text/html,application/xhtml+xml,*/*"
    try:
        r = session.get(url, timeout=TIMEOUT, headers=h, allow_redirects=True)
        r.raise_for_status()
        log.info(f"  OK — {url[:90]}")
        return r
    except Exception as e:
        log.warning(f"  FAIL — {url[:80]} — {type(e).__name__}")
        return None


def extract_llm(text, source, url):
    if len(text.strip()) < 100: return []
    time.sleep(0.8)
    try:
        r = requests.post("https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
            json={"model": LLM_MODEL, "temperature": 0.1, "max_tokens": 4000,
                  "messages": [{"role": "user", "content": f"Extract camera listings. JSON array: name, price (INR), brand, condition, camera_type, description. Cameras only. [] if none.\n\nSource: {source}\nURL: {url}\n\n{text[:10000]}"}]},
            timeout=60)
        r.raise_for_status()
        c = r.json()["choices"][0]["message"]["content"]
        c = re.sub(r"^```(?:json)?\s*","",c.strip())
        c = re.sub(r"\s*```$","",c.strip())
        items = json.loads(c)
        if not isinstance(items, list): items = [items]
        log.info(f"    LLM: {len(items)} items")
        return items
    except: return []


def shopify_scrape(name, base, collections, location):
    """Scrape Shopify store collections."""
    log.info(f"\n  {name}")
    for coll in collections:
        for page in range(1, 4):
            url = f"{base}/collections/{coll}/products.json?limit=250&page={page}"
            r = fetch(url)
            if not r: break
            try: data = r.json()
            except: break
            products = data.get("products", [])
            if not products: break
            for p in products:
                v = p.get("variants", [{}])
                price = float(v[0].get("price", "0") or "0") if v else 0
                body = p.get("body_html", "") or ""
                desc = BeautifulSoup(body, "lxml").get_text(separator=" ", strip=True)[:250]
                avail = any(x.get("available", False) for x in v)
                all_results.append({
                    "name": p.get("title", "?"), "price": price,
                    "brand": p.get("vendor", "Unknown"),
                    "source": f"{name} — {coll}", "location": location,
                    "url": f"{base}/products/{p.get('handle','')}",
                    "description": desc, "available": "Yes" if avail else "Sold Out",
                    "scraped_at": datetime.now().isoformat(),
                })
            log.info(f"    {coll} p{page}: {len(products)}")


def generic_scrape(name, urls, location):
    """Scrape generic sites with LLM extraction."""
    log.info(f"\n  {name}")
    for url in urls:
        r = fetch(url, json_mode=False)
        if not r: continue
        soup = BeautifulSoup(r.text, "lxml")
        for t in soup(["script","style","nav","footer","header","noscript","svg","iframe"]): t.decompose()
        text = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n", strip=True))[:12000]
        if len(text) < 100: continue
        for item in extract_llm(text, name, url):
            item.update({"source": name, "url": item.get("url", url), "location": location, "scraped_at": datetime.now().isoformat()})
            all_results.append(item)


def main():
    log.info("=" * 65)
    log.info("WAVE 3 — New Sites + Missed Collections")
    log.info("=" * 65)

    # ── Missed Shopify collections ───────────────────────────────
    shopify_scrape("CameraClub — Used Camera+Lens", "https://cameraclub.in",
                   ["used-camera", "unboxed", "instant-cameras", "medium-format-camera"], "India")

    shopify_scrape("Detec.in — Sony E-mount", "https://detec.in",
                   ["sony-e", "canon-1"], "India")

    # ── New sites discovered — try Shopify JSON first ────────────
    new_shopify_attempts = [
        ("Retro Camera India", "https://www.retrocamera.in", ["all", "cameras", "vintage-cameras", "film-cameras"], "India"),
        ("Camveu", "https://www.camveu.com", ["all", "cameras", "used-cameras"], "India"),
        ("Easy-Buy.in", "https://easy-buy.in", ["all", "used-cameras", "cameras"], "India"),
        ("UsedCamera.in", "https://usedcamera.in", ["all", "cameras"], "India"),
        ("Future Forward — Film", "https://futureforward.in", ["film-cameras-2", "cameras", "all"], "Delhi"),
        ("IMASTUDENT.COM", "https://www.imastudent.com", ["disposable-cameras", "film-camera", "all"], "India"),
        ("RetinaPix", "https://retinapix.com", ["cameras", "all"], "India"),
        ("HeyJimmy.in", "https://heyjimmy.in", ["all", "cameras"], "India"),
        ("CinemaCenter Pre-owned", "https://cinemacenter.in", ["pre-owned", "cameras", "all"], "India"),
        ("iTradeit.in", "https://itradeit.in", ["camera-and-lenses", "all"], "India"),
        ("SellYourGadget", "https://sellyourgadget.shop", ["all", "cameras"], "Delhi"),
        ("Equiperz.in", "https://equiperz.in", ["all", "cameras", "sk-cameras"], "India"),
        ("UsedGear.Pro", "https://usedgear.pro", ["all", "camera", "cameras"], "India"),
        ("Reliable Store Mumbai", "https://www.thereliablestore.com", ["all", "cameras"], "Mumbai"),
        ("SharePal.in", "https://sharepal.in", ["all", "cameras"], "India"),
        ("Vintage Camera Hut UK", "https://www.vintagecamerahut.com", ["vintage-film-cameras", "yashica-film-cameras"], "UK (Ships to India)"),
    ]

    for name, base, colls, loc in new_shopify_attempts:
        shopify_scrape(name, base, colls, loc)

    # ── Generic sites ────────────────────────────────────────────
    generic_scrape("Click.in Mumbai Cameras", [
        "https://www.click.in/mumbai/camera-ctgid166",
        "https://www.click.in/delhi/camera-ctgid166",
    ], "Mumbai/Delhi")

    generic_scrape("Cashify Refurbished DSLR", [
        "https://www.cashify.in/buy-refurbished-dslr-camera",
    ], "India")

    generic_scrape("IndiaMART Used Cameras", [
        "https://dir.indiamart.com/impcat/second-hand-and-used-camera.html",
    ], "India")

    generic_scrape("Eastern Photographic Delhi", [
        "https://www.easternphotographic.com/",
    ], "Delhi")

    # ── Deduplicate & save ───────────────────────────────────────
    seen = set()
    unique = []
    for r in all_results:
        key = re.sub(r"\s+", " ", r.get("name","").lower().strip())
        if key not in seen and len(key) > 3:
            seen.add(key)
            unique.append(r)

    log.info(f"\n{'='*65}")
    log.info(f"WAVE 3: {len(unique)} unique items (from {len(all_results)} raw)")

    csv_file = "vintage_cameras_wave3.csv"
    cols = ["name","price","brand","condition","camera_type","source","url","location","description","available","scraped_at"]
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in unique:
            w.writerow({c: r.get(c,"") for c in cols})
    log.info(f"Saved to {csv_file}")

    from collections import Counter
    log.info("\nBy source (top 15):")
    for s, n in Counter(r.get("source","").split(" — ")[0] for r in unique).most_common(15):
        log.info(f"  {s:<45} {n:>4}")


if __name__ == "__main__":
    main()
