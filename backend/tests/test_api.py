import io

import numpy as np
import pandas as pd
import pytest

from tests.conftest import signup

PROJECT = {"name": "Smoking study", "description": "d",
           "research_question": "Does smoking affect lung capacity?",
           "hypothesis": "Smokers have lower lung capacity than non-smokers."}


def make_csv(n=90, seed=3):
    rng = np.random.default_rng(seed)
    grp = np.repeat(["Control", "Low", "High"], n // 3)
    y = np.concatenate([rng.normal(100, 8, n // 3), rng.normal(95, 8, n // 3), rng.normal(85, 8, n // 3)])
    df = pd.DataFrame({
        "Patient ID": [f"P{i:03d}" for i in range(n)],
        "Age (years)": rng.integers(20, 70, n).astype(object),
        "Sex": rng.choice(["Male", "male", "Female"], n),
        "Dose group": grp, "Lung capacity": np.round(y, 1).astype(object),
        "Height": np.round(rng.normal(170, 8, n), 0).astype(object),
        "Smoker": rng.choice(["Yes", "No"], n),
    })
    df.loc[3, "Age (years)"] = "N/A"
    df.loc[5, "Age (years)"] = 999
    df.loc[7, "Lung capacity"] = 400            # outlier
    df.loc[9, "Height"] = 1.7                   # metres instead of cm
    df.loc[11, "Lung capacity"] = ""            # truly missing
    df = pd.concat([df, df.iloc[[20]]], ignore_index=True)   # exact duplicate row
    return df.to_csv(index=False).encode()


def upload(client, pid, content=None, name="data.csv"):
    r = client.post(f"/api/projects/{pid}/dataset", files={"file": (name, content or make_csv(), "text/csv")})
    assert r.status_code == 201, r.text
    return r.json()


def new_project(client, **over):
    r = client.post("/api/projects", json={**PROJECT, **over})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_auth_flow_and_validation(client):
    assert client.get("/api/projects").status_code == 401
    assert client.post("/api/auth/signup", json={"email": "bad", "password": "password123"}).status_code == 422
    assert client.post("/api/auth/signup", json={"email": "x@y.com", "password": "short"}).status_code == 422
    signup(client, "x@y.com")
    assert client.post("/api/auth/signup", json={"email": "X@y.com", "password": "password123"}).status_code == 409
    assert client.get("/api/auth/me").json()["email"] == "x@y.com"
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"email": "x@y.com", "password": "nope-nope"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "x@y.com", "password": "password123"}).status_code == 200


def test_project_requires_research_question_and_hypothesis(authed):
    r = authed.post("/api/projects", json={"name": "x", "description": ""})
    assert r.status_code == 422
    pid = new_project(authed)
    p = authed.get(f"/api/projects/{pid}").json()
    assert p["research_question"].startswith("Does smoking") and p["hypothesis"]
    assert p["status"] == "Draft" and p["last_step"] == "Project created"
    assert authed.patch(f"/api/projects/{pid}", json={"name": "Renamed"}).json()["name"] == "Renamed"


def test_project_isolation_between_users(client):
    signup(client, "a@x.com")
    pid = new_project(client)
    upload(client, pid)
    client.post("/api/auth/logout")
    signup(client, "b@x.com")
    assert client.get("/api/projects").json() == []
    for path in ("", "/dataset", "/dataset/rows", "/cleaning/report", "/descriptive", "/tests", "/charts"):
        assert client.get(f"/api/projects/{pid}{path}").status_code == 404, path
    assert client.delete(f"/api/projects/{pid}").status_code == 404
    assert client.patch(f"/api/projects/{pid}", json={"name": "hijack"}).status_code == 404
    pid_b = new_project(client)
    # a second project of the same user starts empty
    assert client.get(f"/api/projects/{pid_b}/dataset").json() is None


def test_upload_detection_types_and_excel(authed):
    pid = new_project(authed)
    info = upload(authed, pid)
    types = {c["name"]: c["type"] for c in info["columns"]}
    assert types["Patient ID"] == "identifier" and types["Lung capacity"] == "numeric"
    assert types["Sex"] == "categorical" and info["n_rows"] == 91
    # override
    info = authed.put(f"/api/projects/{pid}/dataset/types", json={"column": "Height", "type": "categorical"}).json()
    assert {c["name"]: c["type"] for c in info["columns"]}["Height"] == "categorical"
    authed.put(f"/api/projects/{pid}/dataset/types", json={"column": "Height", "type": "numeric"})
    rows = authed.get(f"/api/projects/{pid}/dataset/rows", params={"limit": 20, "sort": "Lung capacity", "dir": "desc"}).json()
    assert rows["total"] == 91 and len(rows["rows"]) == 20 and rows["rows"][0]["Lung capacity"] == "400"
    # re-upload requires confirmation
    r = authed.post(f"/api/projects/{pid}/dataset", files={"file": ("a.csv", make_csv(), "text/csv")})
    assert r.status_code == 409
    # bad files
    pid2 = new_project(authed)
    assert authed.post(f"/api/projects/{pid2}/dataset", files={"file": ("a.pdf", b"x", "application/pdf")}).status_code == 422
    buf = io.BytesIO()
    pd.read_csv(io.BytesIO(make_csv()), dtype=str).to_excel(buf, index=False)
    info = upload(authed, pid2, buf.getvalue(), "data.xlsx")
    assert info["n_rows"] == 91


def test_full_workflow(authed):
    c = authed
    pid = new_project(c)
    base = f"/api/projects/{pid}"
    upload(c, pid)
    # downstream steps are locked until cleaning is finalized
    assert c.get(f"{base}/descriptive").json()["result"] is None
    assert c.put(f"{base}/descriptive", json={}).status_code == 409

    rep = c.get(f"{base}/cleaning/report").json()
    ph = rep["A_completeness"]["placeholders"]["Age (years)"]
    assert {h["value"] for h in ph} == {"N/A", "999"}
    assert rep["D_duplicates"]["n_full_row_duplicates"] == 1
    assert any(g["column"] == "Sex" for g in rep["B_validity"]["label_groups"])
    assert rep["E_structural"]["header_mapping"]["Age (years)"] == "Age years"

    # nothing is silently modified
    assert c.get(f"{base}/dataset").json()["n_rows"] == 91

    # A: placeholders -> missing -> impute (bulk "all")
    r = c.post(f"{base}/cleaning/actions", json={"action_type": "set_missing_codes",
               "params": {"column": "Age (years)", "codes": ["N/A", "999"]}})
    assert r.status_code == 201
    r = c.post(f"{base}/cleaning/actions", json={"action_type": "impute", "params": {"columns": "ALL", "method": "median"}})
    assert r.status_code == 201 and r.json()["actions"][0]["result"]["values_imputed"] == 3
    # B: merge labels, D: duplicates, E: headers
    c.post(f"{base}/cleaning/actions", json={"action_type": "merge_categories",
           "params": {"column": "Sex", "mapping": {"male": "Male"}}})
    c.post(f"{base}/cleaning/actions", json={"action_type": "remove_duplicates", "params": {"scope": "rows", "keep": "first"}})
    c.post(f"{base}/cleaning/actions", json={"action_type": "rename_columns", "params": {"mapping": {"Age (years)": "Age years"}}})
    # C: unit flags
    c.put(f"{base}/cleaning/config", json={"units": {"Height": {"unit": "cm"}},
                                           "valid_ranges": {"Lung capacity": {"min": 0, "max": 250}}})
    rep = c.get(f"{base}/cleaning/report").json()
    assert rep["C_consistency"]["units"]["Height"]["items"][0]["factor"] == 100
    assert rep["B_validity"]["ranges"]["Lung capacity"]["n"] == 1
    assert rep["F_outliers"]["Lung capacity"]["n"] >= 1
    assert c.post(f"{base}/cleaning/decisions", json={"kind": "unit", "decision": "rescale"}).status_code == 201
    assert c.post(f"{base}/cleaning/decisions", json={"kind": "range", "decision": "exclude"}).status_code == 201
    # F: outliers - keep remaining ones as reviewed
    c.post(f"{base}/cleaning/decisions", json={"kind": "outlier", "decision": "keep"})
    # G: derived
    r = c.post(f"{base}/cleaning/actions", json={"action_type": "derive_column",
               "params": {"name": "Ratio", "formula": "[Lung capacity]/(Height/100)"}})
    assert r.status_code == 201
    assert c.post(f"{base}/cleaning/actions", json={"action_type": "derive_column",
                  "params": {"name": "X", "formula": "__import__('os').system('ls')"}}).status_code == 422
    rep = c.get(f"{base}/cleaning/report").json()
    assert rep["summary"]["rows_removed"] == 2 and rep["summary"]["values_imputed"] == 3
    assert rep["summary"]["labels_merged"] == 1 and rep["dirty"] is True
    assert "2 rows removed" in rep["summary"]["text"]

    # raw is never overwritten
    raw = c.get(f"{base}/dataset/rows", params={"source": "raw", "limit": 200}).json()
    assert raw["total"] == 91 and any(r["Age (years)"] == "N/A" for r in raw["rows"])

    # finalize
    f = c.post(f"{base}/cleaning/finalize").json()
    assert f["n_rows"] == 89
    wf = c.get(base).json()["workflow"]
    assert wf["status"] == "Cleaned" and not next(s for s in wf["steps"] if s["key"] == "descriptive")["locked"]

    # Step 3
    d = c.put(f"{base}/descriptive", json={}).json()
    names = [x["column"] for x in d["result"]["continuous"]]
    assert "Lung capacity" in names and "Patient ID" not in names
    assert c.get(f"{base}/descriptive/chart", params={"column": "Lung capacity"}).content[:4] == b"\x89PNG"

    # Step 4
    dm = c.put(f"{base}/demographic", json={"columns": ["Age years", "Sex"], "group_var": "Dose group", "split": True}).json()
    assert dm["result"]["N"] == 89 and len(dm["result"]["groups"]) == 3
    assert all("p" in r for r in dm["result"]["rows"] if r["level"] == 0)
    assert c.get(f"{base}/demographic/export", params={"fmt": "csv"}).status_code == 200
    assert c.get(f"{base}/demographic/export", params={"fmt": "pdf"}).content[:4] == b"%PDF"
    assert "\t" in c.get(f"{base}/demographic/export", params={"fmt": "text"}).text

    # Step 5
    opts = c.post(f"{base}/tests/options", json={"dv": "Lung capacity", "iv": "Dose group"}).json()
    assert opts["default"] == "anova"
    t = c.post(f"{base}/tests", json={"dv": "Lung capacity", "iv": "Dose group", "alpha": 0.01, "h0": "my h0"}).json()
    assert t["decision"] == "Decision: REJECT H0" and t["h0"] == "my h0" and t["display"]["post_hoc"]
    assert c.post(f"{base}/tests", json={"dv": "Lung capacity", "iv": "Sex", "test": "anova"}).status_code == 422
    t2 = c.post(f"{base}/tests", json={"dv": "Smoker", "iv": "Sex"}).json()
    assert t2["test_type"] == "chi_square" and "Decision:" in t2["statement"]
    hist = c.get(f"{base}/tests").json()
    assert len(hist) == 2 and hist[0]["id"] == t2["id"]
    assert c.get(f"{base}/tests/{t['id']}/export", params={"fmt": "pdf"}).content[:4] == b"%PDF"
    assert c.get(f"{base}/tests/export").status_code == 200

    # Step 6
    sug = c.post(f"{base}/charts/suggest", json={"x": "Dose group", "y": "Lung capacity"}).json()
    assert sug["suggested"] == ["box"]
    ch = c.post(f"{base}/charts", json={"chart_type": "box", "x": "Dose group", "y": "Lung capacity"}).json()
    assert c.get(f"{base}/charts/{ch['id']}/image", params={"download": True}).content[:4] == b"\x89PNG"
    c.post(f"{base}/charts", json={"chart_type": "pie", "x": "Sex"})
    assert c.post(f"{base}/charts", json={"chart_type": "line", "x": "Sex"}).status_code == 422
    assert c.post(f"{base}/charts", json={"chart_type": "scatter", "x": "Sex", "y": "Smoker"}).status_code == 422

    # Step 7
    for fmt, magic in (("pdf", b"%PDF"), ("docx", b"PK")):
        r = c.post(f"{base}/export/report", json={"format": fmt})
        assert r.status_code == 200 and r.content[:len(magic)] == magic, fmt
    csv_out = c.get(f"{base}/export/dataset.csv").text
    assert csv_out.count("\n") == 90 and "Ratio" in csv_out.splitlines()[0]
    assert c.get(base).json()["workflow"]["steps"][6]["complete"] is True

    # re-cleaning flags later steps as stale instead of silently going stale
    c.post(f"{base}/cleaning/actions", json={"action_type": "exclude_rows", "params": {"row_ids": [1, 2]}})
    assert c.get(base).json()["workflow"]["steps"][1]["stale"] is True      # unsaved cleaning changes
    c.post(f"{base}/cleaning/finalize")
    wf = c.get(base).json()["workflow"]
    for key in ("descriptive", "demographic", "tests", "charts", "export"):
        assert next(s for s in wf["steps"] if s["key"] == key)["stale"] is True, key
    assert c.post(f"{base}/export/report", json={"format": "pdf"}).status_code == 409
    assert c.post(f"{base}/export/report", json={"format": "pdf", "allow_stale": True}).status_code == 200
    rerun = c.post(f"{base}/tests/{t['id']}/rerun").json()
    assert rerun["stale"] is False and rerun["n"] == 87

    # undo / reset / project finalize / delete
    assert c.delete(f"{base}/cleaning/actions/last").status_code == 200
    assert c.delete(f"{base}/cleaning/actions").status_code == 200
    assert c.get(f"{base}/dataset").json()["n_rows"] == 91
    assert c.post(f"{base}/finalize", json={"finalized": True}).status_code == 200
    assert c.get(base).json()["status"] == "Finalized"
    assert c.delete(base).status_code == 204 and c.get(base).status_code == 404


def test_logic_rules_and_csv_injection(authed):
    c = authed
    pid = new_project(c)
    base = f"/api/projects/{pid}"
    csv = b"id,sex,pregnant,note\n1,Male,Yes,=cmd|calc\n2,Male,No,ok\n3,Female,Yes,fine\n4,Male,No,+cmd|x\n5,Female,No,x\n"
    upload(c, pid, csv)
    c.put(f"{base}/cleaning/config", json={"logic_rules": [
        {"if_col": "sex", "if_op": "=", "if_value": "Male", "then_col": "pregnant", "then_op": "=", "then_value": "No"}]})
    rep = c.get(f"{base}/cleaning/report").json()
    logic = rep["B_validity"]["logic"][0]
    assert logic["n"] == 1 and logic["items"][0]["rid"] == 1
    rule_id = logic["rule"]["id"]
    r = c.post(f"{base}/cleaning/decisions", json={"kind": "logic", "decision": "keep", "rule_id": rule_id})
    assert r.status_code == 201
    assert c.get(f"{base}/cleaning/report").json()["B_validity"]["logic"][0]["n"] == 0
    out = c.get(f"{base}/export/dataset.csv", params={"source": "draft"}).text
    assert "'=cmd|calc" in out and "'+cmd|x" in out
