export function formatDate(value) {
  if (!value) return '-';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat('en-IN', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(date);
}

export function titleCase(value) {
  if (!value) return '';
  return value
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function getSubmissionSourceLabel(submission) {
  if (submission.github_link) return 'GitHub';
  if (submission.sharepoint_link) return 'SharePoint';
  if (submission.project_filenames?.length > 1) return `${submission.project_filenames.length} files`;
  if (submission.project_filenames?.length === 1) return submission.project_filenames[0];
  if (submission.original_filename) return submission.original_filename;
  return titleCase(submission.source_type);
}

export function getSubmissionDisplayTitle(submission) {
  if (submission.title?.trim()) return submission.title.trim();
  if (submission.project_filenames?.length === 1) return submission.project_filenames[0];
  if (submission.project_filenames?.length > 1) return `${submission.project_filenames.length} uploaded files`;
  if (submission.original_filename) return submission.original_filename;

  if (submission.github_link) {
    const parts = submission.github_link.split('/').filter(Boolean);
    const repo = parts[parts.length - 1];
    if (repo) return repo;
  }

  if (submission.sharepoint_link) {
    const parts = submission.sharepoint_link.split('/').filter(Boolean);
    const name = parts[parts.length - 1];
    if (name) return decodeURIComponent(name);
  }

  return `Submission #${submission.id}`;
}

export function scoreTone(score) {
  if (score == null) return 'text-slate-400';
  if (score >= 80) return 'text-emerald-700';
  if (score >= 60) return 'text-amber-700';
  return 'text-rose-700';
}

export function formatEvaluationMessage(message) {
  if (!message) return '';
  const text = String(message).trim();
  const lowered = text.toLowerCase();

  if (lowered.includes('no evaluation criteria are configured')) {
    return text;
  }

  if (lowered.startsWith('github fetch failed on the server:') || lowered.startsWith('github fetch failed:')) {
    return text;
  }

  if (lowered.includes('api.github.com') && (lowered.includes('failed to establish a new connection') || lowered.includes('forbidden by its access permissions'))) {
    return text;
  }

  if (lowered.includes('without evidence_artifact_ids') || lowered.includes('returned no cited evidence')) {
    return 'Evaluation could not complete because the review did not return enough file-based evidence for scoring. Please run the evaluation again.';
  }

  if (
    lowered.includes('cited artifacts it did not read')
    || lowered.includes('used unread artifacts')
    || lowered.includes('used unassigned artifacts')
  ) {
    return 'Evaluation could not complete because the review returned inconsistent file evidence. Please run the evaluation again.';
  }

  if (lowered.includes('no valid structured json payload found') || lowered.includes('invalid response format')) {
    return 'Evaluation failed because the AI model returned an invalid response format. Please run the evaluation again.';
  }

  if (
    lowered.includes('rate_limit_exceeded')
    || lowered.includes('rate limit reached')
    || lowered.includes('tokens per minute')
    || lowered.includes('size or rate limit')
  ) {
    return 'Evaluation failed because the configured AI model hit a size or rate limit. Try a smaller submission or run the evaluation again in a moment.';
  }

  if (lowered.includes('tool call validation failed') || lowered.includes('tool_use_failed')) {
    return 'Evaluation failed because the AI model returned an unsupported tool response. Please run the evaluation again.';
  }

  if (
    (lowered.includes('sharepoint') || lowered.includes('onedrive'))
    && (lowered.includes('signed-in work account') || lowered.includes('access failed') || lowered.includes('access was denied'))
  ) {
    return 'This SharePoint link needs your work login. Submit a browser-openable shared link instead, or use file upload.';
  }

  return text;
}

export function formatSimilarityPercent(value) {
  if (value == null || value === '') return null;
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return null;
  return `${(numeric * 100).toFixed(1)}%`;
}

export function getOriginalityFlagMessage(record) {
  if (!record?.evaluation_originality_flagged && !record?.originality_flagged) return '';
  const summary = record.evaluation_originality_summary || record.originality_summary;
  if (summary) return formatEvaluationMessage(summary);
  const percent = formatSimilarityPercent(record.evaluation_originality_top_similarity || record.originality_top_similarity);
  return percent
    ? `Originality flagged. Strongest earlier match: ${percent} similar.`
    : 'Originality flagged. This submission closely matches an earlier student submission.';
}

export function getSubmissionReportSummary(submission) {
  if (!submission) return '-';

  if (submission.evaluation_status === 'completed') {
    if (submission.evaluation_originality_flagged) {
      return getOriginalityFlagMessage(submission);
    }
    if (submission.evaluation_final_feedback) {
      return formatEvaluationMessage(submission.evaluation_final_feedback);
    }
    if (submission.evaluation_overall_score != null) {
      return `Score: ${submission.evaluation_overall_score}`;
    }
    return 'Evaluation completed successfully.';
  }

  if (submission.evaluation_status === 'failed') {
    return formatEvaluationMessage(submission.evaluation_failure_reason)
      || 'Evaluation failed. Re-run the evaluation to try again.';
  }

  if (submission.evaluation_status === 'evaluating') {
    return 'Evaluation is in progress.';
  }

  return 'Submission received and waiting for evaluation.';
}
