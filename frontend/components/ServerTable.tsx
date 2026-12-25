"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Spinner } from "./ui";

/** Server-side sorted/paginated view of a project's dataset (raw | draft | cleaned). */
export default function ServerTable({ projectId, source, pageSize = 20, refreshKey = 0, highlight = {} }: { projectId: number; source: "raw" | "draft" | "cleaned"; pageSize?: number; refreshKey?: any; highlight?: Record<number, string> }) {
  const [data, setData] = useState<any>(null);
  const [offset, setOffset] = useState(0);
  const [sort, setSort] = useState<string | null>(null);
  const [dir, setDir] = useState<"asc" | "desc">("asc");
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const q = new URLSearchParams({ source, offset: String(offset), limit: String(pageSize), dir });
      if (sort) q.set("sort", sort);
      setData(await api(`/projects/${projectId}/dataset/rows?${q}`));
      setErr("");
    } catch (e: any) { setErr(e.message); } finally { setLoading(false); }
  }, [projectId, source, offset, pageSize, sort, dir]);
  useEffect(() => { load(); }, [load, refreshKey]);
  if (err) return <p className="text-sm text-red-600">{err}</p>;
  if (!data) return <Spinner label="Loading data…" />;
  const pages = Math.max(1, Math.ceil(data.total / pageSize));
  const page = Math.floor(offset / pageSize);
  return (
    <div>
      <div className="relative overflow-x-auto rounded-lg border border-slate-200">
        {loading && <div className="absolute right-2 top-2"><Spinner /></div>}
        <table className="min-w-full">
          <thead>
            <tr>
              <th className="th w-14">#</th>
              {data.columns.map((c: string) => (
                <th key={c} className="th cursor-pointer select-none" onClick={() => { if (sort === c) setDir(dir === "asc" ? "desc" : "asc"); else { setSort(c); setDir("asc"); } setOffset(0); }}>
                  {c}{sort === c ? (dir === "asc" ? " ▲" : " ▼") : ""}
                  <div className="font-normal normal-case text-[10px] text-slate-400">{data.types[c]}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((r: any) => (
              <tr key={r._rid} className={highlight[r._rid] || "hover:bg-slate-50"}>
                <td className="td text-xs text-slate-400">{r._rid}</td>
                {data.columns.map((c: string) => <td key={c} className="td whitespace-nowrap">{r[c] === null ? <span className="text-slate-300">missing</span> : String(r[c])}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
        <span>{data.total.toLocaleString()} rows · page {page + 1} of {pages}</span>
        <div className="flex gap-1">
          <button className="btn-secondary btn-sm" disabled={page === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>Previous</button>
          <button className="btn-secondary btn-sm" disabled={page >= pages - 1} onClick={() => setOffset(offset + pageSize)}>Next</button>
        </div>
      </div>
    </div>
  );
}
