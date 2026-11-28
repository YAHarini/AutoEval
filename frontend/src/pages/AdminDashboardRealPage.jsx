import { useMemo, useState } from 'react';
import OriginalityFlag from '../components/OriginalityFlag';
import StatusBadge from '../components/StatusBadge';
import {
  formatDate,
  getSubmissionDisplayTitle,
  getSubmissionReportSummary,
  getSubmissionSourceLabel,
} from '../lib/format';

function StatCard({ label, value, meta }) {
  return (
    <div className="rounded-2xl bg-white p-6 shadow-soft">
      <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">{label}</div>
      <div className="mt-3 text-4xl font-bold tracking-tight text-ink">{value}</div>
      <div className="mt-2 text-sm text-slate-500">{meta}</div>
    </div>
  );
}

export default function AdminDashboardRealPage({ submissions, onNavigate, onEvaluate, evaluatingId, onApprove, onDownloadReport }) {
  const [filters, setFilters] = useState({
    status: 'all',
    techStack: 'all',
    student: '',
  });
  const [downloadingId, setDownloadingId] = useState(null);
  const [approvingId, setApprovingId] = useState(null);
  const [downloadError, setDownloadError] = useState('');

  const submitted = submissions.filter((item) => item.evaluation_status === 'not_started').length;
  const evaluating = submissions.filter((item) => item.evaluation_status === 'evaluating').length;
  const evaluated = submissions.filter((item) => item.evaluation_status === 'completed').length;
  const failed = submissions.filter((item) => item.evaluation_status === 'failed').length;

  const categories = useMemo(
    () => Array.from(new Set(submissions.map((item) => item.tech_stack_name).filter(Boolean))).sort(),
    [submissions],
  );

  const filteredSubmissions = useMemo(() => {
    const query = filters.student.trim().toLowerCase();

    return submissions.filter((submission) => {
      const matchesStatus = filters.status === 'all' || submission.evaluation_status === filters.status;
      const matchesCategory = filters.techStack === 'all' || submission.tech_stack_name === filters.techStack;
      const studentLabel = `${submission.student_name || ''} ${submission.student_email || ''}`.toLowerCase();
      const matchesStudent = !query || studentLabel.includes(query);
      return matchesStatus && matchesCategory && matchesStudent;
    });
  }, [filters, submissions]);

  function getDisplayTime(submission) {
    return submission.evaluation_updated_at || submission.created_at;
  }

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
      <section className="grid gap-5 md:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Total submissions" value={submissions.length} meta="All student submissions in the system" />
        <StatCard label="Submitted" value={submitted} meta="Submitted submissions waiting for evaluation" />
        <StatCard label="Evaluating" value={evaluating} meta="Currently being processed for scoring and feedback" />
        <StatCard label="Evaluated" value={evaluated} meta="Completed runs available for supervisor review" />
        <StatCard label="Failed" value={failed} meta="Need supervisor follow-up or rerun" />
      </section>

      <section className="rounded-[24px] bg-white shadow-soft">
        <div className="border-b border-slate-200 px-6 py-5">
          <div>
            <h2 className="text-3xl font-bold tracking-tight text-ink">Submission and report monitor</h2>
            <p className="mt-2 text-sm text-slate-500">
              Review submissions, evaluation status, scores, and generated feedback in one place.
            </p>
          </div>
        </div>

        <div className="grid gap-4 border-b border-slate-200 px-6 py-5 md:grid-cols-3">
          <label className="block">
            <span className="mb-2 block text-xs font-bold uppercase tracking-[0.14em] text-slate-500">Status</span>
            <select
              value={filters.status}
              onChange={(event) => setFilters((current) => ({ ...current, status: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
            >
              <option value="all">All statuses</option>
              <option value="not_started">Not started</option>
              <option value="evaluating">Evaluating</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
            </select>
          </label>
          <label className="block">
            <span className="mb-2 block text-xs font-bold uppercase tracking-[0.14em] text-slate-500">Category</span>
            <select
              value={filters.techStack}
              onChange={(event) => setFilters((current) => ({ ...current, techStack: event.target.value }))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
            >
              <option value="all">All categories</option>
              {categories.map((category) => (
                <option key={category} value={category}>
                  {category}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="mb-2 block text-xs font-bold uppercase tracking-[0.14em] text-slate-500">Student</span>
            <input
              value={filters.student}
              onChange={(event) => setFilters((current) => ({ ...current, student: event.target.value }))}
              placeholder="Search by name or email"
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm outline-none transition focus:border-primary"
            />
          </label>
        </div>

        {downloadError ? (
          <div className="mx-6 mt-5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{downloadError}</div>
        ) : null}

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">
                <th className="px-6 py-4">Submission</th>
                <th className="px-6 py-4">Category</th>
                <th className="px-6 py-4">Source</th>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4">Report</th>
                <th className="px-6 py-4">Latest update</th>
                <th className="px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredSubmissions.length ? (
                filteredSubmissions.map((submission) => (
                  <tr
                    key={submission.id}
                    className={`border-b border-slate-100 transition ${
                      submission.evaluation_originality_flagged
                        ? 'bg-rose-50/70 hover:bg-rose-50'
                        : 'hover:bg-slate-50'
                    }`}
                  >
                    <td className="px-6 py-5">
                      <div className="flex items-center gap-2">
                        {submission.evaluation_originality_flagged ? <OriginalityFlag compact /> : null}
                        <div className="font-semibold text-ink">{getSubmissionDisplayTitle(submission)}</div>
                        {submission.is_approved ? (
                          <span className="rounded-full bg-emerald-100 px-2 py-1 text-[10px] font-bold uppercase tracking-[0.12em] text-emerald-700">
                            Approved
                          </span>
                        ) : null}
                      </div>
                      {submission.student_name ? (
                        <div className="mt-1 text-xs text-slate-500">{submission.student_name} | {submission.student_email}</div>
                      ) : null}
                    </td>
                    <td className="px-6 py-5 text-sm text-slate-600">{submission.tech_stack_name || '-'}</td>
                    <td className="px-6 py-5 text-sm text-slate-600">{getSubmissionSourceLabel(submission)}</td>
                    <td className="px-6 py-5">
                      <StatusBadge status={submission.evaluation_status} />
                    </td>
                    <td className="max-w-md px-6 py-5 text-sm text-slate-600">
                      <div className="flex items-start gap-2">
                        {submission.evaluation_originality_flagged ? <OriginalityFlag compact /> : null}
                        <div className="line-clamp-3">{getSubmissionReportSummary(submission)}</div>
                      </div>
                    </td>
                    <td className="px-6 py-5 text-sm text-slate-500">{formatDate(getDisplayTime(submission))}</td>
                    <td className="px-6 py-5">
                      <div className="flex justify-end gap-3">
                        <button
                          type="button"
                          onClick={() => onNavigate(`/admin/submissions/${submission.id}`)}
                          className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
                        >
                          View
                        </button>
                        {submission.evaluation_status === 'completed' ? (
                          <>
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
                          </>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => onEvaluate(submission.id)}
                          disabled={evaluatingId === submission.id || submission.evaluation_status === 'evaluating' || submission.is_approved}
                          title={submission.is_approved ? 'Approved submissions cannot be evaluated again' : undefined}
                          className="rounded-xl bg-brand-gradient px-4 py-2 text-sm font-semibold text-white transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          {submission.evaluation_status === 'evaluating' ? 'Evaluating...' : evaluatingId === submission.id ? 'Running...' : 'Re-run'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan="7" className="px-6 py-12 text-center text-sm text-slate-500">
                    No submissions match the current filters.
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
