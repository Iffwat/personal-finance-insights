"""Parser registry and automatic bank/format detection."""
from pathlib import Path

from parsers.base import open_pdf
from parsers.generic_bank import GenericBankParser
from parsers.maybank import TX_PATTERN, MaybankParser
from parsers.tabular import CsvParser, OfxParser

AUTO = "Auto-detect"


def _maybank_detect(text):
    upper = text.upper()
    if "MALAYAN BANKING" in upper or "MAYBANK" in upper:
        return True
    lines = [line.strip() for line in text.splitlines()]
    return sum(bool(TX_PATTERN.match(line)) for line in lines) >= 2


# name -> (parser class, file extensions, detect(first_pages_text) or None)
PARSERS = {
    "Maybank": (MaybankParser, (".pdf",), _maybank_detect),
    "Generic PDF": (GenericBankParser, (".pdf",), None),
    "CSV / Excel": (CsvParser, (".csv", ".xlsx", ".xls"), None),
    "OFX / QFX": (OfxParser, (".ofx", ".qfx"), None),
}
UPLOAD_TYPES = sorted({ext.lstrip(".") for _, exts, _ in PARSERS.values() for ext in exts})


def parser_names():
    return [AUTO] + list(PARSERS)


def _first_pages_text(path, password, pages=2):
    with open_pdf(path, password) as pdf:
        return "\n".join((page.extract_text() or "") for page in pdf.pages[:pages])


def detect_parser_name(path, password=None):
    """Pick a parser from the file extension and, for PDFs, its text."""
    ext = Path(path).suffix.lower()
    candidates = [name for name, (_, exts, _) in PARSERS.items() if ext in exts]
    if not candidates:
        raise ValueError(f"Unsupported file type: {ext or 'no extension'}")
    if ext != ".pdf":
        return candidates[0]
    text = _first_pages_text(path, password)
    for name in candidates:
        detect = PARSERS[name][2]
        if detect is not None and detect(text):
            return name
    return "Generic PDF"


def make_parser(path, choice=AUTO, password=None):
    """Return (parser name, parser instance) for ``path``."""
    name = detect_parser_name(path, password) if choice == AUTO else choice
    if name not in PARSERS:
        raise ValueError(f"Unknown statement format: {name}")
    ext = Path(path).suffix.lower()
    if ext not in PARSERS[name][1]:
        raise ValueError(f"{name} cannot read {ext} files.")
    return name, PARSERS[name][0](path, password)
