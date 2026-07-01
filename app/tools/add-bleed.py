#!/usr/bin/env python3
"""
Add MPC bleed margins to card images referenced by a card-browser order JSON.

Reads the order at app/card-browser/orders/<name>.json, locates each card's source
image in app/vendor/Altered-TCG-Card-Database/IMAGES/, and writes bleed-prepped
versions to output/print/. Skips cards whose output already exists.

Usage:
    python add-bleed.py ORDER [options]

Examples:
    python add-bleed.py set-6-7
    python add-bleed.py set-6-7 --dpi 600 --border replicate
    python add-bleed.py set-6-7 --engine pillow --bleed-in 0.139
"""

import argparse
import json
import sys
from pathlib import Path

from mpc_names import normalise_extension, print_filename
from riftbound_fetch import cache_path as riftbound_cache_path

APP_ROOT = Path(__file__).resolve().parent.parent
USER_ROOT = APP_ROOT.parent
ORDERS_DIR = APP_ROOT / "card-browser" / "orders"
IMAGES_DIR = APP_ROOT / "vendor" / "Altered-TCG-Card-Database" / "IMAGES"
RIFTBOUND_CACHE_DIR = APP_ROOT / "vendor" / "riftbound-cache"
OUTPUT_DIR = USER_ROOT / "output" / "print"


def target_dims(dpi, cut_in, bleed_in):
    cut_w = round(cut_in[0] * dpi)
    cut_h = round(cut_in[1] * dpi)
    bleed = round(bleed_in * dpi)
    return cut_w, cut_h, bleed


# --------------------------------------------------------------------------- #
# OpenCV backend
# --------------------------------------------------------------------------- #
def prep_opencv(src, dst, dpi, cut_in, bleed_in, border, min_dpi_warn, rotate=False):
    import cv2
    import numpy as np

    img = cv2.imread(str(src), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"could not read image: {src}")

    if img.ndim == 3 and img.shape[2] == 4:
        bgr = img[:, :, :3].astype(float)
        a = img[:, :, 3:4].astype(float) / 255.0
        img = (bgr * a + 255.0 * (1 - a)).round().astype(np.uint8)
    elif img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)

    if rotate:
        img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)

    cut_w, cut_h, bleed = target_dims(dpi, cut_in, bleed_in)

    h, w = img.shape[:2]
    eff_dpi = w / cut_in[0]
    if eff_dpi < min_dpi_warn:
        print(f"  ! {src.name}: source ~{eff_dpi:.0f} DPI (< {min_dpi_warn}); "
              f"upscaling won't add real detail.")

    interp = cv2.INTER_AREA if (w > cut_w or h > cut_h) else cv2.INTER_LANCZOS4
    face = cv2.resize(img, (cut_w, cut_h), interpolation=interp)

    mode = cv2.BORDER_REPLICATE if border == "replicate" else cv2.BORDER_REFLECT_101
    out = cv2.copyMakeBorder(face, bleed, bleed, bleed, bleed, borderType=mode)

    cv2.imwrite(str(dst), out)
    _retag_dpi(dst, dpi)


def _retag_dpi(path, dpi):
    try:
        from PIL import Image
        im = Image.open(path)
        im.save(path, dpi=(dpi, dpi))
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Pillow backend
# --------------------------------------------------------------------------- #
def prep_pillow(src, dst, dpi, cut_in, bleed_in, border, min_dpi_warn, rotate=False):
    from PIL import Image

    cut_w, cut_h, bleed = target_dims(dpi, cut_in, bleed_in)
    full_w, full_h = cut_w + 2 * bleed, cut_h + 2 * bleed

    img = Image.open(src)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img).convert("RGB")
    else:
        img = img.convert("RGB")

    if rotate:
        img = img.rotate(-90, expand=True)

    eff_dpi = img.width / cut_in[0]
    if eff_dpi < min_dpi_warn:
        print(f"  ! {src.name}: source ~{eff_dpi:.0f} DPI (< {min_dpi_warn}); "
              f"upscaling won't add real detail.")

    face = img.resize((cut_w, cut_h), Image.LANCZOS)
    canvas = Image.new("RGB", (full_w, full_h))
    canvas.paste(face, (bleed, bleed))

    if border == "replicate":
        canvas.paste(face.crop((0, 0, 1, cut_h)).resize((bleed, cut_h)), (0, bleed))
        canvas.paste(face.crop((cut_w - 1, 0, cut_w, cut_h)).resize((bleed, cut_h)),
                     (bleed + cut_w, bleed))
        canvas.paste(face.crop((0, 0, cut_w, 1)).resize((cut_w, bleed)), (bleed, 0))
        canvas.paste(face.crop((0, cut_h - 1, cut_w, cut_h)).resize((cut_w, bleed)),
                     (bleed, bleed + cut_h))
    else:
        FH, FV = Image.FLIP_LEFT_RIGHT, Image.FLIP_TOP_BOTTOM
        canvas.paste(face.crop((0, 0, bleed, cut_h)).transpose(FH), (0, bleed))
        canvas.paste(face.crop((cut_w - bleed, 0, cut_w, cut_h)).transpose(FH),
                     (bleed + cut_w, bleed))
        canvas.paste(face.crop((0, 0, cut_w, bleed)).transpose(FV), (bleed, 0))
        canvas.paste(face.crop((0, cut_h - bleed, cut_w, cut_h)).transpose(FV),
                     (bleed, bleed + cut_h))

    R = Image.ROTATE_180
    canvas.paste(face.crop((0, 0, bleed, bleed)).transpose(R), (0, 0))
    canvas.paste(face.crop((cut_w - bleed, 0, cut_w, bleed)).transpose(R),
                 (bleed + cut_w, 0))
    canvas.paste(face.crop((0, cut_h - bleed, bleed, cut_h)).transpose(R),
                 (0, bleed + cut_h))
    canvas.paste(face.crop((cut_w - bleed, cut_h - bleed, cut_w, cut_h)).transpose(R),
                 (bleed + cut_w, bleed + cut_h))

    save_kwargs = {"dpi": (dpi, dpi)}
    if dst.suffix.lower() in (".jpg", ".jpeg"):
        save_kwargs["quality"] = 95
    canvas.save(dst, **save_kwargs)


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(
        description="Add MPC bleed to cards from a card-browser order."
    )
    ap.add_argument(
        "order",
        help="Order name (with or without .json) in card-browser/orders/",
    )
    ap.add_argument("--engine", choices=["opencv", "pillow"], default="opencv")
    ap.add_argument("--dpi", type=int, default=600,
                    help="output DPI (default 600; MPC press caps at 800).")
    ap.add_argument("--cut-w-in", type=float, default=2.5)
    ap.add_argument("--cut-h-in", type=float, default=3.5)
    ap.add_argument("--bleed-in", type=float, default=0.12,
                    help="bleed per side in inches (default 0.12).")
    ap.add_argument("--border", choices=["reflect", "replicate"], default="reflect")
    ap.add_argument("--ext", default=".png",
                    help="output extension, e.g. .png or .jpg (default .png).")
    ap.add_argument("--min-dpi-warn", type=float, default=300.0)
    args = ap.parse_args()

    order_name = args.order.removesuffix(".json")
    order_path = ORDERS_DIR / f"{order_name}.json"
    if not order_path.exists():
        print(f"Order not found: {order_path}", file=sys.stderr)
        sys.exit(1)

    with open(order_path, encoding="utf-8") as f:
        order = json.load(f)

    cut_in = (args.cut_w_in, args.cut_h_in)
    cw, ch, bl = target_dims(args.dpi, cut_in, args.bleed_in)
    print(f"Target: cut {cw}x{ch}px, bleed {bl}px/side -> "
          f"{cw + 2*bl}x{ch + 2*bl}px @ {args.dpi} DPI ({args.engine}, {args.border})")

    OUTPUT_DIR.mkdir(exist_ok=True)
    prep = prep_opencv if args.engine == "opencv" else prep_pillow

    cards = order["cards"].values()
    ok, skipped = 0, 0
    for card in cards:
        ref = card["reference"]
        dst = OUTPUT_DIR / print_filename(card, normalise_extension(args.ext))

        if dst.exists():
            skipped += 1
            continue

        game = card.get("game", "altered")
        if game == "riftbound":
            src = riftbound_cache_path(card["code"], RIFTBOUND_CACHE_DIR)
        else:
            rel_path = card["image_url"].removeprefix("/api/images/")
            src = IMAGES_DIR / rel_path
        if not src.exists():
            print(f"  x {ref}: source not found at {src}", file=sys.stderr)
            continue

        try:
            prep(src, dst, args.dpi, cut_in, args.bleed_in,
                 args.border, args.min_dpi_warn, bool(card.get("rotate")))
            ok += 1
        except Exception as e:
            print(f"  x {ref}: {e}", file=sys.stderr)

    print(f"Done: {ok} processed, {skipped} already existed, "
          f"{len(order['cards'])} total in order. Output: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
