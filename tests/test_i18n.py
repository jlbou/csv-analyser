"""The text catalogue: every language has every text, and numbers and dates follow the language."""
import datetime
import re
import string

import pytest

from csv_analyzer import i18n
from csv_analyzer.i18n import TEXTS, compact, date, decimal, integer, language, number, percent, text, using_language


def fields(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


@pytest.mark.parametrize("lang", list(TEXTS))
def test_every_language_has_every_text_with_the_same_blanks(lang):
    english = TEXTS["en"]
    assert set(TEXTS[lang]) == set(english), set(english) ^ set(TEXTS[lang])
    for key, template in english.items():
        assert fields(TEXTS[lang][key]) == fields(template), key


def test_no_text_is_empty_and_months_are_twelve():
    for lang, table in TEXTS.items():
        assert all(value.strip() for value in table.values()), lang
        assert len(table["month.short"].split()) == len(table["month.long"].split()) == 12


def test_english_numbers_are_written_as_before():
    assert integer(1234567) == "1,234,567"
    assert number(11245.03) == "11,245" and number(8.88) == "8.88"
    assert compact(950) == "950" and compact(12400) == "12.4K" and compact(3_100_000) == "3.1M"
    assert compact(4.735) == "4.74" and compact(12.5, 2) == "12.50"
    assert percent(0.1234) == "12.3%" and percent(0.5, 0) == "50%"
    assert decimal(1234.5, 1) == "1,234.5"


def test_dates_use_the_language_s_month_names():
    when = datetime.date(2024, 1, 5)
    assert date(when) == "05 Jan 2024" and date(when, "%d %B %Y") == "05 January 2024"


def test_the_language_is_set_for_a_block_only(monkeypatch):
    monkeypatch.setitem(TEXTS, "xx", dict(TEXTS["en"], **{"freq.D": "jour"}))
    assert language() == "en"
    with using_language("xx"):
        assert text("freq.D") == "jour"
    assert text("freq.D") == "day"
    with using_language("klingon"):  # unknown: English
        assert language() == "en"


def test_another_language_swaps_the_separators(monkeypatch):
    monkeypatch.setitem(TEXTS, "xx", TEXTS["en"])
    monkeypatch.setitem(i18n._SEPARATORS, "xx", (".", ","))
    with using_language("xx"):
        assert integer(1234567) == "1.234.567"
        assert number(11245.03) == "11.245" and number(8.88) == "8,88"
        assert compact(12400) == "12,4K" and decimal(1234.5, 1) == "1.234,5"


def test_charts_and_checks_take_their_words_from_the_catalogue(monkeypatch):
    """A word changed in the catalogue reaches a chart title and a quality check."""
    import pandas as pd
    from csv_analyzer.utils import vl_charts
    from csv_analyzer.utils.quality import quality_report
    from csv_analyzer.utils.types import ColumnType

    monkeypatch.setitem(TEXTS, "xx", dict(TEXTS["en"], **{
        "chart.distribution.title": "Verteilung von {name}", "issue.empty": "leer"}))
    df = pd.DataFrame({"price": [1.0, 2.0, 3.0, 4.0], "nothing": [None] * 4})
    with using_language("xx"):
        title = vl_charts.numeric_distribution(df["price"]).to_dict(validate=False)["title"]["text"]
        issues = quality_report(df, {"price": ColumnType.NUMERIC, "nothing": ColumnType.TEXT})
    assert title == "Verteilung von price"
    assert issues.set_index("column").at["nothing", "issues"] == "leer"
