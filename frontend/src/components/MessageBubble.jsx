import { useState } from 'react';
import { Check, Copy, Globe, Volume2, Square } from 'lucide-react';

function isSafeHref(url) {
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' || parsed.protocol === 'http:';
  } catch {
    return false;
  }
}

function renderInline(text, keyPrefix) {
  const parts = [];
  const regex = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^)]+\)|https?:\/\/[^\s)]+)/g;
  let lastIndex = 0;
  let match;
  let idx = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith('**') && token.endsWith('**')) {
      parts.push(<strong key={`${keyPrefix}-b-${idx++}`} className="font-semibold text-gray-100">{token.slice(2, -2)}</strong>);
    } else if (token.startsWith('`') && token.endsWith('`')) {
      parts.push(
        <code key={`${keyPrefix}-c-${idx++}`} className="px-1.5 py-0.5 rounded bg-gray-800/80 text-cyan-300 text-[0.9em]">
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith('[')) {
      const m = token.match(/^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/);
      if (m && isSafeHref(m[2])) {
        parts.push(
          <a
            key={`${keyPrefix}-l-${idx++}`}
            href={m[2]}
            target="_blank"
            rel="noopener noreferrer"
            className="text-cyan-400 underline underline-offset-2 hover:text-cyan-300 break-all"
          >
            {m[1]}
          </a>
        );
      } else {
        parts.push(token);
      }
    } else if (isSafeHref(token)) {
      parts.push(
        <a
          key={`${keyPrefix}-u-${idx++}`}
          href={token}
          target="_blank"
          rel="noopener noreferrer"
          className="text-cyan-400 underline underline-offset-2 hover:text-cyan-300 break-all"
        >
          {token}
        </a>
      );
    } else {
      parts.push(token);
    }
    lastIndex = regex.lastIndex;
  }
  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

function CodeBlock({ language, code }) {
  const [copied, setCopied] = useState(false);
  const copyCode = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard API unavailable in non-HTTPS contexts.
    }
  };
  return (
    <div className="my-2.5 rounded-lg border border-gray-800 bg-[#050607] overflow-hidden">
      <div className="flex items-center justify-between px-3 py-1.5 bg-gray-900/80 border-b border-gray-800 text-[10px] font-mono text-gray-400">
        <span>{language || 'code'}</span>
        <button
          type="button"
          onClick={copyCode}
          className="flex items-center gap-1 hover:text-cyan-300 transition-colors"
        >
          {copied ? <Check size={11} /> : <Copy size={11} />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="p-3 overflow-x-auto text-xs font-mono text-cyan-100 leading-relaxed">
        <code>{code}</code>
      </pre>
    </div>
  );
}

function FormattedContent({ text }) {
  if (!text) return null;
  const blocks = [];
  const fenceRegex = /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g;
  let lastIndex = 0;
  let match;
  let bIdx = 0;

  while ((match = fenceRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      blocks.push({ type: 'text', value: text.slice(lastIndex, match.index), key: bIdx++ });
    }
    blocks.push({ type: 'code', lang: match[1], value: match[2].replace(/\n$/, ''), key: bIdx++ });
    lastIndex = fenceRegex.lastIndex;
  }
  if (lastIndex < text.length) {
    blocks.push({ type: 'text', value: text.slice(lastIndex), key: bIdx });
  }

  return blocks.map((block) => {
    if (block.type === 'code') {
      return <CodeBlock key={block.key} language={block.lang} code={block.value} />;
    }
    const lines = block.value.split('\n');
    return (
      <div key={block.key} className="space-y-1.5">
        {lines.map((line, lineIdx) => {
          const trimmed = line.trim();
          if (!trimmed) return <div key={lineIdx} className="h-1" />;
          const heading = trimmed.match(/^(#{1,3})\s+(.*)$/);
          if (heading) {
            return (
              <p key={lineIdx} className="font-semibold text-cyan-100 text-sm pt-1">
                {renderInline(heading[2], `${block.key}-${lineIdx}`)}
              </p>
            );
          }
          const bullet = trimmed.match(/^[-*•]\s+(.*)$/);
          if (bullet) {
            return (
              <div key={lineIdx} className="flex items-start gap-2 pl-1">
                <span className="text-cyan-500 mt-1 text-[10px]">▸</span>
                <span className="flex-1 break-words">{renderInline(bullet[1], `${block.key}-${lineIdx}`)}</span>
              </div>
            );
          }
          const ordered = trimmed.match(/^(\d+)\.\s+(.*)$/);
          if (ordered) {
            return (
              <div key={lineIdx} className="flex items-start gap-2 pl-1">
                <span className="text-cyan-500 font-semibold shrink-0">{ordered[1]}.</span>
                <span className="flex-1 break-words">{renderInline(ordered[2], `${block.key}-${lineIdx}`)}</span>
              </div>
            );
          }
          return (
            <p key={lineIdx} className="break-words">
              {renderInline(line, `${block.key}-${lineIdx}`)}
            </p>
          );
        })}
      </div>
    );
  });
}

export default function MessageBubble({ msg, userName, isSpeaking, onSpeak, onStopSpeak }) {
  const isUser = msg.role === 'user';
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(msg.text || '');
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Ignore if clipboard blocked.
    }
  };

  return (
    <div className={`flex w-full ${isUser ? 'justify-end' : 'justify-start'}`}>
      {!isUser && (
        <span className="studio-mark mr-2.5 sm:mr-3" aria-hidden="true" />
      )}
      <div
        className={`max-w-[88%] sm:max-w-[78%] rounded-xl p-3.5 sm:p-4 min-w-0 ${
          isUser
            ? 'bg-[#102c3b] border border-[#31566a] text-cyan-50'
            : 'bg-[#101e2a] border border-[#244151] text-gray-200'
        }`}
      >
        <div className="flex justify-between items-center gap-3 mb-1.5">
          <span className="text-xs font-semibold text-cyan-200 truncate">
            {isUser ? (userName || 'You') : 'JARVIS'}
          </span>
          {msg.text && (
            <div className="flex items-center gap-1.5 shrink-0">
              {!isUser && (
                <button
                  type="button"
                  onClick={() => (isSpeaking ? onStopSpeak() : onSpeak(msg))}
                  aria-label={isSpeaking ? 'Stop speaking' : 'Read aloud'}
                  title={isSpeaking ? 'Stop speaking' : 'Read aloud'}
                  className={`p-1 rounded transition-colors ${
                    isSpeaking ? 'text-cyan-400 bg-cyan-950/40' : 'text-gray-500 hover:text-cyan-300'
                  }`}
                >
                  {isSpeaking ? <Square size={11} /> : <Volume2 size={12} />}
                </button>
              )}
              <button
                type="button"
                onClick={handleCopy}
                aria-label="Copy message"
                title="Copy message"
                className="p-1 rounded text-gray-500 hover:text-cyan-300 transition-colors"
              >
                {copied ? <Check size={12} className="text-emerald-400" /> : <Copy size={11} />}
              </button>
            </div>
          )}
        </div>

        {msg.image && (
          <img
            src={msg.image}
            alt="Attached image"
            className="max-w-full sm:max-w-xs rounded-lg mb-3 border border-gray-800"
          />
        )}

        <div className="text-sm sm:text-[15px] leading-relaxed">
          {msg.text ? (
            isUser ? <p className="whitespace-pre-wrap break-words">{msg.text}</p> : <FormattedContent text={msg.text} />
          ) : isUser ? null : (
            <span className="inline-block w-2 h-4 bg-cyan-400/70 animate-pulse rounded-sm" />
          )}
        </div>

        {msg.sources && msg.sources.length > 0 && (
          <div className="mt-3 pt-2.5 border-t border-cyan-950/60">
            <span className="text-[9px] text-cyan-500 font-mono flex items-center mb-1.5 uppercase tracking-wider">
              <Globe size={11} className="mr-1" /> Sources
            </span>
            <div className="flex flex-wrap gap-1.5">
              {msg.sources.slice(0, 4).map((src, idx) =>
                isSafeHref(src.uri) ? (
                  <a
                    key={`${src.uri}-${idx}`}
                    href={src.uri}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="max-w-full truncate text-[10px] font-mono px-2 py-1 rounded-md border border-gray-800 bg-gray-950/60 text-gray-400 hover:text-cyan-300 hover:border-cyan-800/60 transition-colors"
                  >
                    {src.title || src.uri}
                  </a>
                ) : null
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
