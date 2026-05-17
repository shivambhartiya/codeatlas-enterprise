import { topRiskFiles } from '../../utils/riskCalculator';
import { riskColor } from '../../utils/formatters';

export default function RiskHeatmap({ files = [], onSelect }) {
  const riskyFiles = topRiskFiles(files, 12);

  return (
    <div className="grid grid-cols-2 gap-2 md:grid-cols-3">
      {riskyFiles.map((file) => (
        <button
          key={file.path}
          onClick={() => onSelect?.(file.path)}
          className="rounded-lg border border-white/10 bg-white/[0.03] p-3 text-left transition-colors hover:border-cyan-400/30"
        >
          <div className="mb-2 h-1.5 rounded-full bg-slate-800">
            <div className="h-full rounded-full" style={{ width: `${file.risk.score}%`, background: riskColor(file.risk.level) }} />
          </div>
          <p className="path-text font-mono text-[11px] leading-4 text-slate-300">{file.path}</p>
          <p className="mt-1 text-[10px] uppercase tracking-wide" style={{ color: riskColor(file.risk.level) }}>
            {file.risk.level} · {file.risk.score}
          </p>
        </button>
      ))}
    </div>
  );
}
