"""Year Wrapped page: the year's highlights as full-screen story slides.

The slides' wording is put together here; ui/wrapped_story.html draws and
animates them inside a frame.
"""
import json
from pathlib import Path

import streamlit as st

from analysis.periods import OTHER_MONTHS, compare
from analysis.wrapped import review_years, year_review
from storage.database import load_claims, load_periods
from ui.tabs.periods import month_range

TEMPLATE = Path(__file__).resolve().parent.parent / "wrapped_story.html"
HEIGHT = 620
CHAPTERS_SHOWN = 4


def _rm(value):
    return f"{'-' if value < 0 else ''}RM {abs(value):,.0f}"


def _figure(value, prefix="RM ", suffix=""):
    """A headline number that counts up."""
    return {"value": round(value), "prefix": prefix, "suffix": suffix}


def _ranked(pairs):
    largest = max(total for _, total in pairs)
    return [{"label": name, "value": _rm(total), "share": total / largest} for name, total in pairs]


def coverage(review):
    months = review["months"]
    return (f"Statements from {review['first']:%d %b} to {review['last']:%d %b %Y} · "
            f"{months} month{'s' if months != 1 else ''}")


def chapter_slide(chapters):
    """Compare the year's life periods, or None when none has statements."""
    chapters = [c for c in chapters if c["with_data"]]
    named = [c for c in chapters if c["name"] != OTHER_MONTHS]
    if not named:
        return None
    shown = chapters[:CHAPTERS_SHOWN]
    largest = max(max(c["spent_month"] for c in shown), 1)
    best = max(chapters, key=lambda c: c["kept_month"])
    if len(chapters) == 1:
        title = best["name"]
    elif best["kept_month"] > 0 and best["name"] == OTHER_MONTHS:
        title = "You kept the most outside your periods"
    elif best["kept_month"] > 0:
        title = f"{best['name']}: you kept the most"
    else:
        title = "How your chapters compare"
    hidden = len(chapters) - len(shown)
    return {
        "theme": "midnight", "kicker": "Chapters of your year", "title": title,
        "chapters": [{
            "name": c["name"],
            "when": month_range(c["start"], c["end"]) if c["start"] is not None
            else f"{c['with_data']} month{'s' if c['with_data'] != 1 else ''}",
            "income": _rm(c["income_month"]), "spent": _rm(c["spent_month"]),
            "kept": _rm(c["kept_month"]), "share": max(c["spent_month"], 0) / largest,
        } for c in shown],
        "note": "Averages per month with statements. The bar shows spending."
        + (f" {hidden} more on the Periods page." if hidden else ""),
    }


def story_slides(review, chapters=()):
    """The slides for one year's review, leaving out what there is no data for."""
    year = review["year"]
    slides = [{"theme": "violet", "kicker": "Personal Finance Insights",
               "title": f"Your {year}, Wrapped", "text": coverage(review),
               "note": "Tap to move on"}]

    def add(theme, kicker, **parts):
        slides.append({"theme": theme, "kicker": kicker, **parts})

    if review["income"] > 0:
        add("green", "First, the money in", number=_figure(review["income"]),
            text="came your way.",
            note=f"About {_rm(review['income'] / review['months'])} a month.")
    if review["spent"] > 0:
        add("coral", "Then you went out and lived", number=_figure(review["spent"]),
            text=f"spent, across {review['payments']:,} payments.",
            note=f"That is about {_rm(review['spent'] / review['days'])} a day.")
    if review["categories"]:
        name, total = review["categories"][0]
        add("ocean", "Where it went", title=f"{name} took the crown",
            items=_ranked(review["categories"]),
            note=f"{total / review['spent'] * 100:.0f}% of everything you spent."
            if review["spent"] > 0 else "")
    if review["merchants"]:
        add("pink", "Your top spots", title="Where your money knows the way",
            items=_ranked(review["merchants"]))
    if review["regular"]:
        name, visits, total = review["regular"]
        add("sunset", "Your regular", title=name, number=_figure(visits, prefix="", suffix="×"),
            text="you came back.", note=f"{_rm(total)} in total. They should know your order.")
    if review["biggest"]:
        name, amount, date = review["biggest"]
        add("midnight", "The big one", number=_figure(amount),
            text=f"at {name}", note=f"Your biggest single purchase, on {date:%d %B}.")
    if review["top_month"] is not None:
        largest = max(total for _, total in review["month_spend"])
        calm = review["calm_month"]
        add("ocean", "Month by month",
            title=f"{review['top_month'].strftime('%B')} went big",
            columns=[{"label": period.strftime("%b"), "share": max(total, 0) / largest,
                      "value": _rm(total), "top": period == review["top_month"]}
                     for period, total in review["month_spend"]],
            note=f"{calm.strftime('%B')} was your calmest month." if calm is not None else "")
    if comparison := chapter_slide(chapters):
        slides.append(comparison)
    if review["weekday"]:
        quiet = review["quiet_days"]
        add("violet", "Your spending rhythm", title=f"{review['weekday']}s",
            text="are when your wallet works hardest.",
            note=f"And {quiet} day{'s' if quiet != 1 else ''} without a single purchase."
            if quiet else "Not one day without a purchase. Impressive stamina.")
    if review["family"] > 0:
        add("sunset", "Family first", number=_figure(review["family"]),
            text="went to the people who matter.")
    if review["income"] > 0:
        extras = []
        if review["tabung"] > 0:
            extras.append(f"{_rm(review['tabung'])} into Tabung")
        if review["invested"] > 0:
            extras.append(f"{_rm(review['invested'])} invested")
        if review["kept"] >= 0:
            add("green", "What you kept", number=_figure(review["kept"]),
                text=f"stayed with you: {review['kept_rate']:.0f}% of your income.",
                note=" · ".join(extras), confetti=True)
        else:
            add("coral", "The plot twist", number=_figure(-review["kept"]),
                text="more went out than came in.",
                note="Next year's sequel: the comeback.")
    name, reason = review["persona"]
    add("pink", "Your money personality", title=name, text=reason, big=True, confetti=True)

    stats = [("Money in", _rm(review["income"])), ("Spent", _rm(review["spent"])),
             ("Kept", _rm(review["kept"]))]
    if review["categories"]:
        stats.append(("Top category", review["categories"][0][0]))
    if review["merchants"]:
        stats.append(("Top spot", review["merchants"][0][0]))
    stats.append(("Personality", name))
    add("violet", "That's a wrap", title=f"{year} in one card", stats=stats,
        text=coverage(review), save=f"wrapped-{year}.png", confetti=True)
    return slides


def story_html(slides):
    # Merchant names come from statements: "<" is escaped so that none of them
    # can close the script block, and the page writes them as plain text.
    data = json.dumps(slides).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("__SLIDES__", data)


def render(*, clean_df):
    years = review_years(clean_df)
    if not years:
        st.info("Your statements have no dates to build a year from.")
        return
    year = years[0]
    if len(years) > 1:
        year = st.selectbox("Year", years, key="wrapped_year")
    claims = load_claims()
    claimed = claims.loc[claims["status"] != "rejected", "tx_hash"]
    review = year_review(clean_df, year, claimed)
    chapters = compare(clean_df, load_periods(), claimed, year)
    st.iframe(story_html(story_slides(review, chapters)), height=HEIGHT)
    st.caption("Tap the right side or press → to go on, the left side or ← to go back. "
               "Own-account moves, investments and work claims are not counted as spending. "
               "Name stretches of months on the Periods page to compare them here.")
