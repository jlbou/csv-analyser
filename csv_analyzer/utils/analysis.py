from pandas.api.types import is_datetime64_any_dtype, is_numeric_dtype

from csv_analyzer.utils.types import name_tokens

# Words that usually name the column people want to explain, most telling first.
FOCUS_NAME_HINTS = ["total", "revenue", "sales", "amount", "price", "cost", "income", "salary"]


def guess_focus(numeric: list[str]) -> str | None:
    """The numeric column people most likely want to explain, from its name; None if no hint fits.

    A column named exactly like a hint ("price") wins; then the first hint found in a name.
    """
    for hint in FOCUS_NAME_HINTS:
        if hint in numeric:
            return hint
    for hint in FOCUS_NAME_HINTS:
        match = next((c for c in numeric if hint in name_tokens(str(c))), None)
        if match:
            return match
    return None


def get_summary(df):
    """Function to summarize the dataframe"""
    numeric = df.select_dtypes(include="number")
    summary = {'Column names': df.columns.to_list(),
               'Number of rows': df.shape[0],
               'Number of columns': df.shape[1],
               'Number of missing values': {k: v for k,v in df.isnull().sum().to_dict().items() if v>0},
               'Number of duplicated': int(df.duplicated().sum()),
               # None when there is nothing numeric to describe (describe() would fail)
               'Statistics': numeric.describe().drop('count', axis=0) if not numeric.empty else None
               }
    return summary

def get_column_info(df, column):
    """Function to get column information"""
    series = df[column]
    info = {'Data type': str(series.dtype),
            'Unique values': int(series.nunique()),
            'Most frequent values': {str(k): int(v) for k, v in series.value_counts().head().items()},
            }
    if is_numeric_dtype(series) and series.notna().any():
        modes = series.mode()
        info.update({'Mean': round(float(series.mean()), 2),
                     'Median': round(float(series.median()), 2),
                     # every mode, not just one, so ties are visible
                     'Mode': [float(m) for m in modes] if len(modes) > 1 else float(modes[0]),
                     })
    elif is_datetime64_any_dtype(series) and series.notna().any():
        info.update({'First': str(series.min().date()),
                     'Last': str(series.max().date()),
                     })
    return info
