import matplotlib

matplotlib.use("Agg")  # no window needed to draw figures in tests

import matplotlib.pyplot as plt
import pandas as pd

from utils.charts import plot_sales_over_time


def test_sales_over_time_does_not_modify_input():
    df = pd.DataFrame({
        "purchase_date": ["2023-01-05", "2023-01-20", "2023-02-03"],
        "total_purchase": [10.0, 20.0, 5.0],
        "quantity": [1, 2, 1],
    })
    original = df.copy()

    fig = plot_sales_over_time(df)
    plt.close(fig)

    pd.testing.assert_frame_equal(df, original)
