import { useEffect, useState } from 'react';
import OriginalityFlag from '../components/OriginalityFlag';
import StatusBadge from '../components/StatusBadge';
import {
  formatDate,
  formatEvaluationMessage,
  getSubmissionDisplayTitle,
  scoreTone,
  titleCase,
} from '../lib/format';

function SectionCard({ title, children }) {
  return (
    <section className="rounded-[24px] bg-white p-6 shadow-soft">
      <h3 className="text-2xl font-bold tracking-tight text-ink">{title}</h3>
      <div className="mt-5">{children}</div>
    </section>
  );
}

function getEvaluationAreaLabel(name) {
  const labels = {
    code_review_agent: 'Code quality review',
    documentation_agent: 'Documentation review',
    plagiarism_agent: 'Originality review',
    ml_evaluation_agent: 'ML review',
  };
  return labels[name] || titleCase(name);
}

function splitMarkedHighlights(text) {
  const parts = [];
  const markerPattern = /\*\*(.*?)\*\*/gs;
  let cursor = 0;
  let match;

  while ((match = markerPattern.exec(text)) !== null) {
    if (match.index > cursor) {
      parts.push({ text: text.slice(cursor, match.index), highlighted: false });
    }
    if (match[1]) {
      parts.push({ text: match[1], highlighted: true });
    }
    cursor = markerPattern.lastIndex;
  }

  if (cursor < text.length) {
    parts.push({ text: text.slice(cursor), highlighted: false });
  }

  return parts.length ? parts : null;
}

function splitByHighlights(text, highlights = []) {
  const markedParts = splitMarkedHighlights(text);
  if (markedParts) return markedParts;

  const spans = highlights
    .map((highlight) => String(highlight || '').trim())
    .filter(Boolean);
  if (!spans.length) return [{ text, highlighted: false }];

  const parts = [];
  let cursor = 0;
  while (cursor < text.length) {
    const next = spans
      .map((span) => ({ span, index: text.indexOf(span, cursor) }))
      .filter((match) => match.index >= 0)
      .sort((a, b) => a.index - b.index || b.span.length - a.span.length)[0];

    if (!next) {
      parts.push({ text: text.slice(cursor), highlighted: false });
      break;
    }
    if (next.index > cursor) {
      parts.push({ text: text.slice(cursor, next.index), highlighted: false });
    }
    parts.push({ text: next.span, highlighted: true });
    cursor = next.index + next.span.length;
  }

  return parts.length ? parts : [{ text, highlighted: false }];
}

function FinalFeedbackText({ message, highlights = [] }) {
  const text = message || 'No final feedback available.';
  const parts = splitByHighlights(text, highlights);

  return (
    <p className="mt-3 whitespace-pre-wrap text-sm leading-7 text-slate-600">
      {parts.map((part, index) => part.highlighted ? (
        <span key={`${part.text}-${index}`} className="rounded-md bg-rose-100 px-1 py-0.5 font-semibold text-rose-700 ring-1 ring-rose-200">
          {part.text}
        </span>
      ) : (
        <span key={`${part.text}-${index}`}>{part.text}</span>
      ))}
    </p>
  );
}

function RubricBreakdown({ rubricBreakdown }) {
  if (!rubricBreakdown?.length) {
    return (
      <div className="rounded-xl bg-slate-50 px-4 py-4 text-sm text-slate-500">
        No criteria breakdown available for this evaluation.
      </div>
    );
  }

  return (
    <div className="overflow-x-auto rounded-[20px] border border-slate-200 bg-white">
      <table className="w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-slate-200 text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">
            <th className="px-4 py-3">Criterion</th>
            <th className="px-4 py-3">Score</th>
            <th className="px-4 py-3">Reason</th>
          </tr>
        </thead>
        <tbody>
          {rubricBreakdown.map((item, index) => (
            <tr key={`${item.criterion_name}-${index}`} className="border-b border-slate-100 align-top last:border-b-0">
              <td className="px-4 py-4 text-sm font-semibold text-ink">{item.criterion_name || '-'}</td>
              <td className="px-4 py-4 text-sm font-bold text-slate-700">
                {item.score != null && item.max_score != null ? `${item.score}/${item.max_score}` : item.score ?? '-'}
              </td>
              <td className="px-4 py-4 text-sm leading-6 text-slate-600">{item.reason || 'No reason provided.'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function SubmissionDetailRealPage({
  submissionId,
  token,
  role,
  fetchSubmission,
  fetchLatestEvaluation,
  fetchEvaluationHistory,
  downloadEvaluationReport,
  approveSubmission,
  runEvaluation,
  deleteSubmission,
  onDeleted,
}) {
  const [submission, setSubmission] = useState(null);
  const [latest, setLatest] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionError, setActionError] = useState('');
  const [actionMessage, setActionMessage] = useState('');
  const [evaluating, setEvaluating] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [approving, setApproving] = useState(false);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const isStudent = role === 'student';
  const originalityRecord = latest?.originality_flagged ? latest : submission;

  async function load() {
    setLoading(true);
    setError('');
    try {
      const [submissionData, historyData] = await Promise.all([
        fetchSubmission(submissionId, token),
        fetchEvaluationHistory(submissionId, token).catch(() => []),
      ]);
      setSubmission(submissionData);
      setHistory(historyData);

      try {
        const latestData = await fetchLatestEvaluation(submissionId, token);
        setLatest(latestData);
      } catch {
        setLatest(null);
      }
    } catch (err) {
      setError(err.message || 'Failed to load submission detail');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [submissionId]);

  useEffect(() => {
    if (latest?.status !== 'evaluating') return undefined;
    const timer = window.setInterval(() => {
      load();
    }, 4000);
    return () => window.clearInterval(timer);
  }, [latest?.status, submissionId]);

  async function handleEvaluate() {
    if (submission.is_approved) {
      setActionError('This submission has been approved by the admin and cannot be evaluated again.');
      return;
    }
    setActionError('');
    setActionMessage('');
    setEvaluating(true);
    try {
      await runEvaluation(submissionId, token);
      setActionMessage('Evaluation started. This page will refresh automatically while the agents are working.');
      await load();
    } catch (err) {
      setActionError(err.message || 'Failed to run evaluation');
    } finally {
      setEvaluating(false);
    }
  }

  async function handleDelete() {
    if (submission.is_approved) {
      setActionError('This submission has been approved by the admin and cannot be deleted.');
      return;
    }
    setShowDeleteConfirm(true);
  }

  async function confirmDelete() {
    setActionError('');
    setDeleting(true);
    try {
      await deleteSubmission(submissionId, token);
      await onDeleted();
    } catch (err) {
      setActionError(err.message || 'Failed to delete submission');
      setShowDeleteConfirm(false);
    } finally {
      setDeleting(false);
    }
  }

  async function handleDownloadReport() {
    if (!downloadEvaluationReport) return;
    setActionError('');
    setDownloading(true);
    try {
      await downloadEvaluationReport(submissionId, token);
    } catch (err) {
      setActionError(err.message || 'Failed to download report PDF');
    } finally {
      setDownloading(false);
    }
  }

  async function handleApprove() {
    if (!approveSubmission) return;
    setActionError('');
    setActionMessage('');
    setApproving(true);
    try {
      const updatedSubmission = await approveSubmission(submissionId, token);
      setSubmission(updatedSubmission);
      setActionMessage('Submission report approved. Student deletion is now disabled.');
    } catch (err) {
      setActionError(err.message || 'Failed to approve submission');
    } finally {
      setApproving(false);
    }
  }

  if (loading) {
    return <div className="rounded-[24px] bg-white p-8 shadow-soft text-sm text-slate-500">Loading submission...</div>;
  }

  if (error) {
    return <div className="rounded-[24px] bg-rose-50 p-8 text-sm text-rose-700">{error}</div>;
  }

  return (
    <div className="space-y-6">
      <section className="rounded-[24px] bg-white p-6 shadow-soft">
        <div className="flex flex-col gap-5 xl:flex-row xl:items-start xl:justify-between">
          <div>
            <div className="flex items-center gap-3">
              <StatusBadge status={submission.evaluation_status || submission.status} />
              {submission.is_approved ? (
                <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold uppercase tracking-[0.12em] text-emerald-700">
                  Approved
                </span>
              ) : null}
              {submission.evaluation_originality_flagged ? <OriginalityFlag /> : null}
              <span className="text-sm text-slate-500">Submission #{submission.id}</span>
            </div>
            <h2 className="mt-4 text-4xl font-bold tracking-tight text-ink">
              {getSubmissionDisplayTitle(submission)}
            </h2>
            <div className="mt-5 grid gap-4 md:grid-cols-3">
              <div className="rounded-xl bg-slate-50 p-4">
                <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Category</div>
                <div className="mt-2 text-sm font-semibold text-ink">{submission.tech_stack_name || '-'}</div>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Source type</div>
                <div className="mt-2 text-sm font-semibold capitalize text-ink">{submission.source_type}</div>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Latest evaluation</div>
                <div className="mt-2 text-sm font-semibold text-ink">{formatDate(submission.evaluation_updated_at || submission.created_at)}</div>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Link / file</div>
                <div className="mt-2 break-all text-sm font-semibold text-ink">
                  {submission.github_link || submission.sharepoint_link || submission.project_filenames?.join(', ') || submission.original_filename || '-'}
                </div>
                {submission.report_filenames?.length ? (
                  <div className="mt-2 text-xs text-slate-500">
                    Report files: {submission.report_filenames.join(', ')}
                  </div>
                ) : null}
              </div>
            </div>
          </div>

          <div className="min-w-[220px] space-y-3">
            {role === 'admin' ? (
              <div className="space-y-3">
                {latest?.status === 'completed' && !submission.is_approved ? (
                  <button
                    type="button"
                    onClick={handleApprove}
                    disabled={approving}
                    className="w-full rounded-xl bg-emerald-700 px-5 py-3 text-sm font-bold text-white shadow-soft transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {approving ? 'Approving...' : 'Approve report'}
                  </button>
                ) : null}
                {submission.is_approved ? (
                  <div className="rounded-xl bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-700">
                    Approved{submission.approved_by_name ? ` by ${submission.approved_by_name}` : ''}{submission.approved_at ? ` on ${formatDate(submission.approved_at)}` : ''}
                  </div>
                ) : null}
                {latest?.status === 'completed' ? (
                  <button
                    type="button"
                    onClick={handleDownloadReport}
                    disabled={downloading}
                    className="w-full rounded-xl border border-primary/20 px-5 py-3 text-sm font-semibold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {downloading ? 'Preparing PDF...' : 'Download PDF'}
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={handleEvaluate}
                  disabled={evaluating || latest?.status === 'evaluating' || submission.is_approved}
                  title={submission.is_approved ? 'Approved submissions cannot be evaluated again' : undefined}
                  className="w-full rounded-xl bg-brand-gradient px-5 py-3 text-sm font-bold text-white shadow-soft transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {evaluating || latest?.status === 'evaluating' ? 'Evaluating...' : 'Run evaluation'}
                </button>
              </div>
            ) : (
              <div className="space-y-3">
                {latest?.status === 'completed' ? (
                  <button
                    type="button"
                    onClick={handleDownloadReport}
                    disabled={downloading}
                    className="w-full rounded-xl border border-primary/20 px-5 py-3 text-sm font-semibold text-primary transition hover:bg-primary/5 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {downloading ? 'Preparing PDF...' : 'Download PDF'}
                  </button>
                ) : null}
                <button
                  type="button"
                  onClick={handleEvaluate}
                  disabled={evaluating || latest?.status === 'evaluating' || submission.is_approved}
                  className="w-full rounded-xl bg-brand-gradient px-5 py-3 text-sm font-bold text-white shadow-soft transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {latest?.status === 'failed'
                      ? 'Retry evaluation'
                      : evaluating || latest?.status === 'evaluating'
                        ? 'Evaluating...'
                        : 'Start evaluation'}
                </button>
                <button
                  type="button"
                  onClick={handleDelete}
                  disabled={submission.is_approved}
                  className="w-full rounded-xl border border-rose-200 px-5 py-3 text-sm font-semibold text-rose-700 transition hover:bg-rose-50 disabled:cursor-not-allowed disabled:border-slate-200 disabled:bg-slate-100 disabled:text-slate-400 disabled:hover:bg-slate-100"
                >
                  Delete submission
                </button>
              </div>
            )}
            {actionError ? <div className="mt-3 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{actionError}</div> : null}
            {actionMessage ? <div className="mt-3 rounded-xl bg-blue-50 px-4 py-3 text-sm text-blue-700">{actionMessage}</div> : null}
          </div>
        </div>
      </section>

      {isStudent ? (
        <SectionCard title="Evaluation report">
          {latest ? (
            <div className="space-y-5">
              {latest.status === 'evaluating' ? (
                <div className="rounded-xl bg-blue-50 px-4 py-4 text-sm text-blue-700">
                  Evaluation is in progress. This page refreshes automatically while the agents are working.
                </div>
              ) : null}
              {latest.status === 'failed' && latest.failure_reason ? (
                <div className="rounded-xl bg-rose-50 px-4 py-4 text-sm text-rose-700">
                  Evaluation failed: {formatEvaluationMessage(latest.failure_reason)}
                </div>
              ) : null}
              <div className="grid gap-4 xl:grid-cols-[0.72fr_1.28fr]">
                <div className="rounded-[24px] bg-slate-50 p-6">
                  <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Final score</div>
                  <div className={`mt-3 text-6xl font-bold tracking-tight ${scoreTone(latest.overall_score)}`}>
                    {latest.overall_score ?? '-'}
                  </div>
                  <div className="mt-2 text-sm text-slate-500">Overall evaluation result</div>
                </div>
                <div className="rounded-[24px] bg-slate-50 p-6">
                  <div className="grid gap-4 md:grid-cols-2">
                    <div>
                      <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Completed</div>
                      <div className="mt-2 text-sm font-semibold text-ink">{latest.status === 'completed' ? formatDate(latest.created_at) : '-'}</div>
                    </div>
                    <div>
                      <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Status</div>
                      <div className="mt-2 flex items-center gap-2">
                        <StatusBadge status={latest.status} />
                        {originalityRecord?.originality_flagged || originalityRecord?.evaluation_originality_flagged ? <OriginalityFlag /> : null}
                      </div>
                    </div>
                  </div>
                  <div className="mt-5">
                    <div className="flex items-center gap-2">
                      <h4 className="text-lg font-bold text-ink">Final feedback</h4>
                      {originalityRecord?.originality_flagged || originalityRecord?.evaluation_originality_flagged ? <OriginalityFlag compact /> : null}
                    </div>
                    <FinalFeedbackText
                      message={latest.final_feedback || formatEvaluationMessage(latest.failure_reason)}
                      highlights={latest.feedback_highlights}
                    />
                  </div>
                </div>
              </div>

              <div className="grid gap-5 md:grid-cols-3">
                <div className="rounded-[20px] bg-emerald-50 p-5">
                  <h4 className="text-sm font-bold uppercase tracking-[0.14em] text-emerald-700">Strengths</h4>
                  <ul className="mt-3 space-y-2 text-sm text-slate-600">
                    {latest.strengths?.length ? latest.strengths.map((item) => <li key={item}>- {item}</li>) : <li>- None</li>}
                  </ul>
                </div>
                <div className="rounded-[20px] bg-rose-50 p-5">
                  <h4 className="text-sm font-bold uppercase tracking-[0.14em] text-rose-700">Weaknesses</h4>
                  <ul className="mt-3 space-y-2 text-sm text-slate-600">
                    {latest.weaknesses?.length ? latest.weaknesses.map((item) => <li key={item}>- {item}</li>) : <li>- None</li>}
                  </ul>
                </div>
                <div className="rounded-[20px] bg-blue-50 p-5">
                  <h4 className="text-sm font-bold uppercase tracking-[0.14em] text-primary">Suggestions</h4>
                  <ul className="mt-3 space-y-2 text-sm text-slate-600">
                    {latest.suggestions?.length ? latest.suggestions.map((item) => <li key={item}>- {item}</li>) : <li>- None</li>}
                  </ul>
                </div>
              </div>

              <div className="rounded-[24px] bg-slate-50 p-6">
                <h4 className="text-lg font-bold text-ink">Scoring breakdown</h4>
                <p className="mt-2 text-sm text-slate-500">
                  Scores are shown against the evaluation criteria used for this submission.
                </p>
                <div className="mt-4">
                  <RubricBreakdown rubricBreakdown={latest.rubric_breakdown} />
                </div>
              </div>
            </div>
          ) : (
            <div className="rounded-xl bg-slate-50 px-4 py-4 text-sm text-slate-500">
              No evaluation has been run for this submission yet.
            </div>
          )}
        </SectionCard>
      ) : (
        <>
          <div className="grid gap-6 xl:grid-cols-[1.25fr_0.75fr]">
            <SectionCard title="Latest evaluation">
              {latest ? (
                <div className="space-y-5">
                  <div className="grid gap-4 md:grid-cols-3">
                    <div className="rounded-xl bg-slate-50 p-4">
                      <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Overall score</div>
                      <div className={`mt-2 text-4xl font-bold tracking-tight ${scoreTone(latest.overall_score)}`}>
                        {latest.overall_score ?? '-'}
                      </div>
                    </div>
                    <div className="rounded-xl bg-slate-50 p-4">
                      <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Confidence</div>
                      <div className="mt-2 text-sm font-semibold text-ink">{latest.overall_confidence || '-'}</div>
                    </div>
                    <div className="rounded-xl bg-slate-50 p-4">
                      <div className="text-[11px] font-bold uppercase tracking-[0.16em] text-slate-500">Completed</div>
                      <div className="mt-2 text-sm font-semibold text-ink">{latest.status === 'completed' ? formatDate(latest.created_at) : '-'}</div>
                    </div>
                  </div>

                  {latest.status === 'evaluating' ? (
                    <div className="rounded-xl bg-blue-50 px-4 py-3 text-sm text-blue-700">
                      Evaluation is in progress. This page refreshes automatically while the agents are working.
                    </div>
                  ) : null}
                  {latest.failure_reason ? (
                    <div className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">
                      Evaluation failed: {formatEvaluationMessage(latest.failure_reason)}
                    </div>
                  ) : null}

                  <div>
                    <div className="flex items-center gap-2">
                      <h4 className="text-lg font-bold text-ink">Final feedback</h4>
                      {originalityRecord?.originality_flagged || originalityRecord?.evaluation_originality_flagged ? <OriginalityFlag compact /> : null}
                    </div>
                    <FinalFeedbackText
                      message={latest.final_feedback || formatEvaluationMessage(latest.failure_reason)}
                      highlights={latest.feedback_highlights}
                    />
                  </div>

                  <div className="grid gap-5 md:grid-cols-3">
                    <div>
                      <h4 className="text-sm font-bold uppercase tracking-[0.14em] text-emerald-700">Strengths</h4>
                      <ul className="mt-3 space-y-2 text-sm text-slate-600">
                        {latest.strengths?.length ? latest.strengths.map((item) => <li key={item}>- {item}</li>) : <li>- None</li>}
                      </ul>
                    </div>
                    <div>
                      <h4 className="text-sm font-bold uppercase tracking-[0.14em] text-rose-700">Weaknesses</h4>
                      <ul className="mt-3 space-y-2 text-sm text-slate-600">
                        {latest.weaknesses?.length ? latest.weaknesses.map((item) => <li key={item}>- {item}</li>) : <li>- None</li>}
                      </ul>
                    </div>
                    <div>
                      <h4 className="text-sm font-bold uppercase tracking-[0.14em] text-primary">Suggestions</h4>
                      <ul className="mt-3 space-y-2 text-sm text-slate-600">
                        {latest.suggestions?.length ? latest.suggestions.map((item) => <li key={item}>- {item}</li>) : <li>- None</li>}
                      </ul>
                    </div>
                  </div>

                  <div>
                    <h4 className="text-lg font-bold text-ink">Scoring breakdown</h4>
                    <div className="mt-3">
                      <RubricBreakdown rubricBreakdown={latest.rubric_breakdown} />
                    </div>
                  </div>
                </div>
              ) : (
                <div className="rounded-xl bg-slate-50 px-4 py-4 text-sm text-slate-500">
                  No evaluation has been run for this submission yet.
                </div>
              )}
            </SectionCard>

            {latest?.agent_evaluations?.length ? (
              <SectionCard title="Evaluation areas">
                <div className="space-y-4">
                  {latest.agent_evaluations.map((agent) => (
                    <div key={agent.agent_name} className="rounded-xl border border-slate-200 p-4">
                      <div className="flex items-center justify-between gap-4">
                        <div>
                          <div className="text-sm font-bold uppercase tracking-[0.12em] text-slate-500">
                            {getEvaluationAreaLabel(agent.agent_name)}
                          </div>
                          <div className="mt-1 text-sm text-slate-600">{agent.summary || 'No summary available'}</div>
                        </div>
                        <div className={`text-2xl font-bold ${scoreTone(agent.score)}`}>{agent.score ?? '-'}</div>
                      </div>
                      {'skipped' in agent && agent.skipped ? (
                        <div className="mt-3 text-xs text-slate-500">
                          Not applicable for this submission.
                        </div>
                      ) : null}
                    </div>
                  ))}
                </div>
              </SectionCard>
            ) : null}
          </div>

        </>
      )}

      {showDeleteConfirm ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/30 px-4">
          <div className="w-full max-w-md rounded-[24px] bg-white p-6 shadow-soft">
            <h3 className="text-xl font-bold text-ink">Delete submission?</h3>
            <p className="mt-3 text-sm leading-6 text-slate-600">
              This will remove the submission and its evaluation data. This action cannot be undone.
            </p>
            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setShowDeleteConfirm(false)}
                disabled={deleting}
                className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDelete}
                disabled={deleting}
                className="rounded-xl bg-rose-700 px-4 py-2 text-sm font-bold text-white transition hover:bg-rose-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {deleting ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
