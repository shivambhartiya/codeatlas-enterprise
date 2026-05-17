import { Scatter, ScatterChart, ResponsiveContainer, Tooltip, XAxis, YAxis, CartesianGrid } from 'recharts';

export default function DependencyDensity({ metrics }) {
  const data = [
    { name: 'Dependencies', x: metrics?.total_dependencies || 0, y: metrics?.dependency_density || 0.1 },
    { name: 'Frameworks', x: (metrics?.framework_count || 0) * 4, y: metrics?.framework_count || 0 },
    { name: 'Languages', x: (metrics?.language_count || 0) * 3, y: metrics?.language_count || 0 },
  ];

  return (
    <div className="rounded-lg border border-white/10 bg-white/[0.04] p-5">
      <h3 className="mb-4 text-sm font-semibold text-white">Dependency Density</h3>
      <div className="h-52">
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 12, right: 12, bottom: 8, left: -18 }}>
            <CartesianGrid stroke="rgba(255,255,255,0.06)" />
            <XAxis dataKey="x" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 11 }} />
            <YAxis dataKey="y" stroke="#64748b" tick={{ fill: '#64748b', fontSize: 11 }} />
            <Tooltip cursor={{ strokeDasharray: '3 3' }} contentStyle={{ background: '#0f172a', border: '1px solid rgba(255,255,255,0.1)', color: '#e2e8f0' }} />
            <Scatter data={data} fill="#38BDF8" />
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
