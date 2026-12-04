// Display helpers for answers returned by the backend. They only change how text is
// shown; the stored result is never modified.

const GAP_LINE =
  /^Aspect (\d+): Some requested details could not be established from the supplied source evidence\.?$/;

// Split an answer into ordinary paragraphs and "part not answered" notes.
export function answerSegments(answer = '', aspects = []) {
  const questions = new Map(aspects.map((aspect) => [aspect.aspect_id, aspect.question]));
  return answer.split(/\n{2,}/).map((paragraph) => {
    const match = paragraph.trim().match(GAP_LINE);
    if (!match) return { type: 'text', text: paragraph };
    const id = Number(match[1]);
    return { type: 'gap', id, question: questions.get(id) || null };
  });
}

// Plain text for compact previews, such as the model comparison cards.
export function plainAnswer(answer = '', aspects = []) {
  return answerSegments(answer, aspects)
    .map((segment) =>
      segment.type === 'text'
        ? segment.text
        : `Not fully answered: ${segment.question ? `“${capitalize(segment.question)}”` : `part ${segment.id}`}.`,
    )
    .join('\n\n');
}

const DETAIL_RULES = [
  [/conditions and alternatives/i, 'The exact conditions, including what happens otherwise'],
  [/(returned|yielded) value/i, 'The value that is returned or yielded'],
  [/actual calls|argument expressions/i, 'Which calls are made, and with which arguments'],
  [/error or cleanup path|trigger and chaining/i, 'What triggers each error or cleanup step'],
  [/checks and state changes/i, 'The checks and state changes, in order'],
  [/order and early exits/i, 'The order of steps and any early exits'],
];

// Turn the generator's internal checklist wording into a short, readable phrase.
export function plainDetail(detail = '') {
  const text = detail.trim();
  for (const [pattern, phrase] of DETAIL_RULES) if (pattern.test(text)) return phrase;
  const caseMatch = text.match(/^Explain the (.+?) case separately/i);
  if (caseMatch) return `The “${caseMatch[1]}” case`;
  const cleaned = text.replace(/[.\s]+$/, '');
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

export function plainDetails(details = []) {
  return [...new Set(details.map(plainDetail).filter(Boolean))];
}

export const aspectLabels = {
  supported: 'Answered with cited source',
  partial: 'Partly answered',
  insufficient_evidence: 'Not answered: no supporting source found',
  outside_indexed_scope: 'Outside this snapshot',
};

export const capitalize = (text = '') => text.charAt(0).toUpperCase() + text.slice(1);

export function formatDuration(ms) {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes}:${String(seconds % 60).padStart(2, '0')}` : `${seconds}s`;
}
