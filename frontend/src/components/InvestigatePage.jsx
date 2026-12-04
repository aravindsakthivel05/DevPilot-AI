import { useEffect, useRef, useState } from 'react';
import { api, isAbort } from '../api';
import AnswerCoverage from './AnswerCoverage';
import AnswerProgress from './AnswerProgress';
import { answerSegments, capitalize } from './answerText';
import {
  answerStatus,
  comparisonModels,
  EvidenceInspector,
  ModelComparison,
} from './InvestigationTools';
import './investigation-tools.css';
import {
  AlertCircle,
  ArrowUpRight,
  ArrowUp,
  GitCompareArrows,
  Search,
  Layers,
  Plus,
  Check,
  ChevronRight,
  Loader2,
  Clock,
  ShieldCheck,
  Command,
} from 'lucide-react';

function CitedText({ text, result, activeNumber, onSelect }) {
  return text.split(/(\[\d+\])/g).map((part, index) => {
    const match = part.match(/^\[(\d+)\]$/);
    if (!match) return part;
    const number = Number(match[1]);
    return result.evidence[number - 1] ? (
      <button
        className="inline-citation"
        key={index}
        aria-label={`Open citation ${number}`}
        aria-pressed={activeNumber === number}
        onClick={() => onSelect(number)}
      >
        {part}
      </button>
    ) : (
      part
    );
  });
}

function AnswerBody({ result, activeNumber, onSelect }) {
  return (
    <div className="answer-text">
      {answerSegments(result.answer, result.aspect_statuses).map((segment, index) =>
        segment.type === 'gap' ? (
          <p className="answer-gap" key={index}>
            <AlertCircle size={14} aria-hidden="true" />
            <span>
              Not fully answered
              {segment.question ? (
                <>
                  : <q>{capitalize(segment.question)}</q>
                </>
              ) : (
                ` (part ${segment.id})`
              )}
              . Some requested details are not established by the source found.
            </span>
          </p>
        ) : (
          <p key={index}>
            <CitedText
              text={segment.text}
              result={result}
              activeNumber={activeNumber}
              onSelect={onSelect}
            />
          </p>
        ),
      )}
    </div>
  );
}

function SourceList({ result, activeNumber, onSelect, openFile }) {
  return (
    <ol className="source-list">
      {result.evidence.map((source, index) => (
        <li key={source.id} className={activeNumber === index + 1 ? 'is-active' : undefined}>
          <button
            type="button"
            className="source-row"
            aria-pressed={activeNumber === index + 1}
            onClick={() => onSelect(index + 1)}
          >
            <span className="citation">{index + 1}</span>
            <span className="source-row-main">
              <b>{source.qualified || source.name}</b>
              <small>
                {source.path}:{source.start_line}–{source.end_line}
                {source.reason && <> · {source.reason}</>}
              </small>
            </span>
            <span className="kind">{source.kind}</span>
          </button>
          <button
            type="button"
            className="source-row-open"
            aria-label={`Open ${source.path} in the code explorer`}
            onClick={() => openFile(source.path, source.start_line)}
          >
            <ArrowUpRight size={14} aria-hidden="true" />
          </button>
        </li>
      ))}
    </ol>
  );
}

function ResultMeta({ result }) {
  const calls =
    result.generation_diagnostics?.provider_calls ?? result.generation_diagnostics?.attempt_count;
  return (
    <div className="result-meta">
      <span>Execution: not run</span>
      {result.workflow && (
        <span>LangGraph · {result.workflow.retrieval_passes} search pass(es)</span>
      )}
      {result.generated && <span>Source identity and lines checked · meaning needs review</span>}
      <span>{result.semantic_used ? 'Semantic + structural context' : 'Text-based context'}</span>
      {result.usage?.total_tokens && <span>{result.usage.total_tokens} tokens</span>}
      {result.generation_diagnostics?.attempt_count > 0 && (
        <span>
          Model {calls} call{calls === 1 ? '' : 's'} ·{' '}
          {(result.generation_diagnostics.total_request_ms / 1000).toFixed(1)}s
        </span>
      )}
    </div>
  );
}

export default function InvestigatePage({
  ask,
  askNotice,
  asking,
  busy,
  cancelAsk,
  deep,
  health,
  history,
  indexStatus,
  learningQueuedRun,
  mode,
  openFile,
  openOntologyEvidence,
  question,
  queueAnswerForReview,
  repo,
  result,
  setDeep,
  setMode,
  setQuestion,
  setResult,
  setUseModel,
  setUseOntology,
  suggestions,
  useModel,
  useOntology,
}) {
  const [selection, setSelection] = useState(null);
  const [comparison, setComparison] = useState(null);
  const [preferred, setPreferred] = useState(null);
  const [view, setView] = useState('answer');
  const live = useRef(true);
  const compareController = useRef(null);
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
      compareController.current?.abort();
    };
  }, []);
  useEffect(() => setView('answer'), [result]);
  const activeEvidence = Boolean(result && selection?.result === result);
  const activeNumber = activeEvidence ? selection.number : null;
  const selectEvidence = (number) => setSelection({ result, number });
  const comparing = Boolean(comparison?.running);
  const excerptCount = result?.generation_context?.length || 0;

  async function compare() {
    const text = question.trim();
    if (text.length < 2 || busy || comparing || deep) return;
    const input = { question: text, mode, use_ontology: useOntology, snapshot: repo.fingerprint };
    const controller = new AbortController();
    compareController.current = controller;
    setPreferred(null);
    setComparison({
      question: text,
      entries: {},
      running: comparisonModels[0].id,
      startedAt: Date.now(),
    });
    for (const model of comparisonModels) {
      if (!live.current || controller.signal.aborted) break;
      setComparison((state) => ({ ...state, running: model.id, startedAt: Date.now() }));
      let entry;
      try {
        entry = {
          result: await api(
            `/repositories/${repo.id}/compare-model`,
            { ...input, model: model.id },
            { signal: controller.signal },
          ),
        };
      } catch (reason) {
        entry = isAbort(reason) ? { cancelled: true } : { error: reason.message };
      }
      if (!live.current) return;
      setComparison((state) => ({ ...state, entries: { ...state.entries, [model.id]: entry } }));
    }
    compareController.current = null;
    if (live.current) setComparison((state) => ({ ...state, running: null, startedAt: null }));
  }

  const actions = result && (
    <div className="investigation-actions">
      {result.evidence.length > 0 && (
        <button
          className="button"
          onClick={() => selectEvidence(result.generation_context?.[0]?.source_id || 1)}
        >
          Open evidence
        </button>
      )}
      {result.ontology?.paths.length > 0 && (
        <button className="button" onClick={openOntologyEvidence}>
          Show evidence on map
        </button>
      )}
    </div>
  );
  const reviewButton = result?.id && (
    <button
      className="button learning-queue-button"
      disabled={busy || learningQueuedRun === result.id}
      onClick={queueAnswerForReview}
    >
      {learningQueuedRun === result.id ? <Check size={15} /> : <Plus size={15} />}
      {learningQueuedRun === result.id ? 'Queued for review' : 'Queue for review'}
    </button>
  );

  return (
    <div className={`investigate-layout${activeEvidence ? ' has-evidence-inspector' : ''}`}>
      <section>
        <div className="question-card">
          <div className="card-label">
            <span>
              <Search size={16} />
              Ask your codebase
            </span>
            <span className="tiny-tag">
              {health?.model_configured ? health.model || 'Model configured' : 'Evidence only'}
            </span>
          </div>
          <textarea
            aria-label="Repository question"
            placeholder="How does this repository handle a request?"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.metaKey || e.ctrlKey) && !comparing) ask();
            }}
          />
          <div className="question-toolbar">
            <div className="query-options">
              <div className="mode-select">
                <Layers size={14} />
                <select
                  aria-label="Retrieval strategy"
                  value={mode}
                  onChange={(e) => setMode(e.target.value)}
                >
                  <option value="hybrid">Hybrid retrieval</option>
                  <option value="lexical">Text baseline</option>
                  <option value="graph">Graph expansion</option>
                  <option
                    value="semantic"
                    disabled={!health?.embedding_configured || !indexStatus?.semantic_ready}
                  >
                    Semantic retrieval
                  </option>
                </select>
              </div>
              <div className="mode-select">
                <select
                  aria-label="Answer style"
                  value={useModel ? 'ai' : 'evidence'}
                  onChange={(e) => setUseModel(e.target.value === 'ai')}
                >
                  <option value="ai">AI explanation</option>
                  <option value="evidence">Evidence only</option>
                </select>
              </div>
              {health?.langgraph_enabled && (
                <div className="mode-select">
                  <select
                    aria-label="Investigation depth"
                    value={deep ? 'deep' : 'quick'}
                    onChange={(e) => setDeep(e.target.value === 'deep')}
                  >
                    <option value="quick">Quick answer</option>
                    <option value="deep">Deep investigation</option>
                  </select>
                </div>
              )}
              <button
                type="button"
                role="switch"
                aria-checked={useOntology}
                className="ontology-toggle"
                onClick={() => setUseOntology(!useOntology)}
              >
                <span className="ontology-toggle-track" aria-hidden="true" />
                <span>Use ontology</span>
              </button>
            </div>
            <div className="ask-actions">
              <span className="shortcut-hint" aria-hidden="true">
                ⌘/Ctrl + Enter
              </span>
              <button
                type="button"
                className="button compare-model-button"
                onClick={compare}
                disabled={busy || comparing || deep || question.trim().length < 2}
                title={
                  deep
                    ? 'Model comparison uses Quick answer'
                    : 'Compare both local models using this question and retrieval settings'
                }
              >
                <GitCompareArrows size={15} aria-hidden="true" /> Compare models
              </button>
              <button
                className="ask-button"
                disabled={busy || comparing || !question.trim()}
                onClick={() => ask()}
                aria-label="Ask question"
              >
                {busy ? <Loader2 size={18} className="spin" /> : <ArrowUp size={20} />}
              </button>
            </div>
          </div>
        </div>
        {comparison && (
          <ModelComparison
            run={comparison}
            preferred={preferred}
            onPrefer={setPreferred}
            onCancel={() => compareController.current?.abort()}
            onUseAnswer={(answer) => {
              setQuestion(comparison.question);
              setResult(answer);
              setComparison(null);
            }}
            onClose={() => setComparison(null)}
          />
        )}
        {asking && (
          <AnswerProgress
            startedAt={asking.startedAt}
            usesModel={asking.usesModel}
            onCancel={cancelAsk}
          />
        )}
        {askNotice && !asking && <div className="warning">{askNotice}</div>}
        {!result && !comparison && !asking && (
          <>
            <div className="section-title">
              START AN INVESTIGATION<span>Suggested questions</span>
            </div>
            <div className="suggestions">
              {(repo.name === 'parcel-service'
                ? suggestions
                : [
                    'What are the main entry points in this repository?',
                    'How are requests validated and errors handled?',
                    'Which tests cover the core functionality?',
                  ]
              ).map((q) => (
                <button key={q} disabled={busy} onClick={() => ask(q)}>
                  <span>{q}</span>
                  <ArrowUpRight size={16} />
                </button>
              ))}
            </div>
            <div className="explain-panel">
              <div className="explain-line">
                <span className="step-dot">1</span>
                <div>
                  <b>Find relevant symbols</b>
                  <p>Search source code and documentation.</p>
                </div>
                <span className="step-dot">2</span>
                <div>
                  <b>Follow dependencies</b>
                  <p>Expand through structural relationships.</p>
                </div>
                <span className="step-dot">3</span>
                <div>
                  <b>Show the evidence</b>
                  <p>Trace every source back to its snapshot.</p>
                </div>
              </div>
            </div>
          </>
        )}
        {result && !asking && !comparison && (
          <div className="result">
            <div className="result-heading">
              <span className="result-icon">
                <Command size={16} />
              </span>
              <b
                className={result.partial || result.abstained ? 'answer-status-partial' : undefined}
              >
                {answerStatus(result)}
              </b>
              <span className="time">
                <Clock size={13} />
                {(result.elapsed_ms / 1000).toFixed(2)}s
              </span>
            </div>
            {result.warning && <div className="warning">{result.warning}</div>}
            {result.generated ? (
              <>
                <div className="result-tabs" role="tablist" aria-label="Answer sections">
                  {[
                    ['answer', 'Answer'],
                    ['sources', `Sources (${result.evidence.length})`],
                    ...(excerptCount ? [['excerpts', `Sent to model (${excerptCount})`]] : []),
                  ].map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      role="tab"
                      id={`result-tab-${id}`}
                      aria-selected={view === id}
                      aria-controls={`result-panel-${id}`}
                      className={view === id ? 'is-selected' : undefined}
                      onClick={() => setView(id)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <div
                  role="tabpanel"
                  id={`result-panel-${view}`}
                  aria-labelledby={`result-tab-${view}`}
                >
                  {view === 'answer' && (
                    <>
                      <AnswerBody
                        result={result}
                        activeNumber={activeNumber}
                        onSelect={selectEvidence}
                      />
                      {actions}
                      <AnswerCoverage aspects={result.aspect_statuses} />
                      {result.citation_check.invalid.length > 0 && (
                        <div className="warning">
                          Unresolved citations: {result.citation_check.invalid.join(', ')}
                        </div>
                      )}
                      <ResultMeta result={result} />
                      {reviewButton}
                    </>
                  )}
                  {view === 'sources' && (
                    <>
                      <p className="muted-note">Select a source to read it beside the answer.</p>
                      <SourceList
                        result={result}
                        activeNumber={activeNumber}
                        onSelect={selectEvidence}
                        openFile={openFile}
                      />
                    </>
                  )}
                  {view === 'excerpts' && (
                    <div className="excerpt-list">
                      <p className="muted-note">
                        The exact lines given to the model, with their original line numbers.
                      </p>
                      {result.generation_context.map((item) => (
                        <div className="excerpt" key={item.source_id}>
                          <b>
                            [{item.source_id}] {item.qualified}
                          </b>
                          <small>{item.path}</small>
                          <pre>
                            {item.source
                              .split('\n')
                              .map((line, i) => `${item.source_line_numbers[i]}: ${line}`)
                              .join('\n')}
                          </pre>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            ) : (
              <>
                <p className="answer-notice">{result.answer.split(/\n{2,}/)[0]}</p>
                {result.evidence.length > 0 && (
                  <>
                    <div className="section-title">
                      SOURCE EVIDENCE<span>{result.evidence.length} locations</span>
                    </div>
                    <SourceList
                      result={result}
                      activeNumber={activeNumber}
                      onSelect={selectEvidence}
                      openFile={openFile}
                    />
                  </>
                )}
                {actions}
                <ResultMeta result={result} />
                {reviewButton}
              </>
            )}
          </div>
        )}
      </section>
      {activeEvidence ? (
        <EvidenceInspector
          result={result}
          number={selection.number}
          onSelect={selectEvidence}
          onClose={() => setSelection(null)}
          openFile={openFile}
          openMap={openOntologyEvidence}
        />
      ) : (
        <aside className="context-panel">
          <div className="section-title">
            SNAPSHOT CONTEXT
            <Layers size={15} />
          </div>
          <div className="context-row">
            <span>Analysis</span>
            <b>
              {Object.keys(repo.stats.languages || {})
                .filter((language) => language !== 'text')
                .join(', ') || 'Legacy source index'}
            </b>
          </div>
          <div className="context-row">
            <span>Search</span>
            <b>{repo.stats.embedding_status === 'ready' ? 'Embeddings + text' : 'Text + graph'}</b>
          </div>
          <div className="context-row">
            <span>Snapshot</span>
            <code>{repo.fingerprint?.slice(0, 10)}</code>
          </div>
          <div className="context-row">
            <span>Unresolved references</span>
            <b>{repo.stats.unresolved_count || 0}</b>
          </div>
          <p className="muted-note">
            Static relationships are evidence, not a complete model of runtime behaviour.
          </p>
          <div className="panel-divider" />
          <div className="section-title">
            RECENT INVESTIGATIONS
            <Clock size={14} />
          </div>
          {history.length ? (
            history.slice(0, 6).map((h) => (
              <button
                className="history-item"
                key={h.id}
                onClick={() => {
                  setQuestion(h.question);
                  setResult(h.result);
                }}
              >
                <Search size={13} />
                <span>{h.question}</span>
                <ChevronRight size={13} />
              </button>
            ))
          ) : (
            <p className="muted-note">Your investigations will appear here.</p>
          )}
          <div className="panel-tip">
            <span>BUILT ON EVIDENCE</span>
            <p>
              Source citations show what the answer used. Suggested fixes and tests need manual
              review.
            </p>
            <ShieldCheck size={24} />
          </div>
        </aside>
      )}
    </div>
  );
}
