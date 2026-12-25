"""Turns stored result JSON into display blocks (tables + decision box) shared by the web UI and
the PDF/DOCX exports, so the three can never disagree. All text here is a fixed template."""
from .common import fmt_p


def f(x, d=4):
    if x is None:
        return "n/a"
    try:
        return f"{float(x):.{d}f}"
    except (TypeError, ValueError):
        return str(x)


def table(title, header, rows, bold_rows=None, indent_rows=None):
    return {"type": "table", "title": title, "header": header, "rows": [[str(c) for c in r] for r in rows],
            "bold_rows": bold_rows or [], "indent_rows": indent_rows or []}


def _contingency_table(title, t, decimals=0):
    header = [""] + t["cols"] + ["Total"]
    fmt = (lambda v: f"{v:.2f}") if decimals else (lambda v: str(int(v)))
    rows = [[r] + [fmt(v) for v in vals] + [fmt(tot)] for r, vals, tot in zip(t["rows"], t["values"], t["row_totals"])]
    rows.append(["Total"] + [fmt(v) for v in t["col_totals"]] + [fmt(t["total"])])
    return table(title, header, rows, bold_rows=[len(rows) - 1])


def _groups_table(groups):
    return table("Group statistics", ["Group", "n", "Mean", "SD", "Median", "Min", "Max"],
                 [[g["group"], g["n"], f(g["mean"], 3), f(g["sd"], 3), f(g["median"], 3), f(g["min"], 3), f(g["max"], 3)]
                  for g in groups])


def _stats_table(title, pairs):
    return table(title, ["Statistic", "Value"], pairs)


def test_display(r: dict) -> dict:
    n, t = r["numbers"], r["test"]
    blocks = []
    if t == "chi_square":
        blocks += [_contingency_table(f"Observed counts ({r['dv']} × {r['iv']})", n["observed"]),
                   _contingency_table("Expected counts", n["expected"], decimals=2),
                   _stats_table("Chi-square test", [
                       ["Chi-square statistic", f(n["chi2"])], ["Degrees of freedom", n["dof"]],
                       ["p-value", fmt_p(n["p"])], ["Continuity correction (Yates)", "Yes" if n["continuity_correction"] else "No"],
                       ["Cramér's V (effect size)", f(n["cramers_v"])], ["N", n["n"]]])]
    elif t == "fisher":
        blocks += [_contingency_table(f"Observed counts ({r['dv']} × {r['iv']})", n["observed"]),
                   _stats_table("Fisher's exact test", [
                       ["Odds ratio", f(n["odds_ratio"])],
                       ["95% CI for odds ratio", f"{f(n['odds_ratio_ci'][0])} to {f(n['odds_ratio_ci'][1])}"],
                       ["p-value (two-sided)", fmt_p(n["p"])], ["Cramér's V (effect size)", f(n["cramers_v"])],
                       ["N", n["n"]]])]
    elif t in ("t_welch", "t_student"):
        blocks += [_groups_table(n["groups"]),
                   _stats_table(r["label"], [
                       ["t-statistic", f(n["t"])], ["Degrees of freedom", f(n["df"], 2)], ["p-value", fmt_p(n["p"])],
                       [f"Mean difference ({n['difference_label']})", f(n["mean_difference"])],
                       ["95% CI of difference", f"{f(n['ci95'][0])} to {f(n['ci95'][1])}"],
                       ["Cohen's d (effect size)", f(n["cohens_d"])]])]
    elif t == "mann_whitney":
        blocks += [_groups_table(n["groups"]),
                   _stats_table(r["label"], [["U statistic", f(n["u"], 2)], ["p-value", fmt_p(n["p"])],
                                             ["Rank-biserial correlation (effect size)", f(n["rank_biserial"])]])]
    elif t == "anova":
        blocks += [_groups_table(n["groups"]),
                   table("ANOVA table", ["Source", "Sum of squares", "df", "Mean square", "F", "p-value"], [
                       ["Between groups", f(n["ss_between"]), n["df_between"], f(n["ms_between"]), f(n["f"]), fmt_p(n["p"])],
                       ["Within groups", f(n["ss_within"]), n["df_within"], f(n["ms_within"]), "", ""]]),
                   _stats_table("Effect size", [["Eta-squared", f(n["eta_squared"])], ["N", n["n"]]])]
    elif t == "welch_anova":
        blocks += [_groups_table(n["groups"]),
                   _stats_table(r["label"], [["F-statistic", f(n["f"])], ["df (between)", f(n["df_between"], 2)],
                                             ["df (within)", f(n["df_within"], 2)], ["p-value", fmt_p(n["p"])]])]
    elif t == "kruskal":
        blocks += [_groups_table(n["groups"]),
                   _stats_table(r["label"], [["H statistic", f(n["h"])], ["Degrees of freedom", n["df"]],
                                             ["p-value", fmt_p(n["p"])], ["Epsilon-squared (effect size)", f(n["epsilon_squared"])]])]
    post = []
    if r.get("post_hoc"):
        ph = r["post_hoc"]
        post.append(table(f"Post-hoc: {ph['method']} (alpha = {ph['alpha']:g})",
                          ["Comparison", "Mean difference", "Adjusted p", "95% CI", "Result"],
                          [[f"{p['group1']} vs {p['group2']}", f(p["mean_diff"]), fmt_p(p["p_adj"]),
                            f"{f(p['ci_lower'])} to {f(p['ci_upper'])}",
                            "Significant" if p["significant"] else "Not significant"] for p in ph["pairs"]]))
    return {"numbers": blocks, "assumptions": r["assumptions"]["checks"],
            "recommendation": r["assumptions"].get("recommendation"),
            "decision": r["decision"], "post_hoc": post,
            "post_hoc_lines": [p["line"] for p in r["post_hoc"]["pairs"]] if r.get("post_hoc") else [],
            "notes": r.get("notes", [])}


def descriptive_blocks(res: dict):
    out = []
    if res.get("continuous"):
        out.append(table("Continuous variables",
                         ["Variable", "n", "Missing", "Mean", "Median", "SD", "Min", "Max", "Range"],
                         [[c["column"], c["n"], c["missing"], f(c["mean"], 3), f(c["median"], 3), f(c["sd"], 3),
                           f(c["min"], 3), f(c["max"], 3), f(c["range"], 3)] for c in res["continuous"]]))
    for c in res.get("categorical", []):
        out.append(table(f"{c['column']} (n = {c['n']}, missing = {c['missing']})", ["Category", "Frequency", "Percent"],
                         [[l["level"], l["count"], f"{l['pct']:.1f}%"] for l in c["levels"]]))
    return out


def demographic_block(res: dict):
    groups = [g["name"] for g in res.get("groups", [])]
    header = ["Variable", f"Overall (N = {res['N']})"] + [f"{g['name']} (n = {g['n']})" for g in res.get("groups", [])]
    if res.get("split"):
        header += ["Test", "p-value"]
    rows, bold, indent = [], [], []
    for i, r in enumerate(res["rows"]):
        row = [r["label"], r["overall"]] + [r["by_group"].get(g, "") for g in groups]
        if res.get("split"):
            row += [r.get("test", ""), r.get("p_text", "") if r["level"] == 0 else ""]
        rows.append(row)
        if r.get("significant"):
            bold.append(i)
        if r["level"] == 1:
            indent.append(i)
    return table(f"Table 1. Demographic characteristics (N = {res['N']})", header, rows, bold, indent)
