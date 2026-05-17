import { useNavigate } from 'react-router-dom';
import { ArrowRight, BarChart3, FileText, GitBranch, MessageSquare, Network, ShieldAlert, Workflow } from 'lucide-react';
import { motion } from 'framer-motion';

const FEATURES = [
  { icon: GitBranch, title: 'Architecture Intelligence', desc: 'Service maps and dependency graphs generated from real repository context.' },
  { icon: ShieldAlert, title: 'Change Risk Prediction', desc: 'Blast-radius analysis for risky files before a change ships.' },
  { icon: MessageSquare, title: 'Repository Q&A', desc: 'Technical answers grounded in scanned files and detected architecture.' },
  { icon: FileText, title: 'Documentation Automation', desc: 'Onboarding guides, API references, and ADRs in one click.' },
  { icon: BarChart3, title: 'Engineering Metrics', desc: 'Health, complexity, dependency density, and onboarding impact.' },
  { icon: Workflow, title: 'Workflow Designer', desc: 'Business and platform workflows translated into interactive process maps.' },
];

function PreviewGraph() {
  const nodes = [
    ['Frontend', 'Client', '#3B82F6', 'left-[8%] top-[18%]'],
    ['API Gateway', 'REST', '#06B6D4', 'left-[38%] top-[10%]'],
    ['Risk Engine', 'Bob', '#F59E0B', 'left-[64%] top-[30%]'],
    ['Repo Scanner', 'Ingest', '#10B981', 'left-[18%] top-[58%]'],
    ['Graph Builder', 'Flow', '#8B5CF6', 'left-[48%] top-[62%]'],
  ];
  return (
    <div className="relative mx-auto mt-16 h-[340px] max-w-4xl overflow-hidden rounded-lg border border-white/10 bg-[#0a0f1a]">
      <div className="absolute inset-0 bg-[linear-gradient(90deg,rgba(255,255,255,0.05)_1px,transparent_1px),linear-gradient(0deg,rgba(255,255,255,0.05)_1px,transparent_1px)] bg-[length:36px_36px]" />
      <svg className="absolute inset-0 h-full w-full" viewBox="0 0 800 340" preserveAspectRatio="none">
        <path d="M160 85 C280 40 330 60 390 70" stroke="#38BDF8" strokeWidth="2" fill="none" strokeDasharray="8 7" />
        <path d="M470 82 C560 95 590 130 650 150" stroke="#F59E0B" strokeWidth="2" fill="none" strokeDasharray="8 7" />
        <path d="M230 230 C310 200 360 220 430 238" stroke="#10B981" strokeWidth="2" fill="none" strokeDasharray="8 7" />
        <path d="M470 238 C560 230 600 190 650 160" stroke="#8B5CF6" strokeWidth="2" fill="none" strokeDasharray="8 7" />
      </svg>
      {nodes.map(([label, type, color, position]) => (
        <div key={label} className={`absolute ${position} w-44 rounded-lg border bg-slate-950/90 p-3`} style={{ borderColor: `${color}66` }}>
          <div className="mb-2 flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: color }} />
            <p className="text-sm font-semibold text-white">{label}</p>
          </div>
          <span className="rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide" style={{ color, background: `${color}20` }}>
            {type}
          </span>
        </div>
      ))}
      <div className="absolute bottom-4 left-4 rounded-lg border border-white/10 bg-slate-950/85 px-3 py-2 font-mono text-xs text-slate-400">
        IBM Bob inference · Repository intelligence graph
      </div>
    </div>
  );
}

export default function LandingPage() {
  const navigate = useNavigate();

  return (
    <div className="min-h-screen">
      <nav className="flex items-center justify-between border-b border-white/10 px-5 py-4 md:px-8">
        <div className="flex items-center gap-3">
          <img src="/logo.svg" alt="CodeAtlas logo" className="h-9 w-9" />
          <span className="font-display font-bold text-white">CodeAtlas Enterprise</span>
        </div>
        <button onClick={() => navigate('/ingest')} className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 transition-colors hover:bg-cyan-300">
          Start <ArrowRight className="h-4 w-4" />
        </button>
      </nav>

      <main className="px-5 py-16 md:px-8 md:py-20">
        <motion.section initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} className="mx-auto max-w-6xl text-center">
          <div className="mb-7 inline-flex items-center gap-2 rounded-full border border-cyan-400/20 bg-cyan-500/8 px-4 py-2">
            <Network className="h-4 w-4 text-cyan-300" />
            <span className="text-xs font-medium text-cyan-200">IBM Bob-Powered Engineering Intelligence</span>
          </div>
          <h1 className="font-display text-5xl font-extrabold leading-[1.05] text-white md:text-7xl">CodeAtlas Enterprise</h1>
          <p className="mx-auto mt-6 max-w-3xl text-lg leading-8 text-slate-400 md:text-xl">
            Turn complex codebases into actionable engineering intelligence with architecture maps, risk prediction, onboarding automation, and repository knowledge systems.
          </p>
          <div className="mt-9 flex justify-center">
            <motion.button
              whileTap={{ scale: 0.98 }}
              onClick={() => navigate('/ingest')}
              className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-7 py-4 text-base font-bold text-slate-950 transition-colors hover:bg-cyan-300"
            >
              Analyze Repository <ArrowRight className="h-5 w-5" />
            </motion.button>
          </div>
          <PreviewGraph />
        </motion.section>

        <section className="mx-auto mt-14 grid max-w-6xl gap-4 md:grid-cols-2 xl:grid-cols-3">
          {FEATURES.map((feature, index) => {
            const Icon = feature.icon;
            return (
              <motion.div
                key={feature.title}
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ delay: index * 0.04 }}
                className="rounded-lg border border-white/10 bg-white/[0.04] p-5"
              >
                <Icon className="mb-3 h-6 w-6 text-cyan-300" />
                <h3 className="text-sm font-semibold text-white">{feature.title}</h3>
                <p className="mt-2 text-sm leading-6 text-slate-500">{feature.desc}</p>
              </motion.div>
            );
          })}
        </section>
      </main>
    </div>
  );
}
