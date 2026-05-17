import { useEffect, useMemo, useRef, useState } from 'react';
import { GitBranch, Loader2, Sparkles } from 'lucide-react';
import { getArchitectureJob, getWorkflow, startArchitectureAnalysis } from '../api/client';
import PageWrapper from '../components/layout/PageWrapper';
import WorkflowDesigner from '../components/workflow/WorkflowDesigner';
import { useRepoStore } from '../store/useRepoStore';
import { normalizeWorkflows, workflowsToReactFlow } from '../utils/graphTransformers';
import { resolveStartedJob } from '../utils/jobPolling';

export default function WorkflowPage() {
  const { repoId, graphData, architectureData, setArchitectureData, setGraphData } = useRepoStore();
  const [isGenerating, setIsGenerating] = useState(false);
  const [architectureJob, setArchitectureJob] = useState({ status: graphData ? 'completed' : 'idle', message: '' });
  const [diagram, setDiagram] = useState({ nodes: [], edges: [] });
  const startedForRepo = useRef('');
  const rawWorkflows = graphData?.workflows || architectureData?.business_workflows || [];
  const workflows = useMemo(() => normalizeWorkflows(rawWorkflows), [rawWorkflows]);
  const initial = useMemo(() => workflowsToReactFlow(workflows), [workflows]);

  useEffect(() => {
    setDiagram(initial);
  }, [initial]);

  useEffect(() => {
    if (!repoId || workflows.length > 0 || startedForRepo.current === repoId) return;
    startedForRepo.current = repoId;
    let cancelled = false;

    const run = async () => {
      setArchitectureJob({ status: 'queued', message: 'Queued repository workflow extraction' });
      try {
        const result = await resolveStartedJob(
          await startArchitectureAnalysis(repoId),
          getArchitectureJob,
          { onUpdate: (job) => !cancelled && setArchitectureJob({ status: job.status, message: job.message }) },
        );
        if (!cancelled && result) {
          setArchitectureData(result.analysis);
          setGraphData(result.graph);
          setArchitectureJob({ status: 'completed', message: 'Workflows ready' });
        }
      } catch (error) {
        if (!cancelled) setArchitectureJob({ status: 'failed', message: error.message });
      }
    };

    run();
    return () => {
      cancelled = true;
    };
  }, [repoId, workflows.length, setArchitectureData, setGraphData]);

  const generateFromRepository = async () => {
    setIsGenerating(true);
    try {
      // Get workflow from backend API
      const response = await getWorkflow(repoId);
      if (response.data?.workflow) {
        setDiagram(response.data.workflow);
      } else {
        // Fallback to existing workflow transformation
        setDiagram(workflowsToReactFlow(workflows));
      }
    } catch (error) {
      console.error('Failed to generate workflow:', error);
      // Fallback to existing workflow transformation
      setDiagram(workflowsToReactFlow(workflows));
    } finally {
      setIsGenerating(false);
    }
  };

  const action = (
    <div className="flex items-center gap-2">
      <span className="inline-flex items-center gap-2 rounded-lg border border-emerald-400/20 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">
        <GitBranch className="h-4 w-4" />
        {workflows.length} workflows
      </span>
      <button
        onClick={generateFromRepository}
        disabled={isGenerating}
        className="inline-flex items-center gap-2 rounded-lg border border-cyan-400/25 bg-cyan-500/12 px-3 py-2 text-sm font-medium text-cyan-200 transition-colors hover:bg-cyan-500/20 disabled:cursor-not-allowed disabled:opacity-45"
      >
        {isGenerating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
        Generate
      </button>
    </div>
  );

  return (
    <PageWrapper title="Workflow Designer" subtitle="Repository workflows translated into an editable process map" action={action}>
      {workflows.length === 0 && (
        <div className="mb-4 flex items-center gap-3 rounded-lg border border-cyan-400/25 bg-cyan-500/10 px-4 py-3 text-sm text-cyan-100">
          <Loader2 className="h-4 w-4 animate-spin" />
          {architectureJob.message || 'IBM Bob is extracting workflows from the repository.'}
        </div>
      )}
      <WorkflowDesigner initialNodes={diagram.nodes} initialEdges={diagram.edges} />
    </PageWrapper>
  );
}
