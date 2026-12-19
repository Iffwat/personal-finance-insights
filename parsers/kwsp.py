"""Read a KWSP member statement (Penyata Ahli) PDF from i-Akaun.

Only dates and amounts are returned. The name, address, IC, member and
employer numbers printed on the statement are never read out or stored.
"""
import re

import pdfplumber

_MONEY = r"-?[\d,]+\.\d{2}"
_MONTHS = {"jan": 1, "feb": 2, "mac": 3, "apr": 4, "mei": 5, "jun": 6, "jul": 7,
           "ogo": 8, "ogos": 8, "sep": 9, "okt": 10, "nov": 11, "dis": 12}
_ACCOUNT = re.compile(
    rf"^Akaun (Persaraan|Sejahtera|Fleksibel) \(Akaun \d\)((?:\s+{_MONEY}){{4,}})\s*$", re.M)
# Month, transaction, date credited, employer share, member share, total.
_CONTRIBUTION = re.compile(
    rf"^([A-Za-z]{{3,4}})-(\d{{2}})\s+.*?(\d{{2}}/\d{{2}}/\d{{4}})\s+({_MONEY})\s+({_MONEY})\s+({_MONEY})\s*$",
    re.M)


def _number(text):
    return float(text.replace(",", ""))


def parse_statement(text):
    """Parse the statement's text. Raises ValueError if it is not one."""
    year = re.search(r"PENYATA AHL\s?I\s+TAHUN\s+(\d{4})", text)
    total = re.search(rf"JUMLAH SIMPANAN\s*:\s*RM\s*({_MONEY})", text)
    if not year or not total:
        raise ValueError("This does not look like a KWSP member statement (Penyata Ahli).")
    dated = re.search(r"Tarikh Penyata\s*:\s*(\d{2})/(\d{2})/(\d{4})", text)

    accounts = {}
    for name, figures in _ACCOUNT.findall(text):
        values = [_number(v) for v in figures.split()]
        accounts[name] = {"opening": values[0], "in": values[1], "out": values[2],
                          "balance": values[-1]}

    contributions = []
    for month, short_year, credited, employer, member, _ in _CONTRIBUTION.findall(text):
        if month.lower() not in _MONTHS:
            continue
        day, mon, yr = credited.split("/")
        contributions.append({
            "month": f"20{short_year}-{_MONTHS[month.lower()]:02d}",
            "credited": f"{yr}-{mon}-{day}",
            "employer": _number(employer), "employee": _number(member),
        })

    result = {
        "year": int(year.group(1)),
        "date": f"{dated.group(3)}-{dated.group(2)}-{dated.group(1)}" if dated else None,
        "total": _number(total.group(1)),
        "accounts": accounts,
        "contributions": contributions,
        "warnings": [],
    }
    if len(accounts) != 3 or abs(sum(a["balance"] for a in accounts.values()) - result["total"]) > 0.01:
        result["warnings"].append("The account balances do not add up to the total: check them.")
    printed = re.search(rf"CARUMAN SEMASA.*?JUMLAH \(RM\)\s*({_MONEY})", text, re.S)
    read = sum(c["employer"] + c["employee"] for c in contributions)
    if printed and abs(_number(printed.group(1)) - read) > 0.01:
        result["warnings"].append("Some contribution rows could not be read: check the list.")
    return result


def read_statement(source, password=None):
    """Parse a PDF path or file object."""
    with pdfplumber.open(source, password=password or "") as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    return parse_statement(text)
