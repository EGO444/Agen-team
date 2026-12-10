import React, { useState } from 'react';
import { Copy, Check, Eye, Code2 } from 'lucide-react';
import { getApiBase } from './api.js';

function CodeBlock({ lang, code }) {
  const [copied, setCopied] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(lang === 'svg');
  const isSvg = lang === 'svg';
  const isHtml = lang === 'html';

  const handleCopy = (e) => {
    e.stopPropagation();
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  return (
    <div
      onClick={(e) => e.stopPropagation()}
      className="my-3 rounded-xl overflow-hidden border border-[#2D214A] bg-[#0B0813] shadow-md"
    >
      <div className="flex items-center justify-between px-3.5 py-1.5 bg-[#151024] border-b border-[#241A3D] text-[11px] text-slate-400">
        <span className="font-mono font-medium text-purple-300">{lang || 'code'}</span>
        <div className="flex items-center gap-3">
          {(isSvg || isHtml) && (
            <button
              onClick={() => setPreviewOpen(!previewOpen)}
              className="flex items-center gap-1 text-purple-300 hover:text-white transition cursor-pointer"
            >
              {previewOpen ? <Code2 className="w-3 h-3" /> : <Eye className="w-3 h-3" />}
              {previewOpen ? 'ดูโค้ด' : 'พรีวิว'}
            </button>
          )}
          <button
            onClick={handleCopy}
            className="flex items-center gap-1 hover:text-slate-100 transition cursor-pointer"
          >
            {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
            {copied ? 'คัดลอกแล้ว' : 'คัดลอก'}
          </button>
        </div>
      </div>
      {previewOpen && isSvg ? (
        <div
          className="p-4 bg-[#09070F] flex items-center justify-center overflow-x-auto"
          dangerouslySetInnerHTML={{ __html: code }}
        />
      ) : previewOpen && isHtml ? (
        <iframe
          title="html-preview"
          srcDoc={code}
          sandbox="allow-scripts"
          className="w-full h-80 bg-white border-0"
        />
      ) : (
        <pre className="p-3.5 text-xs font-mono text-emerald-300 overflow-x-auto leading-relaxed">
          {code}
        </pre>
      )}
    </div>
  );
}

function renderInline(text) {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\(https?:\/\/[^)]+\)|https?:\/\/[^\s)]+)/g);
  return parts.map((part, i) => {
    if (part.startsWith('`') && part.endsWith('`')) {
      return (
        <code
          key={i}
          className="px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300 font-mono text-[12px] border border-purple-500/25"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={i} className="font-semibold text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    const mdLink = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
    if (mdLink) {
      return (
        <a
          key={i}
          href={mdLink[2]}
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          className="text-purple-300 underline decoration-purple-500/50 hover:text-purple-200"
        >
          {mdLink[1]}
        </a>
      );
    }
    if (part.startsWith('http://') || part.startsWith('https://')) {
      return (
        <a
          key={i}
          href={part}
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          className="text-purple-300 underline decoration-purple-500/50 hover:text-purple-200 break-all"
        >
          {part}
        </a>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

export default function MarkdownMessage({ content, large = false }) {
  const blocks = (content || '').split(/(```[\s\S]*?```)/g);

  return (
    <div className={`space-y-2.5 ${large ? 'text-[15px] leading-7' : 'text-sm leading-relaxed'} text-slate-200`}>
      {blocks.map((block, idx) => {
        if (block.startsWith('```') && block.endsWith('```')) {
          const inner = block.slice(3, -3);
          const firstNewline = inner.indexOf('\n');
          const lang = firstNewline >= 0 ? inner.slice(0, firstNewline).trim() : '';
          const code = firstNewline >= 0 ? inner.slice(firstNewline + 1) : inner;
          return <CodeBlock key={idx} lang={lang} code={code} />;
        }

        const lines = block.split('\n');
        return (
          <div key={idx} className="space-y-1.5">
            {lines.map((line, lIdx) => {
              const trimmed = line.trim();
              if (!trimmed) return <div key={lIdx} className="h-1" />;
              if (trimmed.startsWith('### ')) {
                return (
                  <h4 key={lIdx} className="text-sm font-bold text-purple-300 pt-1">
                    {renderInline(trimmed.slice(4))}
                  </h4>
                );
              }
              if (trimmed.startsWith('## ')) {
                return (
                  <h3 key={lIdx} className="text-base font-bold text-white pt-1.5">
                    {renderInline(trimmed.slice(3))}
                  </h3>
                );
              }
              if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
                return (
                  <div key={lIdx} className="flex items-start gap-2.5 pl-1">
                    <span className="mt-2 w-1.5 h-1.5 rounded-full bg-purple-400 shrink-0" />
                    <div>{renderInline(trimmed.slice(2))}</div>
                  </div>
                );
              }
              const imgMatch = trimmed.match(/^!\[([^\]]*)\]\(((?:https?:\/\/|\/images\/)[^)]+)\)$/);
              if (imgMatch) {
                const srcUrl = imgMatch[2].startsWith('/images/')
                  ? `${getApiBase()}${imgMatch[2]}`
                  : imgMatch[2];
                return (
                  <div key={lIdx} className="my-2">
                    <img
                      src={srcUrl}
                      alt={imgMatch[1] || 'image'}
                      className="max-w-full max-h-80 rounded-xl border border-[#2D214A] shadow-lg"
                    />
                  </div>
                );
              }
              return <p key={lIdx}>{renderInline(line)}</p>;
            })}
          </div>
        );
      })}
    </div>
  );
}
