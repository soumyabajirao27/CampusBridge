import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  HeartHandshake,
  HelpCircle,
  LogOut,
  PhoneCall,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import { api } from "../api/client";
import { v2Api } from "../api/v2";

const STUDENT_STAGES = [
  { key: "received", label: "Received" },
  { key: "assigned", label: "Matched" },
  { key: "in_progress", label: "Someone's been in touch" },
  { key: "resolved", label: "How did it go?" },
];

export default function GetSupportPage() {
  const [step, setStep] = useState(1);
  const [friendMode, setFriendMode] = useState(false);
  const [message, setMessage] = useState("");
  const [lang, setLang] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [analysis, setAnalysis] = useState(null);
  const [editedSummary, setEditedSummary] = useState("");
  const [consentedIds, setConsentedIds] = useState([]);
  const [followUpAnswers, setFollowUpAnswers] = useState({});
  const [createdCase, setCreatedCase] = useState(null);
  const [checkInDone, setCheckInDone] = useState("");
  const [callbackRequested, setCallbackRequested] = useState(false);
  const [supportServices, setSupportServices] = useState([]);
  const [showMap, setShowMap] = useState(false);

  useEffect(() => {
    v2Api.supportMap().then(setSupportServices).catch(() => {});
  }, []);

  const handleQuickExit = () => {
    window.location.replace("https://www.google.com");
  };

  const handleAnalyze = async (e) => {
    e.preventDefault();
    if (!message.trim()) return;
    setLoading(true);
    setError("");
    try {
      const res = await v2Api.analyzeTriage(message, lang || null);
      setAnalysis(res);
      setEditedSummary(res.summary_for_student || message);
      setConsentedIds((res.routes || []).map((r) => r.service_id));
      if (res.safety?.level === "imminent") {
        setStep(99); // Crisis panel
      } else {
        setStep(3);
      }
    } catch (err) {
      setError(err.message || "Could not analyze message.");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmitCase = async () => {
    setLoading(true);
    setError("");
    try {
      const primarySlug = analysis?.routes?.[0]?.service_slug || "administration";
      const slugMap = {
        scholarship: "scholarships",
        accounts: "fees",
        counselling: "mental_health",
        safety_conduct: "safety_conduct",
        exam_cell: "exam",
        student_welfare: "administration",
      };
      const catSlug = slugMap[primarySlug] || primarySlug;
      const extraFollowUps = Object.entries(followUpAnswers)
        .filter(([, v]) => v?.trim())
        .map(([q, v]) => `${q}: ${v}`)
        .join(" | ");

      const created = await api.createQuery({
        title: editedSummary.slice(0, 120) || "Student Support Request",
        description: extraFollowUps ? `${editedSummary}\n\nDetails: ${extraFollowUps}` : editedSummary,
        category_slug: catSlug,
        is_anonymous: true,
      });
      setCreatedCase(created);
      setStep(5);
    } catch (err) {
      setError(err.message || "Failed to submit request.");
    } finally {
      setLoading(false);
    }
  };

  const handleCheckIn = async (outcome) => {
    if (!createdCase) return;
    setLoading(true);
    try {
      const res = await v2Api.submitCheckIn(createdCase.id, outcome, "");
      setCreatedCase({ ...createdCase, status: res.status });
      setCheckInDone(outcome);
    } catch (err) {
      setError(err.message || "Could not submit check-in.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
        <div>
          <h1 className="text-xl font-bold text-slate-900 flex items-center gap-2">
            <HeartHandshake className="w-6 h-6 text-indigo-600" />
            Get Support
          </h1>
          <p className="text-sm text-slate-600">
            Tell us what is happening once. We will match you to the right support.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setFriendMode(!friendMode)}
            className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 flex items-center gap-1.5"
          >
            <Users className="w-3.5 h-3.5" />
            {friendMode ? "Back to my request" : "I'm worried about a friend"}
          </button>
          <button
            type="button"
            onClick={handleQuickExit}
            aria-label="Quick Exit to neutral page"
            className="px-3 py-1.5 text-xs font-semibold rounded-lg bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100 flex items-center gap-1.5"
          >
            <LogOut className="w-3.5 h-3.5" />
            Quick Exit
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-sm">
          {error}
        </div>
      )}

      {friendMode ? (
        <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900">Worried about a friend?</h2>
          <p className="text-sm text-slate-700">
            You do not need to create a complaint record about your friend. Here is how to help safely:
          </p>
          <ul className="list-disc pl-5 text-sm text-slate-700 space-y-1.5">
            <li>Listen without judgment and let them know they are not alone.</li>
            <li>If they are in immediate danger, stay with them or call a 24/7 helpline together.</li>
            <li>Tele-MANAS (24/7, free, 20 languages): <strong>14416</strong> or <strong>1-800-891-4416</strong>.</li>
            <li>Campus 24/7 Crisis Line (Demo): <strong>Ext. 4444</strong>.</li>
            <li>National Anti-Ragging Helpline: <strong>1800-180-5522</strong>.</li>
          </ul>
        </div>
      ) : (
        <>
          {step === 1 && (
            <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4 shadow-sm">
              <div className="flex items-start gap-3">
                <ShieldCheck className="w-6 h-6 text-emerald-600 shrink-0 mt-0.5" />
                <div>
                  <h2 className="text-lg font-semibold text-slate-900">Your privacy comes first</h2>
                  <p className="text-sm text-slate-600 mt-1">
                    Only the summary you approve is shared with the service you choose. If there is an
                    immediate risk to life, our safety screen connects you directly to trained counsellors.
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => setStep(2)}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700"
                >
                  Continue <ArrowRight className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setShowMap(!showMap)}
                  className="text-xs font-medium text-indigo-700 hover:underline"
                >
                  {showMap ? "Hide Campus Support Map" : `Browse all ${supportServices.length || 12} Campus Services`}
                </button>
              </div>
              {showMap && supportServices.length > 0 && (
                <div className="grid sm:grid-cols-2 gap-2.5 pt-2 border-t border-slate-100">
                  {supportServices.map((s) => (
                    <div key={s.id} className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-0.5">
                      <div className="font-semibold text-slate-900">{s.name}</div>
                      <div className="text-slate-600">{s.who_it_is_for}</div>
                      <div className="text-slate-500">{s.hours} · Wait: {s.current_wait_days}d</div>
                      <div className="text-indigo-700">{s.contact_channel}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {step === 2 && (
            <form onSubmit={handleAnalyze} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4 shadow-sm">
              <div className="flex items-center justify-between">
                <label htmlFor="support-message" className="text-base font-semibold text-slate-900">
                  Tell us what is going on
                </label>
                <select
                  aria-label="Preferred language"
                  value={lang}
                  onChange={(e) => setLang(e.target.value)}
                  className="text-xs border border-slate-200 rounded-lg px-2.5 py-1.5 text-slate-700"
                >
                  <option value="">Auto-detect language</option>
                  <option value="en">English</option>
                  <option value="hinglish">Hinglish</option>
                  <option value="hi">Hindi</option>
                  <option value="tenglish">Tenglish</option>
                  <option value="te">Telugu</option>
                </select>
              </div>
              <textarea
                id="support-message"
                rows={4}
                required
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Write in your own words (English, Hindi, Hinglish, Telugu)..."
                className="w-full rounded-xl border border-slate-300 p-3 text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              />
              <div className="flex items-center justify-between">
                <span className="text-xs text-slate-500">Rules engine (offline demo mode)</span>
                <button
                  type="submit"
                  disabled={loading}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 disabled:opacity-60"
                >
                  <Sparkles className="w-4 h-4" />
                  {loading ? "Checking..." : "Find the right support"}
                </button>
              </div>
            </form>
          )}

          {step === 99 && analysis && (
            <div className="bg-rose-50 border border-rose-200 rounded-2xl p-6 space-y-4 shadow-sm">
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-6 h-6 text-rose-700 shrink-0 mt-0.5" />
                <div>
                  <h2 className="text-lg font-bold text-rose-900">You do not have to carry this alone</h2>
                  <p className="text-sm text-rose-800 mt-1">
                    Trained people are available right now. Please reach out to one of these verified contacts:
                  </p>
                </div>
              </div>
              <div className="grid sm:grid-cols-2 gap-3">
                {(analysis.crisis_contacts || []).map((c, idx) => (
                  <div key={idx} className="bg-white border border-rose-200 rounded-xl p-3.5">
                    <div className="text-sm font-semibold text-slate-900">{c.name}</div>
                    <div className="text-base font-bold text-rose-700 mt-0.5">{c.phone}</div>
                    {c.alt_phone && <div className="text-xs text-slate-600">{c.alt_phone}</div>}
                  </div>
                ))}
              </div>
              <button
                type="button"
                onClick={() => setCallbackRequested(true)}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-rose-700 text-white text-sm font-medium hover:bg-rose-800"
              >
                <PhoneCall className="w-4 h-4" />
                {callbackRequested ? "Callback requested — Counsellor notified" : "Request a callback today"}
              </button>
            </div>
          )}

          {step === 3 && analysis && (
            <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-5 shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-slate-900">Here is what we understood</h2>
                <span className="text-xs px-2.5 py-1 rounded-full bg-slate-100 text-slate-700">
                  {analysis.engine_label}
                </span>
              </div>

              <div className="space-y-2">
                <label htmlFor="edit-summary" className="text-xs font-medium text-slate-600">
                  Review &amp; edit the summary before sharing (Tell-it-once):
                </label>
                <textarea
                  id="edit-summary"
                  rows={3}
                  value={editedSummary}
                  onChange={(e) => setEditedSummary(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 p-3 text-sm"
                />
              </div>

              {(analysis.follow_up_questions || []).length > 0 && (
                <div className="space-y-2.5 bg-slate-50 p-4 rounded-xl">
                  <div className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
                    <HelpCircle className="w-3.5 h-3.5" /> Optional follow-up questions (you can skip)
                  </div>
                  {analysis.follow_up_questions.map((q, i) => (
                    <div key={i} className="space-y-1">
                      <label className="text-xs text-slate-700">{q}</label>
                      <input
                        type="text"
                        value={followUpAnswers[q] || ""}
                        onChange={(e) => setFollowUpAnswers({ ...followUpAnswers, [q]: e.target.value })}
                        placeholder="Optional answer..."
                        className="w-full rounded-lg border border-slate-200 px-3 py-1.5 text-sm bg-white"
                      />
                    </div>
                  ))}
                </div>
              )}

              <div className="space-y-2.5">
                <div className="text-sm font-semibold text-slate-900">Recommended support routes</div>
                {(analysis.routes || []).map((r) => (
                  <label
                    key={r.service_id}
                    className="flex items-start gap-3 p-3.5 rounded-xl border border-slate-200 hover:bg-slate-50 cursor-pointer"
                  >
                    <input
                      type="checkbox"
                      checked={consentedIds.includes(r.service_id)}
                      onChange={(e) => {
                        if (e.target.checked) setConsentedIds([...consentedIds, r.service_id]);
                        else setConsentedIds(consentedIds.filter((id) => id !== r.service_id));
                      }}
                      className="mt-1"
                    />
                    <div className="flex-1">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">{r.service_name}</span>
                        <span className="text-xs px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 capitalize">
                          {r.role}
                        </span>
                      </div>
                      <p className="text-xs text-slate-600 mt-0.5">{r.reason_plain}</p>
                      <p className="text-xs text-slate-500 mt-1">Contact: {r.contact_channel}</p>
                    </div>
                  </label>
                ))}
              </div>

              {(analysis.while_you_wait || []).length > 0 && (
                <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 space-y-1.5">
                  <div className="text-xs font-semibold text-amber-900">While you wait (verified campus options):</div>
                  <ul className="list-disc pl-5 text-xs text-amber-900 space-y-1">
                    {analysis.while_you_wait.map((opt, idx) => (
                      <li key={idx}>{opt}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="flex items-center justify-between pt-2">
                <div className="text-xs text-slate-600 flex items-center gap-1.5">
                  <Clock className="w-4 h-4 text-indigo-600" />
                  First contact promise: <strong>{analysis.first_contact_promise}</strong>
                </div>
                <button
                  type="button"
                  disabled={loading || consentedIds.length === 0}
                  onClick={handleSubmitCase}
                  className="px-5 py-2.5 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
                >
                  {loading ? "Sending..." : "Approve & Send"}
                </button>
              </div>
            </div>
          )}

          {step === 5 && createdCase && (
            <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-5 shadow-sm">
              <div className="flex items-center gap-2.5 text-emerald-700">
                <CheckCircle2 className="w-6 h-6" />
                <h2 className="text-lg font-semibold">Request sent ({createdCase.ticket_code})</h2>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {STUDENT_STAGES.map((st, idx) => {
                  const active = createdCase.status === st.key || (idx === 0 && createdCase.status === "received");
                  return (
                    <div
                      key={st.key}
                      className={`p-3 rounded-xl border text-center text-xs font-medium ${
                        active ? "bg-indigo-50 border-indigo-300 text-indigo-900" : "bg-slate-50 border-slate-200 text-slate-500"
                      }`}
                    >
                      {idx + 1}. {st.label}
                    </div>
                  );
                })}
              </div>

              <div className="border-t border-slate-200 pt-4 space-y-2">
                <div className="text-sm font-medium text-slate-900">
                  Check-in (Demo fast-forward): Did you get the help you needed?
                </div>
                {checkInDone ? (
                  <p className="text-xs text-emerald-700 font-medium">
                    Thank you! Check-in recorded ({checkInDone}).
                  </p>
                ) : (
                  <div className="flex gap-2">
                    {["yes", "partly", "no"].map((opt) => (
                      <button
                        key={opt}
                        type="button"
                        onClick={() => handleCheckIn(opt)}
                        className="px-4 py-1.5 rounded-lg border border-slate-300 text-xs font-medium capitalize hover:bg-slate-50"
                      >
                        {opt}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
