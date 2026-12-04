import { useEffect, useId, useRef, useState } from 'react';
import {
  ArrowRight,
  Braces,
  Code2,
  Database,
  FolderOpen,
  GitFork,
  ScanLine,
  Search,
  Workflow,
} from 'lucide-react';
import { api } from '../api';
import { SourceLink } from './ResearchUI';
import './ontology.css';

const label = (value) => value.replaceAll('_', ' ');
const groupName = (value) => (value === '.' ? 'Repository root' : value);
const pageSize = 15;
const nodeStyles = {
  package: ['package', FolderOpen],
  entry_point: ['entry', Workflow],
  data_model: ['data', Database],
  field: ['data', Braces],
  validation_rule: ['rule', ScanLine],
};

function graphOrder(nodes, edges) {
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const outgoing = new Map(nodes.map((node) => [node.id, []]));
  for (const edge of edges)
    if (outgoing.has(edge.source) && byId.has(edge.target))
      outgoing.get(edge.source).push(edge.target);
  const ordered = new Set();
  const visit = (seed) => {
    const pending = [seed];
    for (const id of pending) {
      if (ordered.has(id)) continue;
      ordered.add(id);
      pending.push(...outgoing.get(id));
    }
  };
  for (const node of nodes) if (node.kind === 'entry_point') visit(node.id);
  for (const node of nodes) visit(node.id);
  return [...ordered].map((id) => byId.get(id));
}

function MapCanvas({ nodes, edges, active, choose, chooseEdge, highlighted, fitted }) {
  const marker = useId();
  const frame = useRef(null);
  const [width, setWidth] = useState(630);
  useEffect(() => {
    const element = frame.current;
    const measure = () => setWidth(Math.max(210, Math.floor(element.clientWidth)));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const ordered = graphOrder(nodes, edges);
  const columns = Math.min(nodes.length, width >= 620 ? 3 : width >= 420 ? 2 : 1);
  const inset = 22;
  const lane = (width - inset * 2) / columns;
  const nodeWidth = Math.min(245, lane - 22);
  const nodeHeight = 64;
  const positions = new Map(
    ordered.map((node, i) => [
      node.id,
      {
        x: inset + (i % columns) * lane + (lane - nodeWidth) / 2,
        y: 26 + Math.floor(i / columns) * 108,
      },
    ]),
  );
  const height = Math.max(184, Math.ceil(nodes.length / columns) * 108 + 6);
  const scale = fitted ? Math.min(1, 420 / height) : 1;
  const emphasizedNodes = new Set(active ? [active] : []);
  for (const edge of edges) {
    if (highlighted.has(edge.id) || [edge.id, edge.source, edge.target].includes(active)) {
      emphasizedNodes.add(edge.source);
      emphasizedNodes.add(edge.target);
    }
  }
  return (
    <div
      className="ontology-scroll"
      ref={frame}
      role="region"
      aria-label="Ontology diagram"
      tabIndex={0}
    >
      <div style={{ height: height * scale, width: width * scale, marginInline: 'auto' }}>
        <div
          className="ontology-canvas"
          style={{ height, width, transform: `scale(${scale})`, transformOrigin: 'top left' }}
        >
          <svg viewBox={`0 0 ${width} ${height}`} width={width} height={height} aria-hidden="true">
            <defs>
              {[
                ['base', '#627572'],
                ['active', '#c2eea4'],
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
                  <path
                    d="M1 1 L7 4 L1 7"
                    stroke={color}
                    fill="none"
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </marker>
              ))}
            </defs>
            {edges.map((edge) => {
              const a = positions.get(edge.source);
              const b = positions.get(edge.target);
              if (!a || !b) return null;
              const lit =
                highlighted.has(edge.id) ||
                edge.id === active ||
                edge.source === active ||
                edge.target === active;
              const self = edge.source === edge.target;
              const sameColumn = a.x === b.x;
              const right = a.x < b.x;
              const x1 = a.x + (sameColumn || right ? nodeWidth : 0);
              const x2 = b.x + (sameColumn || !right ? nodeWidth : 0);
              const y1 = a.y + (self ? 19 : nodeHeight / 2);
              const y2 = b.y + (self ? 45 : nodeHeight / 2);
              const bend = sameColumn ? x1 + 22 : (x1 + x2) / 2;
              const path = `M${x1} ${y1} C${bend} ${y1},${bend} ${y2},${x2} ${y2}`;
              return (
                <g key={edge.id}>
                  <path
                    d={path}
                    className={`ontology-line ${lit ? 'is-lit' : active ? 'is-muted' : ''} ${edge.basis && !['static', 'configured'].includes(edge.basis) ? 'is-inferred' : ''}`}
                    markerEnd={`url(#${marker}-${lit ? 'active' : 'base'})`}
                  />
                  <path d={path} className="ontology-edge-hit" onClick={() => chooseEdge(edge.id)}>
                    <title>{label(edge.kind)}</title>
                  </path>
                </g>
              );
            })}
          </svg>
          {ordered.map((node) => {
            const { x, y } = positions.get(node.id);
            const [tone, Icon] = nodeStyles[node.kind] || ['code', Code2];
            return (
              <button
                key={node.id}
                onClick={() => choose(node)}
                aria-pressed={active === node.id}
                aria-label={node.kind === 'package' ? `Open ${groupName(node.id)}` : undefined}
                className={`ontology-node tone-${tone}${emphasizedNodes.has(node.id) ? ' is-related' : ''}`}
                style={{ left: x, top: y, width: nodeWidth, height: nodeHeight }}
                title={node.qualified || node.name}
              >
                <span className="ontology-node-icon">
                  <Icon size={16} aria-hidden="true" />
                </span>
                <span className="ontology-node-text">
                  <small>{node.caption || label(node.kind)}</small>
                  <strong>{node.name}</strong>
                </span>
                {node.kind === 'package' && (
                  <ArrowRight className="ontology-node-arrow" size={14} aria-hidden="true" />
                )}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}

export default function OntologyPage({ repoId, openFile, evidenceMap }) {
  const [selection, setSelection] = useState({
    group: null,
    focus: null,
    evidence: Boolean(evidenceMap),
  });
  const [data, setData] = useState(null);
  const [active, setActive] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(0);
  const [search, setSearch] = useState('');
  const [fitted, setFitted] = useState(false);
  const endpoint = `/repositories/${repoId}/ontology`;
  const highlighted = new Set(selection.evidence ? evidenceMap?.paths.flatMap((p) => p.edges) : []);

  useEffect(() => {
    let current = true;
    const params = new URLSearchParams();
    if (selection.group !== null) params.set('group', selection.group);
    if (selection.focus) params.set('focus', selection.focus);
    if (selection.query) params.set('query', selection.query);
    if (selection.evidence && evidenceMap)
      params.set('edges', [...new Set(evidenceMap.paths.flatMap((p) => p.edges))].join(','));
    setBusy(true);
    setError('');
    api(`${endpoint}?${params}`)
      .then((value) => {
        if (current) setData(value);
      })
      .catch((reason) => {
        if (current) setError(reason.message);
      })
      .finally(() => {
        if (current) setBusy(false);
      });
    return () => {
      current = false;
    };
  }, [endpoint, evidenceMap, selection]);

  function navigate(next, selected = null) {
    setSelection(next);
    setActive(selected);
  }

  async function build() {
    setBusy(true);
    setError('');
    try {
      setData(await api(endpoint, {}));
    } catch (reason) {
      setError(reason.message);
    } finally {
      setBusy(false);
    }
  }

  const overview =
    selection.group === null && !selection.focus && !selection.evidence && !selection.query;
  const groups = data?.groups || [];
  const packages = groups.slice(page * pageSize, (page + 1) * pageSize).map((group) => ({
    id: group.id,
    kind: 'package',
    caption: `${group.count} concepts`,
    name: group.id === '.' ? groupName(group.id) : group.id.split('/').at(-1),
    qualified: `${groupName(group.id)} · ${group.count} concepts`,
  }));
  const nodes = overview ? packages : data?.nodes || [];
  const edges = overview
    ? (data?.connections || []).map((edge) => ({
        ...edge,
        kind: 'package connection',
        id: JSON.stringify([edge.source, edge.target]),
      }))
    : data?.edges || [];
  const activeNode = nodes.find((node) => node.id === active);
  const activeEdge = edges.find((edge) => edge.id === active);
  const lookup = new Map(nodes.map((node) => [node.id, node]));
  const visibleEdges = edges.filter((edge) => lookup.has(edge.source) && lookup.has(edge.target));
  const listed = activeNode
    ? visibleEdges.filter((edge) => edge.source === active || edge.target === active)
    : visibleEdges;

  return (
    <section className="research-page ontology-page">
      <div className="ontology-heading">
        <div>
          <h2>
            <GitFork size={20} /> Ontology Explorer
          </h2>
          <p>See how entry points, data models and rules connect in this snapshot.</p>
        </div>
        {data?.available && (
          <span className="ontology-version">
            Schema v{data.version} · {data.digest.slice(0, 8)}
          </span>
        )}
      </div>
      {busy && <p role="status">Loading ontology…</p>}
      {error && (
        <p className="warning" role="alert">
          {error}
        </p>
      )}
      {data?.available === false && (
        <button className="button primary" disabled={busy} onClick={build}>
          Build from indexed source
        </button>
      )}
      {data?.available && (
        <>
          <div className="ontology-controls">
            <button
              className="button"
              onClick={() => {
                setSearch('');
                navigate({ group: null, focus: null, evidence: false });
              }}
            >
              Repository overview
            </button>
            <select
              aria-label="Package"
              value={selection.group ?? ''}
              onChange={(event) =>
                navigate({ group: event.target.value || null, focus: null, evidence: false })
              }
            >
              <option value="">All packages</option>
              {groups.map((g) => (
                <option value={g.id} key={g.id}>
                  {groupName(g.id)} ({g.count})
                </option>
              ))}
            </select>
            <form
              className="ontology-search"
              onSubmit={(event) => {
                event.preventDefault();
                navigate({
                  group: selection.group,
                  focus: null,
                  evidence: false,
                  query: search.trim(),
                });
              }}
            >
              <Search size={16} aria-hidden="true" />
              <input
                aria-label="Find a concept"
                placeholder="Find a concept"
                maxLength={120}
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
              <button className="button" type="submit">
                Find
              </button>
            </form>
            <button
              type="button"
              className="button"
              aria-pressed={fitted}
              onClick={() => setFitted(!fitted)}
            >
              {fitted ? 'Actual size' : 'Fit map'}
            </button>
            {overview && groups.length > pageSize && (
              <>
                <button className="button" disabled={!page} onClick={() => setPage(page - 1)}>
                  Previous
                </button>
                <button
                  className="button"
                  disabled={(page + 1) * pageSize >= groups.length}
                  onClick={() => setPage(page + 1)}
                >
                  Next
                </button>
              </>
            )}
          </div>
          {selection.evidence && evidenceMap?.digest !== data.digest ? (
            <p>The ontology version for this answer is no longer current.</p>
          ) : (
            <div className="ontology-workspace">
              <div className="ontology-board">
                <div className="ontology-board-header">
                  <h3>
                    {overview
                      ? 'Repository map'
                      : selection.evidence
                        ? 'Evidence path'
                        : selection.group
                          ? groupName(selection.group)
                          : 'Concept map'}
                  </h3>
                  <span>
                    {nodes.length} {overview ? 'packages' : 'concepts'}{' '}
                    <span aria-hidden="true">·</span> {visibleEdges.length} connections
                  </span>
                </div>
                {nodes.length ? (
                  <MapCanvas
                    nodes={nodes}
                    edges={visibleEdges}
                    active={active}
                    highlighted={highlighted}
                    fitted={fitted}
                    chooseEdge={setActive}
                    choose={(node) =>
                      overview
                        ? navigate({ group: node.id, focus: null, evidence: false })
                        : setActive(node.id)
                    }
                  />
                ) : (
                  <p className="ontology-empty">No mapped concepts in this view.</p>
                )}
              </div>
              <aside className="ontology-inspector" aria-label="Ontology evidence">
                <div className="ontology-inspector-label">
                  <GitFork size={14} aria-hidden="true" /> {active ? 'Selection' : 'Relationships'}
                </div>
                <h3>
                  {activeNode?.name ||
                    (activeEdge && label(activeEdge.kind)) ||
                    (overview ? 'Package connections' : 'Connections')}
                </h3>
                {overview ? (
                  <>
                    {!activeEdge && <p>Select a package to explore its concepts.</p>}
                    {activeEdge && (
                      <p>
                        {groupName(activeEdge.source)} → {groupName(activeEdge.target)} ·{' '}
                        {activeEdge.count} relationships
                      </p>
                    )}
                  </>
                ) : (
                  <>
                    {activeNode && (
                      <>
                        <p>
                          {label(activeNode.kind)}
                          {activeNode.classification ? ` · ${activeNode.classification}` : ''}
                        </p>
                        <SourceLink
                          path={activeNode.path}
                          line={activeNode.start_line}
                          openFile={openFile}
                        />
                        <button
                          className="button"
                          onClick={() =>
                            navigate(
                              { ...selection, focus: activeNode.id, evidence: false },
                              activeNode.id,
                            )
                          }
                        >
                          Focus connections
                        </button>
                      </>
                    )}
                    {activeEdge && (
                      <>
                        <div className="ontology-edge-detail">
                          {lookup.get(activeEdge.source)?.name}{' '}
                          <ArrowRight size={13} aria-hidden="true" />{' '}
                          {lookup.get(activeEdge.target)?.name}
                        </div>
                        <p>
                          {activeEdge.basis === 'type annotation'
                            ? 'Possible target from a type annotation. Runtime dispatch is unresolved.'
                            : `Evidence basis · ${activeEdge.basis}`}
                        </p>
                        <SourceLink
                          path={activeEdge.path}
                          line={activeEdge.start_line}
                          openFile={openFile}
                        />
                      </>
                    )}
                    {selection.evidence && (
                      <p>Highlighted connections guided retrieval for this answer.</p>
                    )}
                    <ul className="ontology-edges">
                      {listed.map((edge) => (
                        <li key={edge.id}>
                          <button
                            onClick={() => setActive(edge.id)}
                            aria-pressed={active === edge.id}
                          >
                            <b>{label(edge.kind)}</b>
                            <span>
                              {lookup.get(edge.source)?.name}{' '}
                              <ArrowRight size={12} aria-hidden="true" />{' '}
                              {lookup.get(edge.target)?.name}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </aside>
            </div>
          )}
          {!overview && data.truncated && (
            <p>This view shows a subset. Focus a concept to explore its connections.</p>
          )}
          {!overview &&
            visibleEdges.some((edge) => !['static', 'configured'].includes(edge.basis)) && (
              <p className="ontology-legend">
                <span />
                Dashed lines have an inferred or indirect source basis.
              </p>
            )}
        </>
      )}
    </section>
  );
}
