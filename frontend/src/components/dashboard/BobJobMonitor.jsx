import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Clock3, Loader2, RefreshCw, XCircle } from 'lucide-react';
import { getJobs } from '../../api/client';
import GlassCard from '../shared/GlassCard';

const STATUS_STYLES = {
  completed: 'border-emerald-400/25 bg-emerald-500/10 text-emerald-200',
  failed: 'border-red-400/25 bg-red-500/10 text-red-200',
  running: 'border-cyan-400/25 bg-cyan-500/10 text-cyan-200',
  queued: 'border-amber-400/25 bg-amber-500/10 text-amber-200',
};

function labelFor(job) {
  if (job.kind === 'documentation') {
    return `${job.payload?.doc_type || 'documentation'} docs`;
  }
  return job.kind;
}

function keyFor(job) {
  return `${job.kind}:${job.payload?.doc_type || ''}`;
}

function iconFor(status) {
  if (status === 'completed') return CheckCircle2;
  if (status === 'failed') return XCircle;
  if (status === 'queued') return Clock3;
  return Loader2;
}

function seconds(value) {
  if (value === null || value === undefined) return '0s';
  const number = Number(value) || 0;
  if (number < 60) return `${Math.round(number)}s`;
  const mins = Math.floor(number / 60);
  const secs = Math.round(number % 60);
  return `${mins}m ${secs}s`;
}

function jobMessage(job) {
  if (job.status === 'failed' && job.error) return job.error;
  return job.message || job.status;
}

export default function BobJobMonitor({ repoId, onJobs }) {
  const [jobs, setJobs] = useState([]);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!repoId) return undefined;
    let cancelled = false;

    const refresh = async () => {
      try {
        const response = await getJobs(repoId);
        if (!cancelled) {
          const nextJobs = response.data.jobs || [];
          setJobs(nextJobs);
          onJobs?.(nextJobs);
          setError('');
        }
      } catch (caught) {
        if (!cancelled) setError(caught.message || 'Unable to read Bob jobs.');
      }
    };

    refresh();
    const timer = window.setInterval(refresh, 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [repoId, onJobs]);

  const visibleJobs = useMemo(() => {
    const seen = new Set();
    return jobs
      .filter((job) => {
        const key = keyFor(job);
        if (seen.has(key)) return false;
        seen.add(key);
        return true;
      })
      .slice(0, 5);
  }, [jobs]);
  const runningCount = jobs.filter((job) => ['queued', 'running'].includes(job.status)).length;

  if (!repoId) return null;

  return (
    <GlassCard>
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-white">Bob Job Monitor</h3>
          <p className="text-xs text-slate-500">{runningCount ? `${runningCount} active task${runningCount === 1 ? '' : 's'}` : 'No active Bob tasks'}</p>
        </div>
        <span className="inline-flex items-center gap-2 rounded-lg border border-cyan-400/20 bg-cyan-500/10 px-3 py-1.5 text-xs text-cyan-100">
          <RefreshCw className="h-3.5 w-3.5" />
          Live
        </span>
      </div>

      {error && <p className="rounded-lg border border-red-400/20 bg-red-500/10 p-3 text-xs text-red-200">{error}</p>}

      <div className="space-y-2">
        {visibleJobs.length === 0 && !error && (
          <div className="rounded-lg border border-white/10 bg-white/[0.03] p-3 text-sm text-slate-500">
            Bob tasks appear here as soon as analysis starts.
          </div>
        )}

        {visibleJobs.map((job) => {
          const Icon = iconFor(job.status);
          const style = STATUS_STYLES[job.status] || STATUS_STYLES.queued;
          const runtime = job.status === 'completed' || job.status === 'failed' ? job.runtime_seconds : job.elapsed_seconds;
          const progress = Math.min(96, Math.max(8, ((Number(job.elapsed_seconds) || 0) / Math.max(Number(job.timeout_seconds) || 600, 1)) * 100));
          return (
            <div key={job.job_id} className={`rounded-lg border p-3 ${style}`}>
              <div className="mb-2 flex items-center gap-3">
                <Icon className={`h-4 w-4 flex-shrink-0 ${job.status === 'running' ? 'animate-spin' : ''}`} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold capitalize">{labelFor(job)}</p>
                  <p className="path-text text-xs opacity-80">{jobMessage(job)}</p>
                </div>
                <span className="font-mono text-xs">{seconds(runtime)}</span>
              </div>
              {job.status !== 'completed' && job.status !== 'failed' && (
                <div className="h-1.5 overflow-hidden rounded-full bg-slate-950/60">
                  <div className="h-full rounded-full bg-current transition-all" style={{ width: `${progress}%` }} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    </GlassCard>
  );
}
