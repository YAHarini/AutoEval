export default function OriginalityFlag({ compact = false }) {
  return (
    <span
      title="Originality flagged"
      aria-label="Originality flagged"
      className={`inline-flex items-center justify-center rounded-full border border-rose-200 bg-rose-100 font-bold text-rose-700 ${
        compact ? 'h-6 w-6 text-xs' : 'h-7 w-7 text-sm'
      }`}
    >
      !
    </span>
  );
}
