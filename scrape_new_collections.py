#!/usr/bin/env python3
"""Scrape newly discovered Shopify collections from all stores."""

import csv, json, logging, re, time
from datetime import datetime
import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("collections")

DELAY = 2.0
TIMEOUT = 20
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "application/json",
}
session = requests.Session()
session.headers.update(HEADERS)

# ── Collections to scrape ────────────────────────────────────────
TARGETS = [
    # FilmCam.in — NEW collections not previously scraped
    ("FilmCam.in — SLRs", "https://filmcam.in", "slrs", "India (Online)"),
    ("FilmCam.in — Rangefinders", "https://filmcam.in", "rangefinders", "India (Online)"),
    ("FilmCam.in — Point & Shoots", "https://filmcam.in", "point-shoots", "India (Online)"),
    ("FilmCam.in — TLRs", "https://filmcam.in", "tlrs", "India (Online)"),
    ("FilmCam.in — DSLRs", "https://filmcam.in", "dslrs", "India (Online)"),
    ("FilmCam.in — Mirrorless", "https://filmcam.in", "mirrorless", "India (Online)"),
    ("FilmCam.in — Handycams", "https://filmcam.in", "handycams", "India (Online)"),
    ("FilmCam.in — Folder Cameras", "https://filmcam.in", "folder-cameras", "India (Online)"),
    ("FilmCam.in — Half Frame", "https://filmcam.in", "half-frame", "India (Online)"),
    ("FilmCam.in — Re-leathered", "https://filmcam.in", "re-leathered-cameras", "India (Online)"),
    ("FilmCam.in — Showpieces", "https://filmcam.in", "showpieces", "India (Online)"),
    ("FilmCam.in — New Arrivals", "https://filmcam.in", "new-arrivals", "India (Online)"),
    ("FilmCam.in — Best Sellers", "https://filmcam.in", "our-best-sellers", "India (Online)"),
    ("FilmCam.in — Beginners", "https://filmcam.in", "perfect-for-beginners", "India (Online)"),

    # Camera Club India — NEW
    ("CameraClub — Used Cameras", "https://cameraclub.in", "used-cameras", "India (Online)"),
    ("CameraClub — Action Cameras", "https://cameraclub.in", "action-camera", "India (Online)"),
    ("CameraClub — Canon", "https://cameraclub.in", "canon-camera", "India (Online)"),
    ("CameraClub — Best Selling Cameras", "https://cameraclub.in", "best-selling-camera-1", "India (Online)"),

    # Detec.in — NEW
    ("Detec.in — Used Vintage Camera", "https://detec.in", "used-vintage-camera", "India (Online)"),
    ("Detec.in — Camera Bodies", "https://detec.in", "camera-1", "India (Online)"),
    ("Detec.in — Canon Camera", "https://detec.in", "canon-2", "India (Online)"),
    ("Detec.in — Olympus Camera", "https://detec.in", "olympus-camera", "India (Online)"),

    # Srishti Digilife — NEW
    ("Srishti — 35mm Camera", "https://www.srishtidigilife.co.in", "35mm-camera", "India (Online)"),
    ("Srishti — Instant Film Camera", "https://www.srishtidigilife.co.in", "instant-film-camera", "India (Online)"),
    ("Srishti — Yashica", "https://www.srishtidigilife.co.in", "yashica", "India (Online)"),
    ("Srishti — DSLR Camera", "https://www.srishtidigilife.co.in", "dslr-camera", "India (Online)"),
    ("Srishti — Mirrorless", "https://www.srishtidigilife.co.in", "mirrorless-cameras", "India (Online)"),
    ("Srishti — Lomography", "https://www.srishtidigilife.co.in", "lomography", "India (Online)"),
    ("Srishti — Action Cameras", "https://www.srishtidigilife.co.in", "action-cameras", "India (Online)"),

    # Tanotis — NEW
    ("Tanotis — 35mm Cameras", "https://www.tanotis.com", "35mm-cameras", "India (Online)"),
]

all_results = []

def fetch_collection(base, collection, pages=5):
    """Fetch all products from a Shopify collection."""
    products = []
    for page in range(1, pages + 1):
        url = f"{base}/collections/{collection}/products.json?limit=250&page={page}"
        time.sleep(DELAY)
        try:
            r = session.get(url, timeout=TIMEOUT)
            r.raise_for_status()
            data = r.json()
            batch = data.get("products", [])
            if not batch:
                break
            products.extend(batch)
            log.info(f"    Page {page}: {len(batch)} products")
        except Exception as e:
            if page == 1:
                log.warning(f"    FAIL page {page}: {type(e).__name__}")
            break
    return products


def process_product(p, source, base, location):
    """Convert a Shopify product to our format."""
    variants = p.get("variants", [{}])
    price = float(variants[0].get("price", "0") or "0") if variants else 0
    body = p.get("body_html", "") or ""
    desc = BeautifulSoup(body, "lxml").get_text(separator=" ", strip=True)
    title = p.get("title", "Unknown")
    tags = [t.lower() for t in p.get("tags", [])]
    available = any(v.get("available", False) for v in variants)

    # Classify type
    combined = f"{title} {' '.join(tags)} {desc}".lower()
    if any(w in combined for w in ["instant", "instax", "polaroid"]): cam_type = "Instant"
    elif any(w in combined for w in ["disposable", "single use"]): cam_type = "Disposable/Reloadable"
    elif "dslr" in combined: cam_type = "DSLR"
    elif "mirrorless" in combined: cam_type = "Mirrorless"
    elif any(w in combined for w in ["slr", "reflex"]) and "digital" not in combined: cam_type = "Film SLR"
    elif "rangefinder" in combined: cam_type = "Film Rangefinder"
    elif any(w in combined for w in ["point and shoot", "point-and-shoot", "compact"]): cam_type = "Film Point & Shoot"
    elif any(w in combined for w in ["medium format", "120"]): cam_type = "Medium Format"
    elif any(w in combined for w in ["tlr", "twin lens"]): cam_type = "TLR"
    elif any(w in combined for w in ["handycam", "camcorder"]): cam_type = "Camcorder"
    elif any(w in combined for w in ["half frame", "half-frame"]): cam_type = "Half Frame"
    elif any(w in combined for w in ["folder", "folding"]): cam_type = "Folder Camera"
    elif any(w in combined for w in ["digicam", "digital compact", "cyber-shot", "coolpix", "ixus", "powershot"]): cam_type = "Digital Compact"
    elif any(w in combined for w in ["film", "analog", "35mm"]): cam_type = "Film (General)"
    else: cam_type = "Other"

    # Condition
    if any(w in combined for w in ["not functional", "parts only", "display only", "for parts"]): condition = "For Parts"
    elif any(w in combined for w in ["mint", "new / unused", "brand new", "sealed"]): condition = "Mint"
    elif any(w in combined for w in ["excellent"]): condition = "Excellent"
    elif any(w in combined for w in ["good condition", "good", "tested", "working"]): condition = "Good"
    elif any(w in combined for w in ["fair", "wear"]): condition = "Fair"
    else: condition = "Unknown"

    # Working condition
    if any(w in combined for w in ["not functional", "non-functional", "not working", "broken"]): working = "Not Working"
    elif any(w in combined for w in ["display only", "display piece", "parts only", "display / parts"]): working = "Display/Parts Only"
    elif any(w in combined for w in ["fully functional", "tested and working", "film tested"]): working = "Working"
    elif condition == "Mint": working = "Working"
    elif condition in ("Excellent", "Good"): working = "Likely Working"
    else: working = "Unknown"

    # Quality
    if working in ("Not Working", "Display/Parts Only"): quality = 1
    elif condition == "Mint": quality = 5
    elif condition == "Excellent": quality = 4
    elif condition == "Good": quality = 3
    elif condition == "Fair": quality = 2
    elif working == "Working": quality = 3
    elif working == "Likely Working": quality = 3
    else: quality = 0

    return {
        "name": title,
        "price": price,
        "condition": condition,
        "working_condition": working,
        "quality_rating": quality,
        "camera_type": cam_type,
        "brand": p.get("vendor", "Unknown"),
        "source": source,
        "url": f"{base}/products/{p.get('handle', '')}",
        "description": desc[:250],
        "location": location,
        "available": "Yes" if available else "Sold Out",
        "scraped_at": datetime.now().isoformat(),
    }


def main():
    log.info("=" * 65)
    log.info("SHOPIFY COLLECTION SCRAPER — Newly Discovered Collections")
    log.info(f"Targets: {len(TARGETS)} collections")
    log.info("=" * 65)

    for source, base, collection, location in TARGETS:
        log.info(f"\n  {source} [{collection}]")
        products = fetch_collection(base, collection)
        if not products:
            continue
        for p in products:
            result = process_product(p, source, base, location)
            all_results.append(result)
        log.info(f"    Total: {len(products)} products")

    # Deduplicate
    seen = set()
    unique = []
    for r in all_results:
        key = (r["name"].lower().strip(), r["source"].split(" — ")[0].lower())
        if key not in seen:
            seen.add(key)
            unique.append(r)

    log.info(f"\n{'='*65}")
    log.info(f"Total: {len(unique)} unique items (from {len(all_results)} raw)")

    # Save
    csv_file = "vintage_cameras_new_collections.csv"
    cols = ["name","price","condition","working_condition","quality_rating","camera_type","brand",
            "source","url","description","location","available","scraped_at"]
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in unique:
            w.writerow({c: r.get(c,"") for c in cols})
    log.info(f"Saved to {csv_file}")

    # Stats
    from collections import Counter
    log.info("\nBy source:")
    for s, n in Counter(r["source"] for r in unique).most_common(20):
        log.info(f"  {s:<45} {n:>4}")
    log.info("\nBy type:")
    for t, n in Counter(r["camera_type"] for r in unique).most_common():
        log.info(f"  {t:<30} {n:>4}")
    log.info("\nBy working condition:")
    for w, n in Counter(r["working_condition"] for r in unique).most_common():
        log.info(f"  {w:<25} {n:>4}")

    under3k = [r for r in unique if r["price"] and r["price"] <= 3000 and r["price"] > 0]
    log.info(f"\nUnder Rs 3,000: {len(under3k)}")
    for r in sorted(under3k, key=lambda x: x["price"])[:15]:
        log.info(f"  {r['name'][:48]:<48} Rs.{r['price']:>7,.0f}  {r['working_condition']:<18} [{r['source'][:25]}]")


if __name__ == "__main__":
    main()
