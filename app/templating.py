"""Instans Jinja2 bersama (dengan filter tanggal zona WIB) untuk router baru."""
from datetime import datetime, timedelta, timezone
from fastapi.templating import Jinja2Templates
from app.config import BASE_DIR

WIB = timezone(timedelta(hours=7))

templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


def wib(value, fmt: str = "%d %b %Y %H:%M") -> str:
    if not value:
        return "-"
    if isinstance(value, datetime):
        if value.tzinfo is None:  # SQLite mengembalikan datetime tanpa zona; seluruh data disimpan UTC
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(WIB).strftime(fmt) + " WIB"
    return str(value)


def filesize(num: int | None) -> str:
    n = float(num or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return "-"


def angka(value) -> str:
    """Angka ringkas dengan koma desimal: 3.0 -> '3', 2.54 -> '2,54'."""
    return f"{value:g}".replace(".", ",") if isinstance(value, (int, float)) else str(value)


templates.env.filters["angka"] = angka
templates.env.filters["wib"] = wib
templates.env.filters["filesize"] = filesize
