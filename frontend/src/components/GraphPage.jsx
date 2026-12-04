import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { ArrowUpRight, Crosshair, FileCode2, GitFork, Loader2, Search, X } from 'lucide-react';
import { api } from '../api';
import { Json, SourceLink } from './ResearchUI';
import './dependencies.css';

const NODE_W = 190;
const NODE_H = 50;
const COL_GAP = 84;
const ROW_GAP = 12;
const PAD = 16;
const MAX_PER_COLUMN = 14;
const MINOR_KINDS = new Set(['parameter', 'field', 'variable', 'attribute', 'property']);
const CORE_KINDS = new Set(['function', 'method', 'class', 'interface', 'struct', 'enum', 'trait']);

const directions = [
  ['both', 'Both directions'],
  ['incoming', 'Incoming (used by)'],
  ['outgoing', 'Outgoing (uses)'],
];

function label(value = '') {
  return value.replaceAll('_', ' ');
}

function shortName(node) {
  if (!node) return '';
  if (node.kind === 'file' || node.kind === 'repository') return node.name;
  return node.name || node.qualified;
}

// Rank symbols and files for the search box.
function searchIndex(items, text) {
  const query = text.trim().toLowerCase();
  if (!query) return [];
  const scored = [];
  for (const item of items) {
    const name = (item.name || '').toLowerCase();
    const qualified = (item.qualified || '').toLowerCase();
    const path = (item.path || '').toLowerCase();
    const base =
      name === query
        ? 0
        : name.startsWith(query)
          ? 1
          : name.includes(query)
            ? 2
            : qualified.includes(query)
              ? 3
              : path.includes(query)
                ? 4
                : -1;
    const score = base < 0 ? -1 : base + (MINOR_KINDS.has(item.kind) ? 5 : 0);
    if (score >= 0) scored.push([score, name.length, item]);
  }
  return scored
    .sort((a, b) => a[0] - b[0] || a[1] - b[1])
    .slice(0, 10)
    .map(([, , item]) => item);
}

// Place the starting symbols in the middle, what they use to the right and what uses
// them to the left. This is a reading aid for the returned static relationships only.
function layoutGraph(graph, seedIds) {
  const nodes = new Map(graph.nodes.map((node) => [node.id, node]));
  const layer = new Map();
  const queue = [];
  for (const id of seedIds) {
    if (nodes.has(id)) {
      layer.set(id, 0);
      queue.push(id);
    }
  }
  if (!queue.length && graph.nodes.length) {
    layer.set(graph.nodes[0].id, 0);
    queue.push(graph.nodes[0].id);
  }
  const outgoing = new Map();
  const incoming = new Map();
  for (const edge of graph.edges) {
    if (!outgoing.has(edge.source)) outgoing.set(edge.source, []);
    if (!incoming.has(edge.target)) incoming.set(edge.target, []);
    outgoing.get(edge.source).push(edge.target);
    incoming.get(edge.target).push(edge.source);
  }
  for (let i = 0; i < queue.length; i++) {
    const id = queue[i];
    const here = layer.get(id);
    const visit = (next, step) => {
      if (layer.has(next) || !nodes.has(next)) return;
      // Stay on the side of the first hop; further columns are further away.
      const value = here === 0 ? step : Math.max(-3, Math.min(3, here + Math.sign(here)));
      layer.set(next, value);
      queue.push(next);
    };
    for (const next of outgoing.get(id) || []) visit(next, 1);
    for (const next of incoming.get(id) || []) visit(next, -1);
  }
  for (const node of graph.nodes) if (!layer.has(node.id)) layer.set(node.id, 1);

  const columns = new Map();
  for (const [id, value] of layer) {
    if (!columns.has(value)) columns.set(value, []);
    columns.get(value).push(nodes.get(id));
  }
  const order = [...columns.keys()].sort((a, b) => a - b);
  const positions = new Map();
  const hidden = [];
  let tallest = 0;
  order.forEach((value, columnIndex) => {
    const column = columns
      .get(value)
      .sort(
        (a, b) =>
          (seedIds.includes(b.id) ? 1 : 0) - (seedIds.includes(a.id) ? 1 : 0) ||
          shortName(a).localeCompare(shortName(b)),
      );
    const visible = column.slice(0, MAX_PER_COLUMN);
    if (column.length > visible.length)
      hidden.push({ column: columnIndex, count: column.length - visible.length });
    visible.forEach((node, row) => {
      positions.set(node.id, {
        x: PAD + columnIndex * (NODE_W + COL_GAP),
        y: PAD + 26 + row * (NODE_H + ROW_GAP),
        layer: value,
      });
    });
    tallest = Math.max(tallest, visible.length);
  });
  return {
    positions,
    hidden,
    order,
    width: PAD * 2 + order.length * NODE_W + Math.max(0, order.length - 1) * COL_GAP,
    height: PAD * 2 + 26 + tallest * (NODE_H + ROW_GAP) + (hidden.length ? 24 : 0),
  };
}

function columnTitle(value) {
  if (value === 0) return 'Starting point';
  const distance = Math.abs(value);
  if (distance === 1) return value < 0 ? 'Points to it' : 'It points to';
  return `${distance} steps away`;
}

function useWidth(ref) {
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const measure = () => setWidth(element.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}

function Diagram({ graph, seedIds, selected, onSelect, onCenter }) {
  const marker = useId();
  const frame = useRef(null);
  const available = useWidth(frame);
  const layout = useMemo(() => layoutGraph(graph, seedIds), [graph, seedIds]);
  const byId = useMemo(() => new Map(graph.nodes.map((node) => [node.id, node])), [graph]);
  const visibleEdges = graph.edges.filter(
    (edge) => layout.positions.has(edge.source) && layout.positions.has(edge.target),
  );
  const showAllLabels = visibleEdges.length <= 24;
  // Shrink wide diagrams to fit (down to 70%), then scroll.
  const scale = available ? Math.max(0.7, Math.min(1, (available - 2) / layout.width)) : 1;
  return (
    <div
      ref={frame}
      className="dep-diagram-scroll"
      role="region"
      aria-label="Relationship diagram"
      tabIndex={0}
    >
      <div
        style={{
          width: layout.width * scale,
          height: layout.height * scale,
          marginInline: 'auto',
        }}
      >
        <div
          className="dep-diagram"
          style={{
            width: layout.width,
            height: layout.height,
            transform: `scale(${scale})`,
            transformOrigin: 'top left',
          }}
        >
          {layout.order.map((value, index) => (
            <span
              key={value}
              className="dep-column-title"
              style={{ left: PAD + index * (NODE_W + COL_GAP), width: NODE_W }}
            >
              {columnTitle(value)}
            </span>
          ))}
          <svg width={layout.width} height={layout.height} aria-hidden="true">
            <defs>
              {[
                ['base', '#56685b'],
                ['lit', '#b9ee85'],
              ].map(([state, color]) => (
                <marker
                  key={state}
                  id={`${marker}-${state}`}
                  viewBox="0 0 8 8"
                  refX="7"
                  refY="4"
                  markerWidth="7"
                  markerHeight="7"
                  orient="auto"
                >
                  <path d="M1 1 L7 4 L1 7" stroke={color} fill="none" strokeWidth="1.4" />
                </marker>
              ))}
            </defs>
            {visibleEdges.map((edge, index) => {
              const a = layout.positions.get(edge.source);
              const b = layout.positions.get(edge.target);
              const lit = selected && (edge.source === selected || edge.target === selected);
              const forward = a.x < b.x;
              const same = a.x === b.x;
              const x1 = a.x + (forward || same ? NODE_W : 0);
              const x2 = b.x + (forward ? 0 : NODE_W);
              const y1 = a.y + NODE_H / 2;
              const y2 = b.y + NODE_H / 2;
              const bend = same ? Math.max(x1, x2) + 34 : (x1 + x2) / 2;
              const path = `M${x1} ${y1} C${bend} ${y1},${bend} ${y2},${x2} ${y2}`;
              const inferred = !['exact', 'static', 'filesystem', 'configured'].includes(
                edge.confidence,
              );
              return (
                <g key={index} className={lit ? 'is-lit' : selected ? 'is-muted' : undefined}>
                  <path
                    d={path}
                    className={`dep-edge${inferred ? ' is-inferred' : ''}`}
                    markerEnd={`url(#${marker}-${lit ? 'lit' : 'base'})`}
                  />
                  {(showAllLabels || lit) && (
                    <text
                      x={same ? bend + 4 : (x1 + x2) / 2}
                      y={(y1 + y2) / 2 - 5}
                      textAnchor={same ? 'start' : 'middle'}
                      className="dep-edge-label"
                    >
                      {label(edge.kind)}
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
          {[...layout.positions].map(([id, position]) => {
            const node = byId.get(id);
            const seed = seedIds.includes(id);
            return (
              <button
                key={id}
                type="button"
                className={`dep-node${seed ? ' is-seed' : ''}${selected === id ? ' is-selected' : ''}`}
                style={{ left: position.x, top: position.y, width: NODE_W, height: NODE_H }}
                title={`${node.qualified || node.name}\nClick to inspect · double-click to center`}
                aria-pressed={selected === id}
                onClick={() => onSelect(id)}
                onDoubleClick={() => onCenter(node)}
              >
                <small>{label(node.kind)}</small>
                <b>{shortName(node)}</b>
              </button>
            );
          })}
          {layout.hidden.map(({ column, count }) => (
            <span
              key={column}
              className="dep-hidden-note"
              style={{ left: PAD + column * (NODE_W + COL_GAP), width: NODE_W }}
            >
              +{count} more in the table below
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function SymbolSearch({ items, onPick, disabled }) {
  const [text, setText] = useState('');
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const matches = useMemo(() => searchIndex(items, text), [items, text]);
  function pick(item) {
    onPick(item);
    setText('');
    setOpen(false);
  }
  return (
    <div className="dep-search">
      <Search size={15} aria-hidden="true" />
      <input
        role="combobox"
        aria-expanded={open && matches.length > 0}
        aria-controls={listId}
        aria-activedescendant={open && matches[active] ? `${listId}-${active}` : undefined}
        aria-label="Search for a function, class or file"
        placeholder={disabled ? 'Loading symbols…' : 'Search for a function, class or file…'}
        disabled={disabled}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
          setActive(0);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown') {
            event.preventDefault();
            setActive((value) => Math.min(value + 1, matches.length - 1));
          } else if (event.key === 'ArrowUp') {
            event.preventDefault();
            setActive((value) => Math.max(value - 1, 0));
          } else if (event.key === 'Enter' && matches[active]) {
            event.preventDefault();
            pick(matches[active]);
          } else if (event.key === 'Escape') {
            setOpen(false);
          }
        }}
      />
      {open && text.trim() && (
        <ul id={listId} role="listbox" className="dep-search-results">
          {matches.length ? (
            matches.map((item, index) => (
              <li
                key={item.key}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === active}
                className={index === active ? 'is-active' : undefined}
                onMouseDown={(event) => {
                  event.preventDefault();
                  pick(item);
                }}
                onMouseEnter={() => setActive(index)}
              >
                {item.type === 'file' ? (
                  <FileCode2 size={14} aria-hidden="true" />
                ) : (
                  <span className="kind">{item.kind}</span>
                )}
                <span>
                  <b>{item.type === 'file' ? item.path : item.qualified || item.name}</b>
                  {item.type !== 'file' && (
                    <small>
                      {item.path}:{item.start_line}
                    </small>
                  )}
                </span>
              </li>
            ))
          ) : (
            <li className="dep-search-empty">No matching symbol or file in this snapshot.</li>
          )}
        </ul>
      )}
    </div>
  );
}

export function GraphPage({ repoId, openFile }) {
  const [index, setIndex] = useState(null);
  const [indexError, setIndexError] = useState('');
  const [start, setStart] = useState(null);
  const [trail, setTrail] = useState([]);
  const [depth, setDepth] = useState(1);
  const [direction, setDirection] = useState('both');
  const [kinds, setKinds] = useState([]);
  const [graph, setGraph] = useState(null);
  const [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const request = useRef(0);

  useEffect(() => {
    let cancelled = false;
    setIndex(null);
    setIndexError('');
    setStart(null);
    setTrail([]);
    setGraph(null);
    setSelected(null);
    setKinds([]);
    api(`/repositories/${repoId}/graph`)
      .then((data) => {
        if (cancelled) return;
        const degree = new Map();
        const kindCounts = new Map([
          ['contains', 0],
          ['defines', 0],
        ]);
        for (const edge of data.edges) {
          degree.set(edge.source, (degree.get(edge.source) || 0) + 1);
          degree.set(edge.target, (degree.get(edge.target) || 0) + 1);
          kindCounts.set(edge.kind, (kindCounts.get(edge.kind) || 0) + 1);
        }
        const paths = [...new Set(data.nodes.map((node) => node.path).filter(Boolean))];
        setIndex({
          items: [
            ...data.nodes.map((node) => ({ ...node, key: node.id, type: 'symbol' })),
            ...paths.map((path) => ({ key: `file:${path}`, type: 'file', path, name: path })),
          ],
          popular: data.nodes
            .filter((node) => CORE_KINDS.has(node.kind) && degree.get(node.id))
            .sort((a, b) => degree.get(b.id) - degree.get(a.id))
            .slice(0, 8),
          kinds: [...kindCounts].sort((a, b) => b[1] - a[1]).map(([kind]) => kind),
        });
      })
      .catch((reason) => {
        if (!cancelled) setIndexError(reason.message);
      });
    return () => {
      cancelled = true;
    };
  }, [repoId]);

  useEffect(() => {
    if (!start) return;
    const id = ++request.current;
    const params = new URLSearchParams({ depth, direction, limit: 200 });
    if (start.type === 'file') params.set('path', start.path);
    else params.set('seed', start.id);
    if (kinds.length) params.set('kinds', kinds.join(','));
    setBusy(true);
    setError('');
    api(`/repositories/${repoId}/graph/neighborhood?${params}`)
      .then((data) => {
        if (id !== request.current) return;
        setGraph(data);
        setSelected(start.type === 'file' ? null : start.id);
      })
      .catch((reason) => {
        if (id === request.current) {
          setGraph(null);
          setError(reason.message);
        }
      })
      .finally(() => {
        if (id === request.current) setBusy(false);
      });
  }, [repoId, start, depth, direction, kinds]);

  const seedIds = useMemo(() => {
    if (!graph || !start) return [];
    if (start.type !== 'file') return [start.id];
    return graph.nodes
      .filter((node) => node.path === start.path && !node.parent_id && node.kind !== 'file')
      .map((node) => node.id);
  }, [graph, start]);
  const byId = useMemo(() => new Map((graph?.nodes || []).map((n) => [n.id, n])), [graph]);
  const selectedNode = selected ? byId.get(selected) : null;
  const selectedCounts = useMemo(() => {
    if (!selected || !graph) return null;
    return {
      incoming: graph.edges.filter((edge) => edge.target === selected).length,
      outgoing: graph.edges.filter((edge) => edge.source === selected).length,
    };
  }, [graph, selected]);

  function center(item) {
    if (!item || item.kind === 'repository') return;
    const next =
      item.type === 'file' || item.kind === 'file'
        ? { type: 'file', path: item.path, name: item.path, key: `file:${item.path}` }
        : { ...item, type: 'symbol', key: item.id };
    setStart(next);
    setTrail((items) => [...items.filter((entry) => entry.key !== next.key), next].slice(-6));
  }
  function toggleKind(kind) {
    setKinds((items) =>
      items.includes(kind) ? items.filter((item) => item !== kind) : [...items, kind],
    );
  }

  return (
    <div className="research-page dep-page">
      <div className="dep-heading">
        <div>
          <h2>
            <GitFork size={20} aria-hidden="true" /> Dependencies
          </h2>
          <p>
            Pick a function, class or file to see what it uses and what uses it. Relationships come
            from static analysis of the snapshot, not from running the code.
          </p>
        </div>
      </div>

      <SymbolSearch items={index?.items || []} onPick={center} disabled={!index} />
      {indexError && (
        <p role="alert" className="error">
          {indexError}
        </p>
      )}

      {trail.length > 0 && (
        <nav className="dep-trail" aria-label="Recently centered">
          <span>Recent:</span>
          {trail.map((item) => (
            <button
              key={item.key}
              type="button"
              aria-current={start?.key === item.key ? 'true' : undefined}
              onClick={() => center(item)}
            >
              {item.type === 'file' ? item.path : item.name}
            </button>
          ))}
        </nav>
      )}

      <div className="dep-controls">
        <div className="dep-segment" role="group" aria-label="Depth">
          <span>Depth</span>
          {[1, 2, 3].map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={depth === value}
              onClick={() => setDepth(value)}
            >
              {value}
            </button>
          ))}
        </div>
        <div className="dep-segment" role="group" aria-label="Direction">
          <span>Direction</span>
          {directions.map(([value, text]) => (
            <button
              key={value}
              type="button"
              aria-pressed={direction === value}
              onClick={() => setDirection(value)}
            >
              {text}
            </button>
          ))}
        </div>
      </div>
      {index && (
        <div className="dep-kinds" role="group" aria-label="Relationship types">
          <span>Relationships</span>
          <button type="button" aria-pressed={!kinds.length} onClick={() => setKinds([])}>
            All
          </button>
          {index.kinds.map((kind) => (
            <button
              key={kind}
              type="button"
              aria-pressed={kinds.includes(kind)}
              onClick={() => toggleKind(kind)}
            >
              {label(kind)}
            </button>
          ))}
        </div>
      )}

      {!start && (
        <div className="dep-empty">
          <Crosshair size={26} aria-hidden="true" />
          <h3>Choose a starting point</h3>
          <p>Search above, or start from one of the most connected symbols in this snapshot.</p>
          {!index && !indexError && (
            <p className="dep-loading">
              <Loader2 size={14} className="spin" aria-hidden="true" /> Loading symbols…
            </p>
          )}
          {index?.popular.length > 0 && (
            <div className="dep-popular">
              {index.popular.map((node) => (
                <button key={node.id} type="button" onClick={() => center(node)}>
                  <span className="kind">{node.kind}</span>
                  <b>{node.qualified || node.name}</b>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {start && (
        <section className="dep-result" aria-busy={busy}>
          <div className="dep-result-header">
            <div>
              <small>Starting from</small>
              <b>{start.type === 'file' ? start.path : start.qualified || start.name}</b>
            </div>
            <span>
              {busy ? (
                <>
                  <Loader2 size={13} className="spin" aria-hidden="true" /> Loading…
                </>
              ) : graph ? (
                `${graph.nodes.length} items · ${graph.edges.length} relationships${graph.truncated ? ' · limit reached' : ''}`
              ) : null}
            </span>
          </div>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          {graph && graph.edges.length === 0 && !busy && (
            <p className="muted-note dep-none">
              No relationships of the selected types were found from this starting point. Try
              another direction or include more relationship types.
            </p>
          )}
          {graph && graph.edges.length > 0 && (
            <div className="dep-body">
              {selectedNode && (
                <aside className="dep-details" aria-label="Selected item">
                  <span className="kind">{selectedNode.kind}</span>
                  <div className="dep-details-name">
                    <b>{selectedNode.qualified || selectedNode.name}</b>
                    {selectedNode.path && (
                      <small>
                        {selectedNode.path}:{selectedNode.start_line}
                        {selectedNode.end_line > selectedNode.start_line &&
                          `–${selectedNode.end_line}`}
                        {selectedCounts &&
                          ` · ${selectedCounts.incoming} incoming, ${selectedCounts.outgoing} outgoing here`}
                      </small>
                    )}
                  </div>
                  <div className="dep-details-actions">
                    {selectedNode.path && (
                      <button
                        type="button"
                        className="button"
                        onClick={() => openFile(selectedNode.path, selectedNode.start_line)}
                      >
                        Open source <ArrowUpRight size={13} aria-hidden="true" />
                      </button>
                    )}
                    {!seedIds.includes(selectedNode.id) && selectedNode.kind !== 'repository' && (
                      <button
                        type="button"
                        className="button primary"
                        onClick={() => center(selectedNode)}
                      >
                        <Crosshair size={13} aria-hidden="true" /> Center here
                      </button>
                    )}
                    <button
                      type="button"
                      className="investigation-icon-button"
                      aria-label="Clear selection"
                      onClick={() => setSelected(null)}
                    >
                      <X size={15} />
                    </button>
                  </div>
                </aside>
              )}
              <Diagram
                graph={graph}
                seedIds={seedIds}
                selected={selected}
                onSelect={setSelected}
                onCenter={center}
              />
            </div>
          )}
          {graph && graph.edges.length > 0 && (
            <p className="muted-note dep-legend">
              Left: what points to the starting point. Right: what it points to. Arrows show the
              direction. Click an item to inspect it, double-click to center on it. Dashed lines are
              weaker or unresolved relationships.
            </p>
          )}
          {graph && graph.edges.length > 0 && (
            <div className="research-table dep-table">
              <table>
                <caption>All relationships in this view</caption>
                <thead>
                  <tr>
                    <th>From</th>
                    <th>Relationship</th>
                    <th>To</th>
                    <th>Confidence</th>
                    <th>Source</th>
                  </tr>
                </thead>
                <tbody>
                  {graph.edges.map((edge, index) => {
                    const from = byId.get(edge.source);
                    const to = byId.get(edge.target);
                    return (
                      <tr key={index}>
                        <td>
                          <button
                            type="button"
                            className="source-link"
                            onClick={() => setSelected(edge.source)}
                          >
                            {shortName(from) || edge.source}
                          </button>
                        </td>
                        <td>{label(edge.kind)}</td>
                        <td>
                          <button
                            type="button"
                            className="source-link"
                            onClick={() => setSelected(edge.target)}
                          >
                            {shortName(to) || edge.target}
                          </button>
                        </td>
                        <td>{edge.confidence}</td>
                        <td>
                          {from?.path && edge.line ? (
                            <SourceLink path={from.path} line={edge.line} openFile={openFile} />
                          ) : (
                            '—'
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          {graph && (
            <details className="dep-raw">
              <summary>Raw response data</summary>
              <Json value={graph} />
            </details>
          )}
        </section>
      )}
    </div>
  );
}
