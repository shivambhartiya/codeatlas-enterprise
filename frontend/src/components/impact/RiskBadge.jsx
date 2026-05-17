const CONFIG = {
  critical: 'border-red-400/25 bg-red-500/12 text-red-200',
  high: 'border-orange-400/25 bg-orange-500/12 text-orange-200',
  medium: 'border-amber-400/25 bg-amber-500/12 text-amber-200',
  low: 'border-emerald-400/25 bg-emerald-500/12 text-emerald-200',
};

export default function RiskBadge({ level = 'low' }) {
  const key = String(level).toLowerCase();
  return (
    <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${CONFIG[key] || CONFIG.low}`}>
      {key === 'medium' ? 'MED' : key}
    </span>
  );
}
