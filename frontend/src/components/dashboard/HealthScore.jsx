import { HeartPulse } from 'lucide-react';

export default function HealthScore({ value = 0, index = 'B' }) {
  const score = Number(value) || 0;
  const color = score >= 80 ? '#10B981' : score >= 60 ? '#F59E0B' : '#EF4444';
  return (
    <div className="rounded-lg border border-white/10 bg-white/[0.04] p-5">
      <div className="mb-3 flex items-center gap-2">
        <HeartPulse className="h-4 w-4" style={{ color }} />
        <p className="text-sm font-semibold text-white">Engineering Health</p>
      </div>
      <div className="flex items-end gap-3">
        <p className="font-display text-5xl font-bold" style={{ color }}>{score}</p>
        <div className="pb-2">
          <p className="text-xs uppercase tracking-wide text-slate-500">Maintainability</p>
          <p className="text-lg font-semibold text-white">{index}</p>
        </div>
      </div>
    </div>
  );
}
