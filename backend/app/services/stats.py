"""Statistics engine. Every number comes from scipy / statsmodels / pandas; every sentence is a
fixed template filled with calculated values. No randomness is used anywhere."""
import warnings

import numpy as np
import pandas as pd
import scipy
import statsmodels
from scipy import stats
from scipy.stats.contingency import association, odds_ratio
from statsmodels.formula.api import ols
from statsmodels.stats.anova import anova_lm
from statsmodels.stats.multicomp import pairwise_tukeyhsd
from statsmodels.stats.oneway import anova_oneway

from .common import clean, fmt_num, fmt_p
from .datasets import meta_types

ASSUMPTION_ALPHA = 0.05
TEST_LABELS = {
    "chi_square": "Chi-square test of independence",
    "fisher": "Fisher's exact test",
    "t_welch": "Welch's t-test",
    "t_student": "Student's t-test",
    "mann_whitney": "Mann–Whitney U test",
    "anova": "One-way ANOVA",
    "welch_anova": "Welch's one-way ANOVA",
    "kruskal": "Kruskal–Wallis test",
}
FAMILY = {"chi_square": "Chi-square", "fisher": "Chi-square", "t_welch": "T-test", "t_student": "T-test",
          "mann_whitney": "T-test", "anova": "ANOVA", "welch_anova": "ANOVA", "kruskal": "ANOVA"}


class StatsError(ValueError):
    pass


def versions():
    return {"scipy": scipy.__version__, "statsmodels": statsmodels.__version__,
            "pandas": pd.__version__, "numpy": np.__version__}


# ===================================================================== descriptive
def descriptive(df: pd.DataFrame, meta: list, columns: list | None = None):
    types = meta_types(meta)
    cols = columns or [m["name"] for m in meta if m["type"] in ("numeric", "categorical")]
    continuous, categorical = [], []
    total = len(df)
    for c in cols:
        t = types.get(c)
        if c not in df.columns or t not in ("numeric", "categorical"):
            continue
        s = df[c]
        if t == "numeric":
            x = s.dropna()
            n = len(x)
            continuous.append({
                "column": c, "n": n, "missing": int(total - n),
                "mean": x.mean() if n else None, "median": x.median() if n else None,
                "sd": x.std(ddof=1) if n > 1 else None,
                "min": x.min() if n else None, "max": x.max() if n else None,
                "range": (x.max() - x.min()) if n else None,
            })
        else:
            x = s.dropna()
            n = len(x)
            vc = x.value_counts().sort_index()
            levels = [{"level": str(k), "count": int(v), "pct": float(100 * v / n) if n else None}
                      for k, v in vc.items()]
            categorical.append({"column": c, "n": n, "missing": int(total - n), "levels": levels})
    return clean({"n_rows": total, "continuous": continuous, "categorical": categorical})


# ===================================================================== helpers
def p_phrase(p):
    return "p < 0.0001" if p < 0.0001 else f"p = {p:.4f}"


def decide(p, alpha, family):
    reject = bool(p < alpha)
    cmp_txt = "less than" if reject else "greater than or equal to"
    tails = {
        "assoc": ("There IS a statistically significant association.",
                  "There is NO statistically significant association."),
        "mean": ("There IS a statistically significant difference between group means.",
                 "There is NO statistically significant difference between group means."),
        "dist": ("There IS a statistically significant difference between the groups.",
                 "There is NO statistically significant difference between the groups."),
    }[family]
    word = "REJECT the null hypothesis (H0)" if reject else "FAIL TO REJECT the null hypothesis (H0)"
    return {
        "code": "REJECT" if reject else "FAIL_TO_REJECT",
        "significant": reject,
        "badge": "Decision: REJECT H0" if reject else "Decision: FAIL TO REJECT H0",
        "statement": f"Result: {p_phrase(p)}, which is {cmp_txt} alpha = {alpha:g}. Decision: {word}. {tails[0 if reject else 1]}",
        "p": float(p), "alpha": float(alpha),
    }


def default_hypotheses(test, dv, iv):
    if test in ("chi_square", "fisher"):
        return (f"There is no significant association between {dv} and {iv}.",
                f"There is a significant association between {dv} and {iv}.")
    if test in ("mann_whitney", "kruskal"):
        return (f"There is no significant difference in the distribution of {dv} between the groups of {iv}.",
                f"There is a significant difference in the distribution of {dv} between the groups of {iv}.")
    return (f"There is no significant difference in mean {dv} between the groups of {iv}.",
            f"There is a significant difference in mean {dv} between the groups of {iv}.")


def check(name, status, text, **extra):
    return {"name": name, "status": status, "text": text, **extra}


def shapiro_check(label, x):
    x = np.asarray(x, dtype=float)
    if len(x) < 3:
        return check(f"Shapiro-Wilk — {label}", "N/A", f"Not testable (n = {len(x)}, needs at least 3).", group=label)
    if np.ptp(x) == 0:
        return check(f"Shapiro-Wilk — {label}", "N/A", "Not testable (all values identical).", group=label)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        w, p = stats.shapiro(x)
    ok = p > ASSUMPTION_ALPHA
    text = ("PASS: no significant departure from normality" if ok else "FAIL: significant departure from normality")
    return check(f"Shapiro-Wilk — {label}", "PASS" if ok else "FAIL",
                 f"{text} (W = {w:.4f}, {p_phrase(p)}, n = {len(x)})", group=label, statistic=float(w), p=float(p))


def levene_check(groups):
    if any(len(g) < 2 for g in groups):
        return check("Levene's test (equal variances)", "N/A", "Not testable (a group has fewer than 2 observations).")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        w, p = stats.levene(*groups, center="median")
    ok = p > ASSUMPTION_ALPHA
    text = "PASS: variances are not significantly different" if ok else "FAIL: variances are significantly different"
    return check("Levene's test (equal variances)", "PASS" if ok else "FAIL",
                 f"{text} (W = {w:.4f}, {p_phrase(p)})", statistic=float(w), p=float(p))


def group_table(groups: dict):
    rows = []
    for k, v in groups.items():
        rows.append({"group": k, "n": len(v), "mean": float(np.mean(v)),
                     "sd": float(np.std(v, ddof=1)) if len(v) > 1 else None,
                     "median": float(np.median(v)), "min": float(np.min(v)), "max": float(np.max(v))})
    return rows


def split_groups(df, dv, iv):
    sub = df[[dv, iv]].dropna()
    if sub.empty:
        raise StatsError("No complete observations for the selected variables.")
    groups = {str(k): g[dv].astype(float).values for k, g in sub.groupby(iv, sort=True)}
    return groups, sub


# ===================================================================== options
def resolve_roles(meta, dv, iv):
    t = meta_types(meta)
    for v in (dv, iv):
        if v not in t:
            raise StatsError(f"Unknown variable '{v}'.")
    if dv == iv:
        raise StatsError("Choose two different variables.")
    note = None
    if t[dv] in ("categorical",) and t[iv] == "numeric":
        dv, iv = iv, dv
        note = "The numeric variable was used as the outcome and the categorical variable as the grouping variable."
    return dv, iv, t, note


def test_options(df, meta, dv, iv):
    dv, iv, t, note = resolve_roles(meta, dv, iv)
    td, ti = t[dv], t[iv]
    opts = []

    def add(key, enabled, reason="", default=False):
        opts.append({"test": key, "label": TEST_LABELS[key], "family": FAMILY[key],
                     "enabled": enabled, "reason": reason, "default": default})

    bad_types = [v for v, tt in ((dv, td), (iv, ti)) if tt in ("date", "identifier")]
    if bad_types:
        why = f"'{bad_types[0]}' is a {t[bad_types[0]]} column and cannot be analysed here."
        for k in TEST_LABELS:
            add(k, False, why)
        return {"dv": dv, "iv": iv, "note": note, "options": opts, "default": None}

    cat_cat = td == "categorical" and ti == "categorical"
    num_cat = td == "numeric" and ti == "categorical"
    n_groups = None
    if num_cat:
        sub = df[[dv, iv]].dropna()
        n_groups = int(sub[iv].nunique())
    why_chi = "" if cat_cat else "Chi-square needs two categorical variables."
    add("chi_square", cat_cat, why_chi, default=cat_cat)
    fisher_ok, fisher_why = False, why_chi
    if cat_cat:
        sub = df[[dv, iv]].dropna()
        shape = (sub[dv].nunique(), sub[iv].nunique())
        fisher_ok = shape == (2, 2)
        fisher_why = "" if fisher_ok else "Fisher's exact test is available for 2×2 tables only (here: %d×%d)." % shape
    add("fisher", fisher_ok, fisher_why)

    def need(cond_ok, msg):
        return cond_ok, ("" if cond_ok else msg)

    t_ok, t_why = need(num_cat and n_groups == 2,
                       "T-tests need a numeric outcome and a categorical variable with exactly 2 groups."
                       if not num_cat or n_groups is None else
                       f"'{iv}' has {n_groups} groups; the t-test needs exactly 2 — use ANOVA." if n_groups != 2 else "")
    for k in ("t_welch", "t_student", "mann_whitney"):
        add(k, t_ok, t_why, default=(k == "t_welch" and t_ok))
    a_ok, a_why = need(num_cat and (n_groups or 0) >= 3,
                       "ANOVA needs a numeric outcome and a categorical variable with 3 or more groups."
                       if not num_cat or n_groups is None else
                       f"'{iv}' has {n_groups} group(s); ANOVA needs 3 or more — use a t-test." if n_groups < 3 else "")
    for k in ("anova", "welch_anova", "kruskal"):
        add(k, a_ok, a_why, default=(k == "anova" and a_ok))
    if not cat_cat and not num_cat:
        for o in opts:
            o["reason"] = "Two numeric variables: none of the Chi-square / T-test / ANOVA tests apply."
    default = next((o["test"] for o in opts if o["default"]), None)
    defaults = {k: dict(zip(("h0", "h1"), default_hypotheses(k, dv, iv))) for k in TEST_LABELS}
    return {"dv": dv, "iv": iv, "note": note, "options": opts, "default": default, "default_hypotheses": defaults}


# ===================================================================== tests
def run_test(df, meta, dv, iv, test=None, alpha=0.05, h0="", h1="", options=None):
    options = options or {}
    if alpha not in (0.01, 0.05, 0.10):
        if not (0 < alpha < 1):
            raise StatsError("Alpha must be between 0 and 1.")
    info = test_options(df, meta, dv, iv)
    dv, iv = info["dv"], info["iv"]
    enabled = {o["test"]: o for o in info["options"] if o["enabled"]}
    if not enabled:
        raise StatsError(info["options"][0]["reason"] or "No valid test for these variables.")
    test = test or info["default"]
    if test not in enabled:
        reason = next((o["reason"] for o in info["options"] if o["test"] == test), "Unknown test.")
        raise StatsError(f"{TEST_LABELS.get(test, test)} is not valid here: {reason}")

    fn = {"chi_square": _chi_square, "fisher": _fisher, "t_welch": _ttest, "t_student": _ttest,
          "mann_whitney": _mannwhitney, "anova": _anova, "welch_anova": _welch_anova,
          "kruskal": _kruskal}[test]
    body = fn(df, dv, iv, test, alpha, options)
    dh0, dh1 = default_hypotheses(test, dv, iv)
    body.update({
        "test": test, "label": TEST_LABELS[test], "family": FAMILY[test],
        "dv": dv, "iv": iv, "alpha": alpha,
        "h0": h0.strip() or dh0, "h1": h1.strip() or dh1,
        "h0_is_default": not h0.strip(), "h1_is_default": not h1.strip(),
        "notes": ([info["note"]] if info["note"] else []) + body.get("notes", []),
        "libraries": versions(),
    })
    return clean(body)


def _contingency(df, dv, iv):
    sub = df[[dv, iv]].dropna()
    if sub.empty:
        raise StatsError("No complete observations for the selected variables.")
    table = pd.crosstab(sub[dv], sub[iv])
    table = table.loc[table.sum(axis=1) > 0, table.sum(axis=0) > 0]
    if table.shape[0] < 2 or table.shape[1] < 2:
        raise StatsError("Each variable needs at least 2 categories with data.")
    return table


def _table_json(table):
    return {"rows": [str(r) for r in table.index], "cols": [str(c) for c in table.columns],
            "values": table.values.tolist(), "row_totals": table.sum(axis=1).tolist(),
            "col_totals": table.sum(axis=0).tolist(), "total": int(table.values.sum())}


def _chi_square(df, dv, iv, test, alpha, options):
    table = _contingency(df, dv, iv)
    yates = bool(options.get("yates")) and table.shape == (2, 2)
    chi2, p, dof, expected = stats.chi2_contingency(table.values, correction=yates)
    exp_df = pd.DataFrame(expected, index=table.index, columns=table.columns)
    low = int((expected < 5).sum())
    cells = expected.size
    min_exp = float(expected.min())
    is_2x2 = table.shape == (2, 2)
    v = float(association(table.values, method="cramer", correction=False))
    checks = []
    if low == 0:
        checks.append(check("Expected cell counts", "PASS", f"PASS: all expected counts are at least 5 (minimum = {min_exp:.2f})."))
        rec = None
    else:
        checks.append(check("Expected cell counts", "FAIL",
                            f"FAIL: {low} of {cells} cells ({100 * low / cells:.1f}%) have an expected count below 5 (minimum = {min_exp:.2f})."))
        rec = ({"test": "fisher", "label": TEST_LABELS["fisher"],
                "text": "Recommended: Fisher's exact test (2×2 table)."} if is_2x2 else
               {"test": None, "label": None,
                "text": "Fisher's exact test is available for 2×2 tables only. Consider merging sparse categories and re-running."})
    numbers = {
        "observed": _table_json(table),
        "expected": {**_table_json(exp_df.round(4)), "total": float(expected.sum())},
        "chi2": float(chi2), "dof": int(dof), "p": float(p),
        "continuity_correction": yates,
        "cramers_v": v, "n": int(table.values.sum()),
    }
    return {"numbers": numbers, "assumptions": {"checks": checks, "recommendation": rec},
            "decision": decide(p, alpha, "assoc"), "p_value": float(p), "n": numbers["n"]}


def _fisher(df, dv, iv, test, alpha, options):
    table = _contingency(df, dv, iv)
    if table.shape != (2, 2):
        raise StatsError("Fisher's exact test is available for 2×2 tables only.")
    res = stats.fisher_exact(table.values, alternative="two-sided")
    orr = odds_ratio(table.values)
    ci = orr.confidence_interval(0.95)
    _, _, _, expected = stats.chi2_contingency(table.values, correction=False)
    numbers = {"observed": _table_json(table), "odds_ratio": float(res.statistic),
               "odds_ratio_ci": [float(ci.low), float(ci.high)], "p": float(res.pvalue),
               "cramers_v": float(association(table.values, method="cramer", correction=False)),
               "n": int(table.values.sum())}
    checks = [check("Test conditions", "PASS",
                    "PASS: 2×2 table; Fisher's exact test makes no expected-count assumption "
                    f"(minimum expected count = {expected.min():.2f}).")]
    return {"numbers": numbers, "assumptions": {"checks": checks, "recommendation": None},
            "decision": decide(res.pvalue, alpha, "assoc"), "p_value": float(res.pvalue), "n": numbers["n"]}


def _two_groups(df, dv, iv):
    groups, sub = split_groups(df, dv, iv)
    if len(groups) != 2:
        raise StatsError(f"Expected 2 groups, found {len(groups)}.")
    for k, v in groups.items():
        if len(v) < 2:
            raise StatsError(f"Group '{k}' has fewer than 2 observations.")
    return groups


def _ttest(df, dv, iv, test, alpha, options):
    groups = _two_groups(df, dv, iv)
    (n1, a), (n2, b) = groups.items()
    equal_var = test == "t_student"
    res = stats.ttest_ind(a, b, equal_var=equal_var)
    ci = res.confidence_interval(0.95)
    n_a, n_b = len(a), len(b)
    pooled = np.sqrt(((n_a - 1) * np.var(a, ddof=1) + (n_b - 1) * np.var(b, ddof=1)) / (n_a + n_b - 2))
    d = float((np.mean(a) - np.mean(b)) / pooled) if pooled > 0 else None
    checks = [shapiro_check(k, v) for k, v in groups.items()] + [levene_check(list(groups.values()))]
    numbers = {"groups": group_table(groups), "t": float(res.statistic), "df": float(res.df), "p": float(res.pvalue),
               "mean_difference": float(np.mean(a) - np.mean(b)), "difference_label": f"{n1} − {n2}",
               "ci95": [float(ci.low), float(ci.high)], "cohens_d": d,
               "equal_variance_assumed": equal_var, "n": n_a + n_b}
    notes = []
    if any(c["status"] == "FAIL" for c in checks):
        notes.append("One or more assumption checks failed. The Mann–Whitney U test is available as a "
                     "rank-based alternative in the test builder.")
    return {"numbers": numbers, "assumptions": {"checks": checks, "recommendation": None},
            "decision": decide(res.pvalue, alpha, "mean"), "p_value": float(res.pvalue),
            "n": numbers["n"], "notes": notes}


def _mannwhitney(df, dv, iv, test, alpha, options):
    groups = _two_groups(df, dv, iv)
    (n1, a), (n2, b) = groups.items()
    res = stats.mannwhitneyu(a, b, alternative="two-sided")
    rbc = float(1 - 2 * res.statistic / (len(a) * len(b)))
    checks = [shapiro_check(k, v) for k, v in groups.items()] + [levene_check(list(groups.values()))]
    numbers = {"groups": group_table(groups), "u": float(res.statistic), "p": float(res.pvalue),
               "rank_biserial": rbc, "n": len(a) + len(b)}
    return {"numbers": numbers, "assumptions": {"checks": checks, "recommendation": None},
            "decision": decide(res.pvalue, alpha, "dist"), "p_value": float(res.pvalue), "n": numbers["n"],
            "notes": ["Mann–Whitney U does not assume normality; the checks above are shown for reference."]}


def _multi_groups(df, dv, iv):
    groups, sub = split_groups(df, dv, iv)
    if len(groups) < 3:
        raise StatsError(f"Expected 3 or more groups, found {len(groups)}.")
    for k, v in groups.items():
        if len(v) < 2:
            raise StatsError(f"Group '{k}' has fewer than 2 observations.")
    return groups, sub


def _assumption_checks(groups):
    return [shapiro_check(k, v) for k, v in groups.items()] + [levene_check(list(groups.values()))]


def _anova(df, dv, iv, test, alpha, options):
    groups, sub = _multi_groups(df, dv, iv)
    d = pd.DataFrame({"y": sub[dv].astype(float).values, "g": sub[iv].astype(str).values})
    model = ols("y ~ C(g)", data=d).fit()
    tbl = anova_lm(model, typ=1)
    ss_b, ss_w = float(tbl["sum_sq"].iloc[0]), float(tbl["sum_sq"].iloc[1])
    df_b, df_w = int(tbl["df"].iloc[0]), int(tbl["df"].iloc[1])
    f_stat, p = float(tbl["F"].iloc[0]), float(tbl["PR(>F)"].iloc[0])
    numbers = {"groups": group_table(groups), "f": f_stat, "df_between": df_b, "df_within": df_w, "p": p,
               "ss_between": ss_b, "ss_within": ss_w, "ms_between": ss_b / df_b, "ms_within": ss_w / df_w,
               "eta_squared": ss_b / (ss_b + ss_w), "n": int(len(d))}
    dec = decide(p, alpha, "mean")
    out = {"numbers": numbers,
           "assumptions": {"checks": _assumption_checks(groups), "recommendation": None},
           "decision": dec, "p_value": p, "n": numbers["n"], "notes": []}
    if dec["significant"]:
        out["post_hoc"] = _tukey(d, alpha)
    if any(c["status"] == "FAIL" for c in out["assumptions"]["checks"]):
        out["notes"].append("One or more assumption checks failed. Welch's ANOVA and the Kruskal–Wallis test "
                            "are available as alternatives in the test builder.")
    return out


def _tukey(d, alpha):
    res = pairwise_tukeyhsd(d["y"].values, d["g"].values, alpha=alpha)
    rows = res.summary().data[1:]
    pairs = []
    for i, r in enumerate(rows):
        p = float(res.pvalues[i])
        sig = bool(p < alpha)
        pairs.append({"group1": str(r[0]), "group2": str(r[1]), "mean_diff": float(res.meandiffs[i]),
                      "p_adj": p, "ci_lower": float(res.confint[i][0]), "ci_upper": float(res.confint[i][1]),
                      "significant": sig,
                      "line": f"Group {r[0]} vs Group {r[1]}: {p_phrase(p)} — " +
                              ("Significant difference" if sig else "No significant difference")})
    return {"method": "Tukey HSD", "alpha": alpha, "pairs": pairs}


def _welch_anova(df, dv, iv, test, alpha, options):
    groups, sub = _multi_groups(df, dv, iv)
    res = anova_oneway(list(groups.values()), use_var="unequal", welch_correction=True)
    p = float(res.pvalue)
    numbers = {"groups": group_table(groups), "f": float(res.statistic), "df_between": float(res.df_num),
               "df_within": float(res.df_denom), "p": p, "n": int(len(sub))}
    return {"numbers": numbers, "assumptions": {"checks": _assumption_checks(groups), "recommendation": None},
            "decision": decide(p, alpha, "mean"), "p_value": p, "n": numbers["n"],
            "notes": ["Welch's ANOVA does not assume equal variances. Tukey HSD post-hoc comparisons are only "
                      "provided for the standard one-way ANOVA."]}


def _kruskal(df, dv, iv, test, alpha, options):
    groups, sub = _multi_groups(df, dv, iv)
    res = stats.kruskal(*groups.values())
    k, n = len(groups), int(len(sub))
    p = float(res.pvalue)
    numbers = {"groups": group_table(groups), "h": float(res.statistic), "df": k - 1, "p": p,
               "epsilon_squared": float(res.statistic * (n + 1) / (n ** 2 - 1)) if n > 1 else None, "n": n}
    return {"numbers": numbers, "assumptions": {"checks": _assumption_checks(groups), "recommendation": None},
            "decision": decide(p, alpha, "dist"), "p_value": p, "n": n,
            "notes": ["The Kruskal–Wallis test does not assume normality. Post-hoc comparisons are only "
                      "provided for the standard one-way ANOVA."]}


# ===================================================================== demographic table
def quick_p(df, meta, var, group):
    """p-value for one demographic row vs the grouping variable (chi-square/Fisher, Welch t, ANOVA)."""
    t = meta_types(meta)[var]
    try:
        if t == "categorical":
            table = _contingency(df, var, group)
            if table.shape == (2, 2):
                _, _, _, exp = stats.chi2_contingency(table.values, correction=False)
                if (exp < 5).any():
                    return float(stats.fisher_exact(table.values).pvalue), "Fisher's exact"
            return float(stats.chi2_contingency(table.values, correction=False)[1]), "Chi-square"
        if t == "numeric":
            groups, _ = split_groups(df, var, group)
            groups = {k: v for k, v in groups.items() if len(v) >= 2}
            if len(groups) == 2:
                a, b = groups.values()
                return float(stats.ttest_ind(a, b, equal_var=False).pvalue), "Welch t-test"
            if len(groups) >= 3:
                return float(stats.f_oneway(*groups.values()).pvalue), "ANOVA"
    except (StatsError, ValueError):
        pass
    return None, ""


def _cont_text(x):
    x = x.dropna()
    if x.empty:
        return "—"
    sd = x.std(ddof=1) if len(x) > 1 else float("nan")
    sd_t = fmt_num(sd, 1) if not np.isnan(sd) else "n/a"
    return f"{fmt_num(x.mean(), 1)} ± {sd_t} (Range: {fmt_num(x.min(), 1)}–{fmt_num(x.max(), 1)})"


def demographic_table(df, meta, columns, group_var=None, split=False, alpha=0.05):
    types = meta_types(meta)
    cols = [c for c in columns if types.get(c) in ("numeric", "categorical")]
    if not cols:
        raise StatsError("Select at least one numeric or categorical demographic variable.")
    groups = []
    if split:
        if not group_var or types.get(group_var) != "categorical":
            raise StatsError("Choose a categorical grouping variable to split by group.")
        gv = df[group_var].dropna()
        groups = sorted(gv.unique().tolist(), key=str)
        if len(groups) < 2:
            raise StatsError("The grouping variable needs at least 2 groups.")
    N = int(len(df))
    gdf = {g: df[df[group_var] == g] for g in groups}
    rows = []
    for c in cols:
        if c == group_var and split:
            continue
        if types[c] == "numeric":
            row = {"label": c, "level": 0, "kind": "continuous", "overall": _cont_text(df[c]),
                   "by_group": {str(g): _cont_text(gdf[g][c]) for g in groups}}
            _attach_p(row, df, meta, c, group_var, split, alpha)
            rows.append(row)
        else:
            s = df[c].dropna()
            tot = len(s)
            head = {"label": c, "level": 0, "kind": "categorical", "overall": f"n = {tot}",
                    "by_group": {str(g): f"n = {int(gdf[g][c].notna().sum())}" for g in groups}}
            _attach_p(head, df, meta, c, group_var, split, alpha)
            rows.append(head)
            for lv in sorted(s.unique().tolist(), key=str):
                cnt = int((s == lv).sum())
                r = {"label": str(lv), "level": 1, "kind": "level",
                     "overall": f"{cnt} ({100 * cnt / tot:.1f}%)" if tot else "—", "by_group": {}}
                for g in groups:
                    sg = gdf[g][c].dropna()
                    k = int((sg == lv).sum())
                    r["by_group"][str(g)] = f"{k} ({100 * k / len(sg):.1f}%)" if len(sg) else "—"
                rows.append(r)
    out = {"N": N, "groups": [{"name": str(g), "n": int(len(gdf[g]))} for g in groups], "split": bool(split),
           "group_var": group_var if split else None, "alpha": alpha, "rows": rows,
           "note": ("Rows in bold: p < %g — Significant difference between groups." % alpha) if split else None}
    return clean(out)


def _attach_p(row, df, meta, c, group_var, split, alpha):
    if not split:
        return
    p, test = quick_p(df, meta, c, group_var)
    row["p"] = p
    row["test"] = test
    row["p_text"] = fmt_p(p) if p is not None else "n/a"
    row["significant"] = bool(p is not None and p < alpha)
