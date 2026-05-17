import { BarChart3, FileCode2, GitBranch } from 'lucide-react';
import ChatInterface from '../components/assistant/ChatInterface';
import PageWrapper from '../components/layout/PageWrapper';
import GlassCard from '../components/shared/GlassCard';
import TechBadges from '../components/ingestion/TechBadges';
import { useRepoStore } from '../store/useRepoStore';
import { compactNumber } from '../utils/formatters';

export default function AssistantPage() {
  const { ingestionData, metricsData } = useRepoStore();

  return (
    <PageWrapper title="Repository Assistant" subtitle="Ask IBM Bob questions grounded in the scanned codebase">
      <div className="grid gap-5 xl:grid-cols-[1fr_340px]">
        <ChatInterface />
        <aside className="space-y-5">
          <GlassCard>
            <h3 className="mb-4 text-sm font-semibold text-white">Repository Stats</h3>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-lg border border-white/10 bg-white/[0.03] p-3">
                <FileCode2 className="mb-2 h-4 w-4 text-cyan-200" />
                <p className="font-display text-2xl font-bold text-white">{compactNumber(metricsData?.total_files)}</p>
                <p className="text-xs text-slate-500">Files</p>
              </div>
              <div className="rounded-lg border border-white/10 bg-white/[0.03] p-3">
                <GitBranch className="mb-2 h-4 w-4 text-emerald-200" />
                <p className="font-display text-2xl font-bold text-white">{compactNumber(metricsData?.total_lines)}</p>
                <p className="text-xs text-slate-500">Lines</p>
              </div>
              <div className="rounded-lg border border-white/10 bg-white/[0.03] p-3">
                <BarChart3 className="mb-2 h-4 w-4 text-amber-200" />
                <p className="font-display text-2xl font-bold text-white">{metricsData?.complexity_score || 0}</p>
                <p className="text-xs text-slate-500">Complexity</p>
              </div>
            </div>
          </GlassCard>
          <GlassCard>
            <h3 className="mb-4 text-sm font-semibold text-white">Detected Stack</h3>
            <TechBadges technologies={ingestionData?.technologies} />
          </GlassCard>
        </aside>
      </div>
    </PageWrapper>
  );
}
