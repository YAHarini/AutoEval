import { useEffect, useMemo, useState } from 'react';
import OriginalityFlag from '../components/OriginalityFlag';
import StatusBadge from '../components/StatusBadge';
import { formatDate, getSubmissionDisplayTitle, scoreTone } from '../lib/format';

function StatCard({ label, value, meta }) {
  return (
    <div className="rounded-2xl bg-white p-6 shadow-soft">
      <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">{label}</div>
      <div className="mt-3 text-4xl font-bold tracking-tight text-ink">{value}</div>
      <div className="mt-2 text-sm text-slate-500">{meta}</div>
    </div>
  );
}

export default function AdminReportsRealPage({
  submissions,
  token,
  fetchLatestEvaluation,
  onApprove,
  onDownloadReport,
  onNavigate,
}) {
  const [latestBySubmission, setLatestBySubmission] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [downloadingId, setDownloadingId] = useState(null);
  const [approvingId, setApprovingId] = useState(null);
  const [downloadError, setDownloadError] = useState('');

  useEffect(() => {
    async function loadLatestEvaluations() {
      const candidates = submissions.filter((submission) => submission.evaluation_status === 'completed');
      if (!candidates.length) {
        setLatestBySubmission({});
        return;
      }

      setLoading(true);
      setError('');

      try {
        const results = await Promise.allSettled(
          candidates.map(async (submission) => {
            const latest = await fetchLatestEvaluation(submission.id, token);
            return [submission.id, latest];
          }),
        );

        const nextMap = {};
        for (const result of results) {
          if (result.status === 'fulfilled') {
            const [submissionId, latest] = result.value;
            nextMap[submissionId] = latest;
          }
        }
        setLatestBySubmission(nextMap);
      } catch (err) {
        setError(err.message || 'Failed to load report history');
      } finally {
        setLoading(false);
      }
    }

    loadLatestEvaluations();
  }, [submissions, token, fetchLatestEvaluation]);

  const reportRows = useMemo(
    () =>
      submissions
        .map((submission) => ({
          submission,
          latest: latestBySubmission[submission.id] ?? null,
        }))
        .filter((item) => item.latest),
    [submissions, latestBySubmission],
  );

  const pendingCount = submissions.filter((submission) => submission.evaluation_status === 'not_started').length;
  const evaluatingCount = submissions.filter((submission) => submission.evaluation_status === 'evaluating').length;

  async function handleDownloadReport(submissionId) {
    if (!onDownloadReport) return;
    setDownloadError('');
    setDownloadingId(submissionId);
    try {
      await onDownloadReport(submissionId);
    } catch (err) {
      setDownloadError(err.message || 'Failed to download report PDF');
    } finally {
      setDownloadingId(null);
    }
  }

  async function handleApprove(submissionId) {
    if (!onApprove) return;
    setDownloadError('');
    setApprovingId(submissionId);
    try {
      await onApprove(submissionId);
    } catch (err) {
      setDownloadError(err.message || 'Failed to approve submission');
    } finally {
      setApprovingId(null);
    }
  }

  return (
    <div className="space-y-8">
      <section className="grid gap-5 md:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Evaluated submissions" value={reportRows.length} meta="Submissions with at least one completed evaluation run" />
        <StatCard label="Not started" value={pendingCount} meta="Submitted submissions still waiting for evaluation" />
        <StatCard label="Evaluating now" value={evaluatingCount} meta="Submissions currently being processed" />
        <StatCard label="Archived reports" value={reportRows.length} meta="Available in the live report history table" />
      </section>

      <section className="rounded-[24px] bg-white shadow-soft">
        <div className="border-b border-slate-200 px-6 py-5">
          <div>
            <h2 className="text-3xl font-bold tracking-tight text-ink">Evaluation history</h2>
            <p className="mt-2 text-sm text-slate-500">
              Review completed evaluations and open past reports for each submission.
            </p>
          </div>
        </div>

        {loading ? <div className="px-6 py-5 text-sm text-slate-500">Loading latest evaluations...</div> : null}
        {error ? <div className="mx-6 mt-5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div> : null}
        {downloadError ? <div className="mx-6 mt-5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{downloadError}</div> : null}

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">
                <th className="px-6 py-4">Project / candidate</th>
                <th className="px-6 py-4">Category</th>
                <th className="px-6 py-4">Completed</th>
                <th className="px-6 py-4">Merit score</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {reportRows.length ? (
                reportRows.map(({ submission, latest }) => (
                  <tr
                    key={submission.id}
                    className={`border-b border-slate-100 transition ${
                      latest.originality_flagged || submission.evaluation_originality_flagged
                        ? 'bg-rose-50/70 hover:bg-rose-50'
                        : 'hover:bg-slate-50'
                    }`}
                  >
                    <td className="px-6 py-5">
                      <div className="flex items-center gap-2">
                        {latest.originality_flagged || submission.evaluation_originality_flagged ? <OriginalityFlag compact /> : null}
                        <div className="font-semibold text-ink">{getSubmissionDisplayTitle(submission)}</div>
                        {submission.is_approved ? (
                          <span className="rounded-full bg-emerald-100 px-2 py-1 text-[10px] font-bold uppercase tracking-[0.12em] text-emerald-700">
                            Approved
                          </span>
                        ) : null}
                      </div>
                      <div className="mt-1 text-xs text-slate-500">
                        Submission ID #{submission.id} | Created {formatDate(submission.created_at)}
                      </div>
                    </td>
                    <td className="px-6 py-5 text-sm text-slate-600">{submission.tech_stack_name || `Tech stack #${submission.tech_stack_id}`}</td>
                    <td className="px-6 py-5 text-sm text-slate-500">{formatDate(latest.created_at)}</td>
                    <td className="px-6 py-5">
                      <div className="flex items-center gap-3">
                        <div className="h-2 w-20 overflow-hidden rounded-full bg-slate-100">
                          <div
                            className={`h-full rounded-full ${
                              latest.overall_score >= 80
                                ? 'bg-emerald-700'
                                : latest.overall_score >= 60
                                  ? 'bg-amber-600'
                                  : 'bg-rose-700'
                            }`}
                            style={{ width: `${Math.max(0, Math.min(latest.overall_score ?? 0, 100))}%` }}
                          />
                        </div>
                        <span className={`text-lg font-bold ${scoreTone(latest.overall_score)}`}>
                          {latest.overall_score ?? '-'}
                        </span>
                      </div>
                    </td>
                    <td className="px-6 py-5">
                      <div className="flex items-center gap-2">
                        <StatusBadge status={latest.status} />
                        {latest.originality_flagged || submission.evaluation_originality_flagged ? <OriginalityFlag compact /> : null}
                      </div>
                    </td>
                    <td className="px-6 py-5 text-right">
                      <div className="flex justify-end gap-3">
                        {!submission.is_approved ? (
                          <button
                            type="button"
                            onClick={() => handleApprove(submission.id)}
                            disabled={approvingId === submission.id}
                            className="rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {approvingId === submission.id ? 'Approving...' : 'Approve'}
                          </button>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => handleDownloadReport(submission.id)}
                          disabled={downloadingId === submission.id}
                          className="rounded-xl border border-primary/20 px-4 py-2 text-sm font-semibold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          {downloadingId === submission.id ? 'Preparing...' : 'PDF'}
                        </button>
                        <button
                          type="button"
                          onClick={() => onNavigate(`/admin/submissions/${submission.id}`)}
                          className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
                        >
                          Open report
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan="6" className="px-6 py-12 text-center text-sm text-slate-500">
                    No completed evaluation history found yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
