import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ingestRepo } from '../api/client';
import RepoInputForm from '../components/ingestion/RepoInputForm';
import ScanAnimation from '../components/ingestion/ScanAnimation';
import { useRepoStore } from '../store/useRepoStore';

const EXAMPLE_REPOS = [
  'https://github.com/tiangolo/fastapi',
  'https://github.com/expressjs/express',
  'https://github.com/django/django',
  'https://github.com/vercel/next.js',
];

const STEPS = [
  'Connecting to GitHub',
  'Cloning repository securely',
  'Scanning file structure',
  'Detecting frameworks and databases',
  'Parsing dependency graph',
  'Preparing IBM Bob jobs',
  'Repository ready',
];

export default function IngestionPage() {
  const [url, setUrl] = useState('');
  const [currentStep, setCurrentStep] = useState(0);
  const [error, setError] = useState('');
  const navigate = useNavigate();
  const {
    isIngesting,
    setIngesting,
    setRepoId,
    setRepoUrl,
    setIngestionData,
    setArchitectureData,
    setGraphData,
    setMetricsData,
  } = useRepoStore();

  const runProgress = async () => {
    for (let index = 0; index < STEPS.length; index += 1) {
      setCurrentStep(index);
      await new Promise((resolve) => window.setTimeout(resolve, 650));
    }
  };

  const handleIngest = async () => {
    if (!url.trim()) return;
    setError('');
    setIngesting(true);
    setCurrentStep(0);
    const progress = runProgress();
    try {
      const ingestResponse = await ingestRepo(url.trim());
      const repoId = ingestResponse.data.repo_id;
      setRepoId(repoId);
      setRepoUrl(url.trim());
      setIngestionData({ ...ingestResponse.data, github_url: url.trim() });
      setArchitectureData(null);
      setGraphData(null);
      setMetricsData(null);

      await progress;
      setCurrentStep(STEPS.length - 1);
      window.setTimeout(() => navigate('/dashboard'), 400);
    } catch (caught) {
      setError(caught?.response?.data?.detail || caught.message || 'Repository analysis failed.');
    } finally {
      setIngesting(false);
    }
  };

  if (isIngesting) {
    return (
      <div className="min-h-screen px-5 py-10">
        <ScanAnimation steps={STEPS} currentStep={currentStep} />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-5 py-12">
      <motion.div initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} className="w-full max-w-3xl">
        <div className="mb-8 text-center">
          <img src="/logo.svg" alt="CodeAtlas logo" className="mx-auto mb-5 h-14 w-14" />
          <h1 className="font-display text-4xl font-bold text-white">Connect Your Repository</h1>
          <p className="mt-3 text-slate-400">IBM Bob will analyze architecture, risks, metrics, and documentation context.</p>
        </div>
        <RepoInputForm value={url} onChange={setUrl} onSubmit={handleIngest} examples={EXAMPLE_REPOS} />
        {error && <div className="mt-4 rounded-lg border border-red-400/25 bg-red-500/10 p-3 text-sm text-red-200">{error}</div>}
      </motion.div>
    </div>
  );
}
