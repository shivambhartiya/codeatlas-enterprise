import { useMemo, useState } from 'react';
import { BookOpen, FileText, Landmark, Loader2 } from 'lucide-react';
import { getDocsJob, startDocsGeneration } from '../api/client';
import DocExport from '../components/docs/DocExport';
import DocViewer from '../components/docs/DocViewer';
import OnboardingRoadmap from '../components/docs/OnboardingRoadmap';
import PageWrapper from '../components/layout/PageWrapper';
import GlassCard from '../components/shared/GlassCard';
import { useRepoStore } from '../store/useRepoStore';
import { resolveStartedJob } from '../utils/jobPolling';

const TABS = [
  { id: 'onboarding', label: 'Onboarding Guide', icon: BookOpen },
  { id: 'api', label: 'API Reference', icon: FileText },
  { id: 'architecture', label: 'Architecture ADR', icon: Landmark },
];

export default function DocumentationPage() {
  const [active, setActive] = useState('onboarding');
  const [error, setError] = useState('');
  const [jobMessage, setJobMessage] = useState('');
  const { repoId, docsByType, docsContent, setDocsContent, isGeneratingDocs, setGeneratingDocs, architectureData } = useRepoStore();
  const current = docsByType[active] || (docsContent?.doc_type === active ? docsContent : null);
  const activeTab = useMemo(() => TABS.find((tab) => tab.id === active), [active]);
  const ActiveIcon = activeTab?.icon || BookOpen;

  const generate = async () => {
    setError('');
    setJobMessage('Queued documentation generation');
    setGeneratingDocs(true);
    try {
      const result = await resolveStartedJob(
        await startDocsGeneration(repoId, active),
        getDocsJob,
        { onUpdate: (job) => setJobMessage(job.message || 'IBM Bob is writing documentation') },
      );
      setDocsContent(result);
      setJobMessage('Documentation ready');
    } catch (caught) {
      setError(caught?.response?.data?.detail || caught.message || 'Documentation generation failed.');
    } finally {
      setGeneratingDocs(false);
    }
  };

  const action = <DocExport content={current?.content} fileName={`codeatlas-${active}.md`} />;

  return (
    <PageWrapper title="Documentation Automation" subtitle="Generate onboarding, API, and architecture documentation with IBM Bob" action={action}>
      <div className="grid gap-5 xl:grid-cols-[280px_1fr]">
        <aside className="space-y-5">
          <GlassCard>
            <div className="space-y-2">
              {TABS.map((tab) => {
                const Icon = tab.icon;
                const selected = active === tab.id;
                return (
                  <button
                    key={tab.id}
                    onClick={() => setActive(tab.id)}
                    className={`flex w-full items-center gap-3 rounded-lg border px-3 py-2.5 text-sm transition-colors ${
                      selected
                        ? 'border-cyan-400/30 bg-cyan-500/12 text-cyan-100'
                        : 'border-transparent text-slate-400 hover:border-white/10 hover:bg-white/5'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {tab.label}
                  </button>
                );
              })}
            </div>
            <button
              onClick={generate}
              disabled={isGeneratingDocs}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-3 text-sm font-bold text-slate-950 transition-colors hover:bg-cyan-300 disabled:cursor-not-allowed disabled:opacity-45"
            >
              {isGeneratingDocs ? <Loader2 className="h-4 w-4 animate-spin" /> : <ActiveIcon className="h-4 w-4" />}
              Generate
            </button>
            {error && <p className="mt-3 rounded-lg border border-red-400/25 bg-red-500/10 p-3 text-xs text-red-200">{error}</p>}
            {isGeneratingDocs && jobMessage && (
              <p className="mt-3 rounded-lg border border-cyan-400/25 bg-cyan-500/10 p-3 text-xs text-cyan-100">
                {jobMessage}. You can leave this tab open; CodeAtlas will render the document when Bob finishes.
              </p>
            )}
          </GlassCard>
          <OnboardingRoadmap priorities={architectureData?.onboarding_priority} />
        </aside>
        <DocViewer content={current?.content} />
      </div>
    </PageWrapper>
  );
}
