import { useEffect, useId, useState } from 'react';
import mermaid from 'mermaid';
import { Code2, Network } from 'lucide-react';

mermaid.initialize({
  startOnLoad: false,
  securityLevel: 'loose',
  theme: 'dark',
  themeVariables: {
    background: '#080b14',
    mainBkg: '#111827',
    primaryColor: '#111827',
    primaryTextColor: '#e5e7eb',
    primaryBorderColor: '#38bdf8',
    lineColor: '#7dd3fc',
    secondaryColor: '#1e293b',
    tertiaryColor: '#0f172a',
    clusterBkg: '#0f172a',
    clusterBorder: '#334155',
    fontFamily: 'Inter, sans-serif',
  },
});

export default function MermaidDiagram({ chart }) {
  const rawId = useId();
  const renderId = `mermaid-${rawId.replace(/[^a-zA-Z0-9_-]/g, '')}`;
  const [svg, setSvg] = useState('');
  const [error, setError] = useState('');
  const diagramTitle = extractMermaidTitle(chart);

  useEffect(() => {
    let cancelled = false;
    const source = cleanMermaid(chart);

    if (!source) {
      setSvg('');
      setError('');
      return undefined;
    }

    mermaid
      .render(renderId, source)
      .then(({ svg: rendered }) => {
        if (!cancelled) {
          setSvg(rendered);
          setError('');
        }
      })
      .catch((caught) => {
        if (!cancelled) {
          setSvg('');
          setError(caught?.message || 'Unable to render Mermaid diagram.');
        }
      });

    return () => {
      cancelled = true;
    };
  }, [chart, renderId]);

  if (!chart) {
    return null;
  }

  return (
    <section className="overflow-hidden rounded-lg border border-white/10 bg-[#080b14]">
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
        <div className="flex items-center gap-2">
          <Network className="h-4 w-4 text-cyan-300" />
          <h3 className="text-sm font-semibold text-white">{diagramTitle || 'Architecture Diagram'}</h3>
        </div>
        <span className="inline-flex items-center gap-1 rounded-md border border-cyan-400/25 bg-cyan-500/10 px-2 py-1 text-[11px] text-cyan-100">
          <Code2 className="h-3 w-3" />
          Mermaid
        </span>
      </div>

      {svg ? (
        <div className="overflow-auto p-4">
          <div className="min-w-[760px] [&_svg]:mx-auto [&_svg]:max-w-none" dangerouslySetInnerHTML={{ __html: svg }} />
        </div>
      ) : (
        <div className="p-4">
          <p className="mb-3 text-sm text-amber-200">{error || 'Preparing diagram...'}</p>
          <pre className="max-h-[420px] overflow-auto rounded-lg border border-white/10 bg-slate-950/70 p-4 text-xs leading-5 text-slate-300">
            {cleanMermaid(chart)}
          </pre>
        </div>
      )}
    </section>
  );
}

function cleanMermaid(value) {
  let text = String(value || '')
    .replace(/^```mermaid/i, '')
    .replace(/^```/i, '')
    .replace(/```$/i, '')
    .trim();
  if (text.startsWith('---')) {
    const end = text.indexOf('---', 3);
    if (end > 0) {
      text = text.slice(end + 3).trim();
    }
  }
  return text;
}

function extractMermaidTitle(value) {
  const raw = String(value || '');
  const frontmatter = raw.match(/^---\s*\n([\s\S]*?)\n---/);
  if (!frontmatter) {
    return '';
  }
  const match = frontmatter[1].match(/^title:\s*(.+)$/im);
  return match ? match[1].trim() : '';
}
