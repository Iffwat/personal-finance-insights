"""EPF (KWSP) estimate from a salary figure and figures from member statements.

Rates were gathered in December 2026 from sources other than kwsp.gov.my,
which refused the request. KWSP's Third Schedule works in wage bands, so a
payslip can differ slightly from a straight percentage.
"""

# Age 60 and over: the employee share is optional (0%).
EMPLOYEE_RATE, EMPLOYEE_RATE_60 = 0.11, 0.0
# The employer pays more when the monthly wage is RM5,000 or less.
EMPLOYER_RATE_LOW, EMPLOYER_RATE_HIGH, EMPLOYER_RATE_60 = 0.13, 0.12, 0.04
WAGE_THRESHOLD = 5000.0
# As printed on a KWSP member statement dated December 2026.
ACCOUNTS = [("Akaun Persaraan", 0.75), ("Akaun Sejahtera", 0.15), ("Akaun Fleksibel", 0.10)]
LAST_DIVIDEND = 6.15  # declared for 2025, conventional and shariah
TARGETS = [("Basic", 390_000.0), ("Adequate", 650_000.0), ("Enhanced", 1_300_000.0)]
RETIREMENT_AGE = 60


def contributions(salary, age):
    """Monthly {"employee", "employer", "total"} for a Malaysian employee."""
    salary = max(float(salary), 0.0)
    if age >= RETIREMENT_AGE:
        own, employer = EMPLOYEE_RATE_60, EMPLOYER_RATE_60
    else:
        own = EMPLOYEE_RATE
        employer = EMPLOYER_RATE_LOW if salary <= WAGE_THRESHOLD else EMPLOYER_RATE_HIGH
    result = {"employee": round(salary * own, 2), "employer": round(salary * employer, 2)}
    result["total"] = round(result["employee"] + result["employer"], 2)
    return result


def salary_from_contribution(employee):
    """The wage implied by one month's member share (11%)."""
    return round(employee / EMPLOYEE_RATE, 2)


def missing_months(contributions):
    """Months with no contribution between the first and last recorded."""
    have = sorted({c["month"] for c in contributions})
    if not have:
        return []
    year, month = map(int, have[0].split("-"))
    gaps = []
    while (label := f"{year}-{month:02d}") < have[-1]:
        if label not in have:
            gaps.append(label)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return gaps


def account_split(amount):
    return {name: round(amount * share, 2) for name, share in ACCOUNTS}
