from calendar import monthrange
from datetime import date
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

from app.schemas import Row


def warning_start(end: date, months: int) -> date:
    year, month = divmod(end.year * 12 + end.month - 1 - months, 12)
    return date(year, month + 1, min(end.day, monthrange(year, month + 1)[1]))


def workbook(rows: list[Row], year: int, season: str) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Ведомость"
    term = "Весна" if season == "spring" else "Осень"
    sheet.merge_cells("A1:K1")
    sheet["A1"] = f"Пилатес МАИ · {term} · {year}/{year + 1} учебный год"
    sheet["A1"].font = Font(size=15, bold=True, color="164953")
    sheet.row_dimensions[1].height = 30
    sheet.append(
        [
            "ФИО",
            "Институт",
            "Группа",
            "Курс",
            "Занятий",
            "Зачтено",
            "Норма",
            "Не хватает",
            "Выполнена",
            "Итог",
            "Статус",
        ]
    )
    for cell, width in zip(sheet[2], (42, 13, 22, 9, 12, 12, 10, 14, 15, 14, 22), strict=True):
        sheet.column_dimensions[get_column_letter(cell.column)].width = width
        cell.fill = PatternFill("solid", fgColor="164953")
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center")
    sheet.row_dimensions[2].height = 24
    results = {"passed": "Зачёт", "failed": "Незачёт", None: "Не решено"}
    statuses = {
        "active": "Посещает",
        "inactive": "Не посещает",
        "graduated": "Выпускница",
        "unknown": "Не уточнён",
    }
    for index, row in enumerate(rows, 3):
        status = statuses[row.status] + (" (архив)" if row.archived else "")
        values = [
            row.full_name,
            row.institute or "Уточнить",
            row.group,
            row.course,
            row.actual_visits,
            row.earned_visits,
            row.required_visits,
            row.missing,
            "Да" if row.met else "Нет",
            results[row.result],
            status,
        ]
        for col, value in enumerate(values, 1):
            cell = sheet.cell(index, col, value)
            if isinstance(value, str):
                # Never interpret a name or group as an Excel formula.
                cell.data_type = "s"
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            if index % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="EAF3F3")
    sheet.auto_filter.ref = f"A2:K{sheet.max_row}"
    sheet.freeze_panes = "D3"
    sheet.print_title_rows = "1:2"
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    buffer = BytesIO()
    book.save(buffer)
    return buffer.getvalue()
