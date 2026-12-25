"""Salary cycles: budget periods that run from one payday to the next."""
import pandas as pd

from analysis.income import income_rows

DEFAULT_PAYDAY = 25
# Salary credits closer together than this belong to the same pay (split pay,
# an advance or arrears), so they do not start another cycle.
MIN_CYCLE_DAYS = 20
# A longer gap between salary credits means one is missing from the statements.
MAX_CYCLE_DAYS = 45
# How late a salary may be before a new cycle is assumed to have started.
LATE_DAYS = 7


def salary_dates(df):
    """Dates on which a salary started a new cycle, oldest first."""
    rows = income_rows(df)
    dates = []
    for date in rows.loc[rows["Source"] == "Salary", "Date"]:
        date = date.normalize()
        if not dates or (date - dates[-1]).days >= MIN_CYCLE_DAYS:
            dates.append(date)
    return dates


def _usual_day(dates):
    """Median day of month, treating the 30th and the 1st as neighbours."""
    days = [d.day for d in dates]
    if max(days) - min(days) > 15:
        days = [day + 31 if day <= 15 else day for day in days]
    return (int(round(pd.Series(days).median())) - 1) % 31 + 1


def _payday_in(period, payday):
    return pd.Timestamp(period.year, period.month, min(payday, period.days_in_month))


def _next_payday(start, payday):
    month = start.to_period("M")
    return next(date for date in (_payday_in(month + i, payday) for i in range(3))
                if (date - start).days >= MIN_CYCLE_DAYS - 5)


def _previous_payday(start, payday):
    month = start.to_period("M")
    return next(date for date in (_payday_in(month - i, payday) for i in range(3))
                if (start - date).days >= MIN_CYCLE_DAYS - 5)


def salary_cycles(df, fallback_payday=DEFAULT_PAYDAY):
    """Every cycle from the first transaction to the last, oldest first.

    Each is {start, end, estimated}; ``end`` is the day before the next cycle
    and ``estimated`` means no salary was found on ``start``, so the usual
    payday (or ``fallback_payday`` without any salary) was used.
    """
    data = df.dropna(subset=["Date"])
    if data.empty:
        return []
    first, last = data["Date"].min().normalize(), data["Date"].max().normalize()
    found = salary_dates(data)
    payday = _usual_day(found) if found else int(fallback_payday)

    if found:
        starts = [found[0]]
    else:
        this_month = _payday_in(first.to_period("M"), payday)
        starts = [this_month if this_month <= first else _payday_in(first.to_period("M") - 1, payday)]
    estimated = set() if found else {starts[0]}
    while starts[0] > first:
        starts.insert(0, _previous_payday(starts[0], payday))
        estimated.add(starts[0])

    for date in found[1:]:
        while (date - starts[-1]).days > MAX_CYCLE_DAYS:
            starts.append(_next_payday(starts[-1], payday))
            estimated.add(starts[-1])
        starts.append(date)
    while (last - _next_payday(starts[-1], payday)).days >= (LATE_DAYS if found else 0):
        starts.append(_next_payday(starts[-1], payday))
        estimated.add(starts[-1])

    ends = starts[1:] + [max(_next_payday(starts[-1], payday), last + pd.Timedelta(days=1))]
    return [{"start": start, "end": end - pd.Timedelta(days=1), "estimated": start in estimated}
            for start, end in zip(starts, ends)]
