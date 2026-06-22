"""Naming helpers shared by the local MPC Autofill scripts."""

from __future__ import annotations

import re

DEFAULT_CARDBACK_FILENAME = "white-cardback.png"
DEFAULT_CARDBACK_DIR = "cardbacks"


def normalise_extension(ext: str) -> str:
    return ext if ext.startswith(".") else f".{ext}"


def safe_filename_part(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value.rstrip(". ")


def print_basename(card: dict) -> str:
    """Return a local-file name that searches by card name and stays unique."""
    reference = card["reference"]
    name = safe_filename_part(card.get("name") or reference.replace("_", " "))
    return f"{name} [{reference}]"


def print_filename(card: dict, ext: str = ".png") -> str:
    return f"{print_basename(card)}{normalise_extension(ext)}"


def local_file_identifier(card: dict, ext: str = ".png", prefix: str = "./") -> str:
    return f"{prefix}{print_filename(card, ext)}"


def local_file_identifier_for_filename(
    filename: str,
    prefix: str = "./",
    folder: str | None = None,
) -> str:
    path = f"{folder.strip('/')}/{filename}" if folder else filename
    return f"{prefix}{path}"


def search_query_for_filename(filename: str) -> str:
    return filename.rsplit(".", 1)[0]
