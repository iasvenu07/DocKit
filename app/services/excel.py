import csv
import re
from contextlib import contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from zipfile import ZipFile
from openpyxl import load_workbook
import xlsxwriter
from app.config import Invalid, limits
from app.services.pdf import bound


@contextmanager
def book(path):
    with path.open("rb") as f:
        workbook = load_workbook(f, read_only=True, data_only=True, keep_links=False)
        try:
            yield workbook
        finally:
            workbook.close()


@contextmanager
def writer(path):
    with TemporaryDirectory(dir=path.parent) as scratch:
        with xlsxwriter.Workbook(
            str(path),
            {
                "constant_memory": True,
                "tmpdir": scratch,
                "strings_to_formulas": False,
                "strings_to_urls": False,
                "strings_to_numbers": False,
                "default_date_format": "yyyy-mm-dd hh:mm:ss",
            },
        ) as wb:
            yield wb


def rows(source, budget):
    for i, row in enumerate(source, 1):
        budget[0] -= len(row)
        if i > limits["rows"] or len(row) > limits["columns"] or budget[0] < 0:
            raise Invalid("size")
        for value in row:
            if isinstance(value, str) and len(value) > limits["cellChars"]:
                raise Invalid("size")
        yield row


def copy_rows(sheet, source, budget):
    for i, row in enumerate(rows(source, budget)):
        for j, value in enumerate(row):
            if isinstance(value, str):
                sheet.write_string(i, j, value)
            elif value is not None:
                sheet.write(i, j, value)


def source_rows(sheet):
    sheet.reset_dimensions()
    return sheet.iter_rows(values_only=True)


def safe_csv(value):
    if isinstance(value, str) and (
        value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
        or value.startswith(("\r", "\t", "\n"))
    ):
        return "'" + value
    return value


def title(raw, used):
    base = re.sub(r"[\[\]:*?/\\]", "_", raw).strip("'") or "Sheet"
    if base.casefold() == "history":
        base += "_"
    name = base[:31]
    number = 2
    while name.casefold() in used:
        suffix = f" ({number})"
        name = base[: 31 - len(suffix)] + suffix
        number += 1
    used.add(name.casefold())
    return name


def convert(tool, paths, out, opt):
    budget = [limits["cells"]]
    if tool == "csv-xlsx":
        try:
            with (
                paths[0].open("r", encoding="utf-8-sig", newline="") as src,
                writer(out) as dest,
            ):

                def records():
                    any_value = False
                    for record in csv.reader(src, strict=True):
                        if any(
                            re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", cell) for cell in record
                        ):
                            raise Invalid("csv")
                        any_value |= any(bool(v) for v in record)
                        yield record
                    if not any_value:
                        raise Invalid("csv")

                copy_rows(dest.add_worksheet("Data"), records(), budget)
        except (csv.Error, UnicodeError):
            raise Invalid("csv") from None
    elif tool == "xlsx-csv":
        with book(paths[0]) as wb, out.open("w", encoding="utf-8-sig", newline="") as f:
            if opt["sheet"] > len(wb.worksheets):
                raise Invalid("sheet")
            csv_out = csv.writer(f)
            for row in rows(source_rows(wb.worksheets[opt["sheet"] - 1]), budget):
                csv_out.writerow([safe_csv(v) for v in row])
    elif tool == "merge-xlsx":
        used: set[str] = set()
        with writer(out) as dest:
            for path in paths:
                with book(path) as wb:
                    for sheet in wb.worksheets:
                        copy_rows(
                            dest.add_worksheet(title(sheet.title, used)),
                            source_rows(sheet),
                            budget,
                        )
    else:
        with (
            book(paths[0]) as wb,
            ZipFile(out, "w") as archive,
            TemporaryDirectory(dir=out.parent) as tmp,
        ):
            for index, sheet in enumerate(wb.worksheets, 1):
                path = Path(tmp) / "sheet.xlsx"
                with writer(path) as dest:
                    copy_rows(
                        dest.add_worksheet(title(sheet.title, set())),
                        source_rows(sheet),
                        budget,
                    )
                bound(path)
                archive.write(path, f"sheet-{index:03}.xlsx")
                path.unlink()
                bound(out)
