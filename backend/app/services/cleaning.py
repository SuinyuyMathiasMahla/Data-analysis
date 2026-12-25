"""Data-cleaning engine: replayable action log + deterministic issue detection (checks A-G).

Nothing here modifies stored data. ``replay`` rebuilds the working (draft) dataset from the
immutable raw upload plus the ordered action log; the API layer decides when a draft is
promoted to the finalized cleaned snapshot.
"""
import difflib
import hashlib
import json
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import formula as fx
from .datasets import (TYPES, is_placeholder, to_datetime, to_numeric, typed_frame, meta_types)

LIST_CAP = 200
NUM_RE = re.compile(r"^-?\d+(\.\d+)?$")


class ActionError(ValueError):
    pass


@dataclass
class State:
    df: pd.DataFrame
    meta: list
    reviewed: dict = field(default_factory=dict)     # "kind:column" -> set(rid)
    warnings: list = field(default_factory=list)

    def types(self):
        return meta_types(self.meta)

    def typed(self):
        return typed_frame(self.df, self.meta)

    def need_col(self, name):
        if name not in self.df.columns:
            raise ActionError(f"Column '{name}' does not exist.")
        return name


def num_str(x) -> str:
    return "%.15g" % x


def actions_hash(actions) -> str:
    payload = json.dumps([[a.action_type, a.params] for a in actions], sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


# ======================================================================== actions
def _cols(st, p, key="columns"):
    cols = p.get(key) or ([p["column"]] if p.get("column") else [])
    if not cols:
        raise ActionError("No column selected.")
    return [st.need_col(c) for c in cols]


def _drop(st, rids):
    rids = set(int(r) for r in rids)
    present = [r for r in rids if r in st.df.index]
    st.df = st.df.drop(index=present)
    return len(present)


def a_set_type(st, p):
    c, t = st.need_col(p.get("column")), p.get("type")
    if t not in TYPES:
        raise ActionError("Invalid type.")
    for m in st.meta:
        if m["name"] == c:
            m["type"] = t
    return {"types_changed": 1}, f"Set column '{c}' type to {t}"


def a_set_missing_codes(st, p):
    c = st.need_col(p.get("column"))
    codes = [str(x).strip().lower() for x in p.get("codes", [])]
    if not codes:
        raise ActionError("Select at least one code.")
    nums = set()
    for x in codes:
        try:
            nums.add(float(x))
        except ValueError:
            pass

    def hit(v):
        if not isinstance(v, str):
            return False
        s = v.strip().lower()
        if s in codes:
            return True
        try:
            return float(s.replace(",", "")) in nums
        except ValueError:
            return False

    mask = st.df[c].map(hit)
    st.df.loc[mask, c] = np.nan
    n = int(mask.sum())
    return {"values_set_missing": n}, f"Treated {codes} as missing in '{c}' ({n} values)"


def a_impute(st, p):
    method = p.get("method")
    if method not in ("mean", "median", "mode"):
        raise ActionError("Method must be mean, median or mode.")
    total, done = 0, []
    for c in _cols(st, p):
        miss = st.df[c].isna()
        if not miss.any():
            continue
        if method in ("mean", "median"):
            if st.types()[c] != "numeric":
                raise ActionError(f"'{c}' is not numeric; use mode imputation.")
            nums = to_numeric(st.df[c]).dropna()
            if nums.empty:
                raise ActionError(f"'{c}' has no numeric values to compute a {method}.")
            fill = num_str(nums.mean() if method == "mean" else nums.median())
        else:
            modes = st.df[c].dropna().mode()
            if modes.empty:
                raise ActionError(f"'{c}' has no values to compute a mode.")
            fill = modes.sort_values().iloc[0]
        st.df.loc[miss, c] = fill
        total += int(miss.sum())
        done.append(c)
    return {"values_imputed": total}, f"Imputed {total} missing values with the {method} in {done}"


def a_drop_missing_rows(st, p):
    cols = _cols(st, p)
    mask = st.df[cols].isna().any(axis=1)
    n = _drop(st, st.df.index[mask])
    return {"rows_removed": n}, f"Removed {n} rows with missing values in {cols}"


def a_exclude_rows(st, p):
    n = _drop(st, p.get("row_ids", []))
    reason = p.get("reason", "manual")
    key = "outliers_handled" if reason == "outlier" else None
    res = {"rows_removed": n}
    if key:
        res[key] = n
    return res, f"Excluded {n} rows ({reason})"


def a_edit_value(st, p):
    c = st.need_col(p.get("column"))
    edits = p.get("edits", [])
    if not edits:
        raise ActionError("No edits supplied.")
    is_num = st.types()[c] == "numeric"
    n = 0
    for e in edits:
        rid, val = int(e["rid"]), e.get("value")
        if rid not in st.df.index:
            continue
        val = None if val is None or str(val).strip() == "" else str(val).strip()
        if val is not None and is_num:
            try:
                val = num_str(float(val.replace(",", "")))
            except ValueError:
                raise ActionError(f"'{val}' is not a valid number for numeric column '{c}'.")
        st.df.at[rid, c] = np.nan if val is None else val
        n += 1
    res = {"values_edited": n}
    if p.get("reason") == "outlier":
        res["outliers_handled"] = n
    return res, f"Edited {n} values in '{c}'"


def a_mark_reviewed(st, p):
    kind = p.get("kind", "range")
    c = p.get("column") if kind == "logic" else st.need_col(p.get("column"))   # logic: column holds the rule id
    rids = {int(r) for r in p.get("row_ids", [])}
    st.reviewed.setdefault(f"{kind}:{c}", set()).update(rids)
    res = {"rows_reviewed": len(rids)}
    if kind == "outlier":
        res["outliers_handled"] = len(rids)
    return res, f"Marked {len(rids)} {kind} values in '{c}' as reviewed and valid"


def _map_values(st, p, label):
    c = st.need_col(p.get("column"))
    mapping = {str(k): str(v) for k, v in (p.get("mapping") or {}).items() if str(k) != str(v)}
    if not mapping:
        raise ActionError("The mapping is empty.")
    col = st.df[c]
    mask = col.isin(mapping.keys())
    st.df.loc[mask, c] = col[mask].map(mapping)
    return c, mapping, int(mask.sum())


def a_merge_categories(st, p):
    c, mapping, n = _map_values(st, p, "merge")
    return ({"labels_merged": len(mapping), "values_changed": n},
            f"Merged {len(mapping)} category labels in '{c}'")


def a_recode(st, p):
    c, mapping, n = _map_values(st, p, "recode")
    return ({"values_recoded": n, "codes_standardised": len(mapping)},
            f"Standardised coding in '{c}' ({n} values)")


def a_rescale(st, p):
    c = st.need_col(p.get("column"))
    factor = float(p.get("factor", 1))
    if factor <= 0 or factor == 1:
        raise ActionError("Scale factor must be positive and not 1.")
    rids = [int(r) for r in p.get("row_ids", []) if int(r) in st.df.index]
    nums = to_numeric(st.df.loc[rids, c])
    for rid, v in nums.items():
        if not np.isnan(v):
            st.df.at[rid, c] = num_str(v * factor)
    return {"values_rescaled": len(rids)}, f"Rescaled {len(rids)} values in '{c}' by ×{factor:g}"


def a_remove_duplicates(st, p):
    scope, keep = p.get("scope", "rows"), p.get("keep", "first")
    if keep not in ("first", "last"):
        raise ActionError("keep must be 'first' or 'last'.")
    if scope == "rows":
        mask = st.df.duplicated(keep=keep)
    else:
        c = st.need_col(p.get("column"))
        mask = st.df[c].notna() & st.df[c].duplicated(keep=keep)
    n = _drop(st, st.df.index[mask])
    return {"rows_removed": n, "duplicates_removed": n}, f"Removed {n} duplicate rows (keep {keep})"


def a_rename_columns(st, p):
    mapping = p.get("mapping") or {}
    if not mapping:
        raise ActionError("No header changes.")
    new_names = [mapping.get(c, c) for c in st.df.columns]
    if len(set(new_names)) != len(new_names) or any(not n.strip() for n in new_names):
        raise ActionError("Renamed headers must be unique and non-empty.")
    st.df.columns = new_names
    for m in st.meta:
        m["name"] = mapping.get(m["name"], m["name"])
    st.reviewed = {_rk(k, mapping): v for k, v in st.reviewed.items()}
    return {"columns_renamed": len(mapping)}, f"Renamed {len(mapping)} column headers"


def _rk(key, mapping):
    kind, col = key.split(":", 1)
    return f"{kind}:{mapping.get(col, col)}"


def a_derive_column(st, p):
    name, formula = (p.get("name") or "").strip(), p.get("formula", "")
    if not name:
        raise ActionError("Give the new column a name.")
    typed = st.typed()
    numeric_cols = [c for c, t in st.types().items() if t == "numeric"]
    try:
        calc = fx.evaluate(formula, typed, numeric_cols)
    except fx.FormulaError as exc:
        raise ActionError(str(exc))
    flagged = []
    if name in st.df.columns:
        existing = to_numeric(st.df[name])
        both = existing.notna() & calc.notna()
        tol = np.maximum(0.01, 0.01 * np.abs(existing))
        bad = both & ((existing - calc).abs() > tol)
        flagged = [{"rid": int(r), "existing": float(existing[r]), "computed": float(calc[r])}
                   for r in existing.index[bad]]
    st.df[name] = calc.map(lambda v: np.nan if pd.isna(v) else num_str(v))
    if name in [m["name"] for m in st.meta]:
        for m in st.meta:
            if m["name"] == name:
                m["type"] = "numeric"
    else:
        st.meta.append({"name": name, "type": "numeric", "detected": "numeric", "derived": True})
    return ({"columns_derived": 1, "flagged": flagged[:LIST_CAP], "n_flagged": len(flagged)},
            f"Derived '{name}' = {formula}" + (f" ({len(flagged)} rows differ from existing values)" if flagged else ""))


def a_coerce_numeric(st, p):
    c = st.need_col(p.get("column"))
    nums = to_numeric(st.df[c])
    mask = st.df[c].notna() & nums.isna()
    st.df.loc[mask, c] = np.nan
    n = int(mask.sum())
    return {"values_set_missing": n}, f"Set {n} non-numeric entries in '{c}' to missing"


HANDLERS = {
    "set_type": a_set_type, "set_missing_codes": a_set_missing_codes, "impute": a_impute,
    "drop_missing_rows": a_drop_missing_rows, "exclude_rows": a_exclude_rows,
    "edit_value": a_edit_value, "mark_reviewed": a_mark_reviewed,
    "merge_categories": a_merge_categories, "recode": a_recode, "rescale": a_rescale,
    "remove_duplicates": a_remove_duplicates, "rename_columns": a_rename_columns,
    "derive_column": a_derive_column, "coerce_numeric": a_coerce_numeric,
}


def apply_action(st: State, action_type: str, params: dict):
    if action_type not in HANDLERS:
        raise ActionError(f"Unknown action '{action_type}'.")
    return HANDLERS[action_type](st, params)


def replay(raw_df: pd.DataFrame, raw_meta: list, actions) -> State:
    st = State(df=raw_df.copy(), meta=[dict(m) for m in raw_meta])
    for a in actions:
        try:
            apply_action(st, a.action_type, a.params)
        except ActionError as exc:
            st.warnings.append(f"Action #{a.seq} ({a.action_type}) was skipped: {exc}")
    return st


def summarise(actions) -> dict:
    keys = ["rows_removed", "values_imputed", "labels_merged", "outliers_handled", "values_edited",
            "values_recoded", "values_rescaled", "values_set_missing", "columns_renamed",
            "columns_derived", "rows_reviewed"]
    tot = {k: 0 for k in keys}
    for a in actions:
        for k in keys:
            tot[k] += int((a.result or {}).get(k, 0))
    tot["text"] = (f"{tot['rows_removed']} rows removed, {tot['values_imputed']} values imputed, "
                   f"{tot['labels_merged']} category labels merged, "
                   f"{tot['outliers_handled']} outliers flagged and handled")
    return tot


# ======================================================================== detection
def _reviewed(st, kind, col):
    return st.reviewed.get(f"{kind}:{col}", set())


def flag_ranges(st, settings):
    out = {}
    typed = st.typed()
    for col, rng in (settings.get("valid_ranges") or {}).items():
        if col not in typed.columns or st.types().get(col) != "numeric":
            continue
        lo, hi = rng.get("min"), rng.get("max")
        s = typed[col]
        mask = pd.Series(False, index=s.index)
        if lo is not None:
            mask |= s < float(lo)
        if hi is not None:
            mask |= s > float(hi)
        mask &= ~s.index.isin(_reviewed(st, "range", col))
        if mask.any():
            out[col] = [{"rid": int(r), "value": float(s[r])} for r in s.index[mask]]
    return out


def flag_outliers(st):
    out, typed = {}, st.typed()
    for col, t in st.types().items():
        if t != "numeric" or col not in typed.columns:
            continue
        s = typed[col].dropna()
        if len(s) < 4:
            continue
        q1, q3 = np.percentile(s, [25, 75])
        iqr = q3 - q1
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        mask = ((s < lo) | (s > hi)) & ~s.index.isin(_reviewed(st, "outlier", col))
        if mask.any():
            out[col] = {"q1": float(q1), "q3": float(q3), "iqr": float(iqr), "lower": float(lo),
                        "upper": float(hi),
                        "items": [{"rid": int(r), "value": float(s[r]),
                                   "side": "below" if s[r] < lo else "above"} for r in s.index[mask]]}
    return out


def flag_units(st, settings):
    out, typed = {}, st.typed()
    for col, cfg in (settings.get("units") or {}).items():
        if col not in typed.columns or st.types().get(col) != "numeric":
            continue
        s = typed[col].dropna()
        s = s[s > 0]
        if len(s) < 5:
            continue
        med = float(s.median())
        items = []
        for rid, v in s.items():
            ratio = med / v
            if ratio >= 8 or ratio <= 1 / 8:
                factor = float(10 ** round(np.log10(ratio)))
                if factor != 1:
                    items.append({"rid": int(rid), "value": float(v), "factor": factor,
                                  "suggested": float(v * factor)})
        if items:
            out[col] = {"unit": cfg.get("unit", ""), "median": med, "items": items}
    return out


def _cmp(cell, op, target):
    if cell is None or (isinstance(cell, float) and np.isnan(cell)):
        return False
    try:
        a, b = float(str(cell).replace(",", "")), float(str(target).replace(",", ""))
        numeric = True
    except ValueError:
        a, b, numeric = str(cell).strip().lower(), str(target).strip().lower(), False
    if op == "=":
        return a == b
    if op == "!=":
        return a != b
    if not numeric:
        return False
    return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op]


def flag_logic(st, settings):
    out = []
    for rule in settings.get("logic_rules") or []:
        a, b = rule.get("if_col"), rule.get("then_col")
        if a not in st.df.columns or b not in st.df.columns:
            continue
        rev = _reviewed(st, "logic", rule["id"])
        items = []
        for rid, row in st.df[[a, b]].iterrows():
            if rid in rev:
                continue
            if _cmp(row[a], rule["if_op"], rule["if_value"]) and not _cmp(row[b], rule["then_op"], rule["then_value"]):
                items.append({"rid": int(rid), "if_value": row[a], "then_value": None if pd.isna(row[b]) else row[b]})
        out.append({"rule": rule, "n": len(items), "items": items[:LIST_CAP],
                    "all_rids": [i["rid"] for i in items]})
    return out


def logic_label(rule):
    return (f"IF {rule['if_col']} {rule['if_op']} {rule['if_value']} THEN "
            f"{rule['then_col']} {rule['then_op']} {rule['then_value']}")


def find_placeholders(st):
    out = {}
    for c in st.df.columns:
        vals = st.df[c].dropna()
        hits = vals[vals.map(is_placeholder)]
        if len(hits):
            counts = hits.str.strip().value_counts()
            out[c] = [{"value": k, "count": int(v)} for k, v in counts.items()]
    return out


def _norm_label(v):
    return re.sub(r"[^a-z0-9]+", " ", str(v).lower()).strip()


def near_duplicate_labels(st):
    groups_out = []
    for c, t in st.types().items():
        if t != "categorical" or c not in st.df.columns:
            continue
        counts = st.df[c].dropna().value_counts()
        if not (1 < len(counts) <= 200):
            continue
        vals = list(counts.index)
        parent = {v: v for v in vals}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        norms = {v: _norm_label(v) for v in vals}
        for i, a in enumerate(vals):
            for b in vals[i + 1:]:
                na, nb = norms[a], norms[b]
                same = na == nb
                prefix = (min(len(na), len(nb)) == 1 and (na.startswith(nb) or nb.startswith(na)) and na and nb)
                close = (len(na) > 3 and len(nb) > 3 and
                         difflib.SequenceMatcher(None, na, nb).ratio() >= 0.85 and not (na.isdigit() or nb.isdigit()))
                if same or prefix or close:
                    parent[find(a)] = find(b)
        clusters = {}
        for v in vals:
            clusters.setdefault(find(v), []).append(v)
        for members in clusters.values():
            if len(members) > 1:
                variants = [{"value": m, "count": int(counts[m])} for m in members]
                variants.sort(key=lambda x: -x["count"])
                longest = max(members, key=lambda m: (len(norms[m]), counts[m], m.strip()[:1].isupper()))
                groups_out.append({"column": c, "variants": variants, "suggested": longest.strip()})
    return groups_out


def mixed_coding(st):
    out = []
    for c, t in st.types().items():
        if t != "categorical" or c not in st.df.columns:
            continue
        counts = st.df[c].dropna().astype(str).str.strip().value_counts()
        codes = {k: int(v) for k, v in counts.items() if NUM_RE.match(k)}
        labels = {k: int(v) for k, v in counts.items() if not NUM_RE.match(k)}
        if codes and labels and len(codes) <= 10:
            out.append({"column": c, "codes": [{"value": k, "count": v} for k, v in codes.items()],
                        "labels": [{"value": k, "count": v} for k, v in labels.items()]})
    return out


def duplicate_info(st):
    df = st.df
    rows = []
    dup = df[df.duplicated(keep=False)]
    if len(dup):
        for _, grp in dup.groupby(list(df.columns), dropna=False, sort=False):
            rows.append([int(r) for r in grp.index])
    ids = []
    for c, t in st.types().items():
        if t == "identifier" and c in df.columns:
            s = df[c].dropna()
            d = s[s.duplicated(keep=False)]
            if len(d):
                groups = d.groupby(d).apply(lambda g: [int(r) for r in g.index])
                ids.append({"column": c, "value_groups": [{"value": k, "rids": v} for k, v in groups.items()][:LIST_CAP],
                            "n_groups": int(len(groups))})
    return {"full_row_groups": rows[:LIST_CAP], "n_full_row_groups": len(rows),
            "n_full_row_duplicates": int(sum(len(r) - 1 for r in rows)), "identifier": ids}


def structural_issues(st):
    out = []
    for c, t in st.types().items():
        if c not in st.df.columns:
            continue
        s = st.df[c]
        notna = s.notna()
        if t == "numeric":
            bad = notna & to_numeric(s).isna() & ~s.map(is_placeholder)
        elif t == "date":
            bad = notna & to_datetime(s).isna() & ~s.map(is_placeholder)
        else:
            continue
        if bad.any():
            out.append({"column": c, "type": t, "n": int(bad.sum()),
                        "items": [{"rid": int(r), "value": str(s[r])} for r in s.index[bad]][:LIST_CAP]})
    return out


def propose_headers(st):
    mapping, used = {}, set(st.df.columns)
    for c in st.df.columns:
        new = re.sub(r"[^\w ]", "", str(c), flags=re.UNICODE)
        new = re.sub(r"\s+", " ", new).strip() or "column"
        if new != c:
            base, i = new, 1
            while new in used and new != c:
                i += 1
                new = f"{base}_{i}"
            mapping[c] = new
            used.add(new)
    return mapping


def completeness(st):
    n = len(st.df)
    rows = []
    for m in st.meta:
        c = m["name"]
        miss = int(st.df[c].isna().sum())
        rows.append({"column": c, "type": m["type"], "missing": miss,
                     "pct": round(100 * miss / n, 2) if n else 0.0})
    return rows


def build_report(st: State, settings: dict, actions) -> dict:
    ranges = flag_ranges(st, settings)
    outl = flag_outliers(st)
    units = flag_units(st, settings)
    logic = flag_logic(st, settings)
    derived = [{"action_id": a.id, "name": a.params.get("name"), "formula": a.params.get("formula"),
                "flagged": (a.result or {}).get("flagged", []), "n_flagged": (a.result or {}).get("n_flagged", 0)}
               for a in actions if a.action_type == "derive_column"]
    cap = lambda items: items[:LIST_CAP]
    return {
        "n_rows": int(len(st.df)), "n_cols": int(len(st.df.columns)),
        "columns": st.meta,
        "A_completeness": {"columns": completeness(st), "placeholders": find_placeholders(st)},
        "B_validity": {
            "ranges": {c: {"range": settings["valid_ranges"][c], "n": len(v), "items": cap(v)} for c, v in ranges.items()},
            "label_groups": near_duplicate_labels(st),
            "logic": [{**l, "label": logic_label(l["rule"])} for l in logic],
        },
        "C_consistency": {"mixed_coding": mixed_coding(st),
                          "units": {c: {**v, "n": len(v["items"]), "items": cap(v["items"])} for c, v in units.items()}},
        "D_duplicates": duplicate_info(st),
        "E_structural": {"type_mismatches": structural_issues(st), "header_mapping": propose_headers(st)},
        "F_outliers": {c: {**v, "n": len(v["items"]), "items": cap(v["items"])} for c, v in outl.items()},
        "G_derived": derived,
        "warnings": st.warnings,
    }
