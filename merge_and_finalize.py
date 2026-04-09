#!/usr/bin/env python3
"""
Final merge: Combine all scraped data, clean, enrich, and produce research-grade CSV.
"""

import csv
import json
import logging
import os
import re
import time
from datetime import datetime

import requests
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("finalizer")

OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
LLM_MODEL = "google/gemini-2.0-flash-001"

# ── Load all data ────────────────────────────────────────────────
def parse_price(val):
    if not val:
        return None
    val = str(val).replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").replace("INR", "").strip()
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def load_csv(filepath):
    rows = []
    try:
        with open(filepath, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                row["price"] = parse_price(row.get("price"))
                rows.append(row)
        log.info(f"  Loaded {len(rows)} from {filepath}")
    except FileNotFoundError:
        log.warning(f"  Not found: {filepath}")
    return rows


# ── Junk detection ───────────────────────────────────────────────
NON_CAMERA_KEYWORDS = [
    # Accessories
    "lens cap", "body cap", "lens hood", "filter", "uv filter", "nd filter",
    "tripod", "monopod", "gimbal", "stabilizer",
    "camera bag", "camera case", "camera strap", "neck strap", "wrist strap",
    "memory card", "sd card", "micro sd", "cf card",
    "battery", "charger", "battery grip", "power bank",
    "flash", "speedlight", "softbox", "light stand", "ring light", "led light",
    "film scanner", "negative scanner", "scan & share",
    "teleconverter", "converter", "extender tube", "extension tube",
    "mount adapter", "lens adapter", "3d printed adapter",
    "photo frame", "photo album", "photo book", "scrapbook",
    "cleaning kit", "blower", "lens cloth", "screen protector",
    "remote control", "shutter release", "intervalometer",
    "viewfinder", "eyecup", "eyepiece",
    "hot shoe", "cold shoe", "bracket",
    "diffuser", "reflector", "backdrop",
    "printer", "photo printer",
    "drone", "action cam",
    # Film rolls (not cameras)
    "film roll", "colour negative", "color negative", "b&w film", "black and white film",
    "kodak gold 100", "kodak gold 200", "kodak ultramax", "kodak portra",
    "kodak ektar", "kodak ektachrome", "kodak tri-x", "kodak tmax",
    "ilford hp5", "ilford delta", "ilford fp4", "ilford pan",
    "fujifilm superia", "fuji c200", "fuji pro 400h", "fuji velvia", "fuji provia",
    "cinestill", "lomography film", "nova bw",
    "expired film", "film stock", "c-41", "e-6",
    "36 exposures", "24 exposures", "120 film roll",
    "darkroom", "chemical", "developer", "fixer", "stop bath",
    "enlarger", "developing tank", "reel", "changing bag",
    # Toys
    "kids camera", "kids digital", "toy camera", "children camera",
    "selfie camera toy", "birthday gift", "girls boys", "toddler",
    # Non-camera tech
    "phone lens", "clip lens", "phone case", "tablet",
    "binoculars", "telescope", "microscope", "magnifier",
    "webcam", "security camera", "cctv", "dashcam", "dash cam",
    "projector", "monitor", "display", "screen",
    # Lenses only
    "lens only", "just lens", "no body",
    # Misc
    "related searches", "sponsored", "advertisement", "gift card", "voucher",
    "sticker", "decal", "skin", "poster", "book", "magazine",
    "tshirt", "t-shirt", "merchandise",
]

CAMERA_POSITIVE_KEYWORDS = [
    "camera", "cam body", "slr", "dslr", "mirrorless", "rangefinder",
    "point and shoot", "point-and-shoot", "digicam", "compact camera",
    "instant camera", "film camera", "disposable camera",
    "medium format", "large format", "twin lens", "tlr",
    "holga", "diana f", "lomo lc", "lomoapparat",
    "fisheye no", "sprocket rocket", "simple use",
    "action sampler", "actionsampler",
]


def is_junk(name, desc=""):
    combined = f"{name} {desc}".lower()
    # Check negative keywords
    for kw in NON_CAMERA_KEYWORDS:
        if kw in combined:
            # But not if it also has a camera keyword
            if any(pos in combined for pos in CAMERA_POSITIVE_KEYWORDS):
                continue
            return True
    # Too short
    if len(name.strip()) < 4:
        return True
    return False


def is_likely_camera(name, desc="", brand=""):
    combined = f"{name} {desc} {brand}".lower()
    return any(kw in combined for kw in CAMERA_POSITIVE_KEYWORDS)


CAMERA_BRANDS = {
    "canon", "nikon", "sony", "fujifilm", "fuji", "kodak", "olympus",
    "pentax", "minolta", "konica", "leica", "contax", "yashica", "mamiya",
    "hasselblad", "rollei", "rolleiflex", "polaroid", "lomography", "lomo",
    "ricoh", "panasonic", "agfa", "praktica", "zenit", "kiev",
    "holga", "diana", "vivitar", "chinon", "cosina", "petri", "miranda",
    "topcon", "voigtlander", "bronica", "samsung", "casio", "gopro",
    "instax", "bell+howell", "zeiss", "argus", "fed", "zorki",
    "lubitel", "smena", "chaika",
}


def guess_brand(name):
    nl = name.lower()
    for b in CAMERA_BRANDS:
        if b in nl:
            return b.title().replace("Fuji", "Fujifilm") if b == "fuji" else b.title()
    return "Unknown"


def classify_camera(name, desc=""):
    c = f"{name} {desc}".lower()
    if any(w in c for w in ["instant", "instax", "polaroid"]): return "Instant"
    if any(w in c for w in ["disposable", "single use", "single-use", "simple use"]): return "Disposable/Reloadable"
    if "dslr" in c: return "DSLR"
    if "mirrorless" in c: return "Mirrorless"
    if any(w in c for w in ["slr", "reflex"]) and "digital" not in c: return "Film SLR"
    if "rangefinder" in c: return "Film Rangefinder"
    if any(w in c for w in ["point and shoot", "point-and-shoot", "p&s"]): return "Film Point & Shoot"
    if any(w in c for w in ["medium format", "120", "6x6", "6x7"]): return "Medium Format"
    if any(w in c for w in ["tlr", "twin lens"]): return "TLR"
    if any(w in c for w in ["digicam", "digital compact"]): return "Digital Compact"
    if any(w in c for w in ["film", "analog", "analogue", "35mm", "vintage"]): return "Film (General)"
    if any(w in c for w in ["lomo", "holga", "diana", "fisheye", "sprocket"]): return "Lomography/Toy"
    if any(w in c for w in ["action sampler", "actionsampler"]): return "Lomography/Toy"
    return "Other"


def classify_era(name, desc=""):
    c = f"{name} {desc}".lower()
    if any(w in c for w in ["2020", "2021", "2022", "2023", "2024", "2025", "2026"]): return "2020s"
    if any(w in c for w in ["digital", "mirrorless", "dslr"]): return "2000s-2010s"
    if any(w in c for w in ["point and shoot", "compact", "zoom"]): return "1990s-2000s"
    if "disposable" in c or "single use" in c: return "Modern"
    return "Unknown"


def price_bucket(price):
    if price is None: return "Unknown"
    if price <= 500: return "Under Rs500"
    if price <= 1000: return "Rs500-1000"
    if price <= 2000: return "Rs1000-2000"
    if price <= 3000: return "Rs2000-3000"
    if price <= 5000: return "Rs3000-5000"
    if price <= 10000: return "Rs5000-10000"
    if price <= 25000: return "Rs10000-25000"
    return "Above Rs25000"


def vintage_relevance(name, desc, cam_type):
    c = f"{name} {desc} {cam_type}".lower()
    if any(w in c for w in ["film", "analog", "analogue", "vintage", "retro", "classic",
                            "slr", "rangefinder", "tlr", "medium format",
                            "lomography", "lomo", "holga", "diana",
                            "instant", "polaroid", "instax",
                            "disposable", "reloadable"]): return "High"
    if any(w in c for w in ["digicam", "digital compact", "point and shoot"]): return "Medium"
    return "Low"


def batch_llm_validate(cameras, batch_size=20):
    """Quick LLM pass to validate cameras and get era estimates."""
    validated = []
    for i in range(0, len(cameras), batch_size):
        batch = cameras[i:i + batch_size]
        items = [{"i": j, "name": c.get("name", ""), "price": c.get("price", ""), "brand": c.get("brand", "")}
                 for j, c in enumerate(batch)]

        prompt = f"""For each item, reply with a JSON array. For each, give:
- "i": the index
- "is_camera": true if it's an actual camera body (not lens, accessory, film roll, bag, etc.)
- "era": decade estimate ("1950s", "1960s", "1970s", "1980s", "1990s", "2000s", "2010s", "2020s", "Unknown")

Items:
{json.dumps(items)}

Return ONLY the JSON array."""

        time.sleep(0.8)
        try:
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
                json={"model": LLM_MODEL, "messages": [{"role": "user", "content": prompt}],
                      "temperature": 0.0, "max_tokens": 2000},
                timeout=45,
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
            content = re.sub(r"^```(?:json)?\s*", "", content.strip())
            content = re.sub(r"\s*```$", "", content.strip())
            results = json.loads(content)

            result_map = {r["i"]: r for r in results if isinstance(r, dict)}
            for j, cam in enumerate(batch):
                info = result_map.get(j, {})
                if info.get("is_camera", True):
                    cam["era"] = info.get("era", cam.get("era", "Unknown"))
                    validated.append(cam)

            log.info(f"  LLM batch {i // batch_size + 1}: kept {len([r for r in results if isinstance(r, dict) and r.get('is_camera', True)])} / {len(batch)}")

        except Exception as e:
            log.warning(f"  LLM batch failed: {e} — keeping all")
            validated.extend(batch)

    return validated


# ── Main ─────────────────────────────────────────────────────────
FINAL_COLUMNS = [
    "name", "price_inr", "price_bucket", "condition", "camera_type",
    "era", "brand", "vintage_relevance", "source", "url", "location",
    "available", "description", "scraped_at",
]


def main():
    log.info("=" * 65)
    log.info("FINAL MERGE — Vintage Camera Research Dataset (India)")
    log.info("=" * 65)

    # Load all CSVs
    log.info("\nLoading data sources...")
    original = load_csv("vintage_cameras_india.csv")
    extra = load_csv("vintage_cameras_extra.csv")
    final_pass = load_csv("vintage_cameras_final_pass.csv")
    all_data = original + extra + final_pass
    log.info(f"  Total raw: {len(all_data)}")

    # Step 1: Basic junk removal
    log.info("\nStep 1: Removing non-camera items...")
    filtered = []
    for row in all_data:
        name = row.get("name", "")
        desc = row.get("description", "")
        if not is_junk(name, desc):
            filtered.append(row)
    log.info(f"  Kept: {len(filtered)} / {len(all_data)}")

    # Step 2: Require some camera signal
    log.info("\nStep 2: Filtering for likely cameras...")
    cameras = []
    for row in filtered:
        name = row.get("name", "")
        desc = row.get("description", "")
        brand = row.get("brand", "")
        # Keep if it has camera keywords OR a known camera brand in the name
        name_lower = name.lower()
        has_brand = any(b in name_lower for b in CAMERA_BRANDS)
        has_camera_word = is_likely_camera(name, desc, brand)
        if has_camera_word or has_brand:
            cameras.append(row)
    log.info(f"  Cameras: {len(cameras)}")

    # Step 3: Deduplicate by name (case-insensitive)
    log.info("\nStep 3: Deduplicating...")
    seen = set()
    unique = []
    for cam in cameras:
        key = re.sub(r"\s+", " ", cam.get("name", "").lower().strip())
        source = cam.get("source", "").lower()
        dedup_key = (key, source)
        if dedup_key not in seen and len(key) > 4:
            seen.add(dedup_key)
            unique.append(cam)
    log.info(f"  Unique: {len(unique)}")

    # Step 4: Enrich with classification
    log.info("\nStep 4: Classifying cameras...")
    for cam in unique:
        name = cam.get("name", "")
        desc = cam.get("description", "")
        if not cam.get("brand") or cam["brand"] == "Unknown":
            cam["brand"] = guess_brand(name)
        cam["camera_type"] = classify_camera(name, desc)
        cam["price_inr"] = cam.get("price")
        cam["price_bucket"] = price_bucket(cam.get("price"))
        cam["vintage_relevance"] = vintage_relevance(name, desc, cam.get("camera_type", ""))
        if not cam.get("era") or cam.get("era") == "Unknown":
            cam["era"] = classify_era(name, desc)
        if not cam.get("condition"):
            cam["condition"] = "Unknown"

    # Step 5: LLM validation (quick pass)
    log.info("\nStep 5: LLM validation...")
    validated = batch_llm_validate(unique)
    log.info(f"  Validated: {len(validated)}")

    # Step 6: Sort and save
    log.info("\nStep 6: Generating output files...")

    # Sort by relevance then price
    def sort_key(c):
        rel = {"High": 0, "Medium": 1, "Low": 2}.get(c.get("vintage_relevance", "Low"), 2)
        p = c.get("price") or 999999
        return (rel, p)
    validated.sort(key=sort_key)

    # === FULL DATASET ===
    full_csv = "FINAL_all_cameras_india.csv"
    with open(full_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FINAL_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for cam in validated:
            writer.writerow({col: cam.get(col, "") for col in FINAL_COLUMNS})
    log.info(f"  All cameras: {len(validated)} -> {full_csv}")

    # === UNDER 3K ===
    under_3k = [c for c in validated if c.get("price") and c["price"] <= 3000 and c["price"] > 0]
    under_3k_csv = "FINAL_cameras_under_3k.csv"
    with open(under_3k_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FINAL_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for cam in under_3k:
            writer.writerow({col: cam.get(col, "") for col in FINAL_COLUMNS})
    log.info(f"  Under Rs3k: {len(under_3k)} -> {under_3k_csv}")

    # === VINTAGE ONLY (High relevance) ===
    vintage = [c for c in validated if c.get("vintage_relevance") == "High"]
    vintage_csv = "FINAL_vintage_cameras_india.csv"
    with open(vintage_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FINAL_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for cam in vintage:
            writer.writerow({col: cam.get(col, "") for col in FINAL_COLUMNS})
    log.info(f"  Vintage only: {len(vintage)} -> {vintage_csv}")

    # === RESEARCH SUBSET: Vintage + Under 3k ===
    research = [c for c in vintage if c.get("price") and c["price"] <= 3000 and c["price"] > 0]
    research_csv = "FINAL_research_vintage_under_3k.csv"
    with open(research_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FINAL_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for cam in research:
            writer.writerow({col: cam.get(col, "") for col in FINAL_COLUMNS})
    log.info(f"  Research set: {len(research)} -> {research_csv}")

    # ── Summary ──────────────────────────────────────────────────
    log.info("\n" + "=" * 65)
    log.info("FINAL RESEARCH DATASET SUMMARY")
    log.info("=" * 65)

    log.info(f"\nTotal validated cameras: {len(validated)}")
    log.info(f"Under Rs 3,000: {len(under_3k)}")
    log.info(f"Vintage relevance (High): {len(vintage)}")
    log.info(f"Research subset (Vintage + Under 3k): {len(research)}")

    # By source
    sources = {}
    for c in validated:
        s = c.get("source", "Unknown")
        sources[s] = sources.get(s, 0) + 1
    log.info("\nBy Source:")
    for s, n in sorted(sources.items(), key=lambda x: -x[1])[:15]:
        log.info(f"  {s:<45} {n:>4}")

    # By camera type
    types = {}
    for c in validated:
        t = c.get("camera_type", "Unknown")
        types[t] = types.get(t, 0) + 1
    log.info("\nBy Camera Type:")
    for t, n in sorted(types.items(), key=lambda x: -x[1]):
        log.info(f"  {t:<35} {n:>4}")

    # By era
    eras = {}
    for c in validated:
        e = c.get("era", "Unknown")
        eras[e] = eras.get(e, 0) + 1
    log.info("\nBy Era:")
    for e, n in sorted(eras.items()):
        log.info(f"  {e:<35} {n:>4}")

    # By price bucket
    buckets = {}
    for c in validated:
        b = c.get("price_bucket", "Unknown")
        buckets[b] = buckets.get(b, 0) + 1
    log.info("\nBy Price Range:")
    for b, n in sorted(buckets.items()):
        log.info(f"  {b:<35} {n:>4}")

    # Top vintage cameras under 3k
    if research:
        log.info(f"\n{'='*65}")
        log.info("TOP VINTAGE CAMERAS UNDER Rs 3,000 (For Research Paper)")
        log.info("=" * 65)
        for i, cam in enumerate(sorted(research, key=lambda x: x.get("price", 0)), 1):
            p = cam.get("price", 0)
            log.info(f"  {i:3d}. {cam['name'][:48]:<48} Rs.{p:>8,.0f}  {cam.get('era','?'):>8}  [{cam.get('source','')[:25]}]")

    # Mumbai-specific
    mumbai = [c for c in validated if "mumbai" in c.get("location", "").lower()]
    if mumbai:
        log.info(f"\nMumbai-specific listings: {len(mumbai)}")
        for cam in mumbai[:10]:
            p = cam.get("price", 0) or 0
            log.info(f"  {cam['name'][:50]:<50} Rs.{p:>8,.0f}  [{cam.get('source','')}]")

    log.info("\n" + "=" * 65)
    log.info("OUTPUT FILES:")
    log.info(f"  1. {full_csv:<45} ({len(validated)} entries)")
    log.info(f"  2. {under_3k_csv:<45} ({len(under_3k)} entries)")
    log.info(f"  3. {vintage_csv:<45} ({len(vintage)} entries)")
    log.info(f"  4. {research_csv:<45} ({len(research)} entries)")
    log.info("=" * 65)


if __name__ == "__main__":
    main()
