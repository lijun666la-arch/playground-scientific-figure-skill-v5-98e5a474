"""Read original delimited or XLSX data with stable source cell locators."""
import csv


def column_letter(index):
    name = ""
    while index:
        index, digit = divmod(index-1, 26)
        name = chr(65+digit) + name
    return name


def records(path, spec):
    """Yield (values, cell locators) for each original data record."""
    if path.suffix.lower() == ".xlsx":
        yield from workbook_records(path, spec)
        return
    delimiter = spec.get("delimiter", "\t" if path.suffix.lower() == ".tsv" else ",")
    with path.open(encoding=spec.get("encoding", "utf-8-sig"), newline="") as stream:
        yield from read_rows(csv.reader(stream, delimiter=delimiter), spec, "record")


def workbook_records(path, spec):
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise ValueError("XLSX requires openpyxl. Use the available scientific Python environment or a verified TSV export.") from None
    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        sheet = spec.get("sheet")
        if not sheet and len(book.sheetnames) != 1:
            raise ValueError("Select the exact XLSX sheet when the workbook has several")
        sheet = sheet or book.sheetnames[0]
        yield from read_rows(book[sheet].iter_rows(values_only=True), spec, sheet)
    finally:
        book.close()


def read_rows(rows, spec, origin):
    header_row = spec.get("header_row", 1)
    if type(header_row) is not int or header_row < 1:
        raise ValueError("header_row must be a positive integer")
    header = None
    for index, row in enumerate(rows, 1):
        if index < header_row:
            continue
        if index == header_row:
            header = {key: col for col, key in enumerate(row, 1) if key not in (None, "")}
            if not header or len(header) != sum(key not in (None, "") for key in row):
                raise ValueError(f"Missing or duplicate headers at {origin} row {index}")
            continue
        if all(v in (None, "") for v in row):
            continue
        values = {key: row[col-1] if col <= len(row) else None for key, col in header.items()}
        if origin == "record":
            locators = {key: f"record {index}, column {col} ({key})" for key, col in header.items()}
        else:
            quoted = origin.replace("'", "''")
            locators = {key: f"'{quoted}'!{column_letter(col)}{index}" for key, col in header.items()}
        yield values, locators


def points(path, spec):
    xkey = spec["x"]["column"]
    ykey = spec["y"].get("column")
    series_key = spec.get("series_column")
    wide = spec.get("wide_columns")
    if wide is not None and (not isinstance(wide, dict) or not wide or series_key or ykey):
        raise ValueError("Specify wide_columns as a mapping from original Y columns to series names. Omit y.column and series_column.")
    if wide and (any(not isinstance(v, str) or not v for v in wide.values()) or len(set(wide.values())) != len(wide)):
        raise ValueError("Wide series must have distinct names")
    if not wide and ykey is None:
        raise ValueError("Provide y.column or wide_columns")
    for row, cells in records(path, spec):
        if not ({xkey, *(wide or {ykey}), *([series_key] if series_key else [])} <= row.keys()):
            raise ValueError("A configured column is absent from the source headers")
        for ycol, wide_name in (wide or {ykey: None}).items():
            x, y = row[xkey], row[ycol]
            name = str(row[series_key]) if series_key and row[series_key] not in (None, "") else wide_name
            if not series_key and not wide:
                name = spec["y"]["label"]
            if x in (None, "") or y in (None, "") or name in (None, ""):
                raise ValueError(f"Missing source value at {cells[xkey]} or {cells[ycol]}")
            if isinstance(x, bool) or isinstance(y, bool):
                raise ValueError(f"Boolean source value at {cells[xkey]} or {cells[ycol]}")
            binding = {"x": cells[xkey], "y": cells[ycol]}
            if series_key:
                binding["series"] = cells[series_key]
            yield str(x), str(y), name, ycol, binding
