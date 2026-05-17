const TONES = {
  framework: 'border-cyan-400/25 bg-cyan-500/10 text-cyan-200',
  database: 'border-emerald-400/25 bg-emerald-500/10 text-emerald-200',
  devops: 'border-amber-400/25 bg-amber-500/10 text-amber-200',
  language: 'border-slate-400/20 bg-slate-400/10 text-slate-200',
  api: 'border-blue-400/25 bg-blue-500/10 text-blue-200',
};

export default function TechBadges({ technologies }) {
  if (!technologies) return null;
  const items = [
    ...(technologies.frameworks || []).map((label) => ({ label, tone: 'framework' })),
    ...(technologies.databases || []).map((label) => ({ label, tone: 'database' })),
    ...(technologies.devops || []).map((label) => ({ label, tone: 'devops' })),
    ...(technologies.apis || []).map((label) => ({ label, tone: 'api' })),
    ...(technologies.languages || []).slice(0, 6).map((language) => ({ label: language.name, tone: 'language' })),
  ];

  return (
    <div className="flex flex-wrap gap-2">
      {items.map((item) => (
        <span key={`${item.tone}-${item.label}`} className={`rounded-full border px-3 py-1 text-xs font-medium ${TONES[item.tone]}`}>
          {item.label}
        </span>
      ))}
    </div>
  );
}
