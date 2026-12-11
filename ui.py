import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from pandas.api.types import is_numeric_dtype

from utils.analysis import get_summary, get_column_info
from utils.charts import plot_category_sales, plot_sales_by_region, plot_sales_over_time, plot_age_distribution
from utils.types import ColumnType, apply_types, infer_column_types

TYPE_OPTIONS = [t.value for t in ColumnType]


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
    column = st.selectbox("Select a column", df.columns, key=f"{key_prefix}_column_select")
    st.write(get_column_info(df, column))

    st.subheader("Missing values")
    st.dataframe(summary['Number of missing values'])

    # Fixed charts for the sales dataset. Phase 3 replaces them with charts chosen by column type.
    def numeric(*cols):
        return all(c in df.columns and is_numeric_dtype(df[c]) for c in cols)

    if 'category' in df.columns and numeric('total_purchase', 'quantity'):
        show_figure(plot_category_sales(df))
    else:
        st.warning("Needs 'category' and numeric 'total_purchase' and 'quantity' columns")

    if numeric('age'):
        show_figure(plot_age_distribution(df))
    else:
        st.warning("Needs a numeric 'age' column")

    if 'purchase_date' in df.columns and numeric('total_purchase', 'quantity'):
        show_figure(plot_sales_over_time(df))
    else:
        st.warning("Needs 'purchase_date' and numeric 'total_purchase' and 'quantity' columns")

    if 'region' in df.columns and numeric('total_purchase'):
        show_figure(plot_sales_by_region(df))
    else:
        st.warning("Needs 'region' and a numeric 'total_purchase' column")


def _first_value(series):
    values = series.dropna()
    return str(values.iloc[0]) if not values.empty else ""
