"""Выгрузка в CSV и XLSX."""
from __future__ import annotations

import csv
import re
import time
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import Audit, Company
from .messages import first_message, pain_point
from .normalize import instagram_handle, is_mobile
from .scoring import Verdict

# колонка -> ширина в Excel
COLUMNS = {
    "priority": 10, "score": 8, "confidence": 12, "city": 14, "name": 30, "pain_point": 45, "first_message": 70,
    "offer": 16, "channel": 13, "contact_url": 34, "phone": 18, "email": 26, "instagram": 34, "facebook": 30,
    "website": 32, "booking_page": 32, "other_links": 30, "address": 34, "rating": 8, "reviews": 9,
    "followers": 10, "locations": 10, "http_status": 11, "ssl": 8, "mobile": 9, "online_booking": 16,
    "load_seconds": 13, "maps_url": 30, "sources": 24, "notes": 34,
}
COLORS = {"HOT": "F8CBAD", "WARM": "FFE699", "COLD": "BDD7EE"}


def _yes_no(value: bool | None) -> str:
    return "" if value is None else "да" if value else "нет"


def contact(company: Company) -> tuple[str, str]:
    """Лучший канал для первого сообщения и ссылка, которая сразу его открывает."""
    if company.instagram:
        return "Instagram", f"https://ig.me/m/{instagram_handle(company.instagram)}"
    mobile = next((p for p in company.phones if is_mobile(p)), None)
    if mobile:
        return "WhatsApp", f"https://wa.me/{mobile.lstrip('+')}"
    if company.emails:
        return "Почта", f"mailto:{company.emails[0]}"
    if company.facebook:
        return "Facebook", company.facebook
    if company.phones:
        return "Звонок", f"tel:{company.phones[0]}"
    if company.booking:
        return "Контакты в карточке", company.booking[0]
    return "", ""


def build_row(company: Company, verdict: Verdict, audit: Audit | None, lang: str, sender: str,
              city: str = "") -> dict:
    channel, contact_url = contact(company)
    booking = {"yes": "есть", "no": "нет", "unknown": ""}[audit.booking] if audit else ""
    if audit and audit.booking_via:
        booking += f" ({audit.booking_via})"
    return {
        "priority": verdict.priority, "score": verdict.score, "confidence": verdict.confidence,
        "city": city, "name": company.name, "pain_point": pain_point(verdict, audit),
        "first_message": first_message(company, verdict, audit, lang, sender),
        "offer": verdict.offer, "channel": channel, "contact_url": contact_url,
        "phone": ", ".join(company.phones), "email": ", ".join(company.emails),
        "instagram": company.instagram, "facebook": company.facebook, "website": company.website,
        "booking_page": ", ".join(company.booking),
        "other_links": ", ".join(company.linkhubs + company.messengers + company.socials),
        "address": company.address, "rating": company.rating, "reviews": company.reviews,
        "followers": company.followers, "locations": company.locations,
        "http_status": audit.http_status if audit else None,
        "ssl": _yes_no(audit.ssl_ok) if audit else "", "mobile": _yes_no(audit.viewport) if audit else "",
        "online_booking": booking, "load_seconds": audit.load_seconds if audit else None,
        "maps_url": company.maps_url, "sources": ", ".join(company.sources), "notes": "; ".join(company.notes),
    }


def _safe(value):
    """Названия приходят из интернета: Excel не должен принять их за формулу."""
    if isinstance(value, str):
        value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)
        if value.startswith(("=", "@", "-", "\t", "\r")) or (value[:1] == "+" and not re.fullmatch(r"\+[\d, +]+", value)):
            return "'" + value
    return value


def write_csv(rows: list[dict], path: Path) -> None:
    # utf-8-sig, чтобы Excel правильно показал кириллицу
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS)
        writer.writeheader()
        writer.writerows({k: _safe(v) for k, v in row.items()} for row in rows)


def write_xlsx(rows: list[dict], path: Path) -> None:
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Лиды")
    sheet.freeze_panes = "F2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{len(rows) + 1}"
    for i, width in enumerate(COLUMNS.values(), 1):
        sheet.column_dimensions[get_column_letter(i)].width = width

    def cell(value, bold=False, fill=None, wrap=False):
        item = WriteOnlyCell(sheet, value=re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)
                             if isinstance(value, str) else value)
        if isinstance(value, str):
            item.data_type = "s"  # текст, даже если начинается с «=»
        item.font = Font(bold=bold)
        item.alignment = Alignment(wrap_text=wrap, vertical="top")
        if fill:
            item.fill = PatternFill("solid", fgColor=fill)
        return item

    sheet.append([cell(x, bold=True, fill="D9D9D9") for x in COLUMNS])
    for row in rows:
        sheet.append([
            cell(row[c], fill=COLORS[row["priority"]] if c == "priority" else None,
                 wrap=c in ("pain_point", "first_message", "notes"))
            for c in COLUMNS
        ])
    book.save(path)


def export(rows: list[dict], job: str, fmt: str, output_dir: str) -> list[Path]:
    """Каждый запуск создаёт новый файл: ваши пометки в старом не пропадут."""
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{job}_{time.strftime('%Y-%m-%d_%H%M%S')}"
    paths = []
    for kind, write in (("csv", write_csv), ("xlsx", write_xlsx)):
        if fmt in (kind, "both"):
            path = folder / f"{base}.{kind}"
            write(rows, path)
            paths.append(path)
    return paths
