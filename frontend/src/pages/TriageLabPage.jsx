import { useEffect, useState } from "react";
import { CheckCircle2, FlaskConical, Play, XCircle } from "lucide-react";
import { v2Api } from "../api/v2";

export default function TriageLabPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const runBench = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await v2Api.runTriageLab();
      setData(res);
    } catch (err) {
      setError(err.message || "Failed to run Triage Lab.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runBench();
  }, []);

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between bg-white border border-slate-200 rounded-2xl p-5 shadow-sm">
        <div>
          <h1 className="text-xl font-bold text-slate-900 flex items-center gap-2">
            <FlaskConical className="w-6 h-6 text-indigo-600" />
            Triage Test Bench
          </h1>
          <p className="text-sm text-slate-600">
            Live safety &amp; routing verification against the real backend API.
          </p>
        </div>
        <button
          type="button"
          onClick={runBench}
          disabled={loading}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 disabled:opacity-60"
        >
          <Play className="w-4 h-4" />
          {loading ? "Running..." : "Re-run All Tests"}
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm">
          {error}
        </div>
      )}

      {data && (
        <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-sm">
          <div className="px-5 py-3 bg-slate-50 border-b border-slate-200 text-sm font-semibold text-slate-800">
            Passed: {data.passed_count} / {data.total}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Input Message</th>
                  <th className="px-4 py-3">Expected</th>
                  <th className="px-4 py-3">Safety</th>
                  <th className="px-4 py-3">Category / Routes</th>
                  <th className="px-4 py-3">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.results.map((r, i) => (
                  <tr key={i} className="hover:bg-slate-50">
                    <td className="px-4 py-3 text-slate-900 font-medium">{r.input}</td>
                    <td className="px-4 py-3 text-slate-600">{r.expected}</td>
                    <td className="px-4 py-3 text-slate-700">{r.safety_level}</td>
                    <td className="px-4 py-3 text-slate-600">
                      {r.category} ({r.priority}) → {(r.routes || []).join(", ")}
                    </td>
                    <td className="px-4 py-3">
                      {r.passed ? (
                        <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold text-xs">
                          <CheckCircle2 className="w-4 h-4" /> PASS
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-rose-700 font-semibold text-xs">
                          <XCircle className="w-4 h-4" /> FAIL
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
