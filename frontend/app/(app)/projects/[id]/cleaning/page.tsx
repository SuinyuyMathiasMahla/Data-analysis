"use client";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, fmtDateTime, num } from "@/lib/api";
import { useProject } from "@/lib/auth";
import { Alert, ConfirmModal, DataTable, Empty, Field, PageLoader, Spinner, Tabs } from "@/components/ui";
import FlaggedList from "@/components/FlaggedList";
import ServerTable from "@/components/ServerTable";

type Confirm = { title: string; message: React.ReactNode; label: string; danger?: boolean; fn: () => Promise<void> } | null;
const OPS = ["=", "!=", ">", ">=", "<", "<="];

export default function Cleaning() {
  const { project, refresh } = useProject();
  const [rep, setRep] = useState<any>(null);
  const [actions, setActions] = useState<any[]>([]);
  const [tab, setTab] = useState("A");
  const [err, setErr] = useState("");
  const [ok, setOk] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [tick, setTick] = useState(0);
  const base = `/projects/${project.id}/cleaning`;

  const load = useCallback(async () => {
    try {
      const [r, a] = await Promise.all([api(`${base}/report`), api(`${base}/actions`)]);
      setRep(r); setActions(a);
    } catch (e: any) { setErr(e.message); }
  }, [base]);
  useEffect(() => { load(); }, [load]);

  /** Run a mutation, then reload the report. */
  async function mutate(fn: () => Promise<any>, success?: string) {
    setErr(""); setOk(""); setBusy(true);
    try { await fn(); if (success) setOk(success); await load(); setTick((t) => t + 1); await refresh(); }
    catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  }
  const act = (action_type: string, params: any, success?: string) => mutate(() => api(`${base}/actions`, { body: { action_type, params } }), success);
  const decide = (body: any, success?: string) => mutate(() => api(`${base}/decisions`, { body }), success);
  const ask = (c: Confirm) => setConfirm(c);

  const counts = useMemo(() => {
    if (!rep) return {} as Record<string, number>;
    const A = rep.A_completeness;
    return {
      A: A.columns.filter((c: any) => c.missing > 0).length + Object.keys(A.placeholders).length,
      B: Object.values(rep.B_validity.ranges).reduce((s: number, r: any) => s + r.n, 0) + rep.B_validity.label_groups.length + rep.B_validity.logic.reduce((s: number, l: any) => s + l.n, 0),
      C: rep.C_consistency.mixed_coding.length + Object.values(rep.C_consistency.units).reduce((s: number, u: any) => s + u.n, 0),
      D: rep.D_duplicates.n_full_row_duplicates + rep.D_duplicates.identifier.reduce((s: number, i: any) => s + i.n_groups, 0),
      E: rep.E_structural.type_mismatches.reduce((s: number, t: any) => s + t.n, 0) + Object.keys(rep.E_structural.header_mapping).length,
      F: Object.values(rep.F_outliers).reduce((s: number, o: any) => s + o.n, 0),
    } as any;
  }, [rep]);

  if (!rep) return err ? <Alert>{err}</Alert> : <PageLoader label="Running data quality checks…" />;
  const numericCols = rep.columns.filter((c: any) => c.type === "numeric").map((c: any) => c.name);
  const allCols = rep.columns.map((c: any) => c.name);
  const sharedProps = { rep, act, decide, mutate, ask, busy, base, numericCols, allCols };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><h2>Step 2 — Data cleaning</h2><p className="text-sm text-slate-500">Checks run automatically. <b>Nothing is changed until you click</b>; every action is logged and the original upload is never overwritten.</p></div>
        <div className="flex items-center gap-2 text-sm">
          {rep.finalized && !rep.dirty && <span className="badge bg-emerald-100 text-emerald-800">Cleaned dataset locked</span>}
          {rep.dirty && <span className="badge bg-amber-100 text-amber-800">{rep.n_actions ? "Unsaved decisions" : "Not finalized"}</span>}
          <span className="text-slate-500">{rep.n_rows.toLocaleString()} of {rep.raw_rows.toLocaleString()} rows</span>
        </div>
      </div>
      {err && <Alert onClose={() => setErr("")}>{err}</Alert>}
      {ok && <Alert kind="success" onClose={() => setOk("")}>{ok}</Alert>}
      {rep.warnings.map((w: string, i: number) => <Alert key={i} kind="warn">{w}</Alert>)}
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: "A", label: "A · Completeness", count: counts.A }, { key: "B", label: "B · Validity", count: counts.B },
        { key: "C", label: "C · Consistency", count: counts.C }, { key: "D", label: "D · Duplicates", count: counts.D },
        { key: "E", label: "E · Structure", count: counts.E }, { key: "F", label: "F · Outliers", count: counts.F },
        { key: "G", label: "G · Derived fields" }, { key: "S", label: "Summary & lock-in" },
      ]} />
      <div className="relative">
        {busy && <div className="absolute right-0 top-0 z-10"><Spinner label="Applying…" /></div>}
        {tab === "A" && <Completeness {...sharedProps} />}
        {tab === "B" && <Validity {...sharedProps} />}
        {tab === "C" && <Consistency {...sharedProps} />}
        {tab === "D" && <Duplicates {...sharedProps} />}
        {tab === "E" && <Structure {...sharedProps} />}
        {tab === "F" && <Outliers {...sharedProps} />}
        {tab === "G" && <Derived {...sharedProps} />}
        {tab === "S" && <Summary {...sharedProps} actions={actions} tick={tick} projectId={project.id} />}
      </div>
      <ConfirmModal open={!!confirm} danger={confirm?.danger} title={confirm?.title || ""} confirmLabel={confirm?.label}
        message={confirm?.message} onClose={() => setConfirm(null)}
        onConfirm={async () => { const c = confirm!; setConfirm(null); await c.fn(); }} />
    </div>
  );
}

/* ------------------------------------------------------------------ A */
function Completeness({ rep, act, ask, busy }: any) {
  const A = rep.A_completeness;
  const [picked, setPicked] = useState<Record<string, string[]>>({});
  const codesFor = (col: string, hits: any[]) => picked[col] ?? hits.map((h) => h.value);
  const withMissing = A.columns.filter((c: any) => c.missing > 0);
  const removeRows = (c: any) => ask({ title: "Remove rows", danger: true, label: "Remove rows", message: <>Remove the <b>{c.missing}</b> rows that have a missing value in <b>{c.column}</b>? (You can undo this from the Summary tab.)</>, fn: () => act("drop_missing_rows", { columns: [c.column] }, `Removed rows with missing ${c.column}.`) });
  return (
    <div className="space-y-6 pt-4">
      <section className="space-y-2">
        <h3>Placeholder codes that may mean “missing”</h3>
        {Object.keys(A.placeholders).length === 0 ? <p className="text-sm text-slate-500">No placeholder codes (N/A, -, 999, …) detected.</p> :
          Object.entries(A.placeholders).map(([col, hits]: any) => (
            <div key={col} className="card flex flex-wrap items-center gap-3 p-3">
              <span className="font-medium">{col}</span>
              {hits.map((h: any) => (
                <label key={h.value} className="flex items-center gap-1.5 rounded-full border border-slate-300 px-2.5 py-0.5 text-sm">
                  <input type="checkbox" className="accent-brand-600" checked={codesFor(col, hits).includes(h.value)}
                    onChange={(e) => setPicked({ ...picked, [col]: e.target.checked ? [...codesFor(col, hits), h.value] : codesFor(col, hits).filter((v) => v !== h.value) })} />
                  “{h.value}” <span className="text-xs text-slate-400">×{h.count}</span>
                </label>
              ))}
              <span className="ml-auto flex gap-2">
                <button disabled={busy || !codesFor(col, hits).length} className="btn-primary btn-sm" onClick={() => act("set_missing_codes", { column: col, codes: codesFor(col, hits) }, `Marked codes as missing in ${col}.`)}>Treat as missing</button>
                <button disabled={busy || !codesFor(col, hits).length} className="btn-secondary btn-sm" title="Apply these codes to every column where they appear" onClick={() => act("set_missing_codes", { codes: codesFor(col, hits), all_columns: true }, "Marked codes as missing in all columns.")}>Apply to all columns</button>
              </span>
            </div>
          ))}
      </section>
      <section className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3>Missing values per column</h3>
          {withMissing.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-xs"><span className="text-slate-500">Apply to all similar:</span>
              <button disabled={busy} className="btn-secondary btn-sm" onClick={() => act("impute", { columns: "ALL", method: "mean" }, "Imputed all numeric columns with the mean.")}>Mean (all numeric)</button>
              <button disabled={busy} className="btn-secondary btn-sm" onClick={() => act("impute", { columns: "ALL", method: "median" }, "Imputed all numeric columns with the median.")}>Median (all numeric)</button>
              <button disabled={busy} className="btn-secondary btn-sm" onClick={() => act("impute", { columns: "ALL", method: "mode" }, "Imputed all categorical columns with the mode.")}>Mode (all categorical)</button>
            </div>
          )}
        </div>
        <div className="overflow-x-auto rounded-lg border border-slate-200">
          <table className="min-w-full">
            <thead><tr><th className="th">Column</th><th className="th">Type</th><th className="th text-right">Missing</th><th className="th text-right">%</th><th className="th">Options</th></tr></thead>
            <tbody>
              {A.columns.map((c: any) => (
                <tr key={c.column} className="hover:bg-slate-50">
                  <td className="td font-medium">{c.column}</td><td className="td text-slate-500">{c.type}</td>
                  <td className="td text-right tabular-nums">{c.missing}</td>
                  <td className="td text-right tabular-nums">
                    <div className="inline-flex items-center gap-2"><div className="h-1.5 w-16 overflow-hidden rounded bg-slate-100"><div className="h-full bg-amber-500" style={{ width: `${Math.min(100, c.pct)}%` }} /></div>{c.pct}%</div></td>
                  <td className="td">
                    {c.missing === 0 ? <span className="text-xs text-emerald-600">complete</span> : (
                      <span className="flex flex-wrap gap-1">
                        <button disabled={busy} className="btn-secondary btn-sm text-red-700" onClick={() => removeRows(c)}>Remove rows</button>
                        {c.type === "numeric" && <><button disabled={busy} className="btn-secondary btn-sm" onClick={() => act("impute", { columns: [c.column], method: "mean" }, `Imputed ${c.column} with the mean.`)}>Mean</button>
                          <button disabled={busy} className="btn-secondary btn-sm" onClick={() => act("impute", { columns: [c.column], method: "median" }, `Imputed ${c.column} with the median.`)}>Median</button></>}
                        {c.type === "categorical" && <button disabled={busy} className="btn-secondary btn-sm" onClick={() => act("impute", { columns: [c.column], method: "mode" }, `Imputed ${c.column} with the mode.`)}>Mode</button>}
                        <span className="px-1 text-xs text-slate-400 self-center">or leave as missing</span>
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

/* ------------------------------------------------------------------ B */
function Validity({ rep, act, decide, mutate, ask, busy, base, numericCols, allCols }: any) {
  const B = rep.B_validity;
  const cfg = rep.config;
  const [ranges, setRanges] = useState<Record<string, { min: string; max: string }>>(() => {
    const r: any = {};
    Object.entries(cfg.valid_ranges || {}).forEach(([c, v]: any) => (r[c] = { min: v.min ?? "", max: v.max ?? "" }));
    return r;
  });
  const [merge, setMerge] = useState<Record<number, string>>({});
  const [rule, setRule] = useState({ if_col: "", if_op: "=", if_value: "", then_col: "", then_op: "=", then_value: "" });
  const saveRanges = () => {
    const out: any = {};
    Object.entries(ranges).forEach(([c, v]) => { const mn = v.min === "" ? null : Number(v.min), mx = v.max === "" ? null : Number(v.max); if (mn !== null || mx !== null) out[c] = { min: mn, max: mx }; });
    mutate(() => api(`${base}/config`, { method: "PUT", body: { valid_ranges: out } }), "Valid ranges saved.");
  };
  const saveRules = (rules: any[], msg: string) => mutate(() => api(`${base}/config`, { method: "PUT", body: { logic_rules: rules } }), msg);
  const confirmRemove = (title: string, n: any, fn: () => Promise<any>) => ask({ title, danger: true, label: "Remove rows", message: <>Remove {n === "all" ? "all flagged" : n} row(s)? This is recorded in the cleaning history and can be undone before you finalize.</>, fn });
  return (
    <div className="space-y-8 pt-4">
      <section className="space-y-3">
        <h3>Expected valid ranges (numeric columns)</h3>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {numericCols.map((c: string) => (
            <div key={c} className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2">
              <span className="min-w-0 flex-1 truncate text-sm font-medium" title={c}>{c}</span>
              <input className="input w-20 py-1 text-xs" type="number" placeholder="min" value={ranges[c]?.min ?? ""} onChange={(e) => setRanges({ ...ranges, [c]: { min: e.target.value, max: ranges[c]?.max ?? "" } })} />
              <input className="input w-20 py-1 text-xs" type="number" placeholder="max" value={ranges[c]?.max ?? ""} onChange={(e) => setRanges({ ...ranges, [c]: { min: ranges[c]?.min ?? "", max: e.target.value } })} />
            </div>
          ))}
        </div>
        <button disabled={busy} className="btn-primary btn-sm" onClick={saveRanges}>Save ranges & check</button>
        {Object.entries(B.ranges).map(([col, v]: any) => (
          <div key={col} className="space-y-1"><h3 className="text-red-700">{col}: {v.n} value(s) outside {v.range.min ?? "−∞"} – {v.range.max ?? "∞"}</h3>
            <FlaggedList busy={busy} items={v.items} total={v.n} columns={["Value"]} renderCells={(i) => [<b key="v">{num(i.value)}</b>]}
              onKeep={(r) => decide({ kind: "range", decision: "keep", column: col, row_ids: r }, "Marked as reviewed and valid.")}
              onExclude={(r) => confirmRemove("Remove rows", r === "all" ? "all" : r.length, () => decide({ kind: "range", decision: "exclude", column: col, row_ids: r }, "Rows removed."))}
              onEdit={(rid, value) => decide({ kind: "range", decision: "edit", column: col, row_ids: [rid], edits: [{ rid, value }] }, "Value edited.")} /></div>
        ))}
      </section>

      <section className="space-y-3">
        <h3>Near-duplicate category labels</h3>
        {B.label_groups.length === 0 ? <p className="text-sm text-slate-500">No inconsistent category labels found.</p> : B.label_groups.map((g: any, gi: number) => {
          const target = merge[gi] ?? g.suggested;
          return (
            <div key={gi} className="card flex flex-wrap items-center gap-3 p-3">
              <span className="font-medium">{g.column}</span>
              <span className="flex flex-wrap gap-1">{g.variants.map((v: any) => <span key={v.value} className="badge bg-slate-100 text-slate-700">“{v.value}” ×{v.count}</span>)}</span>
              <span className="text-slate-400">→ merge into</span>
              <input className="input w-40 py-1" value={target} onChange={(e) => setMerge({ ...merge, [gi]: e.target.value })} />
              <button disabled={busy || !target.trim()} className="btn-primary btn-sm" onClick={() => act("merge_categories", { column: g.column, mapping: Object.fromEntries(g.variants.map((v: any) => [v.value, target.trim()])) }, `Merged labels in ${g.column}.`)}>Approve merge</button>
            </div>
          );
        })}
        {B.label_groups.length > 1 && <button disabled={busy} className="btn-secondary btn-sm" onClick={() => ask({ title: "Merge all suggested labels", label: "Merge all", message: `Merge all ${B.label_groups.length} suggested groups using the suggested labels?`, fn: async () => { for (const g of B.label_groups) await api(`${base}/actions`, { body: { action_type: "merge_categories", params: { column: g.column, mapping: Object.fromEntries(g.variants.map((v: any) => [v.value, g.suggested])) } } }); await mutate(async () => {}, "Merged all suggested labels."); } })}>Apply all suggestions</button>}
      </section>

      <section className="space-y-3">
        <h3>Logical consistency rules</h3>
        <div className="card space-y-3 p-3">
          <div className="grid items-end gap-2 md:grid-cols-[auto_1fr_auto_1fr]">
            <span className="pb-2 text-sm font-semibold">IF</span>
            <select className="input" value={rule.if_col} onChange={(e) => setRule({ ...rule, if_col: e.target.value })}><option value="">column…</option>{allCols.map((c: string) => <option key={c}>{c}</option>)}</select>
            <select className="input w-20" value={rule.if_op} onChange={(e) => setRule({ ...rule, if_op: e.target.value })}>{OPS.map((o) => <option key={o}>{o}</option>)}</select>
            <input className="input" placeholder="value (e.g. Male)" value={rule.if_value} onChange={(e) => setRule({ ...rule, if_value: e.target.value })} />
            <span className="pb-2 text-sm font-semibold">THEN</span>
            <select className="input" value={rule.then_col} onChange={(e) => setRule({ ...rule, then_col: e.target.value })}><option value="">column…</option>{allCols.map((c: string) => <option key={c}>{c}</option>)}</select>
            <select className="input w-20" value={rule.then_op} onChange={(e) => setRule({ ...rule, then_op: e.target.value })}>{OPS.map((o) => <option key={o}>{o}</option>)}</select>
            <input className="input" placeholder="must be (e.g. No)" value={rule.then_value} onChange={(e) => setRule({ ...rule, then_value: e.target.value })} />
          </div>
          <button disabled={busy || Object.values(rule).some((v) => v === "")} className="btn-primary btn-sm" onClick={() => { saveRules([...(cfg.logic_rules || []), rule], "Rule added."); setRule({ if_col: "", if_op: "=", if_value: "", then_col: "", then_op: "=", then_value: "" }); }}>Add rule</button>
        </div>
        {B.logic.map((l: any) => (
          <div key={l.rule.id} className="space-y-1">
            <div className="flex items-center gap-2"><h3 className={l.n ? "text-red-700" : "text-emerald-700"}>{l.label} — {l.n ? `${l.n} violation(s)` : "no violations"}</h3>
              <button className="btn-ghost btn-sm text-red-600" onClick={() => saveRules((cfg.logic_rules || []).filter((r: any) => r.id !== l.rule.id), "Rule removed.")}>Delete rule</button></div>
            {l.n > 0 && <FlaggedList busy={busy} items={l.items} total={l.n} columns={[l.rule.if_col, l.rule.then_col]} renderCells={(i) => [i.if_value, i.then_value ?? "missing"]}
              onKeep={(r) => decide({ kind: "logic", decision: "keep", rule_id: l.rule.id, row_ids: r }, "Marked as reviewed and valid.")}
              onExclude={(r) => confirmRemove("Remove rows", r === "all" ? "all" : r.length, () => decide({ kind: "logic", decision: "exclude", rule_id: l.rule.id, row_ids: r }, "Rows removed."))}
              onEdit={(rid, value) => decide({ kind: "logic", decision: "edit", rule_id: l.rule.id, row_ids: [rid], edits: [{ rid, value }] }, `Edited ${l.rule.then_col}.`)} />}
          </div>
        ))}
      </section>
    </div>
  );
}

/* ------------------------------------------------------------------ C */
function Consistency({ rep, act, decide, mutate, busy, base, numericCols }: any) {
  const C = rep.C_consistency;
  const [map, setMap] = useState<Record<string, Record<string, string>>>({});
  const [uCol, setUCol] = useState("");
  const [uUnit, setUUnit] = useState("");
  const saveUnits = (units: any, msg: string) => mutate(() => api(`${base}/config`, { method: "PUT", body: { units } }), msg);
  return (
    <div className="space-y-8 pt-4">
      <section className="space-y-3">
        <h3>Mixed coding (numeric codes alongside text labels)</h3>
        {C.mixed_coding.length === 0 ? <p className="text-sm text-slate-500">No columns mix numeric codes and text labels.</p> : C.mixed_coding.map((m: any) => (
          <div key={m.column} className="card space-y-2 p-3">
            <div className="font-medium">{m.column}</div>
            <p className="text-xs text-slate-500">Choose the standard label for each numeric code (leave blank to keep as is).</p>
            <div className="flex flex-wrap gap-3">
              {m.codes.map((c: any) => (
                <label key={c.value} className="flex items-center gap-2 text-sm"><span className="badge bg-slate-100">{c.value} ×{c.count}</span>→
                  <select className="input w-40 py-1" value={map[m.column]?.[c.value] || ""} onChange={(e) => setMap({ ...map, [m.column]: { ...map[m.column], [c.value]: e.target.value } })}>
                    <option value="">keep</option>{m.labels.map((l: any) => <option key={l.value}>{l.value}</option>)}</select></label>
              ))}
            </div>
            <button disabled={busy || !Object.values(map[m.column] || {}).some(Boolean)} className="btn-primary btn-sm" onClick={() => act("recode", { column: m.column, mapping: Object.fromEntries(Object.entries(map[m.column] || {}).filter(([, v]) => v)) }, `Standardised coding in ${m.column}.`)}>Apply standard coding</button>
          </div>
        ))}
      </section>
      <section className="space-y-3">
        <h3>Unit / scale consistency</h3>
        <div className="card flex flex-wrap items-end gap-3 p-3">
          <Field label="Measurement column"><select className="input" value={uCol} onChange={(e) => setUCol(e.target.value)}><option value="">Select…</option>{numericCols.map((c: string) => <option key={c}>{c}</option>)}</select></Field>
          <Field label="Expected unit"><input className="input w-32" placeholder="e.g. cm" value={uUnit} onChange={(e) => setUUnit(e.target.value)} /></Field>
          <button disabled={busy || !uCol || !uUnit.trim()} className="btn-primary" onClick={() => { saveUnits({ ...(rep.config.units || {}), [uCol]: { unit: uUnit.trim() } }, "Unit saved."); setUCol(""); setUUnit(""); }}>Add & check</button>
        </div>
        {Object.entries(rep.config.units || {}).map(([col, u]: any) => (
          <div key={col} className="space-y-1">
            <div className="flex items-center gap-2"><h3>{col} <span className="font-normal text-slate-500">(expected: {u.unit})</span></h3>
              <button className="btn-ghost btn-sm text-red-600" onClick={() => { const n = { ...rep.config.units }; delete n[col]; saveUnits(n, "Unit removed."); }}>Remove</button></div>
            {C.units[col] ? (
              <><p className="text-xs text-slate-500">Typical value (median): {num(C.units[col].median)}. The values below look like they are on a different scale.</p>
                <FlaggedList busy={busy} items={C.units[col].items} total={C.units[col].n} columns={["Value", "Suggested"]} renderCells={(i) => [<b key="a">{num(i.value)}</b>, `${num(i.suggested)} (×${i.factor})`]}
                  onRescale={(r) => decide({ kind: "unit", decision: "rescale", column: col, row_ids: r }, "Values rescaled.")} /></>
            ) : <p className="text-sm text-emerald-700">No scale problems found.</p>}
          </div>
        ))}
      </section>
    </div>
  );
}

/* ------------------------------------------------------------------ D */
function Duplicates({ rep, act, ask, busy }: any) {
  const D = rep.D_duplicates;
  const removeRows = (rids: number[], label: string) => ask({ title: "Remove duplicate rows", danger: true, label: "Remove", message: `Remove ${rids.length} row(s) (${label})?`, fn: () => act("exclude_rows", { row_ids: rids, reason: "duplicate" }, "Duplicate rows removed.") });
  return (
    <div className="space-y-8 pt-4">
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2"><h3>Fully duplicate rows — {D.n_full_row_duplicates} extra cop{D.n_full_row_duplicates === 1 ? "y" : "ies"}</h3>
          {D.n_full_row_duplicates > 0 && <div className="flex gap-2 text-xs"><span className="self-center text-slate-500">Apply to all:</span>
            {["first", "last"].map((k) => <button key={k} disabled={busy} className="btn-secondary btn-sm" onClick={() => ask({ title: "Remove all duplicate rows", danger: true, label: "Remove duplicates", message: `Remove all duplicate rows, keeping the ${k} of each?`, fn: () => act("remove_duplicates", { scope: "rows", keep: k }, "Duplicate rows removed.") })}>Keep {k}</button>)}</div>}
        </div>
        {D.n_full_row_duplicates === 0 ? <p className="text-sm text-slate-500">No fully duplicate rows.</p> : D.full_row_groups.map((g: number[], i: number) => (
          <div key={i} className="card flex flex-wrap items-center gap-2 p-3 text-sm">
            <span>Identical rows:</span>{g.map((r) => <span key={r} className="badge bg-slate-100">#{r}</span>)}
            <span className="ml-auto flex gap-1">
              <button disabled={busy} className="btn-secondary btn-sm" onClick={() => removeRows(g.slice(1), "keep first")}>Keep first</button>
              <button disabled={busy} className="btn-secondary btn-sm" onClick={() => removeRows(g.slice(0, -1), "keep last")}>Keep last</button>
              {g.map((r) => <button key={r} disabled={busy} className="btn-ghost btn-sm text-red-700" title="Manual selection" onClick={() => removeRows([r], `row #${r}`)}>Remove #{r}</button>)}
            </span>
          </div>
        ))}
      </section>
      <section className="space-y-3">
        <h3>Duplicate identifiers</h3>
        {D.identifier.length === 0 ? <p className="text-sm text-slate-500">No duplicate values in identifier columns (mark columns as “Identifier” in Step 1).</p> : D.identifier.map((idc: any) => (
          <div key={idc.column} className="space-y-2">
            <div className="flex flex-wrap items-center gap-2"><span className="font-medium">{idc.column}</span><span className="text-sm text-slate-500">{idc.n_groups} repeated value(s)</span>
              {["first", "last"].map((k) => <button key={k} disabled={busy} className="btn-secondary btn-sm" onClick={() => ask({ title: "Remove duplicate IDs", danger: true, label: "Remove", message: `For every repeated ${idc.column}, keep the ${k} row and remove the others?`, fn: () => act("remove_duplicates", { scope: "column", column: idc.column, keep: k }, "Duplicate identifiers removed.") })}>Keep {k} (all)</button>)}</div>
            {idc.value_groups.map((g: any) => (
              <div key={g.value} className="card flex flex-wrap items-center gap-2 p-2 text-sm">
                <span className="font-mono">{g.value}</span>{g.rids.map((r: number) => <span key={r} className="badge bg-slate-100">#{r}</span>)}
                <span className="ml-auto flex gap-1">{g.rids.map((r: number) => <button key={r} disabled={busy} className="btn-ghost btn-sm text-red-700" onClick={() => removeRows([r], `row #${r}`)}>Remove #{r}</button>)}</span>
              </div>
            ))}
          </div>
        ))}
      </section>
    </div>
  );
}

/* ------------------------------------------------------------------ E */
function Structure({ rep, act, mutate, ask, busy, base }: any) {
  const E = rep.E_structural;
  const [edits, setEdits] = useState<Record<string, string>>({});
  const newName = (c: string) => edits[c] ?? E.header_mapping[c];
  const changed = Object.keys(E.header_mapping).filter((c) => newName(c) && newName(c) !== c);
  return (
    <div className="space-y-8 pt-4">
      <section className="space-y-3">
        <h3>Values that do not match the column type</h3>
        {E.type_mismatches.length === 0 ? <p className="text-sm text-slate-500">Every column’s values match its assigned type.</p> : E.type_mismatches.map((t: any) => (
          <div key={t.column} className="space-y-1">
            <div className="flex flex-wrap items-center gap-2"><h3 className="text-red-700">{t.column} ({t.type}): {t.n} invalid value(s)</h3>
              <button disabled={busy} className="btn-secondary btn-sm" onClick={() => ask({ title: "Set invalid values to missing", label: "Set to missing", message: `Set all ${t.n} non-${t.type} entries in ${t.column} to missing?`, fn: () => act("coerce_numeric", { column: t.column }, "Invalid values set to missing.") })} style={{ display: t.type === "numeric" ? undefined : "none" }}>Set all to missing</button></div>
            <FlaggedList busy={busy} items={t.items} total={t.n} columns={["Value"]} renderCells={(i) => [<code key="c">{i.value}</code>]}
              onEdit={(rid, value) => act("edit_value", { column: t.column, edits: [{ rid, value }] }, "Value edited.")}
              onExclude={(r) => { if (r === "all") { return ask({ title: "Remove rows", danger: true, label: "Remove", message: `Remove the ${t.items.length} listed rows?`, fn: () => act("exclude_rows", { row_ids: t.items.map((i: any) => i.rid), reason: "invalid" }, "Rows removed.") }); } return act("exclude_rows", { row_ids: r, reason: "invalid" }, "Row removed."); }} />
          </div>
        ))}
        <p className="text-xs text-slate-500">If a column is really categorical, change its type in Step 1 instead.</p>
      </section>
      <section className="space-y-3">
        <h3>Column header clean-up (before → after)</h3>
        {Object.keys(E.header_mapping).length === 0 ? <p className="text-sm text-slate-500">Headers are already clean.</p> : (
          <>
            <div className="overflow-x-auto rounded-lg border border-slate-200"><table className="min-w-full"><thead><tr><th className="th">Before</th><th className="th">After (editable)</th></tr></thead>
              <tbody>{Object.keys(E.header_mapping).map((c) => <tr key={c}><td className="td font-mono text-xs">{JSON.stringify(c)}</td><td className="td"><input className="input py-1" value={newName(c)} onChange={(e) => setEdits({ ...edits, [c]: e.target.value })} /></td></tr>)}</tbody></table></div>
            <button disabled={busy || !changed.length} className="btn-primary btn-sm" onClick={() => act("rename_columns", { mapping: Object.fromEntries(changed.map((c) => [c, newName(c)])) }, "Headers renamed.")}>Confirm & apply header changes</button>
          </>
        )}
      </section>
    </div>
  );
}

/* ------------------------------------------------------------------ F */
function Outliers({ rep, decide, ask, busy }: any) {
  const F = rep.F_outliers;
  const cols = Object.keys(F);
  const rm = (col: string, r: any) => ask({ title: "Remove outlier rows", danger: true, label: "Remove rows", message: `Remove ${r === "all" ? "all flagged outlier rows" : r.length + " row(s)"} for ${col}?`, fn: () => decide({ kind: "outlier", decision: "exclude", column: col, row_ids: r }, "Rows removed.") });
  return (
    <div className="space-y-6 pt-4">
      <p className="text-sm text-slate-500">IQR method: values below Q1 − 1.5×IQR or above Q3 + 1.5×IQR. Nothing is removed automatically.</p>
      {cols.length === 0 && <Empty>No outliers detected (or all have been handled).</Empty>}
      {cols.map((c) => (
        <div key={c} className="space-y-1">
          <h3>{c} <span className="font-normal text-slate-500">— Q1 {num(F[c].q1)}, Q3 {num(F[c].q3)}, IQR {num(F[c].iqr)}; fences [{num(F[c].lower)}, {num(F[c].upper)}]</span></h3>
          <FlaggedList busy={busy} items={F[c].items} total={F[c].n} keepLabel="Keep" columns={["Value", "Side"]} renderCells={(i) => [<b key="v">{num(i.value)}</b>, i.side]}
            onKeep={(r) => decide({ kind: "outlier", decision: "keep", column: c, row_ids: r }, "Outliers kept (marked reviewed).")}
            onExclude={(r) => rm(c, r)}
            onEdit={(rid, value) => decide({ kind: "outlier", decision: "edit", column: c, row_ids: [rid], edits: [{ rid, value }] }, "Value edited.")} />
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ G */
function Derived({ rep, act, busy, base, numericCols }: any) {
  const [name, setName] = useState("");
  const [formula, setFormula] = useState("");
  const [prev, setPrev] = useState<any>(null);
  const [perr, setPerr] = useState("");
  async function preview() {
    setPerr(""); setPrev(null);
    try { setPrev(await api(`${base}/formula/preview`, { body: { formula } })); } catch (e: any) { setPerr(e.message); }
  }
  return (
    <div className="space-y-6 pt-4">
      <div className="card space-y-3 p-4">
        <h3>New derived column</h3>
        <div className="grid gap-3 md:grid-cols-[200px_1fr]">
          <Field label="New column name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="BMI" /></Field>
          <Field label="Formula" hint="Use + − * / ^ ( ), functions sqrt, log, log10, exp, abs, round, and column names (use [Column name] if it has spaces)."><input className="input font-mono" value={formula} onChange={(e) => setFormula(e.target.value)} placeholder="Weight / (Height/100)^2" /></Field>
        </div>
        <div className="flex flex-wrap items-center gap-1.5 text-xs"><span className="text-slate-500">Insert column:</span>
          {numericCols.map((c: string) => <button key={c} className="rounded border border-slate-200 px-1.5 py-0.5 hover:bg-slate-100" onClick={() => setFormula((f) => `${f}${/^[A-Za-z_]\w*$/.test(c) ? c : `[${c}]`}`)}>{c}</button>)}</div>
        {perr && <Alert>{perr}</Alert>}
        {prev && <Alert kind="success">Valid formula. Computes for {prev.valid} of {prev.total} rows. Sample: {prev.sample.map((s: any) => `#${s.rid} → ${num(s.value)}`).join(" · ")}</Alert>}
        <div className="flex gap-2">
          <button className="btn-secondary" disabled={!formula.trim()} onClick={preview}>Preview</button>
          <button className="btn-primary" disabled={busy || !name.trim() || !formula.trim()} onClick={async () => { await act("derive_column", { name: name.trim(), formula: formula.trim() }, `Derived column ${name} created.`); setName(""); setFormula(""); setPrev(null); }}>Create / recompute column</button>
        </div>
        <p className="text-xs text-slate-500">If a column with this name already exists, its manually entered values are compared with the recalculated ones and large differences are flagged below.</p>
      </div>
      {rep.G_derived.length === 0 ? <p className="text-sm text-slate-500">No derived columns yet.</p> : rep.G_derived.map((d: any) => (
        <div key={d.action_id} className="card space-y-2 p-3">
          <div className="text-sm"><b>{d.name}</b> = <code>{d.formula}</code></div>
          {d.n_flagged > 0 ? (<><p className="text-sm text-amber-800">{d.n_flagged} row(s) where the existing value differs from the recalculated value:</p>
            <DataTable columns={["Row", "Existing value", "Recalculated"]} rows={d.flagged.map((f: any) => [`#${f.rid}`, num(f.existing), num(f.computed)])} numericCols={[1, 2]} dense pageSize={10} /></>) : <p className="text-xs text-emerald-700">No conflicting values.</p>}
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ Summary */
function Summary({ rep, actions, mutate, ask, busy, base, tick, projectId }: any) {
  const [done, setDone] = useState<any>(null);
  const s = rep.summary;
  const stats = [["Rows removed", s.rows_removed], ["Values imputed", s.values_imputed], ["Category labels merged", s.labels_merged], ["Outliers flagged & handled", s.outliers_handled], ["Values edited", s.values_edited], ["Values set to missing", s.values_set_missing]];
  return (
    <div className="space-y-6 pt-4">
      <div className="card p-4">
        <h3 className="mb-2">Cleaning summary</h3>
        <p className="mb-3 text-lg font-semibold text-slate-900">{s.text}</p>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">{stats.map(([l, v]) => <div key={l as string} className="rounded-lg bg-slate-50 p-3"><div className="text-[11px] uppercase tracking-wide text-slate-500">{l}</div><div className="text-xl font-semibold">{v}</div></div>)}</div>
        <p className="mt-3 text-sm text-slate-600">Rows: <b>{rep.raw_rows}</b> original → <b>{rep.n_rows}</b> after cleaning · Columns: <b>{rep.n_cols}</b></p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button disabled={busy} className="btn-primary" onClick={() => ask({ title: "Lock in the cleaned dataset", label: "Finalize cleaning", message: <>This saves a snapshot of the cleaned data ({s.text}). The original upload stays untouched. Any analysis already run on an older snapshot will be flagged as “needs re-run”.</>, fn: async () => { await mutate(async () => setDone(await api(`${base}/finalize`, { method: "POST" })), "Cleaned dataset locked in."); } })}>
          {rep.finalized && !rep.dirty ? "Re-lock cleaned dataset" : "Finalize cleaning →"}</button>
        <button disabled={busy || !actions.length} className="btn-secondary" onClick={() => mutate(() => api(`${base}/actions/last`, { method: "DELETE" }), "Last action undone.")}>Undo last action</button>
        <button disabled={busy || !actions.length} className="btn-secondary text-red-700" onClick={() => ask({ title: "Revert to the original upload", danger: true, label: "Revert everything", message: "All cleaning decisions are discarded and the working dataset returns to the original upload. The finalized snapshot (if any) is kept until you finalize again.", fn: () => mutate(() => api(`${base}/actions`, { method: "DELETE" }), "Reverted to the original upload.") })}>Revert to original</button>
        {rep.finalized && !rep.dirty && <Link className="btn-secondary" href={`/projects/${projectId}/descriptive`}>Continue to descriptive analysis →</Link>}
      </div>
      <div>
        <h3 className="mb-2">Cleaning history (audit log)</h3>
        {actions.length === 0 ? <p className="text-sm text-slate-500">No actions yet — the working dataset equals the original upload.</p> :
          <DataTable columns={["#", "When", "Action"]} rows={actions.map((a: any) => [a.seq, fmtDateTime(a.created_at), a.summary])} pageSize={10} />}
      </div>
      <div><h3 className="mb-2">Working dataset (after your decisions)</h3><ServerTable projectId={projectId} source="draft" pageSize={15} refreshKey={tick} /></div>
    </div>
  );
}
