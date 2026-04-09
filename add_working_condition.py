#!/usr/bin/env python3
"""
Add working_condition and quality_rating fields to the camera dataset.
Pure rule-based — no LLM calls. Reads descriptions, names, conditions, and source context.
"""

import csv
import re

INPUT = "FINAL_all_cameras_india.csv"
OUTPUT = "FINAL_all_cameras_india.csv"  # overwrite with new columns

# Also regenerate the subset files
SUBSETS = {
    "FINAL_cameras_under_3k.csv": lambda r: r["_price"] is not None and r["_price"] <= 3000 and r["_price"] > 0,
    "FINAL_vintage_cameras_india.csv": lambda r: r.get("vintage_relevance") == "High",
    "FINAL_research_vintage_under_3k.csv": lambda r: r.get("vintage_relevance") == "High" and r["_price"] is not None and r["_price"] <= 3000 and r["_price"] > 0,
}

# ── Retail/new-product sources (items sold new) ─────────────────
NEW_RETAIL_SOURCES = [
    "flipkart", "amazon", "lomography", "srishti digilife",
    "snapdeal", "meesho", "tata cliq", "reliance digital",
    "croma", "paytm", "tanotis",
]

# ── Working condition rules ──────────────────────────────────────
def assess_working_condition(row):
    """
    Returns one of:
      "Working"           — confirmed functional
      "Working (New)"     — new retail product, assumed working
      "Likely Working"    — used but described positively, no red flags
      "Display/Parts Only"— explicitly sold for display or parts
      "Not Working"       — described as non-functional/broken
      "Unknown"           — insufficient info
    """
    name = (row.get("name") or "").lower()
    desc = (row.get("description") or "").lower()
    cond = (row.get("condition") or "").lower()
    source = (row.get("source") or "").lower()
    available = (row.get("available") or "").lower()
    combined = f"{name} {desc} {cond}"

    # ── Not Working / Parts ──
    not_working_signals = [
        "not functional", "non-functional", "non functional",
        "not working", "doesn't work", "does not work",
        "broken", "faulty", "defective", "dead",
        "for parts", "parts only", "spares only",
        "for repair", "needs repair", "needs servicing",
        "shutter stuck", "shutter jammed", "lens stuck",
        "fungus", "haze", "mold", "mould",
        "no power", "won't turn on", "doesn't turn on",
    ]
    for signal in not_working_signals:
        if signal in combined:
            # "for parts" in condition but also "fully functional" in desc = trust desc
            if "fully functional" in combined or "fully working" in combined:
                break
            return "Not Working"

    # ── Display / Collection Only ──
    display_signals = [
        "display only", "display piece", "collection piece",
        "display / parts", "display/parts", "strictly for display",
        "decorative", "shelf piece", "not for use",
    ]
    for signal in display_signals:
        if signal in combined:
            if "fully functional" in combined:
                return "Working"
            return "Display/Parts Only"

    # ── Confirmed Working ──
    working_signals = [
        "fully functional", "fully working", "tested and working",
        "tested & working", "film tested", "camera is fully functional",
        "in working condition", "works perfectly", "works great",
        "fires correctly", "shutter fires", "meter works",
        "everything works", "all functions work",
        "light meter working", "light meter functional",
        "shutter is accurate", "clean optics",
    ]
    for signal in working_signals:
        if signal in combined:
            return "Working"

    # ── New retail products ──
    if any(s in source for s in NEW_RETAIL_SOURCES):
        if cond in ("", "unknown", "new"):
            return "Working (New)"

    # ── JJ Mehta: Mumbai retail store, new items ──
    if "jj mehta" in source:
        return "Working (New)"

    # ── Condition field gives us info ──
    if cond == "mint":
        return "Working"
    if cond == "like new":
        return "Working"
    if cond == "excellent":
        return "Likely Working"
    if cond == "good":
        return "Likely Working"
    if cond == "for parts":
        return "Not Working"

    # ── Description hints (weaker signals) ──
    likely_working_signals = [
        "excellent condition", "good condition", "great condition",
        "very good condition", "clean", "well maintained",
        "well-maintained", "with pouch", "with original box",
        "new / unused", "unused", "sealed", "brand new",
        "barely used", "lightly used", "minimal wear",
        "reliable", "dependable",
    ]
    for signal in likely_working_signals:
        if signal in combined:
            return "Likely Working"

    # ── Used camera stores default: "Likely Working" if described ──
    used_sources = ["filmcam", "camera club", "detec.in", "camerabecho"]
    if any(s in source for s in used_sources):
        if desc and len(desc) > 50:
            # Has a real description but no negative signals = probably works
            return "Likely Working"

    # ── Sold out items with no info ──
    if available == "sold out" and cond in ("", "unknown"):
        return "Unknown"

    return "Unknown"


# ── Quality rating rules ─────────────────────────────────────────
def assess_quality_rating(row, working_condition):
    """
    Returns a quality rating from 1 to 5:
      5 — Mint / New / Unused / Sealed
      4 — Excellent / Like New
      3 — Good / Working with minor wear
      2 — Fair / Cosmetic issues but functional
      1 — For Parts / Display Only / Not Working
      0 — Unknown / Insufficient data
    Also returns a short quality note.
    """
    cond = (row.get("condition") or "").lower()
    desc = (row.get("description") or "").lower()
    combined = f"{cond} {desc}"

    # Not working / display
    if working_condition in ("Not Working", "Display/Parts Only"):
        return 1, "Non-functional / for parts or display"

    # Mint / New
    if cond == "mint" or "new / unused" in combined or "brand new" in combined or "sealed" in combined:
        return 5, "Mint / New condition"
    if working_condition == "Working (New)":
        return 5, "New retail product"

    # Excellent
    if cond in ("excellent", "like new") or "excellent condition" in combined or "like new" in combined:
        return 4, "Excellent condition with minimal wear"

    # Good
    if cond == "good" or "good condition" in combined:
        return 3, "Good working condition"

    # Fair
    if cond == "fair" or "fair condition" in combined or "signs of wear" in combined or "cosmetic" in combined:
        return 2, "Fair condition, cosmetic wear"

    # Infer from description keywords
    if any(w in combined for w in ["clean optics", "sharp lens", "smooth focus", "accurate shutter"]):
        return 4, "Excellent — clean optics and mechanics"
    if any(w in combined for w in ["fully functional", "tested", "working perfectly"]):
        return 3, "Good — confirmed working"
    if any(w in combined for w in ["with pouch", "with box", "with manual", "with original"]):
        return 3, "Good — comes with accessories/packaging"
    if any(w in combined for w in ["wear", "scratches", "brassing", "paint loss"]):
        return 2, "Fair — visible cosmetic wear"
    if any(w in combined for w in ["fungus", "haze", "dust", "separation"]):
        return 1, "Poor — optical issues"

    # Default by working condition
    if working_condition == "Working":
        return 3, "Good — confirmed working"
    if working_condition == "Likely Working":
        return 3, "Good — likely working based on description"

    return 0, "Unrated — insufficient information"


# ── Main ─────────────────────────────────────────────────────────
COLUMNS = [
    "name", "price_inr", "price_bucket", "condition", "working_condition",
    "quality_rating", "quality_notes", "camera_type", "era", "brand",
    "vintage_relevance", "source", "url", "location", "available",
    "description", "scraped_at",
]


def main():
    # Load
    with open(INPUT, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    print(f"Loaded {len(rows)} cameras")

    # Assess each
    for row in rows:
        try:
            row["_price"] = float(row.get("price_inr") or 0) or None
        except (ValueError, TypeError):
            row["_price"] = None

        wc = assess_working_condition(row)
        row["working_condition"] = wc

        rating, notes = assess_quality_rating(row, wc)
        row["quality_rating"] = rating
        row["quality_notes"] = notes

    # Stats
    from collections import Counter
    wc_counts = Counter(r["working_condition"] for r in rows)
    qr_counts = Counter(r["quality_rating"] for r in rows)

    print("\n=== WORKING CONDITION DISTRIBUTION ===")
    for status, count in wc_counts.most_common():
        pct = count * 100 // len(rows)
        bar = "#" * (pct // 2)
        print(f"  {status:<22} {count:>4} ({pct:>2}%)  {bar}")

    print("\n=== QUALITY RATING DISTRIBUTION ===")
    labels = {5: "5 - Mint/New", 4: "4 - Excellent", 3: "3 - Good", 2: "2 - Fair", 1: "1 - Parts/Display", 0: "0 - Unrated"}
    for rating in [5, 4, 3, 2, 1, 0]:
        count = qr_counts.get(rating, 0)
        pct = count * 100 // len(rows)
        bar = "#" * (pct // 2)
        print(f"  {labels[rating]:<22} {count:>4} ({pct:>2}%)  {bar}")

    # Save main file
    with open(OUTPUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in COLUMNS})
    print(f"\nSaved {len(rows)} -> {OUTPUT}")

    # Save subsets
    for filename, filter_fn in SUBSETS.items():
        subset = [r for r in rows if filter_fn(r)]
        with open(filename, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            for row in subset:
                writer.writerow({col: row.get(col, "") for col in COLUMNS})
        print(f"Saved {len(subset)} -> {filename}")

    # Show some examples
    print("\n=== SAMPLE: Vintage cameras under Rs 3k with condition ===")
    vintage_under_3k = [r for r in rows if r.get("vintage_relevance") == "High"
                        and r["_price"] and r["_price"] <= 3000 and r["_price"] > 0]
    vintage_under_3k.sort(key=lambda x: x["_price"])
    for r in vintage_under_3k:
        n = r["name"][:42]
        p = r["_price"]
        wc = r["working_condition"]
        qr = r["quality_rating"]
        qn = r["quality_notes"][:35]
        print(f"  {n:<42} Rs.{p:>7,.0f}  {wc:<22} Q:{qr}/5  {qn}")


if __name__ == "__main__":
    main()
