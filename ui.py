import hashlib
import html
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

from utils.analysis import get_summary, get_column_info
from utils import vl_charts
from utils.chart_helpers import AGGREGATIONS, MAX_HEATMAP_COLUMNS, NO_VALUE, SEQUENTIAL, TOP_N, color_bins, spearman_with
from utils.quality import format_number, quality_report
from utils.report import ReportOptions, add_share_header, build_report
from utils.shares import ENV_VAR as SHARES_ENV_VAR
from utils.shares import APP_URL, SHARE_BASE_URL, TTL, ShareError, ShareStore
from utils.types import ColumnType, name_tokens, apply_types, find_coordinates, infer_column_types
from utils.usage import log_event

TYPE_OPTIONS = [t.value for t in ColumnType]
CHARTABLE = {ColumnType.NUMERIC, ColumnType.CATEGORICAL, ColumnType.DATETIME}
EXPAND_TYPES_UP_TO = 20  # more columns than this: the type table starts collapsed
NO_FOCUS = "(none)"
# Words that usually name the column people want to explain, most telling first.
FOCUS_NAME_HINTS = ["total", "revenue", "sales", "amount", "price", "cost", "income", "salary"]
MAP_COLORS = SEQUENTIAL       # one hue, light (low) to dark (high); validated ordinal ramp
MAP_NO_VALUE = NO_VALUE


def show_chart(chart, stretch=True):
    """Draw an interactive Vega-Lite chart with the project's own theme (not Streamlit's).

    A chart can ask for an exact frame (usermeta pixel_width/pixel_height) when its
    drawing area alone is smaller than what it needs (the correlation heatmap).
    """
    frame = chart.to_dict().get("usermeta") or {}
    if "pixel_width" in frame:
        st.altair_chart(chart, theme=None, width=frame["pixel_width"], height=frame["pixel_height"])
    else:
        st.altair_chart(chart, theme=None, width="stretch" if stretch else "content")


# The cached steps below take the data with a leading underscore, which Streamlit
# does not hash: hashing a large DataFrame on every rerun costs about as much as
# some of the steps. data_key (a hash of the file, computed once) stands for it.

@st.cache_data(show_spinner="Detecting column types...")
def cached_infer(_raw, data_key):
    return infer_column_types(_raw)


@st.cache_data(show_spinner="Converting columns...")
def cached_apply(_raw, types, data_key):
    return apply_types(_raw, types)


@st.cache_data(show_spinner=False)
def cached_summary(_df, types, data_key):
    return get_summary(_df)


@st.cache_data(show_spinner=False)
def cached_target_chart(_df, types, data_key, focus):
    return vl_charts.target_correlation(_df, focus)


@st.cache_data(show_spinner=False)
def cached_heatmap(_df, types, data_key, numeric, focus):
    shown = _heatmap_columns(_df, list(numeric), focus)
    return shown, vl_charts.correlation(_df[shown])


@st.cache_data(show_spinner=False)
def cached_map_points(_df, types, data_key, lat, lon, focus):
    points = _df[[lat, lon]].dropna().astype(float).rename(columns={lat: "lat", lon: "lon"})
    if not focus:
        points["color"] = MAP_COLORS[2]
        return points, [], 0
    values = _df.loc[points.index, focus]
    points["color"], legend = color_bins(values, MAP_COLORS, MAP_NO_VALUE)
    return points, legend, int(values.isna().sum())


def data_key_of(raw):
    """A content hash for callers that don't have the file's own (tests, other UIs)."""
    return str(pd.util.hash_pandas_object(raw, index=True).sum()) + "|" + "|".join(map(str, raw.columns))


def render_type_editor(raw, key_prefix, data_key):
    """Show the detected type of every column and let the user correct it."""
    detected = cached_infer(raw, data_key)

    st.subheader("Column types")
    st.caption("Detected automatically. If a guess is wrong (e.g. a postal code read as a number), change it here.")
    container = st.expander(f"Show and edit the {len(raw.columns)} column types",
                            expanded=len(raw.columns) <= EXPAND_TYPES_UP_TO)

    table = pd.DataFrame({
        "column": list(raw.columns),
        "type": [detected[c].value for c in raw.columns],
        "example": [_first_value(raw[c]) for c in raw.columns],
    })
    edited = container.data_editor(
        table,
        key=f"{key_prefix}_types",
        hide_index=True,
        disabled=["column", "example"],
        column_config={"type": st.column_config.SelectboxColumn("type", options=TYPE_OPTIONS, required=True)},
    )
    return {row.column: ColumnType(row.type) for row in edited.itertuples()}


def render_analysis(raw, key_prefix="", file_name="data.csv", data_key=None):
    """Render the analysis of a DataFrame read as text by utils.loader.

    data_key identifies the data for the caches (e.g. a hash of the uploaded file);
    without one it is computed from the DataFrame.
    """
    data_key = data_key or data_key_of(raw)
    types = render_type_editor(raw, key_prefix, data_key)
    df, failed = cached_apply(raw, types, data_key)
    for column, count in failed.items():
        st.warning(f"{count} value(s) in '{column}' could not be read as {types[column].value} and were left empty.")

    summary = cached_summary(df, types, data_key)
    quality = cached_quality(df, types, data_key)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Rows", f"{summary['Number of rows']:,}")
    col2.metric("Columns", summary['Number of columns'])
    col3.metric("Duplicates", summary['Number of duplicated'])
    col4.metric("Columns to review", len(quality))

    focus = render_focus_picker(df, types, key_prefix)
    render_report_download(df, types, key_prefix, file_name, focus, data_key)

    render_quality(quality, summary['Number of duplicated'])

    st.subheader("Statistics")
    if summary['Statistics'] is None:
        st.info("No numeric columns to describe.")
    else:
        st.dataframe(summary['Statistics'])

    render_column_section(df, types, key_prefix)

    coordinates = find_coordinates(df, types)
    if coordinates:
        render_map(df, types, data_key, *coordinates, focus)

    if focus:
        st.subheader(f"What moves with {focus}")
        show_chart(cached_target_chart(df, types, data_key, focus))

    render_relationships(df, types, key_prefix, data_key, focus, exclude=coordinates or ())


@st.cache_data(show_spinner="Checking data quality...")
def cached_quality(_df, types, data_key):
    return quality_report(_df, types)


def render_quality(quality, duplicates):
    st.subheader("Data quality")
    if quality.empty and not duplicates:
        st.success("No issues found: no missing values, empty or constant columns, extreme values or duplicated rows.")
        return
    if duplicates:
        st.warning(f"{duplicates} duplicated row(s).")
    if not quality.empty:
        st.dataframe(quality, hide_index=True,
                     column_config={"missing": st.column_config.ProgressColumn(
                         "missing (%)", min_value=0, max_value=100, format="%.1f")})


@st.cache_data(show_spinner="Building the report...")
def cached_report(_df, types, options, data_key):
    return build_report(_df, types, options)


@st.fragment
def render_report_download(df, types, key_prefix, file_name, focus, data_key):
    """Build the HTML report only when asked (it draws every chart), then offer it."""
    report_key = f"{key_prefix}_report"
    if st.button("Prepare HTML report", key=f"{report_key}_build",
                 help="One file with the summary, data quality and charts. Opens offline; easy to email."):
        options = ReportOptions(
            file_name=file_name,
            focus=focus,
            group=st.session_state.get(f"{key_prefix}_rel_group") or _default_report_group(df, types),
            agg=st.session_state.get(f"{key_prefix}_rel_agg", "mean"),
            coordinates=find_coordinates(df, types),
        )
        st.session_state[report_key] = cached_report(df, types, options, data_key)
        log_event("report", st.session_state.get("usage_session", "?"), rows=df.shape[0], columns=df.shape[1])
    if report_key in st.session_state:
        st.download_button("Download report (.html)", st.session_state[report_key],
                           file_name=f"{Path(file_name).stem}_report.html", mime="text/html",
                           key=f"{report_key}_download", type="primary")
        store = share_store()
        if store is not None:
            render_share(store, st.session_state[report_key], key_prefix, df.shape)


SHARE_NOTICE = ("Anyone with the link can see this report. It includes column names, the most frequent "
                "values and, if present, the location of every row. It will be stored on the server "
                "until {date}, unless you delete it sooner. [Privacy](https://csv.jlbou.dev/privacy)")


@st.cache_resource
def _store_for(root):
    return ShareStore(root) if root else None


def share_store():
    """One store per server process (and folder), so the hourly limit counts every visitor's links."""
    return _store_for(os.environ.get(SHARES_ENV_VAR))


def _client_ip():
    # Behind Caddy, the visitor's address arrives in X-Forwarded-For.
    forwarded = st.context.headers.get("X-Forwarded-For", "")
    return forwarded.split(",")[0].strip() or st.context.ip_address or "unknown"


def _show_links(share):
    st.markdown(f"**Link to share** (expires on {share.expires_at.day} {share.expires_at:%B %Y})")
    st.code(f"{SHARE_BASE_URL}/{share.id}", language=None)
    st.markdown("**Link to delete it.** Save it now: it is stored nowhere and can't be shown again "
                "once you leave this page.")
    st.code(f"{APP_URL}/?delete={share.id}&key={share.delete_key}", language=None)


def render_share(store, report_html, key_prefix, shape):
    """Turn the prepared report into a share link, after an explicit consent."""
    created = st.session_state.setdefault(f"{key_prefix}_shares", {})
    digest = hashlib.sha256(report_html.encode("utf-8")).hexdigest()[:16]
    with st.expander("Share this report"):
        if digest in created:
            _show_links(created[digest])
            return
        expires = datetime.now(timezone.utc) + TTL
        st.caption(SHARE_NOTICE.format(date=f"{expires.day} {expires:%B %Y}"))
        agreed = st.checkbox("I understand that anyone with the link can see this report",
                             key=f"{key_prefix}_share_ok_{digest}")
        if st.button("Create link", disabled=not agreed, key=f"{key_prefix}_share_create_{digest}"):
            try:
                share = store.create(add_share_header(report_html, expires, APP_URL), client=_client_ip())
            except ShareError as e:
                st.error(str(e))
                return
            created[digest] = share
            log_event("share_created", st.session_state.get("usage_session", "?"), rows=shape[0], columns=shape[1])
            _show_links(share)


def render_delete_page(share_id, key):
    """Opened from a delete link. Asks before deleting: chat apps open links by themselves
    to show a preview, and that must not delete anything."""
    st.title("Delete a shared report")
    store = share_store()
    if store is None:
        st.info("Share links are not available on this server.")
        return
    st.write("This deletes the shared report for everyone who has the link. It can't be undone.")
    if st.button("Delete this link", type="primary"):
        if store.delete(share_id, key):
            log_event("share_deleted", st.session_state.get("usage_session", "?"))
            st.success("The link was deleted. Anyone who opens it now will see that it no longer exists.")
        else:
            st.error("Nothing was deleted: this link doesn't exist, has expired, or the key is not right.")
    st.link_button("Go to CSV Analyzer", APP_URL)


def _default_report_group(df, types):
    groups = _columns_of(df, types, ColumnType.CATEGORICAL) + _columns_of(df, types, ColumnType.DATETIME)
    return _default_group(df, types, groups) if groups else None


def render_focus_picker(df, types, key_prefix):
    """Optional numeric column the user wants to explain (a price, a sales amount...)."""
    numeric = _columns_of(df, types, ColumnType.NUMERIC)
    if len(numeric) < 2:
        return None
    options = [NO_FOCUS, *numeric]
    guess = _guess_focus(numeric)
    choice = st.selectbox("Focus column: what do you want to explain?", options,
                          index=options.index(guess), key=f"{key_prefix}_focus",
                          help="The charts below put this column first (e.g. a price or a sales amount).")
    return None if choice == NO_FOCUS else choice


def render_map(df, types, data_key, lat, lon, focus):
    """Points on a map; coloured by the focus column when there is one, with a legend."""
    st.subheader("Map")
    points, legend, missing = cached_map_points(df, types, data_key, lat, lon, focus)
    st.map(points, latitude="lat", longitude="lon", color="color", size=12)
    if legend:
        _map_legend(focus, legend, missing)


def _map_legend(focus, legend, missing):
    """st.map has no legend of its own, so draw one with the real value ranges."""
    def item(color, label):
        return (f"<span style='display:inline-flex;align-items:center;margin-right:16px'>"
                f"<span style='width:12px;height:12px;border-radius:50%;background:{color};"
                f"display:inline-block;margin-right:6px'></span>{label}</span>")

    items = [item(color, f"{format_number(low)} – {format_number(high)}") for color, low, high in legend]
    if missing:
        items.append(item(MAP_NO_VALUE, f"no value ({missing:,})"))
    # The column name comes from the user's file: escape it before putting it in HTML.
    st.markdown(f"<div style='font-size:0.85rem'><b>{html.escape(str(focus))}</b> (light: lowest 20%, dark: highest 20%)"
                f"<br>{''.join(items)}</div>", unsafe_allow_html=True)


@st.fragment
def render_column_section(df, types, key_prefix):
    """Changing the selected column reruns only this section, not the whole page."""
    st.subheader("Column information")
    columns = list(df.columns)
    # Start on a column that has a chart, not on an id column.
    first_chartable = next((i for i, c in enumerate(columns)
                            if types[c] in CHARTABLE and df[c].nunique() > 1), 0)
    column = st.selectbox("Select a column", columns, index=first_chartable, key=f"{key_prefix}_column_select")
    info_col, chart_col = st.columns([1, 2])
    info_col.write(get_column_info(df, column))
    with chart_col:
        render_column_chart(df[column], types[column])


def render_column_chart(series, column_type):
    """The chart that fits a single column, according to its type."""
    if series.dropna().empty:
        st.info("This column is empty.")
    elif column_type is ColumnType.NUMERIC:
        show_chart(vl_charts.numeric_distribution(series), stretch=False)
    elif column_type is ColumnType.CATEGORICAL:
        show_chart(vl_charts.top_categories(series))
    elif column_type is ColumnType.DATETIME:
        show_chart(vl_charts.counts_over_time(series))
    else:
        st.info(f"No chart for {column_type.value} columns: almost every value is different.")


@st.fragment
def render_relationships(df, types, key_prefix, data_key, focus=None, exclude=()):
    """Let the user cross a numeric column with a categorical or date column.

    A fragment: changing value, group or aggregation reruns only this section.
    """
    numeric = [c for c in _columns_of(df, types, ColumnType.NUMERIC) if c not in exclude]
    groups = _columns_of(df, types, ColumnType.CATEGORICAL) + _columns_of(df, types, ColumnType.DATETIME)

    st.subheader("Relationships")
    if not numeric or not groups:
        st.info("Needs at least one numeric column and one categorical or date column.")
    else:
        c1, c2, c3 = st.columns(3)
        default = focus if focus in numeric else _default_value(df, numeric)
        value = c1.selectbox("Value", numeric, index=numeric.index(default),
                             key=f"{key_prefix}_rel_value")
        group = c2.selectbox("Grouped by", groups, index=groups.index(_default_group(df, types, groups)),
                             key=f"{key_prefix}_rel_group")
        agg = c3.selectbox("Aggregation", list(AGGREGATIONS), key=f"{key_prefix}_rel_agg")

        if types[group] is ColumnType.DATETIME:
            show_chart(vl_charts.numeric_over_time(df, value, group, agg))
        else:
            show_chart(vl_charts.numeric_by_category(df, value, group, agg))

    if len(numeric) >= 2:
        st.subheader("Correlation")
        shown, heatmap = cached_heatmap(df, types, data_key, tuple(numeric), focus)
        if len(shown) < len(numeric):
            st.caption(f"Showing {len(shown)} of {len(numeric)} numeric columns"
                       + (f": the ones most related to {focus}." if focus else ". Pick a focus column to choose them."))
        show_chart(heatmap, stretch=False)


def _columns_of(df, types, column_type):
    return [c for c in df.columns if types[c] is column_type and df[c].notna().any()]


def _default_value(df, numeric):
    # The column with the largest values is usually the money/amount one.
    return max(numeric, key=lambda c: abs(df[c].astype(float).mean()))


def _default_group(df, types, groups):
    # The categorical column with the most groups that still fit in one readable chart
    # (districts, room types...); binary flags like yes/no say less.
    categorical = [c for c in groups if types[c] is ColumnType.CATEGORICAL and 2 <= df[c].nunique() <= TOP_N]
    if categorical:
        return max(categorical, key=lambda c: df[c].nunique())
    return groups[0]


def _guess_focus(numeric):
    """A column named exactly like a hint ("price") wins; then the first hint found in a name."""
    for hint in FOCUS_NAME_HINTS:
        if hint in numeric:
            return hint
    for hint in FOCUS_NAME_HINTS:
        match = next((c for c in numeric if hint in name_tokens(c)), None)
        if match:
            return match
    return NO_FOCUS


def _heatmap_columns(df, numeric, focus):
    if len(numeric) <= MAX_HEATMAP_COLUMNS:
        return numeric
    if focus:
        ranked = spearman_with(df[numeric], focus).abs()
        others = ranked.sort_values(ascending=False).index[: MAX_HEATMAP_COLUMNS - 1]
        return [focus, *others]
    return numeric[:MAX_HEATMAP_COLUMNS]


def _first_value(series):
    values = series.dropna()
    return str(values.iloc[0]) if not values.empty else ""
