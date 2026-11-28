const toneMap = {
  pending: 'bg-slate-200 text-slate-700',
  submitted: 'bg-slate-200 text-slate-700',
  not_started: 'bg-slate-200 text-slate-700',
  evaluating: 'bg-blue-100 text-blue-700',
  in_progress: 'bg-blue-100 text-blue-700',
  reviewed: 'bg-emerald-100 text-emerald-700',
  evaluated: 'bg-emerald-100 text-emerald-700',
  completed: 'bg-emerald-100 text-emerald-700',
  approved: 'bg-emerald-100 text-emerald-700',
  failed: 'bg-rose-100 text-rose-700',
  evaluation_failed: 'bg-rose-100 text-rose-700',
  error: 'bg-rose-100 text-rose-700',
};

function normalize(value) {
  return String(value ?? 'pending').trim().toLowerCase().replace(/\s+/g, '_');
}

export default function StatusBadge({ status }) {
  const key = normalize(status);
  const tone = toneMap[key] ?? 'bg-slate-200 text-slate-700';
  const label = key.replace(/_/g, ' ');

  return (
    <span className={`inline-flex rounded-full px-3 py-1 text-xs font-bold uppercase tracking-[0.12em] ${tone}`}>
      {label}
    </span>
  );
}
