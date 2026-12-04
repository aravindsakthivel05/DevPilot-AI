import { useEffect, useRef } from 'react';
import { ArrowUpRight, BookOpen, GitCompareArrows, GitFork, Loader2, X } from 'lucide-react';
import { useElapsed } from './AnswerProgress';
import { formatDuration, plainAnswer } from './answerText';

export const comparisonModels = [
  { id: 'qwen2.5-coder:14b', label: 'Qwen 14B' },
  { id: 'qwen3-saluki', label: 'Saluki 27B' },
];

export function answerStatus(result) {
  if (result.abstained) return 'Cannot determine from snapshot';
  if (!result.generated) return 'Evidence report';
  return result.partial ? 'Partial answer' : 'Repository answer';
}

export function EvidenceInspector({ result, number, onSelect, onClose, openFile, openMap }) {
  const panel = useRef(null);
  useEffect(() => {
    panel.current?.focus({ preventScroll: true });
    if (window.matchMedia('(max-width: 1000px)').matches)
      panel.current?.scrollIntoView({ block: 'start' });
  }, []);
  const source = result.evidence[number - 1];
  const context = result.generation_context?.find((entry) => entry.source_id === number);
  const spans = (result.claims || [])
    .flatMap((claim) => claim.citations || [])
    .filter((citation) => citation.source_id === number);
  if (!source) return null;
  const text = context?.source ?? source.source ?? '';
  const lines = text.split('\n');
  const first = spans[0]?.start_line || source.start_line;
  return (
    <aside
      ref={panel}
      tabIndex={-1}
      className="investigation-inspector"
      aria-label="Source evidence"
    >
      <div className="investigation-inspector-top">
        <h3>
          <BookOpen size={16} aria-hidden="true" /> Source evidence
        </h3>
        <button
          type="button"
          className="investigation-icon-button"
          aria-label="Close evidence"
          onClick={onClose}
        >
          <X size={17} />
        </button>
      </div>
      <label className="investigation-source-picker">
        <span>Source</span>
        <select value={number} onChange={(event) => onSelect(Number(event.target.value))}>
          {result.evidence.map((entry, index) => (
            <option key={entry.id} value={index + 1}>
              [{index + 1}] {entry.qualified || entry.name}
            </option>
          ))}
        </select>
      </label>
      <div className="investigation-source-meta">
        <code>{source.path}</code>
        <span>{context ? 'Model excerpt' : 'Retrieved excerpt'}</span>
      </div>
      <pre className="investigation-source-lines" aria-label="Source excerpt">
        {lines.map((line, index) => {
          const lineNumber = context
            ? context.source_line_numbers[index]
            : source.start_line + index;
          const cited =
            Number.isInteger(lineNumber) &&
            spans.some((span) => lineNumber >= span.start_line && lineNumber <= span.end_line);
          return (
            <span key={index} className={cited ? 'is-cited' : undefined}>
              <span aria-hidden="true">{lineNumber ?? ''}</span>
              <code>{line}</code>
            </span>
          );
        })}
      </pre>
      <div className="investigation-actions">
        <button type="button" className="button" onClick={() => openFile(source.path, first)}>
          Open file <ArrowUpRight size={13} />
        </button>
        {result.ontology?.paths?.length > 0 && (
          <button type="button" className="button" onClick={openMap}>
            Show on map <GitFork size={13} />
          </button>
        )}
      </div>
    </aside>
  );
}

function detailsCovered(result) {
  const aspects = result.aspect_statuses || [];
  if (!aspects.length) return null;
  const answered = aspects.filter((aspect) => aspect.status === 'supported').length;
  return `${answered}/${aspects.length} question parts answered`;
}

export function ModelComparison({ run, onUseAnswer, preferred, onPrefer, onCancel, onClose }) {
  const elapsed = useElapsed(run.running ? run.startedAt : null);
  const position = comparisonModels.findIndex((model) => model.id === run.running) + 1;
  return (
    <section className="model-comparison" aria-label="Model comparison">
      <div className="model-comparison-header">
        <h3>
          <GitCompareArrows size={17} aria-hidden="true" /> Model comparison
        </h3>
        {run.running ? (
          <button type="button" className="button" onClick={onCancel}>
            <X size={14} aria-hidden="true" /> Cancel
          </button>
        ) : (
          <button
            type="button"
            className="investigation-icon-button"
            aria-label="Close model comparison"
            onClick={onClose}
          >
            <X size={17} />
          </button>
        )}
      </div>
      <p className="model-comparison-question">{run.question}</p>
      {run.running && (
        <p role="status" className="model-comparison-status">
          <Loader2 size={14} className="spin" aria-hidden="true" />
          Model {position} of {comparisonModels.length}:{' '}
          {comparisonModels.find((model) => model.id === run.running)?.label} ·{' '}
          {formatDuration(elapsed)} elapsed. The models run one after the other, usually 2–5 minutes
          each.
        </p>
      )}
      <div className="model-comparison-grid">
        {comparisonModels.map((model) => {
          const entry = run.entries[model.id];
          const result = entry?.result;
          const running = run.running === model.id;
          return (
            <article
              key={model.id}
              className={
                [preferred === model.id && 'is-preferred', running && 'is-running']
                  .filter(Boolean)
                  .join(' ') || undefined
              }
            >
              <div className="model-comparison-title">
                <h4>{model.label}</h4>
                {result && <span>{(result.elapsed_ms / 1000).toFixed(1)}s</span>}
                {running && <span>{formatDuration(elapsed)}</span>}
              </div>
              {entry?.error && <p className="warning">{entry.error}</p>}
              {entry?.cancelled && <p className="muted-note">Cancelled.</p>}
              {!entry && (
                <p className="muted-note">
                  {running
                    ? 'Finding sources, writing and checking the answer…'
                    : run.running
                      ? 'Waiting for the previous model to finish'
                      : 'Not run'}
                </p>
              )}
              {result && (
                <>
                  <div className="model-comparison-meta">
                    {answerStatus(result)} · {result.evidence.length} sources
                    {detailsCovered(result) && ` · ${detailsCovered(result)}`}
                  </div>
                  {result.warning && <p className="warning">{result.warning}</p>}
                  <p className="model-comparison-answer">
                    {plainAnswer(result.answer, result.aspect_statuses)}
                  </p>
                  <div className="investigation-actions">
                    <button type="button" className="button" onClick={() => onUseAnswer(result)}>
                      Open answer
                    </button>
                    {result.generated && (
                      <button
                        type="button"
                        className="button"
                        aria-pressed={preferred === model.id}
                        onClick={() => onPrefer(model.id)}
                      >
                        {preferred === model.id ? 'Preferred' : 'Prefer this answer'}
                      </button>
                    )}
                  </div>
                </>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}
