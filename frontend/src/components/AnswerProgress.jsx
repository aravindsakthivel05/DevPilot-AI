import { useEffect, useState } from 'react';
import { Loader2, X } from 'lucide-react';
import { formatDuration } from './answerText';

export function useElapsed(startedAt) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!startedAt) return;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [startedAt]);
  return startedAt ? now - startedAt : 0;
}

const steps = [
  ['Find sources', 'Text, graph and semantic search over the snapshot'],
  ['Read the code', 'Select and read the most relevant definitions'],
  ['Write the answer', 'The local model explains the code with citations'],
  ['Check each claim', 'Claims are compared with the cited source lines'],
];

export default function AnswerProgress({ startedAt, usesModel, onCancel, title }) {
  const elapsed = useElapsed(startedAt);
  return (
    <section className="answer-progress" role="status" aria-live="polite">
      <div className="answer-progress-top">
        <Loader2 size={17} className="spin" aria-hidden="true" />
        <div>
          <b>{title || (usesModel ? 'Working on your answer' : 'Collecting source evidence')}</b>
          <span>
            {formatDuration(elapsed)} elapsed
            {usesModel && ' · with a local model this usually takes 2–4 minutes'}
          </span>
        </div>
        {onCancel && (
          <button type="button" className="button" onClick={onCancel}>
            <X size={14} aria-hidden="true" /> Cancel
          </button>
        )}
      </div>
      {usesModel && <p className="answer-progress-note">Each question goes through these steps:</p>}
      {usesModel && (
        <ol className="answer-progress-steps">
          {steps.map(([name, detail]) => (
            <li key={name}>
              <b>{name}</b>
              <span>{detail}</span>
            </li>
          ))}
        </ol>
      )}
      <div className="answer-progress-bar" aria-hidden="true">
        <span />
      </div>
    </section>
  );
}
