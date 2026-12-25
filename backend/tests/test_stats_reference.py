"""The engine must reproduce scipy/statsmodels reference values exactly."""
import numpy as np
import pandas as pd
from scipy import stats

from app.services import stats as sx


def meta(*pairs):
    return [{"name": n, "type": t} for n, t in pairs]


def make():
    rng = np.random.default_rng(42)
    df = pd.DataFrame({
        "g3": np.repeat(["A", "B", "C"], 25),
        "y": np.concatenate([rng.normal(10, 2, 25), rng.normal(12, 2, 25), rng.normal(15, 3, 25)]),
        "a": rng.choice(["x", "y"], 75), "b": rng.choice(["u", "v", "w"], 75),
    })
    return df, meta(("g3", "categorical"), ("y", "numeric"), ("a", "categorical"), ("b", "categorical"))


def test_anova_matches_scipy_and_runs_tukey():
    df, m = make()
    r = sx.run_test(df, m, "y", "g3")
    ref = stats.f_oneway(*[df[df.g3 == g].y for g in "ABC"])
    assert r["test"] == "anova"
    assert abs(r["numbers"]["f"] - ref.statistic) < 1e-9 and abs(r["numbers"]["p"] - ref.pvalue) < 1e-12
    assert r["numbers"]["df_between"] == 2 and r["numbers"]["df_within"] == 72
    assert r["decision"]["badge"] == "Decision: REJECT H0"
    assert len(r["post_hoc"]["pairs"]) == 3
    assert r["post_hoc"]["pairs"][0]["line"].startswith("Group A vs Group B: p")


def test_welch_t_matches_scipy():
    df, m = make()
    d2 = df[df.g3 != "C"]
    r = sx.run_test(d2, m, "y", "g3")
    ref = stats.ttest_ind(d2[d2.g3 == "A"].y, d2[d2.g3 == "B"].y, equal_var=False)
    assert r["test"] == "t_welch"
    assert abs(r["numbers"]["t"] - ref.statistic) < 1e-9 and abs(r["numbers"]["df"] - ref.df) < 1e-9
    student = sx.run_test(d2, m, "y", "g3", test="t_student")
    ref2 = stats.ttest_ind(d2[d2.g3 == "A"].y, d2[d2.g3 == "B"].y, equal_var=True)
    assert abs(student["numbers"]["p"] - ref2.pvalue) < 1e-12


def test_chi_square_matches_scipy_and_decision_logic():
    df, m = make()
    r = sx.run_test(df, m, "a", "b")
    table = pd.crosstab(df.a, df.b)
    chi2, p, dof, _ = stats.chi2_contingency(table, correction=False)
    assert abs(r["numbers"]["chi2"] - chi2) < 1e-9 and r["numbers"]["dof"] == dof
    expected = "REJECT" if p < 0.05 else "FAIL_TO_REJECT"
    assert r["decision"]["code"] == expected
    assert ("FAIL TO REJECT" in r["decision"]["statement"]) == (p >= 0.05)


def test_alpha_changes_decision_not_p():
    df, m = make()
    d2 = df[df.g3 != "C"].copy()
    d2["y"] = np.where(d2.g3 == "A", d2.y, d2.y + 0.8)
    r05 = sx.run_test(d2, m, "y", "g3", alpha=0.05)
    r001 = sx.run_test(d2, m, "y", "g3", alpha=0.001)
    assert r05["p_value"] == r001["p_value"]
    assert r05["decision"]["alpha"] == 0.05 and r001["decision"]["alpha"] == 0.001


def test_fisher_offered_when_expected_counts_small():
    df = pd.DataFrame({"a": ["x"] * 3 + ["y"] * 3 + ["x"] * 1 + ["y"] * 5, "b": ["u"] * 6 + ["v"] * 6})
    m = meta(("a", "categorical"), ("b", "categorical"))
    r = sx.run_test(df, m, "a", "b")
    assert r["assumptions"]["checks"][0]["status"] == "FAIL"
    assert r["assumptions"]["recommendation"]["test"] == "fisher"
    f = sx.run_test(df, m, "a", "b", test="fisher")
    ref = stats.fisher_exact(pd.crosstab(df.a, df.b).values)
    assert abs(f["numbers"]["p"] - ref.pvalue) < 1e-12


def test_invalid_combinations_are_disabled_with_reasons():
    df, m = make()
    opts = sx.test_options(df, m, "y", "g3")["options"]
    t = {o["test"]: o for o in opts}
    assert not t["t_welch"]["enabled"] and "exactly 2" in t["t_welch"]["reason"]
    assert t["anova"]["enabled"] and not t["chi_square"]["enabled"]
    # swapped roles are corrected automatically
    swapped = sx.test_options(df, m, "g3", "y")
    assert swapped["dv"] == "y" and swapped["note"]


def test_results_are_deterministic():
    df, m = make()
    a = sx.run_test(df, m, "y", "g3")
    b = sx.run_test(df, m, "y", "g3")
    assert a["numbers"] == b["numbers"] and a["decision"] == b["decision"]


def test_demographic_table_pvalues_and_bold_flags():
    df, m = make()
    t = sx.demographic_table(df, m, ["y", "a"], "g3", True)
    row = next(r for r in t["rows"] if r["label"] == "y")
    ref = stats.f_oneway(*[df[df.g3 == g].y for g in "ABC"]).pvalue
    assert abs(row["p"] - ref) < 1e-12 and row["significant"] is True and row["test"] == "ANOVA"
    assert t["N"] == 75 and [g["n"] for g in t["groups"]] == [25, 25, 25]
