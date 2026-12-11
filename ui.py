import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from utils.analysis import get_summary, get_column_info
from utils.charts import (AGGREGATIONS, plot_correlation, plot_counts_over_time, plot_numeric_by_category,
                          plot_numeric_distribution, plot_numeric_over_time, plot_top_categories)
from utils.types import ColumnType, apply_types, infer_column_types

TYPE_OPTIONS = [t.value for t in ColumnType]
CHARTABLE = {ColumnType.NUMERIC, ColumnType.CATEGORICAL, ColumnType.DATETIME}


def show_figure(fig):
    """Render a matplotlib figure and free its memory.

    Streamlit reruns the whole script on every interaction, so figures that are
    never closed keep piling up in memory.
    """
    st.pyplot(fig, width=750)
    plt.close(fig)


@st.cache_data(show_spinner=False)
def cached_infer(raw):
    return infer_column_types(raw)


@st.cache_data(show_spinner="Converting columns...")
def cached_apply(raw, types):
    return apply_types(raw, types)


def render_type_editor(raw, key_prefix):
    """Show the detected type of every column and let the user correct it."""
    detected = cached_infer(raw)

    st.subheader("Column types")
    st.caption("Detected automatically. If a guess is wrong (e.g. a postal code read as a number), change it here.")

    table = pd.DataFrame({
        "column": list(raw.columns),
        "type": [detected[c].value for c in raw.columns],
        "example": [_first_value(raw[c]) for c in raw.columns],
    })
    edited = st.data_editor(
        table,
        key=f"{key_prefix}_types",
        hide_index=True,
        disabled=["column", "example"],
        column_config={"type": st.column_config.SelectboxColumn("type", options=TYPE_OPTIONS, required=True)},
    )
    return {row.column: ColumnType(row.type) for row in edited.itertuples()}


def render_analysis(raw, key_prefix=""):
    """Render the analysis of a DataFrame read as text by utils.loader."""

    types = render_type_editor(raw, key_prefix)
    df, failed = cached_apply(raw, types)
    for column, count in failed.items():
        st.warning(f"{count} value(s) in '{column}' could not be read as {types[column].value} and were left empty.")

    summary = get_summary(df)

    col1, col2, col3 = st.columns(3)
    col1.metric("Rows", summary['Number of rows'])
    col2.metric("Columns", summary['Number of columns'])
    col3.metric("Duplicates", summary['Number of duplicated'])

    st.subheader("Statistics")
    if summary['Statistics'] is None:
        st.info("No numeric columns to describe.")
    else:
        st.dataframe(summary['Statistics'])

    st.subheader("Column information")
    columns = list(df.columns)
    # Start on a column that has a chart, not on an id column.
    first_chartable = next((i for i, c in enumerate(columns) if types[c] in CHARTABLE), 0)
    column = st.selectbox("Select a column", columns, index=first_chartable, key=f"{key_prefix}_column_select")
    info_col, chart_col = st.columns([1, 2])
    info_col.write(get_column_info(df, column))
    with chart_col:
        render_column_chart(df[column], types[column])

    st.subheader("Missing values")
    if summary['Number of missing values']:
        st.dataframe(summary['Number of missing values'])
    else:
        st.write("No missing values.")

    render_relationships(df, types, key_prefix)


def render_column_chart(series, column_type):
    """The chart that fits a single column, according to its type."""
    if series.dropna().empty:
        st.info("This column is empty.")
    elif column_type is ColumnType.NUMERIC:
        show_figure(plot_numeric_distribution(series))
    elif column_type is ColumnType.CATEGORICAL:
        show_figure(plot_top_categories(series))
    elif column_type is ColumnType.DATETIME:
        show_figure(plot_counts_over_time(series))
    else:
        st.info(f"No chart for {column_type.value} columns: almost every value is different.")


def render_relationships(df, types, key_prefix):
    """Let the user cross a numeric column with a categorical or date column."""
    numeric = _columns_of(df, types, ColumnType.NUMERIC)
    groups = _columns_of(df, types, ColumnType.CATEGORICAL) + _columns_of(df, types, ColumnType.DATETIME)

    st.subheader("Relationships")
    if not numeric or not groups:
        st.info("Needs at least one numeric column and one categorical or date column.")
    else:
        c1, c2, c3 = st.columns(3)
        value = c1.selectbox("Value", numeric, index=numeric.index(_default_value(df, numeric)),
                             key=f"{key_prefix}_rel_value")
        group = c2.selectbox("Grouped by", groups, index=groups.index(_default_group(df, types, groups)),
                             key=f"{key_prefix}_rel_group")
        agg = c3.selectbox("Aggregation", list(AGGREGATIONS), key=f"{key_prefix}_rel_agg")

        if types[group] is ColumnType.DATETIME:
            show_figure(plot_numeric_over_time(df, value, group, agg))
        else:
            show_figure(plot_numeric_by_category(df, value, group, agg))

    if len(numeric) >= 2:
        st.subheader("Correlation")
        show_figure(plot_correlation(df[numeric]))


def _columns_of(df, types, column_type):
    return [c for c in df.columns if types[c] is column_type and df[c].notna().any()]


def _default_value(df, numeric):
    # The column with the largest values is usually the money/amount one.
    return max(numeric, key=lambda c: abs(df[c].astype(float).mean()))


def _default_group(df, types, groups):
    # Prefer a categorical column with few distinct values: it gives a readable chart.
    categorical = [c for c in groups if types[c] is ColumnType.CATEGORICAL and 2 <= df[c].nunique() <= 15]
    if categorical:
        return min(categorical, key=lambda c: df[c].nunique())
    return groups[0]


def _first_value(series):
    values = series.dropna()
    return str(values.iloc[0]) if not values.empty else ""
