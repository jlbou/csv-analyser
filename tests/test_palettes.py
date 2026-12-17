"""Chart palettes the visitor can choose. They were validated with the dataviz skill's
validate_palette.js (--ordinal); these tests keep the two properties anyone could break
by editing a hex: lightness goes light -> dark, and the lightest step still shows on white."""
import pandas as pd
import pytest

from csv_analyzer.utils import vl_charts
from csv_analyzer.utils.chart_helpers import DEFAULT_PALETTE, PALETTES, palette, using_palette
from csv_analyzer.utils.report import ReportOptions, build_report, map_data
from csv_analyzer.utils.types import ColumnType


def luminance(hex_color):
    def channel(c):
        c = int(hex_color[c:c + 2], 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = channel(1), channel(3), channel(5)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize("key", list(PALETTES))
def test_each_ramp_goes_light_to_dark_and_shows_on_white(key):
    ramp = PALETTES[key].sequential
    lum = [luminance(c) for c in ramp]
    assert lum == sorted(lum, reverse=True)
    assert 1.05 / (lum[0] + 0.05) >= 2.0  # WCAG contrast of the lightest step against white
    # The series is a step of the ramp, except the default green: it is the site's own
    # #0B6B52, darker than the shared middle step, with its ramp built at the same hue.
    assert PALETTES[key].series in ramp or key == DEFAULT_PALETTE


def test_the_default_charts_are_the_site_green():
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "csv_analyzer" / "website" / "static" / "style.css").read_text()
    assert DEFAULT_PALETTE == "green" and next(iter(PALETTES)) == "green"   # first in the picker too
    assert PALETTES["green"].series == "#0B6B52" and "#0B6B52" in css


def test_charts_use_the_palette_they_are_made_in():
    series = pd.Series([1.0, 2.0, 2.5, 3.0, 10.0] * 30)
    with using_palette("green"):
        spec = str(vl_charts.numeric_distribution(series).to_dict())
    assert PALETTES["green"].series in spec and PALETTES["blue"].series not in spec
    assert palette().key == DEFAULT_PALETTE  # back to the default outside the block
    with using_palette("no-such-palette"):
        assert palette().key == DEFAULT_PALETTE


def test_the_report_and_its_map_use_the_chosen_palette():
    df = pd.DataFrame({"lat": [41.38, 41.39, 41.40, 41.41, 41.42] * 5, "lon": [2.15, 2.16, 2.17, 2.18, 2.19] * 5,
                       "price": list(range(25)), "kind": ["a", "b"] * 12 + ["a"]})
    types = {"lat": ColumnType.NUMERIC, "lon": ColumnType.NUMERIC, "price": ColumnType.NUMERIC,
             "kind": ColumnType.CATEGORICAL}
    html = build_report(df, types, ReportOptions(focus="price", group="kind", coordinates=("lat", "lon"),
                                                 palette="violet"))
    assert PALETTES["violet"].series in html and PALETTES["violet"].sequential[-1] in html
    with using_palette("amber"):
        assert set(map_data(df, "lat", "lon", "price")["palette"]) <= set(PALETTES["amber"].sequential)


@pytest.mark.parametrize("key", list(PALETTES))
def test_correlation_charts_use_the_palettes_two_hues(key):
    df = pd.DataFrame({"a": range(40), "b": [x * 2 for x in range(40)], "c": [-x for x in range(40)]})
    with using_palette(key):
        heat = str(vl_charts.correlation(df).to_dict())
        bars = str(vl_charts.target_correlation(df, "a").to_dict())
    for spec in (heat, bars):
        assert PALETTES[key].positive in spec and PALETTES[key].negative in spec
    assert "red" not in bars and "blue" not in bars  # subtitles don't name colours that can change
