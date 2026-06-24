#!/usr/bin/env python3
"""Convert a card-browser order JSON to the CSV format expected by MPC Autofill."""

import argparse
import csv
import json
import sys
from pathlib import Path

from mpc_names import (
    DEFAULT_CARDBACK_DIR,
    DEFAULT_CARDBACK_FILENAME,
    local_file_identifier,
    local_file_identifier_for_filename,
    normalise_extension,
    search_query_for_filename,
)

APP_ROOT = Path(__file__).resolve().parent.parent
ORDERS_DIR = APP_ROOT / "card-browser" / "orders"
CSV_HEADERS = ["Quantity", "Front", "Front ID", "Back", "Back ID"]
DEFAULT_MAX_CARDS_PER_CSV = 612


def split_cards(cards, max_cards_per_csv):
    batches = []
    current_batch = []
    current_count = 0

    for card in cards:
        remaining_quantity = card["quantity"]

        while remaining_quantity > 0:
            available_space = max_cards_per_csv - current_count
            if available_space == 0:
                batches.append(current_batch)
                current_batch = []
                current_count = 0
                available_space = max_cards_per_csv

            quantity = min(remaining_quantity, available_space)
            current_batch.append((card, quantity))
            current_count += quantity
            remaining_quantity -= quantity

    if current_batch:
        batches.append(current_batch)

    return batches


def batch_output_path(output_path, batch_number):
    output = Path(output_path)
    return output.with_name(f"{output.stem}-{batch_number}{output.suffix}")


def write_csv(path, batch, ext, id_prefix, back_query, back_id):
    out = open(path, "w", newline="", encoding="utf-8") if path else sys.stdout
    try:
        writer = csv.DictWriter(out, fieldnames=CSV_HEADERS)
        writer.writeheader()

        for card, quantity in batch:
            writer.writerow({
                "Quantity": quantity,
                "Front": card["name"],
                "Front ID": local_file_identifier(card, ext, id_prefix),
                "Back": back_query,
                "Back ID": back_id,
            })
    finally:
        if path:
            out.close()


def main():
    ap = argparse.ArgumentParser(
        description="Convert a card-browser order to MPC Autofill CSV."
    )
    ap.add_argument(
        "order",
        help="Order filename (with or without .json extension) in card-browser/orders/",
    )
    ap.add_argument(
        "-o", "--output",
        help="Output CSV path (default: prints to stdout)",
    )
    ap.add_argument(
        "--ext",
        default=".png",
        help="Bleed image extension used by add-bleed.py (default: .png)",
    )
    ap.add_argument(
        "--id-prefix",
        default="./",
        help=(
            "Prefix for local MPC Autofill file IDs. Use './' when the print "
            "folder is selected as the local backend folder."
        ),
    )
    ap.add_argument(
        "--cardback",
        default=DEFAULT_CARDBACK_FILENAME,
        help=(
            "Local card back filename in the selected cardbacks folder "
            f"(default: {DEFAULT_CARDBACK_FILENAME})"
        ),
    )
    ap.add_argument(
        "--cardback-dir",
        default=DEFAULT_CARDBACK_DIR,
        help=(
            "Folder inside the selected print folder that contains cardbacks "
            f"(default: {DEFAULT_CARDBACK_DIR})"
        ),
    )
    ap.add_argument(
        "--no-cardback",
        action="store_true",
        help="Leave Back and Back ID blank.",
    )
    ap.add_argument(
        "--max-cards",
        type=int,
        default=DEFAULT_MAX_CARDS_PER_CSV,
        help=(
            "Maximum total card quantity per generated CSV "
            f"(default: {DEFAULT_MAX_CARDS_PER_CSV})"
        ),
    )
    args = ap.parse_args()

    if args.max_cards < 1:
        print("--max-cards must be at least 1", file=sys.stderr)
        sys.exit(1)

    order_name = args.order.removesuffix(".json")
    order_path = ORDERS_DIR / f"{order_name}.json"
    if not order_path.exists():
        print(f"Order not found: {order_path}", file=sys.stderr)
        sys.exit(1)

    with open(order_path, encoding="utf-8") as f:
        order = json.load(f)

    ext = normalise_extension(args.ext)
    back_query = (
        ""
        if args.no_cardback
        else f"b:{search_query_for_filename(args.cardback)}"
    )
    back_id = (
        ""
        if args.no_cardback
        else local_file_identifier_for_filename(
            args.cardback,
            args.id_prefix,
            args.cardback_dir,
        )
    )

    batches = split_cards(order["cards"].values(), args.max_cards)
    if not args.output and len(batches) > 1:
        print(
            "Order exceeds --max-cards; use --output so multiple CSV files can be written.",
            file=sys.stderr,
        )
        sys.exit(1)

    for index, batch in enumerate(batches, start=1):
        output_path = (
            batch_output_path(args.output, index)
            if args.output and len(batches) > 1
            else args.output
        )
        write_csv(output_path, batch, ext, args.id_prefix, back_query, back_id)

        if args.output:
            total_quantity = sum(quantity for _, quantity in batch)
            print(
                f"Wrote {len(batch)} rows / {total_quantity} cards to {output_path}"
            )


if __name__ == "__main__":
    main()
