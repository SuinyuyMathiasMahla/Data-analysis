import math
from datetime import date, datetime

import numpy as np
import pandas as pd


def clean(obj):
    """Make any structure JSON-safe: numpy -> python, NaN/inf -> None."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [clean(v) for v in obj]
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        f = float(obj)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(obj, (pd.Timestamp, datetime, date)):
        return obj.isoformat()
    if obj is pd.NaT:
        return None
    if isinstance(obj, np.ndarray):
        return clean(obj.tolist())
    return obj


def fmt_p(p):
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "n/a"
    if p < 0.0001:
        return "< 0.0001"
    return f"{p:.4f}"


def fmt_num(x, digits=2):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "n/a"
    if float(x).is_integer() and abs(x) < 1e12:
        return str(int(x))
    return f"{x:.{digits}f}"


def csv_safe(value):
    """Neutralise spreadsheet formula injection for text cells (leaves real numbers alone)."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        try:
            float(value.replace(",", ""))
            return value
        except ValueError:
            return "'" + value
    return value
