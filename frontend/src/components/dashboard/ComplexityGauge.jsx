import { motion } from 'framer-motion';

export default function ComplexityGauge({ value = 0 }) {
  const score = Math.min(100, Math.max(0, Number(value) || 0));
  const color = score > 75 ? '#EF4444' : score > 50 ? '#F59E0B' : '#10B981';

  return (
    <div className="rounded-lg border border-white/10 bg-white/[0.04] p-5">
      <p className="mb-4 text-sm font-semibold text-white">Complexity Gauge</p>
      <div className="relative h-4 rounded-full bg-slate-900">
        <motion.div initial={{ width: 0 }} animate={{ width: `${score}%` }} className="h-full rounded-full" style={{ background: color }} />
      </div>
      <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
        <span>Simple</span>
        <span className="font-semibold" style={{ color }}>{score}/100</span>
        <span>Complex</span>
      </div>
    </div>
  );
}
