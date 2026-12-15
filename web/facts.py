"""What an analysis's pages need that doesn't depend on the visitor's choices, computed once.

The summary, the quality checks, the statistics and the correlations only change when the
data does (a column type changes). Each click used to compute them again: about two of the
three seconds a focus or palette change took on the server. They are kept here per analysis
and per set of column types, in this process's memory, for the few analyses in use.
"""
import threading
from collections import OrderedDict

import pandas as pd

from utils.analysis import get_summary
from utils.quality import quality_report

MAX_ANALYSES = 3     # a few people at once on a small server; each holds its data (tens of MB)


def version_of(types: dict) -> tuple:
    """Changes when (and only when) a column type changes."""
    return tuple((column, kind.value) for column, kind in types.items())


class Facts:
    """Computed on first use, then kept."""

    def __init__(self, df: pd.DataFrame, types: dict):
        self.df, self.types = df, types
        self._lock = threading.Lock()
        self._summary = self._quality = self._ranks = self._matrix = None

    @property
    def summary(self):
        with self._lock:
            if self._summary is None:
                self._summary = get_summary(self.df)
            return self._summary

    @property
    def quality(self):
        with self._lock:
            if self._quality is None:
                self._quality = quality_report(self.df, self.types)
            return self._quality

    def numeric(self) -> list[str]:
        # The same columns the charts pick with select_dtypes(include="number")
        return list(self.df.select_dtypes(include="number").columns)

    def spearman_with(self, target: str) -> pd.Series:
        """Same as chart_helpers.spearman_with on the numeric columns; ranks computed once."""
        with self._lock:
            if self._ranks is None:
                self._ranks = self.df[self.numeric()].astype(float).rank()
            ranks = self._ranks
        if target not in ranks.columns:  # never expected; stay correct anyway
            from utils.chart_helpers import spearman_with
            return spearman_with(self.df.select_dtypes(include="number"), target)
        return ranks.drop(columns=[target]).corrwith(ranks[target]).dropna()

    def spearman_matrix(self) -> pd.DataFrame:
        """Same as DataFrame.corr(method="spearman") on the numeric columns, once."""
        with self._lock:
            if self._matrix is None:
                self._matrix = self.df[self.numeric()].astype(float).corr(method="spearman")
            return self._matrix


class _LRU:
    def __init__(self, size: int):
        self.size, self.items, self.lock = size, OrderedDict(), threading.Lock()

    def get(self, key):
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
            return None

    def put(self, key, value):
        with self.lock:
            self.items[key] = value
            self.items.move_to_end(key)
            while len(self.items) > self.size:
                self.items.popitem(last=False)
        return value


_facts = _LRU(MAX_ANALYSES)


def facts_for(analysis) -> Facts:
    key = (analysis.id, version_of(analysis.types))
    found = _facts.get(key)
    return found if found is not None else _facts.put(key, Facts(analysis.df, analysis.types))
