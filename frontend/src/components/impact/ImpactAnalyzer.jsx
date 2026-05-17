import { useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle, ChevronDown, ShieldAlert, Zap } from 'lucide-react';
import { motion } from 'framer-motion';
import { analyzeImpact } from '../../api/client';
import { useRepoStore } from '../../store/useRepoStore';
import { riskColor } from '../../utils/formatters';
import GlassCard from '../shared/GlassCard';
import ImpactGraph from './ImpactGraph';
import RiskBadge from './RiskBadge';
import RiskHeatmap from './RiskHeatmap';

const asList = (value) => {
  if (Array.isArray(value)) return value;
  if (!value) return [];
  return [value];
};

export default function ImpactAnalyzer() {
  const [targetFile, setTargetFile] = useState('');
  const { repoId, impactData, setImpactData, isAnalyzingImpact, setAnalyzingImpact, ingestionData } = useRepoStore();
  const fileList = useMemo(() => ingestionData?.structure?.files?.map((file) => file.path) || [], [ingestionData]);

  const handleAnalyze = async (file = targetFile) => {
    if (!file || !repoId) return;
    setTargetFile(file);
    setAnalyzingImpact(true);
    try {
      const response = await analyzeImpact(repoId, file);
      setImpactData({ ...response.data, target_file: file });
    } finally {
      setAnalyzingImpact(false);
    }
  };

  const color = riskColor(impactData?.risk_level);
  const recommendedTests = asList(impactData?.recommended_tests);
  const deploymentChecklist = asList(impactData?.deployment_checklist);

  return (
    <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
      <div className="space-y-5">
        <GlassCard>
          <div className="mb-4 flex items-center gap-2">
            <ShieldAlert className="h-5 w-5 text-amber-300" />
            <h3 className="font-semibold text-white">Change Impact Analyzer</h3>
          </div>
          <div className="flex flex-col gap-3 md:flex-row">
            <div className="relative flex-1">
              <select
                value={targetFile}
                onChange={(event) => setTargetFile(event.target.value)}
                className="w-full appearance-none overflow-hidden text-ellipsis whitespace-nowrap rounded-lg border border-white/10 bg-slate-950/70 px-4 py-3 pr-10 font-mono text-sm text-slate-200 outline-none focus:border-cyan-400/50"
              >
                <option value="">Select a file to analyze...</option>
                {fileList.map((file) => (
                  <option key={file} value={file}>
                    {file}
                  </option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
            </div>
            <motion.button
              whileTap={{ scale: 0.97 }}
              onClick={() => handleAnalyze()}
              disabled={!targetFile || isAnalyzingImpact}
              className="inline-flex items-center justify-center gap-2 rounded-lg border border-amber-400/25 bg-amber-500/12 px-5 py-3 text-sm font-semibold text-amber-200 transition-colors hover:bg-amber-500/20 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Zap className="h-4 w-4" />
              {isAnalyzingImpact ? 'Analyzing' : 'Analyze'}
            </motion.button>
          </div>
        </GlassCard>

        {impactData && !impactData.error && (
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="space-y-5">
            <div className="rounded-lg border p-5" style={{ borderColor: `${color}55`, background: `${color}12` }}>
              <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
                <div className="flex items-start gap-3">
                  <AlertTriangle className="mt-1 h-6 w-6" style={{ color }} />
                  <div>
                    <RiskBadge level={impactData.risk_level} />
                    <p className="mt-2 text-lg font-semibold text-white">{impactData.summary}</p>
                  </div>
                </div>
                <div className="text-left md:text-right">
                  <p className="font-display text-4xl font-bold" style={{ color }}>
                    {impactData.risk_score}
                  </p>
                  <p className="text-xs uppercase tracking-wide text-slate-500">Risk Score</p>
                </div>
              </div>
              <div className="mt-4 h-2 rounded-full bg-slate-900/80">
                <motion.div initial={{ width: 0 }} animate={{ width: `${impactData.risk_score}%` }} className="h-full rounded-full" style={{ background: color }} />
              </div>
            </div>

            <div className="grid gap-4 xl:grid-cols-2">
              <GlassCard>
                <h4 className="mb-3 text-sm font-semibold text-white">Blast Radius</h4>
                <ImpactGraph impact={impactData} />
              </GlassCard>
              <GlassCard>
                <h4 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
                  <CheckCircle className="h-4 w-4 text-emerald-300" />
                  Recommended Tests
                </h4>
                <div className="space-y-2">
                  {recommendedTests.map((test, index) => (
                    <div key={`${test}-${index}`} className="path-text rounded-lg border border-emerald-400/15 bg-emerald-500/[0.04] p-3 text-sm text-slate-300">
                      {test}
                    </div>
                  ))}
                </div>
              </GlassCard>
            </div>

            <GlassCard>
              <h4 className="mb-3 text-sm font-semibold text-white">Deployment Checklist</h4>
              <div className="grid gap-2 md:grid-cols-2">
                {deploymentChecklist.map((item, index) => (
                  <label key={`${item}-${index}`} className="flex min-w-0 items-start gap-3 rounded-lg border border-white/10 bg-white/[0.03] p-3 text-sm text-slate-300">
                    <input type="checkbox" className="h-4 w-4 rounded border-slate-600 bg-slate-900" />
                    <span className="path-text">{item}</span>
                  </label>
                ))}
              </div>
            </GlassCard>
          </motion.div>
        )}
      </div>

      <GlassCard className="h-fit">
        <h3 className="mb-4 text-sm font-semibold text-white">Risk Heatmap</h3>
        <RiskHeatmap files={ingestionData?.structure?.files || []} onSelect={handleAnalyze} />
      </GlassCard>
    </div>
  );
}
