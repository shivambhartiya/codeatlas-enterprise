import PageWrapper from '../components/layout/PageWrapper';
import ImpactAnalyzer from '../components/impact/ImpactAnalyzer';
import { useRepoStore } from '../store/useRepoStore';
import RiskBadge from '../components/impact/RiskBadge';

export default function ImpactPage() {
  const { impactHistory } = useRepoStore();
  const action = impactHistory?.length ? (
    <span className="rounded-lg border border-amber-400/20 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
      {impactHistory.length} recent analyses
    </span>
  ) : null;

  return (
    <PageWrapper title="Change Impact Analysis" subtitle="Predict blast radius before modifying a file" action={action}>
      <ImpactAnalyzer />
      {impactHistory?.length > 0 && (
        <div className="mt-5 rounded-lg border border-white/10 bg-white/[0.04] p-5">
          <h3 className="mb-3 text-sm font-semibold text-white">Recent Impact Runs</h3>
          <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
            {impactHistory.map((item, index) => (
              <div key={`${item.target_file}-${index}`} className="rounded-lg border border-white/10 bg-slate-950/35 p-3">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <RiskBadge level={item.risk_level} />
                  <span className="text-xs text-slate-500">{item.risk_score}</span>
                </div>
                <p className="path-text font-mono text-xs text-slate-300">{item.target_file}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </PageWrapper>
  );
}
