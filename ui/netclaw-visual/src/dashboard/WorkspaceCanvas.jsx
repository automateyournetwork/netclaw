import React, { useEffect, useRef } from "react";

/** One saved Canvas may include investigation notes and directed relationships. */
export default function WorkspaceCanvas({ content }) {
  const canvas = useRef(null),
    nodes = [],
    links = [],
    notes = [];
  for (const line of content.split(/\r?\n/)) {
    const match = /^(.{1,80}?)\s*(?:->|→)\s*(.{1,80})$/.exec(line.trim());
    if (!match || nodes.length >= 32 || links.length >= 64) {
      if (line.trim()) notes.push(line);
      continue;
    }
    const edge = match.slice(1).map((label) => label.trim());
    for (const label of edge) if (!nodes.includes(label)) nodes.push(label);
    links.push(edge);
  }
  const height = Math.max(110, Math.ceil(nodes.length / 3) * 94);
  useEffect(() => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx) return;
    const width = 750,
      pos = new Map(
        nodes.map((name, i) => [
          name,
          { x: 125 + (i % 3) * 250, y: 46 + Math.floor(i / 3) * 94 },
        ]),
      );
    ctx.clearRect(0, 0, width, height);
    ctx.strokeStyle = "#79aaba";
    ctx.fillStyle = "#79aaba";
    ctx.lineWidth = 2;
    for (const [a, b] of links) {
      const from = pos.get(a),
        to = pos.get(b);
      const dx = to.x - from.x,
        dy = to.y - from.y,
        norm = Math.hypot(dx, dy);
      if (!norm) continue;
      const end = { x: to.x - (dx / norm) * 35, y: to.y - (dy / norm) * 25 };
      ctx.beginPath();
      ctx.moveTo(from.x, from.y);
      ctx.lineTo(end.x, end.y);
      ctx.stroke();
      const angle = Math.atan2(dy, dx);
      ctx.beginPath();
      ctx.moveTo(end.x, end.y);
      ctx.lineTo(
        end.x - 9 * Math.cos(angle - 0.6),
        end.y - 9 * Math.sin(angle - 0.6),
      );
      ctx.lineTo(
        end.x - 9 * Math.cos(angle + 0.6),
        end.y - 9 * Math.sin(angle + 0.6),
      );
      ctx.closePath();
      ctx.fill();
    }
    for (const [name, { x, y }] of pos) {
      ctx.font = "16px sans-serif";
      const w = Math.min(214, ctx.measureText(name).width + 24);
      ctx.fillStyle = "#163347";
      ctx.fillRect(x - w / 2, y - 16, w, 32);
      ctx.fillStyle = "#f5fbff";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(name, x, y, w - 12);
    }
  }, [content]);
  return (
    <div>
      {links.length > 0 && (
        <figure>
          <canvas
            ref={canvas}
            width={750}
            height={height}
            style={{ maxWidth: "100%", height: "auto" }}
            aria-label="Saved Canvas relationships"
          />
          <figcaption>
            {links.map(([a, b], i) => (
              <div key={i}>
                {a} → {b}
              </div>
            ))}
          </figcaption>
        </figure>
      )}
      {notes.length > 0 && (
        <ul aria-label="Canvas notes">
          {notes.map((note, i) => (
            <li key={i}>{note}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
