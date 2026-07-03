import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

DB_PATH = Path(__file__).parent.parent / "vendor" / "Altered-TCG-Card-Database"
SETS_PATH = DB_PATH / "SETS"
META_PATH = DB_PATH / "META"
IMAGES_PATH = DB_PATH / "IMAGES"
ORDERS_PATH = Path(__file__).parent / "orders"
APP_ROOT = Path(__file__).parent.parent
USER_ROOT = APP_ROOT.parent
TOOLS_PATH = APP_ROOT / "tools"
OUTPUT_PATH = USER_ROOT / "output" / "print"
PREP_MANIFEST_PATH = OUTPUT_PATH / "mpc-prep.json"
MPC_DESKTOP_TOOL_PATH = APP_ROOT / "vendor" / "mpc-autofill" / "desktop-tool"
RIFTBOUND_CACHE_PATH = APP_ROOT / "vendor" / "riftbound-cache"
LANGUAGES = ["EN", "FR", "ES", "IT", "DE"]

sys.path.insert(0, str(TOOLS_PATH))
from mpc_names import (  # noqa: E402
    DEFAULT_CARDBACK_DIR,
    DEFAULT_CARDBACK_FILENAME,
    local_file_identifier,
    local_file_identifier_for_filename,
    normalise_extension,
    print_filename,
)
import riftbound_decklist  # noqa: E402
import riftbound_fetch  # noqa: E402

DEFAULT_MPC_CARDSTOCK = "(S30) Standard Smooth"
DEFAULT_MPC_FOIL = False
PRINT_IMAGE_EXT = ".png"
# Largest MPC project bracket. Orders above this are split into multiple
# cards.xml files so the desktop tool treats them as separate projects; a
# single oversized order is NOT split by the tool (order.py:707 short-circuits
# on one order) and is rejected against this cap at execution time.
MPC_MAX_CARDS_PER_ORDER = 612


class CreateOrderBody(BaseModel):
    name: str


class UpdateCardBody(BaseModel):
    quantity: int
    card: dict


class AddFilteredCardsBody(BaseModel):
    lang: str = "EN"
    set: str = ""
    faction: str = ""
    search: str = ""
    card_type: str = ""
    subtype: str = ""
    rarity: str = ""


class ImportRiftboundBody(BaseModel):
    source: str = ""

cards_by_lang: dict[str, list[dict]] = {}
filter_data: dict = {}


def filter_cards(
    lang: str,
    set_ref: str = "",
    faction: str = "",
    search: str = "",
    card_type: str = "",
    subtype: str = "",
    rarity: str = "",
) -> list[dict]:
    cards = cards_by_lang.get(lang.upper(), [])

    if set_ref:
        cards = [c for c in cards if c.get("cardSet", {}).get("reference") == set_ref]
    if faction:
        cards = [c for c in cards if c.get("mainFaction", {}).get("reference") == faction]
    if card_type:
        cards = [c for c in cards if c.get("cardType", {}).get("reference") == card_type]
    if subtype:
        cards = [
            c
            for c in cards
            if any(st.get("reference") == subtype for st in c.get("cardSubTypes", []))
        ]
    if rarity:
        cards = [c for c in cards if c.get("rarity", {}).get("reference") == rarity]
    if search:
        term = search.lower()
        cards = [c for c in cards if term in c.get("name", "").lower()]

    return cards


def serialize_card(card: dict, lang: str) -> dict:
    set_ref = card.get("cardSet", {}).get("reference", "")
    return {
        "reference": card.get("reference", ""),
        "name": card.get("name", ""),
        "set_ref": set_ref,
        "set_name": card.get("cardSet", {}).get("name", ""),
        "faction_ref": card.get("mainFaction", {}).get("reference", ""),
        "faction_name": card.get("mainFaction", {}).get("name", ""),
        "faction_color": card.get("mainFaction", {}).get("color", "#666"),
        "card_type": card.get("cardType", {}).get("name", ""),
        "rarity": card.get("rarity", {}).get("name", ""),
        "image_url": f"/api/images/{lang.lower()}/{set_ref}/{card.get('reference', '')}.jpg",
        "lang": lang.upper(),
    }


def load_cards():
    for set_dir in sorted(SETS_PATH.iterdir()):
        if not set_dir.is_dir():
            continue
        for lang in LANGUAGES:
            file = set_dir / f"{set_dir.name}_{lang}.json"
            if not file.exists():
                continue
            with open(file, encoding="utf-8") as f:
                raw = json.load(f)
            cards_by_lang.setdefault(lang, []).extend(raw)


def load_filters():
    global filter_data
    with open(META_PATH / "filter_data_en.json", encoding="utf-8") as f:
        filter_data = json.load(f)


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_cards()
    load_filters()
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/api/filters")
def get_filters():
    sets = [
        {"reference": s["reference"], "name": s["name"]}
        for s in filter_data.get("cardSet", [])
    ]
    reward_sets = [
        {"reference": s["reference"], "name": s["name"]}
        for s in filter_data.get("cardSetReward", [])
    ]
    factions = [
        {"reference": f["reference"], "name": f["name"], "color": f["color"]}
        for f in filter_data.get("factions", [])
    ]
    card_types = [
        {"reference": t["reference"], "name": t["name"]}
        for t in filter_data.get("cardType", [])
    ]
    subtypes = [
        {"reference": s["reference"], "name": s["name"]}
        for s in filter_data.get("cardSubTypes", [])
    ]
    rarities = [
        {"reference": r["reference"], "name": r["name"]}
        for r in filter_data.get("rarity", [])
    ]
    return {
        "sets": sets + reward_sets,
        "factions": factions,
        "cardType": card_types,
        "cardSubTypes": subtypes,
        "rarity": rarities,
        "languages": LANGUAGES,
    }


@app.get("/api/cards")
def get_cards(
    lang: str = Query("EN"),
    set: str = Query(""),
    faction: str = Query(""),
    search: str = Query(""),
    card_type: str = Query(""),
    subtype: str = Query(""),
    rarity: str = Query(""),
    page: int = Query(1, ge=1),
):
    page_size = 50
    cards = filter_cards(lang, set, faction, search, card_type, subtype, rarity)

    total = len(cards)
    total_pages = max(1, math.ceil(total / page_size))
    start = (page - 1) * page_size
    page_cards = cards[start : start + page_size]

    results = [serialize_card(c, lang) for c in page_cards]

    return {
        "cards": results,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@app.get("/api/images/{lang}/{set_ref}/{filename}")
def get_image(lang: str, set_ref: str, filename: str):
    image_path = (IMAGES_PATH / lang / set_ref / filename).resolve()
    if not str(image_path).startswith(str(IMAGES_PATH.resolve())):
        return FileResponse(status_code=404)
    if not image_path.exists():
        return FileResponse(status_code=404)
    return FileResponse(
        image_path,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=31536000"},
    )


@app.get("/api/riftbound-images/{filename}")
def get_riftbound_image(filename: str):
    image_path = (RIFTBOUND_CACHE_PATH / filename).resolve()
    if not str(image_path).startswith(str(RIFTBOUND_CACHE_PATH.resolve())):
        return FileResponse(status_code=404)
    if not image_path.exists():
        return FileResponse(status_code=404)
    return FileResponse(
        image_path,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=31536000"},
    )


def sanitize_order_name(name: str) -> str:
    name = name.strip().lower()
    name = re.sub(r"[^a-z0-9\s_-]", "", name)
    name = re.sub(r"[\s_]+", "-", name)
    name = re.sub(r"-+", "-", name).strip("-")
    return name


def resolve_order_path(name: str) -> Path | None:
    path = (ORDERS_PATH / f"{name}.json").resolve()
    if not str(path).startswith(str(ORDERS_PATH.resolve())):
        return None
    return path


def run_command(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def command_error(message: str, result: subprocess.CompletedProcess, status_code: int = 500):
    return JSONResponse(
        {
            "error": message,
            "stdout": result.stdout[-4000:],
            "stderr": result.stderr[-4000:],
        },
        status_code=status_code,
    )


def load_csv_front_ids(csv_paths: list[Path]) -> list[str]:
    front_ids = []
    for csv_path in csv_paths:
        with open(csv_path, newline="", encoding="utf-8") as f:
            front_ids.extend(
                row["Front ID"] for row in csv.DictReader(f) if row.get("Front ID")
            )
    return front_ids


def generated_csv_paths(csv_path: Path) -> list[Path]:
    if csv_path.exists():
        return [csv_path]
    split_paths = sorted(csv_path.parent.glob(f"{csv_path.stem}-*{csv_path.suffix}"))
    return split_paths or [csv_path]


def clear_order_csv_outputs(csv_path: Path):
    for path in [csv_path, *csv_path.parent.glob(f"{csv_path.stem}-*{csv_path.suffix}")]:
        if path.exists():
            path.unlink()


def write_prep_manifest(order_name: str, csv_paths: list[Path], xml_paths: list[Path], front_ids: list[str]):
    with open(PREP_MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "order": order_name,
                "csv": [str(path) for path in csv_paths],
                "xml": [str(path) for path in xml_paths],
                "front_ids": front_ids,
                "prepared": datetime.now(timezone.utc).isoformat(),
            },
            f,
            indent=2,
        )


def ensure_default_cardback() -> Path:
    cardback_path = OUTPUT_PATH / DEFAULT_CARDBACK_DIR / DEFAULT_CARDBACK_FILENAME
    cardback_path.parent.mkdir(parents=True, exist_ok=True)
    if cardback_path.exists():
        return cardback_path

    legacy_cardback_path = OUTPUT_PATH / DEFAULT_CARDBACK_FILENAME
    if legacy_cardback_path.exists():
        shutil.copyfile(legacy_cardback_path, cardback_path)
        return cardback_path

    from PIL import Image

    Image.new("RGB", (1644, 2244), "white").save(cardback_path, dpi=(600, 600))
    return cardback_path


def add_text_element(parent: ElementTree.Element, tag: str, value: str | int | bool):
    child = ElementTree.SubElement(parent, tag)
    child.text = str(value).lower() if isinstance(value, bool) else str(value)
    return child


def batch_order_cards(order: dict, max_per_batch: int) -> list[list[tuple[dict, int]]]:
    """Split an order's cards into batches of at most ``max_per_batch`` cards,
    splitting a single card's quantity across batches when it straddles the
    bracket boundary. Mirrors split_cards in tools/order-to-csv.py so the XML
    batches line up with the CSV batches."""
    batches: list[list[tuple[dict, int]]] = []
    current: list[tuple[dict, int]] = []
    count = 0
    for card in order.get("cards", {}).values():
        remaining = max(0, int(card.get("quantity", 0)))
        while remaining > 0:
            space = max_per_batch - count
            if space == 0:
                batches.append(current)
                current = []
                count = 0
                space = max_per_batch
            take = min(remaining, space)
            current.append((card, take))
            count += take
            remaining -= take
    if current:
        batches.append(current)
    return batches


def write_mpc_cards_xml(order: dict, output_dir: Path) -> tuple[list[Path], list[str]]:
    """Write one cards.xml per MPC bracket. Orders at or below the bracket cap
    produce a single ``cards.xml``; larger orders produce ``cards-1.xml`` ..
    ``cards-N.xml`` (each <= MPC_MAX_CARDS_PER_ORDER) so the desktop tool loads
    them as separate projects. Returns the written paths and the de-duplicated
    list of front image ids across all batches."""
    batches = batch_order_cards(order, MPC_MAX_CARDS_PER_ORDER)
    ext = normalise_extension(PRINT_IMAGE_EXT)
    cardback_id = local_file_identifier_for_filename(
        DEFAULT_CARDBACK_FILENAME,
        "./",
        DEFAULT_CARDBACK_DIR,
    )
    multiple = len(batches) > 1
    xml_paths: list[Path] = []
    front_ids: list[str] = []
    seen_front_ids: set[str] = set()

    for index, batch in enumerate(batches, start=1):
        root = ElementTree.Element("order")
        details = ElementTree.SubElement(root, "details")
        batch_quantity = sum(quantity for _, quantity in batch)
        add_text_element(details, "quantity", batch_quantity)
        add_text_element(details, "stock", order.get("cardstock") or DEFAULT_MPC_CARDSTOCK)
        add_text_element(details, "foil", bool(order.get("foil", DEFAULT_MPC_FOIL)))

        fronts = ElementTree.SubElement(root, "fronts")
        slot = 0
        for card, quantity in batch:
            front_id = local_file_identifier(card, ext, "./")
            if front_id not in seen_front_ids:
                seen_front_ids.add(front_id)
                front_ids.append(front_id)
            card_el = ElementTree.SubElement(fronts, "card")
            add_text_element(card_el, "id", front_id)
            add_text_element(card_el, "sourceType", "Local File")
            add_text_element(card_el, "slots", ",".join(str(i) for i in range(slot, slot + quantity)))
            add_text_element(card_el, "name", print_filename(card, ext))
            add_text_element(card_el, "query", card.get("name") or card.get("reference") or "")
            slot += quantity

        add_text_element(root, "cardback", cardback_id)

        ElementTree.indent(root, space="  ")
        xml_path = output_dir / (f"cards-{index}.xml" if multiple else "cards.xml")
        ElementTree.ElementTree(root).write(xml_path, encoding="utf-8", xml_declaration=False)
        xml_paths.append(xml_path)

    return xml_paths, front_ids


def active_xml_paths() -> list[Path]:
    return sorted(OUTPUT_PATH.glob("*.xml"))


def cards_xml_paths_in_output() -> list[Path]:
    """The cards.xml (single order) or cards-1.xml..cards-N.xml (split order)
    files currently sitting in the output folder."""
    paths = []
    single = OUTPUT_PATH / "cards.xml"
    if single.exists():
        paths.append(single)
    paths.extend(sorted(OUTPUT_PATH.glob("cards-*.xml")))
    return paths


def archive_prepared_cards_xmls():
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    for xml_path in cards_xml_paths_in_output():
        xml_path.replace(xml_path.with_name(f"{xml_path.stem}.{timestamp}.xml.stale"))


def prepared_cards_xml_paths() -> list[Path]:
    """The cards.xml file(s) recorded by the most recent prepare step, falling
    back to whatever cards*.xml is present in the output folder."""
    if PREP_MANIFEST_PATH.exists():
        with open(PREP_MANIFEST_PATH, encoding="utf-8") as f:
            manifest = json.load(f)
        xml_entry = manifest.get("xml")
        if isinstance(xml_entry, list):
            paths = [Path(p) for p in xml_entry]
        elif xml_entry:
            paths = [Path(xml_entry)]
        else:
            paths = []
        existing = [p for p in paths if p.exists()]
        if existing:
            return existing
    return cards_xml_paths_in_output()


def archive_other_xmls(keep_xmls: list[Path]):
    keep = {xml_path.resolve() for xml_path in keep_xmls}
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    for xml_path in active_xml_paths():
        if xml_path.resolve() in keep:
            continue
        xml_path.replace(xml_path.with_name(f"{xml_path.stem}.{timestamp}.xml.stale"))


def resolve_output_file(identifier: str) -> Path:
    candidate = (OUTPUT_PATH / identifier).resolve()
    if not str(candidate).startswith(str(OUTPUT_PATH.resolve())):
        raise ValueError(f"Invalid output path in the XML: {identifier}")
    return candidate


def _validate_single_cards_xml(cards_xml: Path) -> tuple[bool, str, list[str]]:
    """Structural + referenced-file check for one cards.xml. Returns
    (ok, error, front_ids); the manifest/front-id-set comparison is handled by
    validate_cards_xmls across the whole batch (a split order's files each hold
    only a subset of the prepared cards)."""
    try:
        tree = ElementTree.parse(cards_xml)
    except ElementTree.ParseError as e:
        return False, f"{cards_xml.name} could not be read: {e}", []

    root = tree.getroot()
    xml_front_ids = [
        (card.findtext("id") or "").strip(' "')
        for card in root.findall("./fronts/card")
    ]
    xml_front_ids = [front_id for front_id in xml_front_ids if front_id]

    if not xml_front_ids:
        return False, f"{cards_xml.name} does not contain any front images.", []

    missing = []
    for card in root.findall("./fronts/card"):
        source_type = (card.findtext("sourceType") or "").strip()
        front_id = (card.findtext("id") or "").strip(' "')
        if source_type == "Local File" and front_id:
            try:
                if not resolve_output_file(front_id).exists():
                    missing.append(front_id)
            except ValueError as e:
                return False, str(e), []

    cardback = (root.findtext("./cardback") or "").strip(' "')
    if cardback:
        try:
            if not resolve_output_file(cardback).exists():
                missing.append(cardback)
        except ValueError as e:
            return False, str(e), []

    if missing:
        preview = ", ".join(missing[:3])
        extra = f" and {len(missing) - 3} more" if len(missing) > 3 else ""
        return (
            False,
            (
                f"{cards_xml.name} references files that are not in the output folder: {preview}{extra}. "
                "Upload the latest CSV to MPC Autofill, export a fresh cards.xml, "
                "and save it in the output folder."
            ),
            [],
        )

    return True, "", xml_front_ids


def validate_cards_xmls(cards_xmls: list[Path], check_manifest: bool = True) -> tuple[bool, str]:
    """Validate one or more prepared cards.xml files. Each file is checked for
    structure and referenced images; the union of their front ids is compared
    against the prepare manifest so a split order validates as a whole."""
    if not cards_xmls:
        return False, "No cards.xml files were found to validate."

    all_front_ids: list[str] = []
    for cards_xml in cards_xmls:
        ok, error, front_ids = _validate_single_cards_xml(cards_xml)
        if not ok:
            return False, error
        all_front_ids.extend(front_ids)

    if check_manifest and PREP_MANIFEST_PATH.exists():
        with open(PREP_MANIFEST_PATH, encoding="utf-8") as f:
            manifest = json.load(f)
        expected_front_ids = set(manifest.get("front_ids", []))
        actual_front_ids = set(all_front_ids)
        if expected_front_ids and expected_front_ids != actual_front_ids:
            return (
                False,
                (
                    "cards.xml does not match the most recently prepared order. "
                    "Upload the latest CSV to MPC Autofill, export a fresh cards.xml, "
                    "and save it in the output folder."
                ),
            )

    return True, ""


def desktop_tool_python() -> Path:
    if os.name == "nt":
        return MPC_DESKTOP_TOOL_PATH / ".venv" / "Scripts" / "python.exe"
    return MPC_DESKTOP_TOOL_PATH / ".venv" / "bin" / "python"


def ensure_desktop_tool_venv() -> tuple[bool, str]:
    python_path = desktop_tool_python()
    requirements_path = MPC_DESKTOP_TOOL_PATH / "requirements.txt"
    marker_path = MPC_DESKTOP_TOOL_PATH / ".venv" / ".deps-installed"

    if not requirements_path.exists():
        return False, f"Missing MPC Autofill requirements file: {requirements_path}"

    needs_install = not python_path.exists()

    if needs_install:
        create = run_command([sys.executable, "-m", "venv", str(python_path.parent.parent)])
        if create.returncode != 0:
            return False, create.stderr or create.stdout or "Failed to create MPC Autofill environment."

    reqs_mtime = requirements_path.stat().st_mtime
    if not needs_install and marker_path.exists():
        try:
            if float(marker_path.read_text().strip()) >= reqs_mtime:
                return True, ""
        except (ValueError, OSError):
            pass

    install = run_command([
        str(python_path),
        "-m",
        "pip",
        "install",
        "-r",
        str(requirements_path),
    ])
    if install.returncode != 0:
        return False, install.stderr or install.stdout or "Failed to install MPC Autofill dependencies."

    marker_path.write_text(str(reqs_mtime))
    return True, ""


def open_path(path: Path) -> tuple[bool, str]:
    path.mkdir(parents=True, exist_ok=True)

    if sys.platform == "darwin":
        cmd = ["open", str(path)]
    elif os.name == "nt":
        cmd = ["explorer", str(path)]
    else:
        opener = shutil.which("xdg-open")
        if not opener:
            return False, f"Open this folder manually: {path}"
        cmd = [opener, str(path)]

    try:
        subprocess.Popen(cmd)
    except OSError as e:
        return False, str(e)

    return True, ""


@app.get("/api/orders")
def list_orders():
    ORDERS_PATH.mkdir(exist_ok=True)
    orders = []
    for f in sorted(ORDERS_PATH.glob("*.json")):
        with open(f, encoding="utf-8") as fh:
            data = json.load(fh)
        cards = data.get("cards", {})
        orders.append({
            "name": data.get("name", f.stem),
            "created": data.get("created", ""),
            "card_count": len(cards),
            "total_quantity": sum(c.get("quantity", 0) for c in cards.values()),
        })
    orders.sort(key=lambda o: o["created"], reverse=True)
    return orders


@app.post("/api/orders")
def create_order(body: CreateOrderBody):
    ORDERS_PATH.mkdir(exist_ok=True)
    name = sanitize_order_name(body.name)
    if not name:
        return JSONResponse({"error": "Invalid order name"}, status_code=422)
    path = resolve_order_path(name)
    if path is None:
        return JSONResponse({"error": "Invalid order name"}, status_code=400)
    if path.exists():
        return JSONResponse({"error": "An order with this name already exists"}, status_code=409)
    order = {
        "name": name,
        "created": datetime.now(timezone.utc).isoformat(),
        "default_cardback": None,
        "cards": {},
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(order, f, indent=2)
    return order


@app.get("/api/orders/{name}")
def get_order(name: str):
    path = resolve_order_path(name)
    if path is None or not path.exists():
        return JSONResponse({"error": "Order not found"}, status_code=404)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@app.delete("/api/orders/{name}")
def delete_order(name: str):
    path = resolve_order_path(name)
    if path is None or not path.exists():
        return JSONResponse({"error": "Order not found"}, status_code=404)
    path.unlink()
    return {"ok": True}


@app.put("/api/orders/{name}/cards/{reference}")
def update_card_in_order(name: str, reference: str, body: UpdateCardBody):
    path = resolve_order_path(name)
    if path is None or not path.exists():
        return JSONResponse({"error": "Order not found"}, status_code=404)
    with open(path, encoding="utf-8") as f:
        order = json.load(f)
    if body.quantity > 0:
        order["cards"][reference] = {**body.card, "quantity": body.quantity, "reference": reference}
    else:
        order["cards"].pop(reference, None)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(order, f, indent=2)
    return order


@app.post("/api/orders/{name}/add-filtered-cards")
def add_filtered_cards_to_order(name: str, body: AddFilteredCardsBody):
    path = resolve_order_path(name)
    if path is None or not path.exists():
        return JSONResponse({"error": "Order not found"}, status_code=404)

    matching_cards = filter_cards(
        body.lang,
        body.set,
        body.faction,
        body.search,
        body.card_type,
        body.subtype,
        body.rarity,
    )

    with open(path, encoding="utf-8") as f:
        order = json.load(f)

    for card in matching_cards:
        card_data = serialize_card(card, body.lang)
        reference = card_data["reference"]
        existing = order["cards"].get(reference, {})
        quantity = existing.get("quantity", 0) + 1
        order["cards"][reference] = {**card_data, "quantity": quantity, "reference": reference}

    with open(path, "w", encoding="utf-8") as f:
        json.dump(order, f, indent=2)

    return {"order": order, "added": len(matching_cards)}


RIFTBOUND_FACTION_COLOR = "#5b8def"


def riftbound_card_entry(code: str, name: str | None, quantity: int, rotate: bool) -> dict:
    display_name = name or code
    return {
        "game": "riftbound",
        "reference": code,
        "code": code,
        "name": display_name,
        "quantity": quantity,
        "rotate": rotate,
        "image_url": f"/api/riftbound-images/{riftbound_fetch.safe_code(code)}.png",
        "card_type": "Riftbound",
        "rarity": "",
        "faction_color": RIFTBOUND_FACTION_COLOR,
    }


@app.post("/api/orders/{name}/import-riftbound")
def import_riftbound(name: str, body: ImportRiftboundBody):
    path = resolve_order_path(name)
    if path is None or not path.exists():
        return JSONResponse({"error": "Order not found"}, status_code=404)

    try:
        parsed = riftbound_decklist.resolve(body.source)
    except Exception as e:
        return JSONResponse({"error": f"Could not read decklist: {e}"}, status_code=422)

    if not parsed:
        return JSONResponse(
            {"error": "No cards found. Paste a deck URL or a '<qty> <CODE>' list."},
            status_code=422,
        )

    with open(path, encoding="utf-8") as f:
        order = json.load(f)

    added = 0
    failed = []
    for code, info in parsed.items():
        cached = riftbound_fetch.fetch(code, RIFTBOUND_CACHE_PATH)
        if cached is None:
            failed.append(code)
            continue
        existing = order["cards"].get(code, {})
        quantity = existing.get("quantity", 0) + info["qty"]
        name_value = existing.get("name") or info.get("name")
        order["cards"][code] = riftbound_card_entry(
            code, name_value, quantity, info["rotate"]
        )
        added += info["qty"]

    with open(path, "w", encoding="utf-8") as f:
        json.dump(order, f, indent=2)

    return {"order": order, "added": added, "failed": failed}


@app.post("/api/orders/{name}/prepare-mpc-files")
def prepare_mpc_files(name: str):
    path = resolve_order_path(name)
    if path is None or not path.exists():
        return JSONResponse({"error": "Order not found"}, status_code=404)

    with open(path, encoding="utf-8") as f:
        order = json.load(f)

    OUTPUT_PATH.mkdir(parents=True, exist_ok=True)
    csv_path = OUTPUT_PATH / f"{name}.csv"
    clear_order_csv_outputs(csv_path)
    # Drop the previous prepare's manifest and archive its cards.xml file(s) so
    # a smaller re-prepare cannot leave stale cards-N.xml siblings behind.
    if PREP_MANIFEST_PATH.exists():
        PREP_MANIFEST_PATH.unlink()
    archive_prepared_cards_xmls()

    bleed = run_command([sys.executable, str(TOOLS_PATH / "add-bleed.py"), name], cwd=USER_ROOT)
    if bleed.returncode != 0:
        return command_error("Failed to prepare card images.", bleed)

    csv_result = run_command(
        [sys.executable, str(TOOLS_PATH / "order-to-csv.py"), name, "-o", str(csv_path)],
        cwd=USER_ROOT,
    )
    if csv_result.returncode != 0:
        return command_error("Failed to export MPC Autofill CSV.", csv_result)

    try:
        ensure_default_cardback()
        xml_paths, xml_front_ids = write_mpc_cards_xml(order, OUTPUT_PATH)
    except Exception as e:
        return JSONResponse({"error": f"Failed to write MPC Autofill XML: {e}"}, status_code=500)

    if not xml_paths:
        return JSONResponse(
            {"error": "This order has no cards to prepare.", "output_folder": str(OUTPUT_PATH)},
            status_code=422,
        )

    valid_xml, validation_error = validate_cards_xmls(xml_paths, check_manifest=False)
    if not valid_xml:
        return JSONResponse(
            {
                "error": validation_error,
                "output_folder": str(OUTPUT_PATH),
                "expected_xml": [str(path) for path in xml_paths],
            },
            status_code=500,
        )

    csv_paths = generated_csv_paths(csv_path)
    write_prep_manifest(name, csv_paths, xml_paths, xml_front_ids)

    return {
        "ok": True,
        "output_folder": str(OUTPUT_PATH),
        "csv": [str(path) for path in csv_paths],
        "xml": [str(path) for path in xml_paths],
        "split": len(xml_paths) > 1,
        "bleed_stdout": bleed.stdout,
        "csv_stdout": csv_result.stdout,
    }


@app.post("/api/open-output-folder")
def open_output_folder():
    ok, error = open_path(OUTPUT_PATH)
    if not ok:
        return JSONResponse({"error": error, "output_folder": str(OUTPUT_PATH)}, status_code=500)
    return {"ok": True, "output_folder": str(OUTPUT_PATH)}


@app.post("/api/orders/{name}/run-mpc-autofill")
def run_mpc_autofill_for_order(name: str):
    path = resolve_order_path(name)
    if path is None or not path.exists():
        return JSONResponse({"error": "Order not found"}, status_code=404)

    order_xmls = prepared_cards_xml_paths()
    if not order_xmls:
        return JSONResponse(
            {
                "error": (
                    "cards.xml was not found. Click Prepare MPC Files before running "
                    "MPC Autofill."
                ),
                "output_folder": str(OUTPUT_PATH),
            },
            status_code=422,
        )

    valid_xml, validation_error = validate_cards_xmls(order_xmls)
    if not valid_xml:
        return JSONResponse(
            {
                "error": validation_error,
                "output_folder": str(OUTPUT_PATH),
                "expected_xml": [str(path) for path in order_xmls],
            },
            status_code=422,
        )

    ok, error = ensure_desktop_tool_venv()
    if not ok:
        return JSONResponse({"error": error}, status_code=500)

    python_path = desktop_tool_python()
    # Keep the whole prepared set so the desktop tool loads each bracket as its
    # own project; archive only unrelated leftover XMLs.
    archive_other_xmls(order_xmls)
    try:
        popen_kwargs: dict = {"cwd": MPC_DESKTOP_TOOL_PATH}
        if os.name == "nt":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_CONSOLE
        subprocess.Popen(
            [
                str(python_path),
                str(MPC_DESKTOP_TOOL_PATH / "autofill.py"),
                "--directory",
                str(OUTPUT_PATH),
            ],
            **popen_kwargs,
        )
    except OSError as e:
        return JSONResponse({"error": str(e)}, status_code=500)

    message = "MPC Autofill desktop tool started."
    if len(order_xmls) > 1:
        message += (
            f" This order was split into {len(order_xmls)} projects "
            f"(MPC's {MPC_MAX_CARDS_PER_ORDER}-card max) — when the tool lists the "
            "XML files, select all of them."
        )
    return {"ok": True, "message": message}


@app.post("/api/run-mpc-autofill")
def run_mpc_autofill():
    return JSONResponse(
        {"error": "Select an order and use the order-specific MPC Autofill action."},
        status_code=422,
    )


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
