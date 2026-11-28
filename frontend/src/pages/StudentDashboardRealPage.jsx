import { formatDate, getSubmissionDisplayTitle } from '../lib/format';
import { useState } from 'react';

function StatCard({ label, value, meta }) {
  return (
    <div className="rounded-2xl bg-white p-6 shadow-soft">
      <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">{label}</div>
      <div className="mt-3 text-4xl font-bold tracking-tight text-ink">{value}</div>
      <div className="mt-2 text-sm text-slate-500">{meta}</div>
    </div>
  );
}

export default function StudentDashboardRealPage({ submissions, techStacks, onNavigate, onDownloadReport }) {
  const [downloadingId, setDownloadingId] = useState(null);
  const [downloadError, setDownloadError] = useState('');
  const savedOnly = submissions.filter((item) => item.evaluation_status === 'not_started').length;
  const evaluating = submissions.filter((item) => item.evaluation_status === 'evaluating').length;
  const evaluated = submissions.filter((item) => item.evaluation_status === 'completed').length;
  const recent = submissions.slice(0, 5);

  async function handleDownloadReport(event, submissionId) {
    event.stopPropagation();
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

  return (
    <div className="space-y-8">
      <section className="grid gap-5 md:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total submissions" value={submissions.length} meta="All your submitted projects and assignments" />
        <StatCard label="Saved only" value={savedOnly} meta="Uploaded or linked, but not yet sent for evaluation" />
        <StatCard label="Evaluating" value={evaluating} meta="Currently being processed by the agent workflow" />
        <StatCard label="Evaluated" value={evaluated} meta="Submissions with completed scores and feedback" />
        <StatCard label="Available categories" value={techStacks.length} meta="Configured streams you can submit into" />
      </section>

      <section className="rounded-[24px] bg-white p-6 shadow-soft">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-3xl font-bold tracking-tight text-ink">Recent submissions</h2>
            <p className="mt-2 text-sm text-slate-500">
              Track status changes after you submit through GitHub, SharePoint, or direct file upload.
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('/student/submit')}
            className="rounded-xl bg-brand-gradient px-4 py-3 text-sm font-bold text-white"
          >
            New submission
          </button>
        </div>

        <div className="mt-6 overflow-x-auto">
          {downloadError ? (
            <div className="mb-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{downloadError}</div>
          ) : null}
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">
                <th className="py-3 pr-4">Title</th>
                <th className="py-3 pr-4">Source</th>
                <th className="py-3 pr-4">Status</th>
                <th className="py-3 pr-4">Created</th>
                <th className="py-3 pr-4 text-right">Report</th>
              </tr>
            </thead>
            <tbody>
              {recent.length ? (
                recent.map((submission) => (
                  <tr
                    key={submission.id}
                    className="cursor-pointer border-b border-slate-100 transition hover:bg-slate-50"
                    onClick={() => onNavigate(`/student/submissions/${submission.id}`)}
                  >
                    <td className="py-4 pr-4">
                      <div className="font-semibold text-ink">{getSubmissionDisplayTitle(submission)}</div>
                    </td>
                    <td className="py-4 pr-4 text-sm capitalize text-slate-600">{submission.source_type}</td>
                    <td className="py-4 pr-4 text-sm capitalize text-slate-600">
                      {(submission.evaluation_status || 'not_started').replace(/_/g, ' ')}
                    </td>
                    <td className="py-4 pr-4 text-sm text-slate-500">{formatDate(submission.created_at)}</td>
                    <td className="py-4 pr-4 text-right">
                      {submission.evaluation_status === 'completed' ? (
                        <button
                          type="button"
                          onClick={(event) => handleDownloadReport(event, submission.id)}
                          disabled={downloadingId === submission.id}
                          className="rounded-xl border border-primary/20 px-4 py-2 text-sm font-semibold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          {downloadingId === submission.id ? 'Preparing...' : 'PDF'}
                        </button>
                      ) : (
                        <span className="text-sm text-slate-400">-</span>
                      )}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan="5" className="py-10 text-center text-sm text-slate-500">
                    No submissions yet. Start with your first project upload.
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
