#!/usr/bin/env python3
"""
Post-processing: Clean, validate, and enrich the scraped camera data.
Removes junk (toy cameras, accessories, film rolls) and uses LLM to assess quality.
"""

import csv
import json
import os
import re
import sys
import time
import logging
from datetime import datetime

import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("cleaner")

OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
LLM_MODEL = "google/gemini-2.0-flash-001"

INPUT_CSV = "vintage_cameras_india.csv"
OUTPUT_CSV = "vintage_cameras_india_cleaned.csv"
RESEARCH_CSV = "research_dataset_cameras_india.csv"

# ── Junk filters ─────────────────────────────────────────────────
JUNK_KEYWORDS = [
    "kids camera", "kids digital", "children camera", "toy camera",
    "selfie camera toy", "birthday gift", "girls boys",
    "toddler", "childran", "kids selfie", "kids mini",
    "related searches", "sponsored", "advertisement",
    "camera bag", "camera case", "camera strap", "tripod",
    "memory card", "sd card", "battery", "charger",
    "lens cap", "lens hood", "filter", "uv filter",
    "flash", "speedlight", "softbox", "light stand",
    "film scanner", "scan & share", "negative scanner",
    "teleconverter", "adapter", "mount adapter", "converter",
    "photo frame", "album", "photo book",
    "lens only", "body cap",
    "3d printed", "phone lens", "clip lens",
    "camera cleaning", "blower", "cleaning kit",
    "screen protector", "tempered glass",
]

FILM_ROLL_KEYWORDS = [
    "expired film", "film roll", "colour negative film",
    "kodak gold 100", "kodak ultramax", "kodak portra",
    "ilford hp5", "ilford delta", "fujifilm superia",
    "nova bw", "black & white film", "c-41",
    "35mm film", "120 film", "film stock",
    "film - expired", "expiry", "36 exposures",
    "24 exposures", "colour film", "color film",
]

# Known real camera brands for validation
REAL_CAMERA_BRANDS = {
    "canon", "nikon", "sony", "fujifilm", "fuji", "kodak", "olympus",
    "pentax", "minolta", "konica", "leica", "contax", "yashica", "mamiya",
    "hasselblad", "rollei", "rolleiflex", "polaroid", "lomography", "lomo",
    "ricoh", "panasonic", "agfa", "praktica", "zenit", "kiev",
    "holga", "diana", "vivitar", "chinon", "cosina", "petri", "miranda",
    "topcon", "voigtlander", "bronica", "instax", "samsung", "gopro",
    "dji", "casio", "epson", "hp", "bell+howell", "bell & howell",
    "argus", "zeiss", "ikon",
}


def is_junk(row):
    """Check if a row is junk (toy, accessory, film roll, etc.)."""
    name = (row.get("name") or "").lower()
    desc = (row.get("description") or "").lower()
    combined = f"{name} {desc}"

    # Check junk keywords
    for kw in JUNK_KEYWORDS:
        if kw in combined:
            return True

    # Check film roll keywords
    for kw in FILM_ROLL_KEYWORDS:
        if kw in combined:
            # But don't filter out cameras that mention film type
            if any(cam_word in name.lower() for cam_word in ["camera", "cam ", "slr", "rangefinder", "point"]):
                return False
            return True

    # Price too low to be a real camera (under ₹200)
    price = row.get("price")
    if price:
        try:
            if float(price) < 200:
                return True
        except (ValueError, TypeError):
            pass

    # Name too short or generic
    if len(name.strip()) < 5:
        return True

    return False


def is_real_camera(row):
    """Heuristic check if the item is an actual camera."""
    name = (row.get("name") or "").lower()
    desc = (row.get("description") or "").lower()
    brand = (row.get("brand") or "").lower()
    combined = f"{name} {desc} {brand}"

    # Check for camera-related words
    camera_words = [
        "camera", "slr", "rangefinder", "point and shoot", "point-and-shoot",
        "digicam", "dslr", "mirrorless", "compact camera", "film camera",
        "instant camera", "disposable camera", "lomo", "holga", "diana",
        "35mm camera", "120 camera", "medium format",
    ]

    has_camera_word = any(w in combined for w in camera_words)

    # Check for known brand
    has_brand = any(b in combined for b in REAL_CAMERA_BRANDS)

    return has_camera_word or has_brand


def classify_vintage_relevance(name, description, camera_type):
    """Classify how relevant this is to vintage/film camera research."""
    combined = f"{name} {description} {camera_type}".lower()

    if any(w in combined for w in ["film", "analog", "analogue", "vintage", "retro", "classic"]):
        return "High"
    if any(w in combined for w in ["slr", "rangefinder", "point and shoot", "compact film"]):
        return "High"
    if any(w in combined for w in ["instant", "polaroid", "instax", "lomography", "lomo"]):
        return "High"
    if any(w in combined for w in ["disposable", "single use"]):
        return "Medium"
    if any(w in combined for w in ["digital compact", "digicam"]):
        return "Medium"
    return "Low"


def batch_enrich_with_llm(cameras, batch_size=15):
    """Use LLM to validate and enrich camera entries in batches."""
    enriched = []

    for i in range(0, len(cameras), batch_size):
        batch = cameras[i:i + batch_size]
        batch_data = []
        for cam in batch:
            batch_data.append({
                "name": cam.get("name", ""),
                "price": cam.get("price", ""),
                "description": cam.get("description", ""),
                "source": cam.get("source", ""),
            })

        prompt = f"""You are validating camera data for an academic research paper on vintage cameras in India.

For each camera below, determine:
1. "is_camera": true/false — Is this an actual camera (not an accessory, film roll, toy, or unrelated item)?
2. "condition_assessment": Rate the likely condition as "New", "Like New", "Excellent", "Good", "Fair", "For Parts", or "Unknown"
3. "era": Estimated era/decade of the camera (e.g., "1970s", "1980s", "2000s", "2020s", "Unknown")
4. "camera_category": One of: "Vintage Film (Pre-1990)", "Classic Film (1990-2005)", "Modern Film", "Digital Vintage (Pre-2010)", "Modern Digital", "Instant/Toy", "Unknown"
5. "research_notes": One sentence about why this camera is relevant to vintage camera culture in India (or "Not relevant" if it's not a camera)

Return ONLY a JSON array of objects with keys: index, is_camera, condition_assessment, era, camera_category, research_notes

Cameras:
{json.dumps(batch_data, indent=2)}"""

        time.sleep(1)
        try:
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": LLM_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                    "max_tokens": 4000,
                },
                timeout=60,
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
            content = re.sub(r"^```(?:json)?\s*", "", content.strip())
            content = re.sub(r"\s*```$", "", content.strip())
            assessments = json.loads(content)

            for assess in assessments:
                idx = assess.get("index", 0)
                if 0 <= idx < len(batch):
                    cam = batch[idx].copy()
                    cam["is_real_camera"] = assess.get("is_camera", True)
                    cam["condition"] = assess.get("condition_assessment", cam.get("condition", "Unknown"))
                    cam["era"] = assess.get("era", "Unknown")
                    cam["camera_category"] = assess.get("camera_category", "Unknown")
                    cam["research_notes"] = assess.get("research_notes", "")
                    enriched.append(cam)

            log.info(f"  LLM enriched batch {i // batch_size + 1} ({len(batch)} items)")

        except Exception as e:
            log.warning(f"  LLM enrichment failed for batch: {e}")
            # Keep original data
            for cam in batch:
                cam["is_real_camera"] = True
                cam["era"] = "Unknown"
                cam["camera_category"] = "Unknown"
                cam["research_notes"] = ""
                enriched.append(cam)

    return enriched


RESEARCH_COLUMNS = [
    "name", "price", "price_bucket", "condition", "camera_type",
    "camera_category", "era", "brand", "source", "url", "location",
    "available", "vintage_relevance", "research_notes", "description",
    "scraped_at",
]


def main():
    log.info("Loading raw data...")
    with open(INPUT_CSV, encoding="utf-8") as f:
        raw = list(csv.DictReader(f))
    log.info(f"  Raw entries: {len(raw)}")

    # Step 1: Remove obvious junk
    log.info("Step 1: Removing junk entries...")
    filtered = [r for r in raw if not is_junk(r)]
    log.info(f"  After junk removal: {len(filtered)} (removed {len(raw) - len(filtered)})")

    # Step 2: Keep only real cameras
    log.info("Step 2: Filtering for real cameras...")
    cameras = [r for r in filtered if is_real_camera(r)]
    log.info(f"  After camera filter: {len(cameras)} (removed {len(filtered) - len(cameras)})")

    # Step 3: Add vintage relevance score
    log.info("Step 3: Adding vintage relevance scores...")
    for cam in cameras:
        cam["vintage_relevance"] = classify_vintage_relevance(
            cam.get("name", ""), cam.get("description", ""), cam.get("camera_type", "")
        )

    # Step 4: LLM enrichment
    log.info("Step 4: LLM enrichment (condition, era, category)...")
    cameras = batch_enrich_with_llm(cameras)

    # Step 5: Remove LLM-flagged non-cameras
    real_cameras = [c for c in cameras if c.get("is_real_camera", True)]
    log.info(f"  After LLM validation: {len(real_cameras)} (removed {len(cameras) - len(real_cameras)})")

    # Step 6: Sort and save
    log.info("Step 6: Saving cleaned dataset...")

    # Sort: High relevance first, then by price
    def sort_key(c):
        relevance_order = {"High": 0, "Medium": 1, "Low": 2}
        rel = relevance_order.get(c.get("vintage_relevance", "Low"), 2)
        price = float(c.get("price", 0) or 0)
        return (rel, price)

    real_cameras.sort(key=sort_key)

    # Save cleaned version
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RESEARCH_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for cam in real_cameras:
            writer.writerow(cam)
    log.info(f"  Saved {len(real_cameras)} entries to {OUTPUT_CSV}")

    # Save research subset (under 3k, high/medium relevance)
    research_set = [
        c for c in real_cameras
        if c.get("vintage_relevance") in ("High", "Medium")
    ]
    with open(RESEARCH_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=RESEARCH_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for cam in research_set:
            writer.writerow(cam)
    log.info(f"  Saved {len(research_set)} entries to {RESEARCH_CSV}")

    # Summary
    log.info("\n" + "=" * 60)
    log.info("CLEANING SUMMARY")
    log.info("=" * 60)

    # By category
    categories = {}
    for c in real_cameras:
        cat = c.get("camera_category", "Unknown")
        categories[cat] = categories.get(cat, 0) + 1
    log.info("By category:")
    for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
        log.info(f"  {cat:<35} {count}")

    # By vintage relevance
    relevance = {}
    for c in real_cameras:
        rel = c.get("vintage_relevance", "Unknown")
        relevance[rel] = relevance.get(rel, 0) + 1
    log.info("\nBy vintage relevance:")
    for rel, count in sorted(relevance.items()):
        log.info(f"  {rel:<35} {count}")

    # By price bucket
    under3k = [c for c in real_cameras if c.get("price") and float(c.get("price", 0) or 0) <= 3000]
    log.info(f"\nUnder Rs 3,000: {len(under3k)}")
    log.info(f"Total cameras: {len(real_cameras)}")

    # Show top vintage cameras
    vintage = [c for c in real_cameras if c.get("vintage_relevance") == "High"]
    vintage.sort(key=lambda x: float(x.get("price", 0) or 0))
    log.info(f"\nTOP VINTAGE CAMERAS (High relevance, sorted by price):")
    for i, cam in enumerate(vintage[:20], 1):
        price = float(cam.get("price", 0) or 0)
        price_str = f"Rs.{price:,.0f}" if price > 0 else "N/A"
        name = cam.get("name", "")[:50]
        era = cam.get("era", "?")
        log.info(f"  {i:2d}. {name:<50} {price_str:>12}  [{era}]  {cam.get('source', '')}")


if __name__ == "__main__":
    main()
