"""Reading uploads, type detection, typed views and on-disk storage.

Internally a dataset is a DataFrame of *strings* (NaN = missing) indexed by ``_rid`` (the
1-based original row number). Keeping strings means text inside numeric columns, placeholder
codes and so on remain visible to the cleaning checks. ``typed_frame`` produces the analysis
view (floats / datetimes / strings).
"""
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import ALLOWED_EXTENSIONS, MAX_ROWS, MAX_UPLOAD_MB, STORAGE_DIR

TYPES = ("numeric", "categorical", "date", "identifier")
PLACEHOLDER_TEXT = {"n/a", "na", "n.a.", "nan", "null", "none", "nil", "-", "--", "---", "?",
                    "missing", "unknown", "not available", "#n/a", "."}
PLACEHOLDER_NUMERIC = {-999.0, -99.0, -9.0, 99.0, 999.0, 9999.0, 99999.0}
ID_NAME = re.compile(r"(^|[^a-z])(id|uuid|guid|identifier|record_?no|serial)([^a-z]|$)", re.I)


class DatasetError(ValueError):
    pass


# ------------------------------------------------------------------ reading
def read_upload(filename: str, content: bytes) -> pd.DataFrame:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DatasetError("Unsupported file type. Upload a .csv, .tsv, .xlsx, .xlsm or .xls file.")
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise DatasetError(f"File is larger than the {MAX_UPLOAD_MB} MB limit.")
    if not content.strip():
        raise DatasetError("The file is empty.")
    try:
        if ext in (".xlsx", ".xlsm", ".xls"):
            df = pd.read_excel(io.BytesIO(content), dtype=str, keep_default_na=False)
        else:
            text = None
            for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
                try:
                    text = content.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            sep = "\t" if ext == ".tsv" else None
            df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False,
                             sep=sep, engine="python")
    except DatasetError:
        raise
    except Exception as exc:  # noqa: BLE001 - surfaced to the user as a readable message
        raise DatasetError(f"Could not read the file: {exc}") from exc

    if df.shape[1] == 0 or df.shape[0] == 0:
        raise DatasetError("The file has no data rows or no columns.")
    if df.shape[0] > MAX_ROWS:
        raise DatasetError(f"The file has more than {MAX_ROWS:,} rows.")
    df = df.dropna(how="all", axis=1)
    df.columns = _unique_headers([str(c) for c in df.columns])
    df = df.loc[:, [not c.startswith("Unnamed: ") or df[c].str.strip().ne("").any() for c in df.columns]]
    df = df.apply(lambda s: s.map(lambda v: v if isinstance(v, str) else ("" if v is None else str(v))))
    df = df.replace(r"^\s*$", np.nan, regex=True)
    df = df.dropna(how="all")
    if df.empty:
        raise DatasetError("The file has no data rows.")
    df.index = pd.RangeIndex(1, len(df) + 1, name="_rid")
    return df


def _unique_headers(names):
    out, seen = [], {}
    for i, n in enumerate(names):
        n = n.strip() or f"column_{i + 1}"
        if n in seen:
            seen[n] += 1
            n = f"{n}_{seen[n]}"
        else:
            seen[n] = 0
        out.append(n)
    return out


# ------------------------------------------------------------------ detection
def to_numeric(series: pd.Series) -> pd.Series:
    s = series.astype("string").str.strip().str.replace(",", "", regex=False)
    return pd.to_numeric(s, errors="coerce").astype(float)


def to_datetime(series: pd.Series) -> pd.Series:
    s = series.astype("string").str.strip()
    try:
        return pd.to_datetime(s, errors="coerce", format="mixed")
    except (ValueError, TypeError):
        return pd.to_datetime(s, errors="coerce")


def is_placeholder(value) -> bool:
    if not isinstance(value, str):
        return False
    v = value.strip().lower()
    if v in PLACEHOLDER_TEXT:
        return True
    try:
        return float(v) in PLACEHOLDER_NUMERIC
    except ValueError:
        return False


def detect_column_type(name: str, s: pd.Series) -> str:
    vals = s.dropna()
    n = len(vals)
    if n == 0:
        return "categorical"
    nunique = vals.nunique()
    if ID_NAME.search(name) and nunique >= 0.95 * n:
        return "identifier"
    real = vals[~vals.map(is_placeholder)]
    if len(real) == 0:
        return "categorical"
    num = to_numeric(real)
    num_ratio = num.notna().mean()
    if num_ratio >= 0.9:
        good = num.dropna()
        if len(good) and (good % 1 == 0).all() and good.nunique() <= 4 and len(good) >= 3 * good.nunique():
            return "categorical"      # small integer codes (e.g. 1/2) behave as categories
        return "numeric"
    # date detection: must not be plain numbers and must parse consistently
    if real.str.contains(r"[-/:.]|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", case=False, regex=True).mean() > 0.9:
        dt = to_datetime(real)
        if dt.notna().mean() >= 0.9:
            return "date"
    return "categorical"


def detect_types(df: pd.DataFrame) -> list[dict]:
    cols = []
    for c in df.columns:
        t = detect_column_type(c, df[c])
        cols.append({"name": c, "type": t, "detected": t})
    return cols


# ------------------------------------------------------------------ typed view
def typed_frame(df: pd.DataFrame, meta: list[dict]) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    types = {m["name"]: m["type"] for m in meta}
    for c in df.columns:
        t = types.get(c, "categorical")
        if t == "numeric":
            out[c] = to_numeric(df[c])
        elif t == "date":
            out[c] = to_datetime(df[c])
        else:
            out[c] = df[c].astype("object").map(lambda v: v.strip() if isinstance(v, str) else v)
    return out


def meta_types(meta):
    return {m["name"]: m["type"] for m in meta}


def column_names_by_type(meta, *types):
    return [m["name"] for m in meta if m["type"] in types]


# ------------------------------------------------------------------ storage
def project_dir(project_id: int) -> Path:
    p = STORAGE_DIR / f"project_{project_id}"
    p.mkdir(parents=True, exist_ok=True)
    return p


def save_frame(project_id: int, name: str, df: pd.DataFrame) -> str:
    path = project_dir(project_id) / f"{name}.csv"
    df.to_csv(path, index=True)
    return str(path)


def load_frame(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""], index_col="_rid")
    df.index = df.index.astype(int)
    df.index.name = "_rid"
    return df
