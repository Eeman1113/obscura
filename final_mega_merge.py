#!/usr/bin/env python3
"""
MEGA MERGE: Combine ALL scraped CSVs into one definitive research dataset.
"""

import csv, json, logging, os, re
from collections import Counter

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-7s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("mega")

CSV_FILES = [
    "vintage_cameras_india.csv",
    "vintage_cameras_extra.csv",
    "vintage_cameras_final_pass.csv",
    "vintage_cameras_deep.csv",
    "vintage_cameras_new_collections.csv",
    "vintage_cameras_wave3.csv",
]

# ── Helpers ──────────────────────────────────────────────────────
def parse_price(val):
    if not val: return None
    val = str(val).replace(",","").replace("₹","").replace("Rs.","").replace("Rs","").replace("INR","").strip()
    try: return float(val)
    except: return None

CAMERA_BRANDS = [
    "canon", "nikon", "sony", "fujifilm", "fuji", "kodak", "olympus",
    "pentax", "minolta", "konica", "leica", "contax", "yashica", "mamiya",
    "hasselblad", "rollei", "rolleiflex", "polaroid", "lomography", "lomo",
    "ricoh", "panasonic", "agfa", "praktica", "zenit", "kiev", "holga",
    "diana", "vivitar", "chinon", "cosina", "petri", "miranda", "topcon",
    "voigtlander", "bronica", "samsung", "casio", "gopro", "instax",
    "zeiss", "argus", "fed", "zorki", "sjcam", "insta360", "dji",
    "sigma", "tamron", "bell+howell",
]

NON_CAMERA_KEYWORDS = [
    "lens cap", "body cap", "lens hood", "uv filter", "nd filter", "cpl filter",
    "tripod", "monopod", "gimbal", "stabilizer",
    "camera bag", "camera case", "camera strap", "neck strap", "wrist strap",
    "memory card", "sd card", "cf card", "micro sd",
    "battery", "charger", "battery grip", "power bank", "ac adapter",
    "flash", "speedlight", "softbox", "light stand", "ring light", "led light",
    "film scanner", "negative scanner", "scan & share",
    "teleconverter", "extender tube", "extension tube",
    "mount adapter", "lens adapter", "3d printed adapter",
    "photo frame", "album", "scrapbook",
    "cleaning kit", "blower", "lens cloth", "screen protector",
    "remote control", "shutter release", "intervalometer",
    "viewfinder", "eyecup", "eyepiece",
    "hot shoe", "cold shoe", "bracket",
    "diffuser", "reflector", "backdrop",
    "printer", "photo printer",
    "film roll", "colour negative", "color negative", "b&w film",
    "expired film", "film stock", "c-41", "e-6",
    "36 exposures", "24 exposures", "120 film roll",
    "darkroom", "chemical", "developer", "fixer", "stop bath",
    "enlarger", "developing tank", "changing bag",
    "kids camera", "kids digital", "toy camera", "children camera",
    "selfie camera toy", "birthday gift", "girls boys", "toddler",
    "phone lens", "clip lens", "phone case",
    "binoculars", "telescope", "microscope",
    "webcam", "security camera", "cctv", "dashcam",
    "projector", "monitor", "display",
    "lens only", "just lens", "no body",
    "related searches", "sponsored", "gift card",
    "sticker", "poster", "book", "magazine",
    "hdmi cable", "usb cable", "card reader",
    "microphone", "audio recorder", "lapel mic",
    "drone",
    "kids camera", "kids digital", "kids instant", "children camera", "kids selfie",
    "kids mini", "kids print", "toddler camera", "print camera for kids",
    "kids cameraa", "children digital", "childr camera", "childran digital",
    "mini digital camera for kids", "digital camera for kids",
    "birthday gift camera", "girls boys camera",
    "instant print camera", "instant selfie camera toy",
    "lego", "building blocks",
    "camera clock", "table clock", "decorative clock", "tripod clock",
    "camera keychain", "keyring", "key chain camera",
    "dummy camera", "fake camera", "cctv fake", "dummy security",
    "camera backpack", "camera bag", "sling bag", "camera pouch",
    "dslr bag", "dslr backpack", "dslr sling",
    "rangefinder case", "golf rangefinder",
    "instax mini film", "instax wide film", "instax square film",
    "film roll", "film stock", "film 10 shots", "film 20 shots",
    "film (10 ex", "film (20 sh", "10 sheets per pack", "20 sheets per pack",
    "single-use film camera case", "camera case compatible",
    "instant camera case",
    "rain cover slr", "rain cover dslr",
    "battery charger", "rechargeable battery", "battery grip",
    "battery (c)", "battery (s)", "battery platinum",
    "en-el", "lp-e", "np-f", "np-w",
    "remote release", "wireless trigger",
    "quick release plate", "qr plate",
    "filter cleaner", "lens cleaner", "filter klear",
    "selfie stick", "invisible selfie",
    "hurricane blower", "lens pen", "lenspen",
    "hot shoe", "cold shoe", "l-type bracket", "vertical bracket",
    "monkey tail mount", "carry case", "lens guards",
    "speed flash", "camera flash", "thinklit",
    "hand strap with ultraplate", "ultrafit hand",
    "mobile film scanner", "slide scanner",
    "screen protector", "tempered glass", "bubble free film",
    "negative film", "color negative film", "colour negative",
    "expired film",
]

CAMERA_KEYWORDS = [
    "camera", "cam body", "slr", "dslr", "mirrorless", "rangefinder",
    "point and shoot", "point-and-shoot", "digicam", "compact camera",
    "instant camera", "film camera", "disposable camera",
    "medium format", "large format", "twin lens", "tlr",
    "holga", "diana f", "lomo lc", "lomoapparat",
    "fisheye no", "sprocket rocket", "simple use",
    "action sampler", "handycam", "camcorder",
    "half frame", "folder camera", "gopro hero",
    "insta360", "osmo action",
]


# These ALWAYS mark an item as junk, even if camera keywords are present
FORCE_JUNK = [
    "camera strap", "neck strap", "wrist strap", "shoulder strap",
    "camera bag", "camera case", "camera backpack", "camera pouch",
    "dslr bag", "dslr sling", "dslr backpack", "sling bag",
    "kids camera", "kids digital", "kids instant", "kids selfie",
    "kids mini camera", "kids cameraa", "children camera", "toddler camera",
    "kids print camera", "print camera for kids", "camera for kids",
    "childran digital", "childr camera", "kids camera 13mp",
    "camera toy for k", "selfie camera toy",
    "instant selfie camera toy", "caddle & toes",
    "camera clock", "table clock", "tripod clock",
    "camera keychain", "dummy camera", "cctv fake", "dummy security",
    "instax mini film", "instax wide film", "instax square film",
    "film (10", "film 10 shots", "film 20 shots", "film (20",
    "10 sheets per pack", "20 sheets per pack", "glosy film",
    "colour negative", "color negative film", "expired film", "film roll",
    "screen protector", "tempered glass", "bubble free film",
    "battery charger", "rechargeable battery", "battery grip",
    "battery (c)", "battery (s)", "battery platinum",
    "en-el", "lp-e", "np-f", "np-w",
    "cleaning kit", "lens cloth", "lens pen", "lenspen", "filter cleaner",
    "hurricane blower", "blower",
    "quick release plate", "qr plate", "l-type bracket",
    "remote release", "wireless trigger", "shutter release",
    "selfie stick", "invisible selfie",
    "monkey tail mount", "carry case", "lens guards",
    "camera flash", "speed flash", "speedlight", "thinklit",
    "hand strap with", "ultrafit hand",
    "mobile film scanner", "slide scanner",
    "tripod", "monopod",
    "lego", "building blocks",
    "rangefinder case", "golf rangefinder",
    "rain cover slr", "rain cover dslr",
    "3d printed adapter",
    "camera cover", "silicone case for camera",
    "instant camera case",
    "photo frame", "album",
    # Misspelled kids cameras from Flipkart
    "kides dital", "digital cemera", "childr digital", "childran digital",
    "kids camera 13mp", "1080p hd kids", "kids mini cam",
    "unicornglazz", "zuigo digital", "teqbot", "pharaoh kids",
    "visshi kids", "playvex kids", "hokti kids", "livora kids",
    "shikharretails kids", "eyepro kids", "buyluxe mini digital",
    "anabia trendy", "omgk 14th camera",
    "veedee instant", "wonderbox diy", "diy polaroid camera kit",
    "vigilant view", "print camera", "miko print",
    # Film stock/rolls that slipped through
    "colrfilm", "glosy film", "glosy (10",
    "harman phoenix", "120 roll film", "kodak tri-x",
    "b&w single-use", "fujifilm instant camera wide film",
    # Accessories with "camera" in name
    "buntting for instax", "tektonic",
    "action camera screen", "gimbal screen",
    "camera vertical", "vertical bracket",
    "insta360 flow", "spotlight",
    "amaran go", "amaran light",
    # Lenses
    "ef-s 18-55", "lens f/", "lens f /",
    "kalart automatic", "synchronizer",
]

def is_junk(name, desc=""):
    combined = f"{name} {desc}".lower()
    # Force-junk items always get removed
    for kw in FORCE_JUNK:
        if kw in combined:
            return True
    # Regular junk with camera-keyword escape hatch
    for kw in NON_CAMERA_KEYWORDS:
        if kw in combined:
            if any(pos in combined for pos in CAMERA_KEYWORDS):
                continue
            return True
    if len(name.strip()) < 4:
        return True
    return False


def is_camera(name, desc="", brand=""):
    combined = f"{name} {desc} {brand}".lower()
    if any(kw in combined for kw in CAMERA_KEYWORDS):
        return True
    if any(b in name.lower() for b in CAMERA_BRANDS):
        return True
    return False


def guess_brand(name):
    nl = name.lower()
    for b in CAMERA_BRANDS:
        if b in nl:
            if b == "fuji" and "fujifilm" in nl: return "Fujifilm"
            return b.title()
    return "Unknown"


def classify_type(name, desc=""):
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
    if any(w in c for w in ["half frame", "half-frame"]): return "Half Frame"
    if any(w in c for w in ["folder", "folding camera"]): return "Folder Camera"
    if any(w in c for w in ["handycam", "camcorder"]): return "Camcorder"
    if any(w in c for w in ["action cam", "gopro", "insta360", "osmo"]): return "Action Camera"
    if any(w in c for w in ["digicam", "digital compact", "cyber-shot", "coolpix", "ixus", "powershot", "easyshare"]): return "Digital Compact"
    if any(w in c for w in ["film", "analog", "analogue", "35mm", "vintage"]): return "Film (General)"
    return "Other"


def classify_working(name, desc, condition):
    combined = f"{name} {desc} {condition}".lower()
    if any(w in combined for w in ["not functional", "non-functional", "not working", "broken", "dead", "faulty"]): return "Not Working"
    if any(w in combined for w in ["display only", "display piece", "collection piece", "display / parts", "strictly for display"]): return "Display/Parts Only"
    if any(w in combined for w in ["fully functional", "fully working", "tested and working", "film tested", "works perfectly"]): return "Working"
    if any(w in combined for w in ["mint", "new / unused", "brand new", "sealed"]): return "Working"
    if any(w in combined for w in ["for parts", "parts only", "spares"]): return "Not Working"
    if any(w in combined for w in ["excellent condition", "good condition", "great condition", "well maintained", "like new"]): return "Likely Working"
    if condition.lower() in ("mint", "like new"): return "Working"
    if condition.lower() in ("excellent",): return "Likely Working"
    if condition.lower() in ("good",): return "Likely Working"
    if condition.lower() in ("for parts",): return "Not Working"
    return "Unknown"


def quality_rating(condition, working):
    if working in ("Not Working", "Display/Parts Only"): return 1
    cl = condition.lower()
    if cl in ("mint", "new"): return 5
    if cl in ("excellent", "like new"): return 4
    if cl in ("good",): return 3
    if cl in ("fair",): return 2
    if working == "Working": return 4
    if working == "Likely Working": return 3
    if working == "Working (New)": return 5
    return 0


def vintage_relevance(name, desc, cam_type):
    c = f"{name} {desc} {cam_type}".lower()
    if any(w in c for w in ["film", "analog", "analogue", "vintage", "retro", "classic",
                            "slr", "rangefinder", "tlr", "medium format", "half frame", "folder",
                            "lomography", "lomo", "holga", "diana",
                            "instant", "polaroid", "instax",
                            "disposable", "reloadable"]): return "High"
    if any(w in c for w in ["digicam", "digital compact", "point and shoot", "camcorder"]): return "Medium"
    if any(w in c for w in ["action cam", "gopro", "dji"]): return "Low"
    return "Low"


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


# ── Main ─────────────────────────────────────────────────────────
COLUMNS = [
    "name", "price_inr", "price_bucket", "condition", "working_condition",
    "quality_rating", "camera_type", "era", "brand", "vintage_relevance",
    "source", "url", "location", "available", "description", "scraped_at",
]


def main():
    log.info("=" * 70)
    log.info("MEGA MERGE — All Camera Data Sources")
    log.info("=" * 70)

    # Load all CSVs
    all_rows = []
    for f in CSV_FILES:
        try:
            with open(f, encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
                all_rows.extend(rows)
                log.info(f"  Loaded {len(rows):>5} from {f}")
        except FileNotFoundError:
            log.warning(f"  NOT FOUND: {f}")
    log.info(f"  TOTAL RAW: {len(all_rows)}")

    # Normalize prices
    for r in all_rows:
        r["_price"] = parse_price(r.get("price_inr") or r.get("price"))

    # Step 1: Remove junk
    log.info("\nStep 1: Remove junk...")
    filtered = [r for r in all_rows if not is_junk(r.get("name",""), r.get("description",""))]
    log.info(f"  {len(filtered)} kept (removed {len(all_rows)-len(filtered)})")

    # Step 2: Camera filter
    log.info("Step 2: Camera filter...")
    cameras = [r for r in filtered if is_camera(r.get("name",""), r.get("description",""), r.get("brand",""))]
    log.info(f"  {len(cameras)} cameras")

    # Step 3: Deduplicate by normalized name + base source
    log.info("Step 3: Deduplicate...")
    seen = set()
    unique = []
    for r in cameras:
        name_norm = re.sub(r"\s+", " ", r.get("name","").lower().strip())
        source_base = r.get("source","").split(" — ")[0].lower().strip()
        key = (name_norm, source_base)
        if key not in seen and len(name_norm) > 3:
            seen.add(key)
            unique.append(r)
    log.info(f"  {len(unique)} unique")

    # Step 4: Classify everything
    log.info("Step 4: Classify...")
    for r in unique:
        name = r.get("name","")
        desc = r.get("description","")
        cond = r.get("condition","Unknown")

        if not r.get("brand") or r["brand"] in ("Unknown",""):
            r["brand"] = guess_brand(name)
        r["camera_type"] = classify_type(name, desc)
        r["price_inr"] = r["_price"]
        r["price_bucket"] = price_bucket(r["_price"])

        # Working condition
        existing_wc = r.get("working_condition","")
        if existing_wc and existing_wc not in ("Unknown",""):
            pass  # keep existing
        else:
            r["working_condition"] = classify_working(name, desc, cond)

        # Quality
        existing_qr = r.get("quality_rating")
        if existing_qr and str(existing_qr) not in ("0",""):
            pass
        else:
            r["quality_rating"] = quality_rating(cond, r["working_condition"])

        r["vintage_relevance"] = vintage_relevance(name, desc, r["camera_type"])

        if not r.get("era"):
            r["era"] = ""

    # Step 5: Sort
    def sort_key(r):
        rel = {"High":0, "Medium":1, "Low":2}.get(r.get("vintage_relevance","Low"), 2)
        p = r.get("_price") or 999999
        return (rel, p)
    unique.sort(key=sort_key)

    # Step 6: Save
    log.info("\nStep 6: Save output files...")

    def save(filename, data):
        with open(filename, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            w.writeheader()
            for r in data:
                w.writerow({c: r.get(c,"") for c in COLUMNS})
        log.info(f"  {len(data):>5} -> {filename}")

    save("FINAL_all_cameras_india.csv", unique)

    under3k = [r for r in unique if r["_price"] and r["_price"] <= 3000 and r["_price"] > 0]
    save("FINAL_cameras_under_3k.csv", under3k)

    vintage = [r for r in unique if r.get("vintage_relevance") == "High"]
    save("FINAL_vintage_cameras_india.csv", vintage)

    research = [r for r in vintage if r["_price"] and r["_price"] <= 3000 and r["_price"] > 0]
    save("FINAL_research_vintage_under_3k.csv", research)

    # ── Statistics ────────────────────────────────────────────────
    log.info(f"\n{'='*70}")
    log.info("FINAL DATASET STATISTICS")
    log.info(f"{'='*70}")
    log.info(f"\n  Total cameras:           {len(unique):,}")
    log.info(f"  Under Rs 3,000:          {len(under3k):,}")
    log.info(f"  Vintage (High):          {len(vintage):,}")
    log.info(f"  Research subset:         {len(research):,}")

    log.info(f"\n  Sources ({len(set(r.get('source','').split(' — ')[0] for r in unique))} unique):")
    for s, n in Counter(r.get("source","").split(" — ")[0] for r in unique).most_common(20):
        log.info(f"    {s:<42} {n:>5}")

    log.info(f"\n  Camera Types:")
    for t, n in Counter(r["camera_type"] for r in unique).most_common():
        log.info(f"    {t:<30} {n:>5}")

    log.info(f"\n  Working Condition:")
    for w, n in Counter(r.get("working_condition","") for r in unique).most_common():
        log.info(f"    {w:<25} {n:>5}")

    log.info(f"\n  Quality Rating:")
    labels = {5:"5-Mint/New", 4:"4-Excellent", 3:"3-Good", 2:"2-Fair", 1:"1-Parts", 0:"0-Unrated"}
    for rating in [5,4,3,2,1,0]:
        count = sum(1 for r in unique if r.get("quality_rating") == rating or str(r.get("quality_rating","")) == str(rating))
        log.info(f"    {labels[rating]:<25} {count:>5}")

    log.info(f"\n  Price Distribution:")
    for b, n in Counter(r["price_bucket"] for r in unique).most_common():
        log.info(f"    {b:<25} {n:>5}")

    log.info(f"\n  Brands (top 20):")
    for b, n in Counter(r["brand"] for r in unique).most_common(20):
        log.info(f"    {b:<25} {n:>5}")

    # Top vintage under 3k
    if research:
        log.info(f"\n{'='*70}")
        log.info(f"VINTAGE CAMERAS UNDER Rs 3,000 ({len(research)} total)")
        log.info(f"{'='*70}")
        for i, r in enumerate(research, 1):
            p = r["_price"]
            wc = r.get("working_condition","?")
            qr = r.get("quality_rating","?")
            log.info(f"  {i:3d}. {r['name'][:45]:<45} Rs.{p:>7,.0f}  {wc:<20} Q:{qr}/5  [{r.get('source','')[:30]}]")

    log.info(f"\n{'='*70}")
    log.info("OUTPUT FILES:")
    log.info(f"  FINAL_all_cameras_india.csv          ({len(unique):,} cameras)")
    log.info(f"  FINAL_cameras_under_3k.csv           ({len(under3k):,} cameras)")
    log.info(f"  FINAL_vintage_cameras_india.csv      ({len(vintage):,} cameras)")
    log.info(f"  FINAL_research_vintage_under_3k.csv  ({len(research):,} cameras)")
    log.info(f"{'='*70}")


if __name__ == "__main__":
    main()
