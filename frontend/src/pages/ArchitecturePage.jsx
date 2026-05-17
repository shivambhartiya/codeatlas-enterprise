import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, FileCode2, Loader2, RefreshCw } from 'lucide-react';
import { getArchitectureJob, getCachedArchitecture, startArchitectureAnalysis } from '../api/client';
import ArchitectureGraph from '../components/architecture/ArchitectureGraph';
import MermaidDiagram from '../components/architecture/MermaidDiagram';
import PageWrapper from '../components/layout/PageWrapper';
import GlassCard from '../components/shared/GlassCard';
import { askQuestion } from '../api/client';
import { useRepoStore } from '../store/useRepoStore';
import { useAnalysisStore } from '../store/useAnalysisStore';
import { resolveStartedJob } from '../utils/jobPolling';
import { normalizeWorkflows, toArray } from '../utils/graphTransformers';

export default function ArchitecturePage() {
  const [searchParams] = useSearchParams();
  const { repoId, graphData, architectureData, setArchitectureData, setGraphData, setRepoId } = useRepoStore();
  const { serviceExplanation, setServiceExplanation, isExplainingService, setExplainingService } = useAnalysisStore();
  const [selectedNode, setSelectedNode] = useState(null);
  const [job, setJob] = useState({ status: graphData ? 'completed' : 'idle', message: '' });
  const [retryToken, setRetryToken] = useState(0);
  const [cacheChecked, setCacheChecked] = useState(Boolean(graphData));
  const startedForRepo = useRef('');

  useEffect(() => {
    const queryRepoId = searchParams.get('repoId');
    if (queryRepoId && queryRepoId !== repoId) {
      setRepoId(queryRepoId);
    }
  }, [searchParams, repoId, setRepoId]);

  useEffect(() => {
    if (!repoId || graphData) {
      setCacheChecked(true);
      return undefined;
    }
    let cancelled = false;
    const loadCached = async () => {
      try {
        const { data } = await getCachedArchitecture(repoId);
        if (!cancelled && data?.analysis && data?.graph) {
          setArchitectureData(data.analysis);
          setGraphData(data.graph);
          setJob({ status: 'completed', message: 'Architecture loaded from cache' });
        }
      } catch {
        // ignore — will run a fresh job below
      } finally {
        if (!cancelled) setCacheChecked(true);
      }
    };
    loadCached();
    return () => {
      cancelled = true;
    };
  }, [repoId, graphData, setArchitectureData, setGraphData]);

  useEffect(() => {
    const runKey = `${repoId}:${retryToken}`;
    if (!repoId || !cacheChecked || graphData || startedForRepo.current === runKey) return;
    startedForRepo.current = runKey;
    let cancelled = false;

    const run = async () => {
      setJob({ status: 'queued', message: 'Queued architecture analysis' });
      try {
        const result = await resolveStartedJob(
          await startArchitectureAnalysis(repoId),
          getArchitectureJob,
          { onUpdate: (nextJob) => !cancelled && setJob({ status: nextJob.status, message: nextJob.message }) },
        );
        if (!cancelled && result) {
          setArchitectureData(result.analysis);
          setGraphData(result.graph);
          setJob({ status: 'completed', message: 'Architecture ready' });
        }
      } catch (error) {
        if (!cancelled) setJob({ status: 'failed', message: error.message });
      }
    };

    run();
    return () => {
      cancelled = true;
    };
  }, [repoId, graphData, retryToken, cacheChecked, setArchitectureData, setGraphData]);

  const explainNode = async (node) => {
    setSelectedNode(node);
    setExplainingService(true);
    setServiceExplanation(null);
    try {
      const response = await askQuestion(repoId, `Explain the ${node.data.label} service in detail`, []);
      setServiceExplanation(response.data);
    } finally {
      setExplainingService(false);
    }
  };
  const mermaidChart = architectureData?.mermaid_diagram || graphData?.mermaid_diagram || graphData?.metadata?.mermaid_diagram;
  const selectedFiles = toArray(selectedNode?.data?.files);
  const workflows = normalizeWorkflows(graphData?.workflows || architectureData?.business_workflows || []);

  return (
    <PageWrapper title="Architecture Intelligence" subtitle={graphData?.metadata?.architecture_type || architectureData?.architecture_type}>
      <div className="space-y-5">
        <MermaidDiagram chart={mermaidChart} />

        <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
          {graphData ? (
            <ArchitectureGraph graphData={graphData} onNodeClick={explainNode} />
          ) : job.status === 'failed' ? (
            <GlassCard className="min-h-[680px]">
              <div className="flex h-full min-h-[620px] flex-col items-center justify-center gap-4 text-center">
                <AlertTriangle className="h-9 w-9 text-amber-300" />
                <h3 className="font-display text-xl font-bold text-white">Architecture job needs a retry</h3>
                <p className="max-w-md text-sm leading-6 text-slate-400">{job.message || 'IBM Bob did not finish this run.'}</p>
                <button
                  onClick={() => {
                    setJob({ status: 'queued', message: 'Retrying architecture analysis' });
                    setRetryToken((value) => value + 1);
                  }}
                  className="inline-flex items-center gap-2 rounded-lg border border-cyan-400/25 bg-cyan-500/12 px-4 py-2 text-sm font-semibold text-cyan-100 hover:bg-cyan-500/20"
                >
                  <RefreshCw className="h-4 w-4" />
                  Retry Bob Analysis
                </button>
              </div>
            </GlassCard>
          ) : (
            <GlassCard className="min-h-[680px]">
              <div className="flex h-full min-h-[620px] flex-col items-center justify-center gap-3 text-center">
                <Loader2 className="h-8 w-8 animate-spin text-cyan-300" />
                <h3 className="font-display text-xl font-bold text-white">IBM Bob is building the architecture map</h3>
                <p className="max-w-md text-sm leading-6 text-slate-400">
                  {job.message || 'This runs as a background job, so the page can wait without timing out.'}
                </p>
              </div>
            </GlassCard>
          )}
          <aside className="space-y-5">
          <GlassCard>
            <h3 className="mb-3 text-sm font-semibold text-white">Service Details</h3>
            {selectedNode ? (
              <div className="space-y-3">
                <div>
                  <p className="text-lg font-semibold text-white">{selectedNode.data.label}</p>
                  <p className="text-xs uppercase tracking-wide" style={{ color: selectedNode.data.color }}>{selectedNode.data.type}</p>
                </div>
                <p className="text-sm leading-6 text-slate-400">{selectedNode.data.description}</p>
                {selectedFiles.length > 0 && (
                  <div>
                    <p className="mb-2 text-xs uppercase tracking-wide text-slate-600">Linked Files</p>
                    <div className="space-y-1">
                      {selectedFiles.slice(0, 6).map((file) => (
                        <div key={file} className="path-chip flex items-start gap-2 rounded-md bg-slate-950/45 px-2 py-1.5 font-mono text-[11px] text-slate-400">
                          <FileCode2 className="h-3 w-3 text-slate-600" />
                          <span className="path-text">{file}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-sm text-slate-500">Select a node to inspect IBM Bob service context.</p>
            )}
          </GlassCard>

          <GlassCard>
            <h3 className="mb-3 text-sm font-semibold text-white">IBM Bob Explanation</h3>
            {isExplainingService && (
              <div className="flex items-center gap-2 text-sm text-cyan-200">
                <Loader2 className="h-4 w-4 animate-spin" />
                Analyzing service
              </div>
            )}
            {!isExplainingService && serviceExplanation && <p className="text-sm leading-6 text-slate-400">{serviceExplanation.answer}</p>}
            {!isExplainingService && !serviceExplanation && <p className="text-sm text-slate-500">Explanations appear after selecting a service node.</p>}
          </GlassCard>

          <GlassCard>
            <h3 className="mb-3 text-sm font-semibold text-white">Business Workflows</h3>
            <div className="space-y-3">
              {workflows.map((workflow) => (
                <div key={workflow.name} className="rounded-lg border border-white/10 bg-white/[0.03] p-3">
                  <p className="text-sm font-semibold text-white">{workflow.name}</p>
                  <p className="path-text mt-1 text-xs leading-5 text-slate-500">{workflow.steps.join(' -> ')}</p>
                </div>
              ))}
            </div>
          </GlassCard>
          </aside>
        </div>
      </div>
    </PageWrapper>
  );
}
