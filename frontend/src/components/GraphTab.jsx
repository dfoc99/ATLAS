import { useEffect, useMemo, useRef, useState } from 'react';
import { forceSimulation, forceLink, forceManyBody, forceCenter, forceCollide } from 'd3-force';
import { api } from '../api.js';
import './GraphTab.css';

const PALETTE = ['#c9a227', '#4fa3a0', '#c2554a', '#7c93c9', '#9a7bc7', '#6fb37c', '#c98a4f'];

function colorForFolder(folder, folderList) {
  const idx = folderList.indexOf(folder);
  return PALETTE[idx % PALETTE.length];
}

export default function GraphTab() {
  const [graph, setGraph] = useState({ nodes: [], edges: [] });
  const [positions, setPositions] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selected, setSelected] = useState(null);
  const svgRef = useRef(null);
  const dragState = useRef(null);
  const width = 900;
  const height = 620;

  useEffect(() => {
    api
      .getGraph()
      .then((g) => setGraph(g))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const folderList = useMemo(
    () => [...new Set(graph.nodes.map((n) => n.folder))].sort(),
    [graph.nodes]
  );

  useEffect(() => {
    if (!graph.nodes.length) return;
    const nodes = graph.nodes.map((n) => ({ ...n }));
    const links = graph.edges.map((e) => ({ ...e }));

    const sim = forceSimulation(nodes)
      .force('link', forceLink(links).id((d) => d.id).distance((l) => 220 - l.weight * 150).strength(0.6))
      .force('charge', forceManyBody().strength(-220))
      .force('center', forceCenter(width / 2, height / 2))
      .force('collide', forceCollide(34))
      .stop();

    for (let i = 0; i < 300; i++) sim.tick();

    const pos = {};
    for (const n of nodes) pos[n.id] = { x: n.x, y: n.y };
    setPositions(pos);
  }, [graph]);

  function onPointerDown(id, e) {
    e.preventDefault();
    dragState.current = { id };
  }

  function onPointerMove(e) {
    if (!dragState.current || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const scaleX = width / rect.width;
    const scaleY = height / rect.height;
    const x = (e.clientX - rect.left) * scaleX;
    const y = (e.clientY - rect.top) * scaleY;
    setPositions((prev) => ({ ...prev, [dragState.current.id]: { x, y } }));
  }

  function onPointerUp() {
    dragState.current = null;
  }

  if (loading) return <div className="graph-tab graph-empty">Mapping connections…</div>;
  if (error) return <div className="graph-tab graph-empty error">{error}</div>;
  if (!graph.nodes.length)
    return (
      <div className="graph-tab graph-empty">
        No documents yet. Upload PDFs in the Archive tab and their connections will appear here.
      </div>
    );

  return (
    <div className="graph-tab">
      <div className="graph-canvas-wrap">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${width} ${height}`}
          className="graph-svg"
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerLeave={onPointerUp}
        >
          {graph.edges.map((e, i) => {
            const a = positions[e.source];
            const b = positions[e.target];
            if (!a || !b) return null;
            return (
              <line
                key={i}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke="var(--rule)"
                strokeOpacity={0.35 + e.weight}
                strokeWidth={1 + e.weight * 4}
              />
            );
          })}

          {graph.nodes.map((n) => {
            const p = positions[n.id];
            if (!p) return null;
            const color = colorForFolder(n.folder, folderList);
            const isSelected = selected === n.id;
            return (
              <g
                key={n.id}
                transform={`translate(${p.x}, ${p.y})`}
                onPointerDown={(e) => onPointerDown(n.id, e)}
                onClick={() => setSelected(n.id)}
                style={{ cursor: 'grab' }}
              >
                <circle r={isSelected ? 12 : 9} fill={color} stroke="var(--ink)" strokeWidth={2} />
                <text x={14} y={4} fill="var(--paper)" fontSize={11.5} fontFamily="var(--sans)">
                  {n.label.length > 28 ? n.label.slice(0, 26) + '…' : n.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <aside className="graph-legend">
        <h3>Folders</h3>
        <ul>
          {folderList.map((f) => (
            <li key={f}>
              <span className="legend-dot" style={{ background: colorForFolder(f, folderList) }} />
              {f}
            </li>
          ))}
        </ul>
        <p className="graph-hint">
          Edges show content similarity between documents (TF-IDF cosine similarity). Drag nodes to
          rearrange; click a node to highlight it.
        </p>
        {graph.edges.length === 0 && (
          <p className="graph-hint">No strong similarities detected yet between the current documents.</p>
        )}
      </aside>
    </div>
  );
}
