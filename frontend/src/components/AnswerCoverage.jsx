import { aspectLabels, capitalize, plainDetails } from './answerText';

export default function AnswerCoverage({ aspects = [] }) {
  if (!aspects.length) return null;
  const incomplete = aspects.filter(
    (aspect) => aspect.status !== 'supported' || aspect.coverage_status === 'partial',
  ).length;
  return (
    <div className="aspect-coverage">
      <div className="aspect-coverage-title">
        <b>What the answer covers</b>
        <span>
          {aspects.length - incomplete} of {aspects.length} question part
          {aspects.length === 1 ? '' : 's'} fully answered
        </span>
      </div>
      <ul>
        {aspects.map((aspect) => {
          const missing = plainDetails(aspect.missing_details);
          const complete = aspect.status === 'supported' && aspect.coverage_status !== 'partial';
          return (
            <li key={aspect.aspect_id} className={complete ? 'is-complete' : 'is-incomplete'}>
              <span className="aspect-status">
                {complete
                  ? aspectLabels.supported
                  : aspect.status === 'supported'
                    ? aspectLabels.partial
                    : aspectLabels[aspect.status] || aspect.status}
              </span>
              <span className="aspect-question">{capitalize(aspect.question)}</span>
              {aspect.coverage_status === 'unknown' && complete && (
                <small>Completeness was not checked.</small>
              )}
              {missing.length > 0 && (
                <div className="aspect-missing">
                  <small>Still missing:</small>
                  <ul>
                    {missing.map((detail) => (
                      <li key={detail}>{detail}</li>
                    ))}
                  </ul>
                </div>
              )}
            </li>
          );
        })}
      </ul>
      <small>Citations show where each claim came from; the meaning still needs your review.</small>
    </div>
  );
}
