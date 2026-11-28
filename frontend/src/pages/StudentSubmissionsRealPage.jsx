import { useEffect, useState } from 'react';

import OriginalityFlag from '../components/OriginalityFlag';
import StatusBadge from '../components/StatusBadge';
import {
  formatDate,
  formatEvaluationMessage,
  getOriginalityFlagMessage,
  getSubmissionDisplayTitle,
  getSubmissionSourceLabel,
} from '../lib/format';

export default function StudentSubmissionsRealPage({ submissions, onNavigate, onDelete, onEvaluate, onRefresh, onDownloadReport }) {
  const [pendingDeleteId, setPendingDeleteId] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [evaluatingId, setEvaluatingId] = useState(null);
  const [downloadingId, setDownloadingId] = useState(null);
  const [downloadError, setDownloadError] = useState('');

  useEffect(() => {
    if (!submissions.some((submission) => submission.evaluation_status === 'evaluating')) {
      return undefined;
    }

    const timer = window.setInterval(() => {
      onRefresh();
    }, 4000);

    return () => window.clearInterval(timer);
  }, [submissions, onRefresh]);

  async function confirmDelete() {
    if (!pendingDeleteId) return;
    setDeleting(true);
    try {
      await onDelete(pendingDeleteId);
      setPendingDeleteId(null);
    } finally {
      setDeleting(false);
    }
  }

  async function handleEvaluate(submissionId) {
    setEvaluatingId(submissionId);
    try {
      await onEvaluate(submissionId);
    } finally {
      setEvaluatingId(null);
    }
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

  function getDisplayTime(submission) {
    return submission.evaluation_updated_at || submission.created_at;
  }

  function getSubmissionReportPreview(submission) {
    if (submission.evaluation_originality_flagged) {
      return getOriginalityFlagMessage(submission);
    }

    if (submission.evaluation_status === 'completed') {
      return submission.evaluation_final_feedback || (
        submission.evaluation_overall_score != null
          ? `Score: ${submission.evaluation_overall_score}`
          : 'Evaluation completed'
      );
    }

    if (submission.evaluation_status === 'failed') {
      return formatEvaluationMessage(submission.evaluation_failure_reason) || 'Evaluation failed';
    }

    if (submission.evaluation_status === 'evaluating') {
      return 'Evaluation in progress...';
    }

    return 'Waiting to start evaluation';
  }

  return (
    <>
      {downloadError ? (
        <div className="mb-5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{downloadError}</div>
      ) : null}
      <div className="rounded-[24px] bg-white shadow-soft">
        <div className="overflow-x-auto">
          <table className="w-full border-separate border-spacing-0 text-left">
            <thead className="sticky top-0 z-10 bg-white">
              <tr className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">
                <th className="border-b border-slate-200 bg-white px-6 py-4">Title</th>
                <th className="border-b border-slate-200 bg-white px-6 py-4">Source</th>
                <th className="border-b border-slate-200 bg-white px-6 py-4">Evaluation</th>
                <th className="border-b border-slate-200 bg-white px-6 py-4">Report</th>
                <th className="border-b border-slate-200 bg-white px-6 py-4">Latest update</th>
                <th className="border-b border-slate-200 bg-white px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {submissions.length ? (
                submissions.map((submission) => (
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
                    </td>
                    <td className="px-6 py-5 text-sm text-slate-600">{getSubmissionSourceLabel(submission)}</td>
                    <td className="px-6 py-5">
                      <StatusBadge status={submission.evaluation_status} />
                    </td>
                    <td className="px-6 py-5 text-sm text-slate-600">
                      {submission.evaluation_originality_flagged ? (
                        <div className="flex items-start gap-2 font-medium text-rose-700">
                          <OriginalityFlag compact />
                          <p className="line-clamp-4 max-w-md overflow-hidden text-ellipsis">
                            {getSubmissionReportPreview(submission)}
                          </p>
                        </div>
                      ) : (
                        <div className="max-w-md">
                          <p className="line-clamp-4 overflow-hidden text-ellipsis leading-6">
                            {getSubmissionReportPreview(submission)}
                          </p>
                        </div>
                      )}
                    </td>
                    <td className="px-6 py-5 text-sm text-slate-500">{formatDate(getDisplayTime(submission))}</td>
                    <td className="px-6 py-5 text-right">
                      <div className="flex justify-end gap-3">
                        <button
                          type="button"
                          onClick={() => onNavigate(`/student/submissions/${submission.id}`)}
                          className="rounded-xl border border-primary/20 px-4 py-2 text-sm font-semibold text-primary transition hover:bg-primary/5"
                        >
                          View detail
                        </button>
                        {submission.evaluation_status === 'completed' ? (
                          <button
                            type="button"
                            onClick={() => handleDownloadReport(submission.id)}
                            disabled={downloadingId === submission.id}
                            className="rounded-xl border border-primary/20 px-4 py-2 text-sm font-semibold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            {downloadingId === submission.id ? 'Preparing...' : 'PDF'}
                          </button>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => handleEvaluate(submission.id)}
                          disabled={evaluatingId === submission.id || submission.evaluation_status === 'evaluating' || submission.is_approved}
                          title={submission.is_approved ? 'Approved submissions cannot be evaluated again' : undefined}
                          className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          {submission.evaluation_status === 'evaluating'
                            ? 'Evaluating...'
                            : evaluatingId === submission.id
                              ? 'Starting...'
                              : 'Run evaluation again'}
                        </button>
                        <button
                          type="button"
                          onClick={() => setPendingDeleteId(submission.id)}
                          disabled={submission.is_approved}
                          title={submission.is_approved ? 'Approved submissions cannot be deleted' : undefined}
                          className="rounded-xl border border-rose-200 px-4 py-2 text-sm font-semibold text-rose-700 transition hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan="6" className="px-6 py-12 text-center text-sm text-slate-500">
                    No submissions found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {pendingDeleteId ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/25 px-4">
          <div className="w-full max-w-md rounded-[24px] bg-white p-6 shadow-soft">
            <h3 className="text-xl font-bold text-ink">Delete submission?</h3>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              This will remove the submission and its evaluation data. This action cannot be undone.
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setPendingDeleteId(null)}
                className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDelete}
                disabled={deleting}
                className="rounded-xl border border-rose-200 px-4 py-2 text-sm font-semibold text-rose-700 transition hover:bg-rose-50 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {deleting ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
