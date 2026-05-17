import { Activity, Boxes, FileCode2, GitBranch, HeartPulse, Library, Timer, Wrench } from 'lucide-react';
import { motion } from 'framer-motion';
import AnimatedCounter from '../shared/AnimatedCounter';

export default function MetricsGrid({ metrics }) {
  if (!metrics) return null;
  const items = [
    { label: 'Complexity', value: metrics.complexity_score, suffix: '/100', color: '#38BDF8', icon: Activity },
    { label: 'Health', value: metrics.health_score, suffix: '/100', color: '#10B981', icon: HeartPulse },
    { label: 'Documentation', value: metrics.documentation_coverage, suffix: '%', color: '#3B82F6', icon: FileCode2 },
    { label: 'Tech Debt', value: metrics.technical_debt_score, suffix: '/100', color: '#F59E0B', icon: Wrench },
    { label: 'Files', value: metrics.total_files, suffix: '', color: '#8B5CF6', icon: Boxes },
    { label: 'Lines', value: metrics.total_lines, suffix: '', color: '#06B6D4', icon: GitBranch },
    { label: 'Dependencies', value: metrics.total_dependencies, suffix: '', color: '#F97316', icon: Library },
    { label: 'Hours Saved', value: metrics.onboarding_hours_saved, suffix: 'h', color: '#34D399', icon: Timer },
  ];

  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {items.map((item, index) => {
        const Icon = item.icon;
        return (
          <motion.div
            key={item.label}
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: index * 0.04 }}
            className="rounded-lg border border-white/10 bg-white/[0.04] p-5"
          >
            <div className="mb-4 flex items-center justify-between">
              <span className="text-xs text-slate-500">{item.label}</span>
              <span className="flex h-8 w-8 items-center justify-center rounded-lg" style={{ background: `${item.color}18` }}>
                <Icon className="h-4 w-4" style={{ color: item.color }} />
              </span>
            </div>
            <div className="flex items-baseline gap-1">
              <AnimatedCounter value={item.value} className="font-display text-3xl font-bold text-white" />
              <span className="text-sm font-semibold" style={{ color: item.color }}>
                {item.suffix}
              </span>
            </div>
          </motion.div>
        );
      })}
    </div>
  );
}
