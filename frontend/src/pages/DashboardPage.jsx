import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowRight, BookOpen, CheckCircle2, GitBranch, Loader2, RefreshCw, ShieldAlert } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { getArchitectureJob, getMetricsJob, startArchitectureAnalysis, startMetrics } from '../api/client';
import PageWrapper from '../components/layout/PageWrapper';
import MetricsGrid from '../components/dashboard/MetricsGrid';
import ComplexityGauge from '../components/dashboard/ComplexityGauge';
import DependencyDensity from '../components/dashboard/DependencyDensity';
import HealthScore from '../components/dashboard/HealthScore';
import RiskModules from '../components/dashboard/RiskModules';
import BobJobMonitor from '../components/dashboard/BobJobMonitor';
import GlassCard from '../components/shared/GlassCard';
import TechBadges from '../components/ingestion/TechBadges';
import { useRepoStore } from '../store/useRepoStore';
import { repoShortName } from '../utils/formatters';
import { resolveStartedJob } from '../utils/jobPolling';

export default function DashboardPage() {
  const navigate = useNavigate();
  const {
    repoId,
    metricsData,
    ingestionData,
    architectureData,
    graphData,
    setArchitectureData,
    setGraphData,
    setMetricsData,
  } = useRepoStore();
  const [architectureJob, setArchitectureJob] = useState({ status: architectureData ? 'completed' : 'idle', message: '' });
  const [metricsJob, setMetricsJob] = useState({ status: metricsData ? 'completed' : 'idle', message: '' });
  const [retryToken, setRetryToken] = useState(0);
  const startedForRepo = useRef('');

  useEffect(() => {
    const runKey = `${repoId}:${retryToken}`;
    if (!repoId || startedForRepo.current === runKey) return;
    startedForRepo.current = runKey;

    let cancelled = false;

    const runArchitecture = async () => {
      if (architectureData && graphData) return;
      setArchitectureJob({ status: 'queued', message: 'Queued architecture analysis' });
      try {
        const result = await resolveStartedJob(
          await startArchitectureAnalysis(repoId),
          getArchitectureJob,
          { onUpdate: (job) => !cancelled && setArchitectureJob({ status: job.status, message: job.message }) },
        );
        if (!cancelled && result) {
          setArchitectureData(result.analysis);
          setGraphData(result.graph);
          setArchitectureJob({ status: 'completed', message: 'Architecture ready' });
        }
      } catch (error) {
        if (!cancelled) setArchitectureJob({ status: 'failed', message: error.message });
      }
    };

    const runMetrics = async () => {
      if (metricsData) return;
      setMetricsJob({ status: 'queued', message: 'Queued engineering metrics' });
      try {
        const result = await resolveStartedJob(
          await startMetrics(repoId),
          getMetricsJob,
          { onUpdate: (job) => !cancelled && setMetricsJob({ status: job.status, message: job.message }) },
        );
        if (!cancelled && result) {
          setMetricsData(result);
          setMetricsJob({ status: 'completed', message: 'Metrics ready' });
        }
      } catch (error) {
        if (!cancelled) setMetricsJob({ status: 'failed', message: error.message });
      }
    };

    runArchitecture();
    runMetrics();

    return () => {
      cancelled = true;
    };
  }, [repoId, architectureData, graphData, metricsData, retryToken, setArchitectureData, setGraphData, setMetricsData]);

  const bobStatus = [
    { label: 'Architecture', state: architectureJob.status, message: architectureJob.message },
    { label: 'Metrics', state: metricsJob.status, message: metricsJob.message },
  ];

  const hydrateCompletedJobs = useCallback(
    (jobs) => {
      const completedArchitecture = jobs.find((job) => job.kind === 'architecture' && job.status === 'completed' && job.result?.analysis && job.result?.graph);
      if (completedArchitecture) {
        setArchitectureData(completedArchitecture.result.analysis);
        setGraphData(completedArchitecture.result.graph);
        setArchitectureJob({ status: 'completed', message: 'Architecture ready' });
      }

      const completedMetrics = jobs.find((job) => job.kind === 'metrics' && job.status === 'completed' && job.result);
      if (completedMetrics) {
        setMetricsData(completedMetrics.result);
        setMetricsJob({ status: 'completed', message: 'Metrics ready' });
      }
    },
    [setArchitectureData, setGraphData, setMetricsData],
  );

  const quickLinks = [
    { icon: GitBranch, label: 'Architecture', path: '/architecture', color: '#38BDF8' },
    { icon: ShieldAlert, label: 'Impact Analysis', path: '/impact', color: '#F59E0B' },
    { icon: BookOpen, label: 'Documentation', path: '/documentation', color: '#10B981' },
  ];

  return (
    <PageWrapper title="Engineering Intelligence" subtitle={repoShortName(ingestionData?.github_url || '')}>
      <div className="space-y-6">
        <div className="grid gap-3 md:grid-cols-2">
          {bobStatus.map((item) => {
            const done = item.state === 'completed';
            const failed = item.state === 'failed';
            return (
              <div
                key={item.label}
                className={`flex items-center gap-3 rounded-lg border px-4 py-3 ${
                  failed
                    ? 'border-red-400/25 bg-red-500/10 text-red-200'
                    : done
                      ? 'border-emerald-400/25 bg-emerald-500/10 text-emerald-200'
                      : 'border-cyan-400/25 bg-cyan-500/10 text-cyan-200'
                }`}
              >
                {done ? <CheckCircle2 className="h-4 w-4" /> : <Loader2 className={`h-4 w-4 ${failed ? '' : 'animate-spin'}`} />}
                <div>
                  <p className="text-sm font-semibold">{item.label}</p>
                  <p className="text-xs opacity-80">{item.message || (done ? 'Ready' : 'IBM Bob is working in the background')}</p>
                </div>
                {failed && (
                  <button
                    onClick={() => setRetryToken((value) => value + 1)}
                    className="ml-auto inline-flex items-center gap-1 rounded-md border border-red-300/30 px-2 py-1 text-xs font-semibold text-red-100 hover:bg-red-500/15"
                  >
                    <RefreshCw className="h-3 w-3" />
                    Retry
                  </button>
                )}
              </div>
            );
          })}
        </div>

        <BobJobMonitor repoId={repoId} onJobs={hydrateCompletedJobs} />

        <GlassCard accent>
          <div className="flex flex-col gap-4 xl:flex-row xl:items-start xl:justify-between">
            <div>
              <div className="mb-3 flex flex-wrap items-center gap-3">
                <h2 className="font-display text-xl font-bold text-white">Architecture Summary</h2>
                <span className="rounded-full border border-cyan-400/25 bg-cyan-500/10 px-3 py-1 text-xs font-medium text-cyan-200">
                  {architectureData?.architecture_type || 'Analyzed System'}
                </span>
              </div>
              <p className="max-w-4xl text-sm leading-7 text-slate-400">
                {architectureData?.summary || 'Repository intelligence is ready. Explore architecture, impact analysis, and generated onboarding material from the navigation.'}
              </p>
            </div>
            <div className="min-w-[260px]">
              <TechBadges technologies={ingestionData?.technologies} />
            </div>
          </div>
        </GlassCard>

        {metricsData ? (
          <MetricsGrid metrics={metricsData} />
        ) : (
          <GlassCard>
            <div className="flex items-center gap-3 text-cyan-200">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span className="text-sm">IBM Bob is preparing engineering metrics. You can open other sections while this finishes.</span>
            </div>
          </GlassCard>
        )}

        <div className="grid gap-5 xl:grid-cols-[1.2fr_0.8fr]">
          <div className="space-y-5">
            <div className="grid gap-5 md:grid-cols-2">
              <ComplexityGauge value={metricsData?.complexity_score} />
              <HealthScore value={metricsData?.health_score} index={metricsData?.maintainability_index} />
            </div>
            <DependencyDensity metrics={metricsData} />
          </div>
          <div className="space-y-5">
            <RiskModules risks={architectureData?.risk_areas} />
            <div className="grid gap-3">
              {quickLinks.map(({ icon: Icon, label, path, color }) => (
                <button
                  key={path}
                  onClick={() => navigate(path)}
                  className="flex items-center gap-3 rounded-lg border border-white/10 bg-white/[0.04] p-4 text-left transition-colors hover:border-cyan-400/30"
                >
                  <span className="flex h-9 w-9 items-center justify-center rounded-lg" style={{ background: `${color}18` }}>
                    <Icon className="h-4 w-4" style={{ color }} />
                  </span>
                  <span className="text-sm font-semibold text-white">{label}</span>
                  <ArrowRight className="ml-auto h-4 w-4 text-slate-500" />
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </PageWrapper>
  );
}
