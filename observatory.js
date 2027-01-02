// @ts-check
// OneBetter Phase 1 (Specimen Showcase & Collective Frontier Wall)
// and Phase 2 (Zero-Backend Lab Mode).
(() => {
  const dataEl = document.getElementById('onebetter-data');
  if (!dataEl || !dataEl.textContent) return;

  /**
   * @typedef {{
   *   id: string,
   *   label: string,
   *   title: string,
   *   status: 'open' | 'beaten' | 'closed',
   *   diff: string,
   *   cat: string,
   *   field: string,
   *   dir: 'min' | 'max',
   *   base: number | null,
   *   best: number | null,
   *   opp: number | null,
   *   exact: boolean,
   *   progress: number | null,
   *   holder: string | null,
   *   holder_display: string | null,
   *   beats: number,
   *   contributors: string[],
   *   last_date: string | null
   * }} Benchmark
   * @typedef {{
   *   id: string,
   *   label: string,
   *   yours: number,
   *   best: number,
   *   holder_slug: string | null,
   *   holder_display: string
   * }} DethronedItem
   * @typedef {{
   *   slug: string,
   *   handle: string,
   *   name: string,
   *   has_page: boolean,
   *   records: number,
   *   beaten: number,
   *   first_bloods: number,
   *   total_beats: number,
   *   built_on: number,
   *   literature: number,
   *   curated: number,
   *   audits: number,
   *   closed_records: number,
   *   record_ids: string[],
   *   dethroned: DethronedItem[]
   * }} Contributor
   * @typedef {{
   *   id: string,
   *   kind: string,
   *   short_title: string,
   *   pill_label?: string,
   *   label: string,
   *   metric_name: string,
   *   status: string,
   *   direction: string,
   *   baseline: number | null,
   *   best: number | null,
   *   opposite_bound: number | null,
   *   holder_slug: string | null,
   *   holder_handle: string | null,
   *   holder_display: string | null,
   *   payload: Record<string, any>
   * }} Specimen
   * @typedef {{
   *   collective: {
   *     total: number,
   *     beaten_total: number,
   *     beaten_only: number,
   *     closed: number,
   *     open: number,
   *     accessible_open: number,
   *     verified_beats: number,
   *     contributors: number,
   *     recent_30d_beats: number,
   *     recent_7d_beats: number,
   *     window_start: string,
   *     window_end: string,
   *     timeline: Array<{d: string, n: number, cum: number}>
   *   },
   *   benchmarks: Benchmark[],
   *   contributors: Contributor[],
   *   specimens: Specimen[]
   * }} ObservatoryData
   */

  /** @type {ObservatoryData} */
  let DATA;
  try {
    DATA = JSON.parse(dataEl.textContent);
  } catch (_) {
    return;
  }

  const SVG_NS = 'http://www.w3.org/2000/svg';
  const LAB_KEY = 'onebetter-lab-handle';
  const HANDLE_RE = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$/;

  /**
   * @param {string} tag
   * @param {Record<string, string | number>} [attrs]
   * @param {string} [text]
   */
  function svgEl(tag, attrs = {}, text) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, String(v));
    }
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /** @param {number | null | undefined} n */
  function fmtNum(n) {
    if (typeof n !== 'number' || !Number.isFinite(n)) return '—';
    return Number.isInteger(n) ? n.toLocaleString('en-US') : n.toPrecision(4);
  }

  /** @param {string} handle */
  function cleanHandle(handle) {
    return handle.trim().replace(/^@+/, '');
  }

  /** @param {string} handle */
  function isSafeHandle(handle) {
    return HANDLE_RE.test(handle);
  }

  /** @param {string} handle @param {string} cls @param {number} size */
  function createAvatarImg(handle, cls, size) {
    const img = document.createElement('img');
    img.className = cls;
    img.width = size;
    img.height = size;
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    if (isSafeHandle(handle)) {
      img.src = `https://github.com/${encodeURIComponent(handle)}.png?size=96`;
    }
    img.addEventListener('error', () => {
      img.classList.add('avatar-fallback');
      img.removeAttribute('src');
    });
    return img;
  }

  /* =========================================================================
   * 1. Mathematical SVG Renderers (Hero Specimen Showcase + #witness-viz)
   * ========================================================================= */

  /**
   * @param {SVGSVGElement} svg
   * @param {Specimen} spec
   * @param {number} W
   * @param {number} H
   */
  function renderSpecimenSvg(svg, spec, W, H) {
    svg.replaceChildren();
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    const p = spec.payload || {};
    const kind = spec.kind;

    if (kind === 'hexagon_dissection' && Array.isArray(p.pieces)) {
      renderHexDissection(svg, p.pieces, W, H, spec.baseline);
      return;
    }
    if (kind === 'torus_quilt' && Array.isArray(p.rows)) {
      renderTorusQuilt(svg, p.rows, W, H);
      return;
    }
    if (kind === 'queens_board' && Array.isArray(p.queens)) {
      renderQueensBoard(svg, p.queens, W, H);
      return;
    }
    if (kind === 'ruler_comb' && Array.isArray(p.rows)) {
      renderRulerComb(svg, p.rows, W, H);
      return;
    }
    if (kind === 'grid_lattice' && Array.isArray(p.points)) {
      renderGridLattice(svg, p.points, W, H, spec.baseline);
      return;
    }
    if (kind === 'bit_necklace' && typeof p.word === 'string') {
      renderBitNecklace(svg, p.word, Number(p.window || 9), Number(p.radius || 1), W, H);
      return;
    }
    if (kind === 'rabung_circle' && Array.isArray(p.S)) {
      renderRabungCircle(svg, p, W, H);
    }
  }

  /** @param {SVGSVGElement} svg @param {number[][][]} pieces @param {number} W @param {number} H @param {number | null} baseline */
  function renderHexDissection(svg, pieces, W, H, baseline) {
    const SQRT3_2 = Math.sqrt(3) / 2;
    /** @param {number[]} pt */
    const project = pt => [pt[0] + 0.5 * pt[1], pt[1] * SQRT3_2];

    const polyInfos = pieces.map((poly, idx) => {
      let twiceArea = 0;
      for (let i = 0; i < poly.length; i++) {
        const [x1, y1] = poly[i];
        const [x2, y2] = poly[(i + 1) % poly.length];
        twiceArea += x1 * y2 - x2 * y1;
      }
      return {
        idx,
        area: Math.abs(twiceArea),
        pts: poly.map(project),
      };
    });

    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const info of polyInfos) {
      for (const [x, y] of info.pts) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
    const wide = W > 480;
    const padX = 16;
    const padTop = wide ? 16 : 10;
    const padBot = wide ? 16 : 26;
    const drawW = wide ? W * 0.56 : W;
    const drawH = H - padTop - padBot;
    const scale = Math.min((drawW - padX * 2) / Math.max(1, maxX - minX), drawH / Math.max(1, maxY - minY));
    const cx = wide ? drawW * 0.52 : W / 2;
    const cy = padTop + drawH / 2;
    const midX = (minX + maxX) / 2;
    const midY = (minY + maxY) / 2;

    const areas = polyInfos.map(a => a.area);
    const minA = Math.min(...areas);
    const maxA = Math.max(...areas);
    const palette = [
      'color-mix(in srgb, var(--accent) 26%, var(--panel))',
      'color-mix(in srgb, var(--accent-2) 28%, var(--panel))',
      'color-mix(in srgb, var(--accent) 42%, var(--panel))',
      'color-mix(in srgb, var(--accent-2) 44%, var(--panel))',
      'color-mix(in srgb, var(--warn) 38%, var(--panel))',
    ];

    for (const info of polyInfos) {
      const t = maxA > minA ? (info.area - minA) / (maxA - minA) : 0.5;
      const colorIdx = Math.min(palette.length - 1, Math.floor(t * palette.length));
      const ptsStr = info.pts
        .map(([x, y]) => `${(cx + (x - midX) * scale).toFixed(1)},${(cy - (y - midY) * scale).toFixed(1)}`)
        .join(' ');
      const polyEl = svgEl('polygon', {
        points: ptsStr,
        fill: palette[colorIdx],
        stroke: 'var(--panel)',
        'stroke-width': 1.8,
        'stroke-linejoin': 'round',
        class: 'spec-poly',
      });
      polyEl.appendChild(svgEl('title', {}, `Piece #${info.idx + 1}: ${info.area} unit triangles`));
      svg.appendChild(polyEl);

      // Subtle inner edge for crisp stained-glass feel.
      svg.appendChild(svgEl('polygon', {
        points: ptsStr,
        fill: 'none',
        stroke: 'color-mix(in srgb, var(--text) 22%, transparent)',
        'stroke-width': 0.75,
        'pointer-events': 'none',
      }));
    }

    const baseNote = baseline !== null ? ` (baseline ${fmtNum(baseline)})` : '';
    if (wide) {
      const lx = Math.round(drawW + 22);
      svg.appendChild(svgEl('text', { x: lx, y: 54, fill: 'var(--text)', 'font-size': 13, 'font-weight': 700, 'font-family': 'var(--mono)' }, 'Convex Hexagon Dissection'));
      svg.appendChild(svgEl('text', { x: lx, y: 78, fill: 'var(--accent-2)', 'font-size': 12, 'font-family': 'var(--mono)' }, `${pieces.length} noncongruent polyiamonds`));
      svg.appendChild(svgEl('text', { x: lx, y: 100, fill: 'var(--muted)', 'font-size': 11, 'font-family': 'var(--mono)' }, `Piece areas: ${minA} to ${maxA} triangles`));
      svg.appendChild(svgEl('text', { x: lx, y: 122, fill: 'var(--warn)', 'font-size': 12, 'font-weight': 700, 'font-family': 'var(--mono)' }, `Area defect = ${maxA - minA}${baseNote}`));
      svg.appendChild(svgEl('text', { x: lx, y: 148, fill: 'var(--muted)', 'font-size': 11, 'font-family': 'var(--mono)' }, 'Hover any piece for exact area'));
    } else {
      svg.appendChild(svgEl('text', {
        x: W / 2, y: H - 6, 'text-anchor': 'middle', fill: 'var(--muted)',
        'font-size': 10, 'font-family': 'var(--mono)',
      }, `${pieces.length} pieces · area ${minA}–${maxA}△`));
    }
  }

  /** @param {SVGSVGElement} svg @param {string[]} rows @param {number} W @param {number} H */
  function renderTorusQuilt(svg, rows, W, H) {
    const nRows = rows.length;
    const nCols = rows[0]?.length || 0;
    if (!nRows || !nCols) return;
    const wide = W > 480;
    const padTop = wide ? 18 : 10;
    const padBot = wide ? 18 : 26;
    const boxW = wide ? W * 0.54 : W - 28;
    const boxH = H - padTop - padBot;
    const cell = Math.floor(Math.min(boxW / nCols, boxH / nRows));
    const gridW = cell * nCols;
    const gridH = cell * nRows;
    const ox = wide ? 36 : Math.round((W - gridW) / 2);
    const oy = Math.round(padTop + (boxH - gridH) / 2);

    svg.appendChild(svgEl('rect', {
      x: ox - 5, y: oy - 5, width: gridW + 10, height: gridH + 10,
      rx: 8, fill: 'var(--panel)', stroke: 'var(--border)', 'stroke-width': 1,
    }));

    let ones = 0;
    for (let r = 0; r < nRows; r++) {
      for (let c = 0; c < nCols; c++) {
        const bit = rows[r][c] === '1';
        if (bit) ones++;
        const tile = svgEl('rect', {
          x: ox + c * cell + 1.5,
          y: oy + r * cell + 1.5,
          width: Math.max(2, cell - 3),
          height: Math.max(2, cell - 3),
          rx: Math.min(4, cell * 0.2),
          fill: bit ? 'var(--accent-2)' : 'color-mix(in srgb, var(--border) 42%, var(--panel-alt))',
          opacity: bit ? 0.9 : 0.85,
        });
        tile.appendChild(svgEl('title', {}, `(${r}, ${c}) = ${bit ? '1' : '0'}`));
        svg.appendChild(tile);
      }
    }

    // Highlight one 2x6 covering window in warm gold + antipodal symmetry axis.
    const winW = Math.min(6, nCols);
    const winH = Math.min(2, nRows);
    svg.appendChild(svgEl('rect', {
      x: ox + 0.5, y: oy + 0.5, width: winW * cell - 1, height: winH * cell - 1,
      rx: 5, fill: 'none', stroke: 'var(--warn)', 'stroke-width': 2.2,
    }));
    if (nCols === 12) {
      svg.appendChild(svgEl('line', {
        x1: ox + 6 * cell, y1: oy - 6, x2: ox + 6 * cell, y2: oy + gridH + 6,
        stroke: 'var(--accent)', 'stroke-width': 1.3, 'stroke-dasharray': '4 3',
      }));
    }

    if (wide) {
      const lx = ox + gridW + 34;
      svg.appendChild(svgEl('text', { x: lx, y: 60, fill: 'var(--text)', 'font-size': 13, 'font-weight': 700, 'font-family': 'var(--mono)' }, `${nRows} × ${nCols} Binary Covering Torus`));
      svg.appendChild(svgEl('text', { x: lx, y: 84, fill: 'var(--accent-2)', 'font-size': 12, 'font-family': 'var(--mono)' }, `Area ${nRows * nCols} cells (${ones} ones, ${nRows * nCols - ones} zeros)`));
      svg.appendChild(svgEl('text', { x: lx, y: 108, fill: 'var(--warn)', 'font-size': 11, 'font-family': 'var(--mono)' }, 'Gold frame: 2×6 cyclic window (r = 2)'));
      svg.appendChild(svgEl('text', { x: lx, y: 130, fill: 'var(--accent)', 'font-size': 11, 'font-family': 'var(--mono)' }, 'Dashed axis: antipodal col[c+6] = ~col[c]'));
    } else {
      svg.appendChild(svgEl('text', {
        x: W / 2, y: H - 6, 'text-anchor': 'middle', fill: 'var(--muted)',
        'font-size': 10, 'font-family': 'var(--mono)',
      }, `${nRows}×${nCols} torus · 2×6 window`));
    }
  }

  /** @param {SVGSVGElement} svg @param {number[][]} queens @param {number} W @param {number} H */
  function renderQueensBoard(svg, queens, W, H) {
    const n = 61;
    const wide = W > 480;
    const padTop = wide ? 14 : 10;
    const padBot = wide ? 14 : 26;
    const availH = H - padTop - padBot;
    const side = Math.min(wide ? availH : W - 40, availH);
    const ox = wide ? 44 : Math.round((W - side) / 2);
    const oy = Math.round(padTop + (availH - side) / 2);
    const step = side / n;

    svg.appendChild(svgEl('rect', {
      x: ox, y: oy, width: side, height: side,
      rx: 4, fill: 'var(--panel)', stroke: 'var(--border)', 'stroke-width': 1.2,
    }));

    // Subtle chessboard grid hairlines every 10 squares.
    for (let k = 10; k < n; k += 10) {
      const p = k * step;
      svg.appendChild(svgEl('line', { x1: ox + p, y1: oy, x2: ox + p, y2: oy + side, stroke: 'var(--border)', 'stroke-width': 0.6, opacity: 0.5 }));
      svg.appendChild(svgEl('line', { x1: ox, y1: oy + p, x2: ox + side, y2: oy + p, stroke: 'var(--border)', 'stroke-width': 0.6, opacity: 0.5 }));
    }
    // Diagonal texture accent.
    svg.appendChild(svgEl('line', { x1: ox, y1: oy, x2: ox + side, y2: oy + side, stroke: 'var(--border)', 'stroke-width': 0.7, 'stroke-dasharray': '3 3', opacity: 0.55 }));
    svg.appendChild(svgEl('line', { x1: ox + side, y1: oy, x2: ox, y2: oy + side, stroke: 'var(--border)', 'stroke-width': 0.7, 'stroke-dasharray': '3 3', opacity: 0.55 }));

    for (const [r, c] of queens) {
      const qx = ox + (c + 0.5) * step;
      const qy = oy + (r + 0.5) * step;
      const dot = svgEl('circle', {
        cx: qx.toFixed(1),
        cy: qy.toFixed(1),
        r: Math.max(2.0, step * 0.72).toFixed(1),
        fill: 'var(--warn)',
        stroke: 'var(--panel)',
        'stroke-width': 0.7,
      });
      dot.appendChild(svgEl('title', {}, `Queen at (${r}, ${c})`));
      svg.appendChild(dot);
    }

    if (wide) {
      const lx = ox + side + 36;
      svg.appendChild(svgEl('text', { x: lx, y: 62, fill: 'var(--text)', 'font-size': 13, 'font-weight': 700, 'font-family': 'var(--mono)' }, 'Black-Square Queens (61 × 61)'));
      svg.appendChild(svgEl('text', { x: lx, y: 86, fill: 'var(--warn)', 'font-size': 12, 'font-weight': 700, 'font-family': 'var(--mono)' }, `${queens.length} nonattacking queens — EXACT CLOSED`));
      svg.appendChild(svgEl('text', { x: lx, y: 110, fill: 'var(--muted)', 'font-size': 11, 'font-family': 'var(--mono)' }, 'Every (r+c) even; distinct rows, cols, diagonals'));
      svg.appendChild(svgEl('text', { x: lx, y: 132, fill: 'var(--muted)', 'font-size': 11, 'font-family': 'var(--mono)' }, 'Counting argument excludes 49 (OEIS A352241)'));
    } else {
      svg.appendChild(svgEl('text', {
        x: W / 2, y: H - 6, 'text-anchor': 'middle', fill: 'var(--warn)',
        'font-size': 10, 'font-weight': 650, 'font-family': 'var(--mono)',
      }, `${queens.length} queens on 61×61 · exact`));
    }
  }

  /** @param {SVGSVGElement} svg @param {number[][]} rows @param {number} W @param {number} H */
  function renderRulerComb(svg, rows, W, H) {
    const nRows = rows.length;
    if (!nRows) return;
    let maxVal = 1;
    for (const r of rows) {
      for (const v of r) if (v > maxVal) maxVal = v;
    }
    const wide = W > 480;
    const padL = 20, padR = 16, padT = 24, padB = 26;
    const uw = W - padL - padR;
    const uh = H - padT - padB;
    const rowStep = uh / Math.max(1, nRows);

    // Scope axis ticks.
    svg.appendChild(svgEl('line', { x1: padL, y1: H - padB + 4, x2: W - padR, y2: H - padB + 4, stroke: 'var(--border)', 'stroke-width': 1 }));
    for (const frac of [0, 0.25, 0.5, 0.75, 1]) {
      const tx = padL + frac * uw;
      svg.appendChild(svgEl('line', { x1: tx.toFixed(1), y1: H - padB + 2, x2: tx.toFixed(1), y2: H - padB + 7, stroke: 'var(--muted)', 'stroke-width': 1 }));
      svg.appendChild(svgEl('text', {
        x: tx.toFixed(1), y: H - 6, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': 9.5, 'font-family': 'var(--mono)',
      }, String(Math.round(frac * maxVal))));
    }

    rows.forEach((marks, idx) => {
      const y = padT + (idx + 0.5) * rowStep;
      const last = marks[marks.length - 1] || 0;
      const xEnd = padL + (last / maxVal) * uw;
      const tone = idx % 2 === 0 ? 'var(--accent)' : 'var(--accent-2)';
      svg.appendChild(svgEl('line', {
        x1: padL, y1: y.toFixed(1), x2: xEnd.toFixed(1), y2: y.toFixed(1),
        stroke: 'color-mix(in srgb, var(--border) 85%, transparent)', 'stroke-width': 1.2,
      }));
      // Origin mark at 0.
      svg.appendChild(svgEl('circle', { cx: padL, cy: y.toFixed(1), r: 2, fill: 'var(--muted)', opacity: 0.7 }));
      for (const m of marks) {
        const mx = padL + (m / maxVal) * uw;
        const pin = svgEl('circle', {
          cx: mx.toFixed(1), cy: y.toFixed(1), r: wide ? 3.2 : 2.4,
          fill: m === maxVal ? 'var(--warn)' : tone,
        });
        pin.appendChild(svgEl('title', {}, `Row ${idx + 1}: mark ${m}`));
        svg.appendChild(pin);
      }
    });

    const headerText = wide
      ? `${nRows} disjoint Golomb rulers · scope ${maxVal} · all pairwise differences distinct`
      : `${nRows} Golomb rulers · scope ${maxVal}`;
    svg.appendChild(svgEl('text', {
      x: wide ? padL : W / 2, y: 15, 'text-anchor': wide ? 'start' : 'middle',
      fill: 'var(--muted)', 'font-size': 10, 'font-family': 'var(--mono)',
    }, headerText));
  }

  /** @param {SVGSVGElement} svg @param {number[][]} points @param {number} W @param {number} H @param {number | null} baseline */
  function renderGridLattice(svg, points, W, H, baseline) {
    const n = 96;
    const wide = W > 480;
    const padTop = wide ? 14 : 10;
    const padBot = wide ? 14 : 26;
    const availH = H - padTop - padBot;
    const side = Math.min(wide ? availH : W - 40, availH - 6);
    const ox = wide ? 44 : Math.round((W - side) / 2);
    const oy = Math.round(padTop + (availH - side) / 2);
    const scale = side / (n - 1);

    svg.appendChild(svgEl('rect', {
      x: ox - 3, y: oy - 3, width: side + 6, height: side + 6,
      rx: 6, fill: 'var(--panel)', stroke: 'var(--border)', 'stroke-width': 1,
    }));
    for (const tick of [24, 48, 72]) {
      const p = tick * scale;
      const isMid = tick === 48;
      svg.appendChild(svgEl('line', {
        x1: (ox + p).toFixed(1), y1: oy, x2: (ox + p).toFixed(1), y2: oy + side,
        stroke: isMid ? 'var(--accent)' : 'var(--border)', 'stroke-width': isMid ? 0.8 : 0.5,
        'stroke-dasharray': isMid ? '3 3' : 'none', opacity: isMid ? 0.45 : 0.55,
      }));
      svg.appendChild(svgEl('line', {
        x1: ox, y1: (oy + p).toFixed(1), x2: ox + side, y2: (oy + p).toFixed(1),
        stroke: isMid ? 'var(--accent)' : 'var(--border)', 'stroke-width': isMid ? 0.8 : 0.5,
        'stroke-dasharray': isMid ? '3 3' : 'none', opacity: isMid ? 0.45 : 0.55,
      }));
    }

    for (const [x, y] of points) {
      const px = ox + x * scale;
      const py = oy + (n - 1 - y) * scale;
      const nearCenter = Math.hypot(x - 47.5, y - 47.5) < 18;
      const dot = svgEl('circle', {
        cx: px.toFixed(1), cy: py.toFixed(1), r: wide ? 2.6 : 2.1,
        fill: nearCenter ? 'var(--accent-2)' : 'var(--accent)',
      });
      dot.appendChild(svgEl('title', {}, `(${x}, ${y})`));
      svg.appendChild(dot);
    }

    const baseNote = baseline !== null ? ` (baseline ${fmtNum(baseline)})` : '';
    if (wide) {
      const lx = ox + side + 36;
      svg.appendChild(svgEl('text', { x: lx, y: 62, fill: 'var(--text)', 'font-size': 13, 'font-weight': 700, 'font-family': 'var(--mono)' }, 'Grid Complete Set (96 × 96)'));
      svg.appendChild(svgEl('text', { x: lx, y: 86, fill: 'var(--accent-2)', 'font-size': 12, 'font-family': 'var(--mono)' }, `${points.length} lattice points${baseNote}`));
      svg.appendChild(svgEl('text', { x: lx, y: 110, fill: 'var(--muted)', 'font-size': 11, 'font-family': 'var(--mono)' }, 'Every lattice point lies on a line'));
      svg.appendChild(svgEl('text', { x: lx, y: 128, fill: 'var(--muted)', 'font-size': 11, 'font-family': 'var(--mono)' }, 'joining two points of the set'));
    } else {
      svg.appendChild(svgEl('text', {
        x: W / 2, y: H - 6, 'text-anchor': 'middle', fill: 'var(--muted)',
        'font-size': 10, 'font-family': 'var(--mono)',
      }, `${points.length} pts in 96×96`));
    }
  }

  /** @param {SVGSVGElement} svg @param {string} word @param {number} win @param {number} rad @param {number} W @param {number} H */
  function renderBitNecklace(svg, word, win, rad, W, H) {
    const n = word.length;
    if (!n) return;
    const wide = W > 480;
    const cx = wide ? 190 : W / 2;
    const cy = H / 2;
    const R = Math.min(wide ? 104 : 84, H * 0.41);

    svg.appendChild(svgEl('circle', { cx, cy, r: R, fill: 'none', stroke: 'var(--border)', 'stroke-width': 1.4 }));

    // Highlight arc for window [0..win-1].
    const a0 = -Math.PI / 2;
    const a1 = (2 * Math.PI * (win - 1)) / n - Math.PI / 2;
    const sx = cx + R * Math.cos(a0), sy = cy + R * Math.sin(a0);
    const ex = cx + R * Math.cos(a1), ey = cy + R * Math.sin(a1);
    svg.appendChild(svgEl('path', {
      d: `M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${R} ${R} 0 0 1 ${ex.toFixed(1)} ${ey.toFixed(1)}`,
      fill: 'none', stroke: 'var(--warn)', 'stroke-width': 6, 'stroke-linecap': 'round', opacity: 0.32,
    }));

    let ones = 0;
    for (let i = 0; i < n; i++) {
      const ang = (2 * Math.PI * i) / n - Math.PI / 2;
      const bx = cx + R * Math.cos(ang);
      const by = cy + R * Math.sin(ang);
      const bit = word[i] === '1';
      if (bit) ones++;
      const inWin = i < win;
      const dot = svgEl('circle', {
        cx: bx.toFixed(1), cy: by.toFixed(1), r: inWin ? 3.8 : 2.9,
        fill: bit ? 'var(--accent-2)' : 'var(--panel)',
        stroke: inWin ? 'var(--warn)' : (bit ? 'var(--accent-2)' : 'var(--muted)'),
        'stroke-width': inWin ? 1.5 : 1,
      });
      dot.appendChild(svgEl('title', {}, `bit[${i}] = ${word[i]}`));
      svg.appendChild(dot);
    }

    svg.appendChild(svgEl('text', { x: cx, y: cy - 3, 'text-anchor': 'middle', fill: 'var(--text)', 'font-size': 14, 'font-weight': 700, 'font-family': 'var(--mono)' }, `${n} bits`));
    svg.appendChild(svgEl('text', { x: cx, y: cy + 14, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': 10, 'font-family': 'var(--mono)' }, `(${win}, ${rad}) cyclic`));

    if (wide) {
      const lx = 345;
      svg.appendChild(svgEl('text', { x: lx, y: 64, fill: 'var(--text)', 'font-size': 13, 'font-weight': 700, 'font-family': 'var(--mono)' }, `Cyclic (${win}, ${rad}) Covering Necklace`));
      svg.appendChild(svgEl('text', { x: lx, y: 88, fill: 'var(--accent-2)', 'font-size': 12, 'font-family': 'var(--mono)' }, `${n} bits · ${ones} ones · ${n - ones} zeros`));
      svg.appendChild(svgEl('text', { x: lx, y: 112, fill: 'var(--warn)', 'font-size': 11, 'font-family': 'var(--mono)' }, `Highlighted window [0..${win - 1}]: ${word.slice(0, win)}`));
      svg.appendChild(svgEl('text', { x: lx, y: 138, fill: 'var(--muted)', 'font-size': 11, 'font-family': 'var(--mono)' }, word.slice(0, 40)));
      if (word.length > 40) {
        svg.appendChild(svgEl('text', { x: lx, y: 156, fill: 'var(--muted)', 'font-size': 11, 'font-family': 'var(--mono)' }, word.slice(40, 80)));
      }
    }
  }

  /** @param {SVGSVGElement} svg @param {Record<string, any>} item @param {number} W @param {number} H */
  function renderRabungCircle(svg, item, W, H) {
    const p = Number(item.p || 1);
    const S = Array.isArray(item.S) ? item.S : [];
    const cosets = Array.isArray(item.cosets) ? item.cosets : [];
    const wide = W > 480;
    const cx = wide ? 190 : W / 2;
    const cy = H / 2;
    const R = Math.min(wide ? 102 : 82, H * 0.41);

    svg.appendChild(svgEl('circle', { cx, cy, r: R, fill: 'none', stroke: 'var(--border)', 'stroke-width': 1.4 }));
    svg.appendChild(svgEl('circle', { cx, cy, r: R * 0.62, fill: 'none', stroke: 'var(--border)', 'stroke-width': 0.7, 'stroke-dasharray': '3 3', opacity: 0.6 }));

    const coords = S.map((/** @type {number} */ s) => {
      const ang = (2 * Math.PI * (s % p)) / p - Math.PI / 2;
      return { s, x: cx + R * Math.cos(ang), y: cy + R * Math.sin(ang) };
    });

    // Geometric chords between residue nodes.
    for (let i = 0; i < coords.length; i++) {
      for (let j = i + 1; j < coords.length; j++) {
        svg.appendChild(svgEl('line', {
          x1: coords[i].x.toFixed(1), y1: coords[i].y.toFixed(1),
          x2: coords[j].x.toFixed(1), y2: coords[j].y.toFixed(1),
          stroke: 'var(--accent)', 'stroke-width': 0.85, opacity: 0.24,
        }));
      }
    }

    const palette = ['var(--accent)', 'var(--accent-2)', 'var(--warn)'];
    coords.forEach((/** @type {{s: number, x: number, y: number}} */ pt, /** @type {number} */ i) => {
      const c = cosets[i];
      const fill = c === -1 ? 'var(--warn)' : palette[Math.abs(Number(c || 0)) % palette.length];
      const dot = svgEl('circle', {
        cx: pt.x.toFixed(1), cy: pt.y.toFixed(1), r: 5.2,
        fill, stroke: 'var(--panel)', 'stroke-width': 1.4,
      });
      dot.appendChild(svgEl('title', {}, `s = ${pt.s} (mod ${p})`));
      svg.appendChild(dot);
    });

    svg.appendChild(svgEl('text', { x: cx, y: cy - 3, 'text-anchor': 'middle', fill: 'var(--text)', 'font-size': 13, 'font-weight': 700, 'font-family': 'var(--mono)' }, `p = ${p.toLocaleString('en-US')}`));
    svg.appendChild(svgEl('text', { x: cx, y: cy + 14, 'text-anchor': 'middle', fill: 'var(--muted)', 'font-size': 10, 'font-family': 'var(--mono)' }, `g = ${item.g} · |S| = ${S.length}`));
  }

  /* =========================================================================
   * 2. Hero Specimen Showcase Wiring + #witness-viz Extended Renderer
   * ========================================================================= */

  const specimens = DATA.specimens || [];
  const specSvg = /** @type {SVGSVGElement | null} */ (document.getElementById('specimen-svg'));
  const specTitle = /** @type {HTMLAnchorElement | null} */ (document.getElementById('specimen-title'));
  const specDelta = document.getElementById('specimen-delta');
  const specSub = document.getElementById('specimen-sub');
  const specCounter = document.getElementById('specimen-counter');
  const specPills = document.getElementById('specimen-pills');
  const specPrev = document.getElementById('specimen-prev');
  const specNext = document.getElementById('specimen-next');

  let specIndex = 0;

  /** @param {number} idx */
  function showSpecimen(idx) {
    if (!specimens.length || !specSvg) return;
    specIndex = ((idx % specimens.length) + specimens.length) % specimens.length;
    const spec = specimens[specIndex];
    renderSpecimenSvg(specSvg, spec, 360, 210);
    specSvg.setAttribute('aria-label', `${spec.short_title} verified witness diagram`);
    if (specTitle) {
      specTitle.textContent = spec.short_title;
      specTitle.href = `problems/${encodeURIComponent(spec.id)}/`;
    }
    if (specDelta) {
      if (spec.baseline !== null && spec.best !== null) {
        specDelta.textContent = `${fmtNum(spec.baseline)} → ${fmtNum(spec.best)}`;
      } else if (spec.best !== null) {
        specDelta.textContent = fmtNum(spec.best);
      } else {
        specDelta.textContent = '';
      }
      specDelta.classList.toggle('is-exact', spec.status === 'closed');
    }
    if (specSub) {
      specSub.replaceChildren();
      if (spec.status === 'closed') {
        const ex = document.createElement('span');
        ex.className = 'spec-exact-tag';
        ex.textContent = 'Exact Closed';
        specSub.append(ex, ' · ');
      }
      if (spec.holder_slug && spec.holder_handle) {
        const by = document.createTextNode('Record by ');
        const link = document.createElement('a');
        link.href = `contributors/${encodeURIComponent(spec.holder_slug)}/`;
        link.textContent = `@${spec.holder_handle}`;
        specSub.append(by, link);
      } else if (spec.holder_display) {
        specSub.textContent = spec.holder_display;
      }
      if (spec.metric_name) {
        const m = document.createElement('span');
        m.className = 'spec-metric-hint';
        m.textContent = ` · ${spec.metric_name}`;
        specSub.append(m);
      }
    }
    if (specCounter) {
      specCounter.textContent = `${specIndex + 1} / ${specimens.length}`;
    }
    if (specPills) {
      const btns = specPills.querySelectorAll('button');
      btns.forEach((b, i) => {
        b.classList.toggle('active', i === specIndex);
        b.setAttribute('aria-selected', String(i === specIndex));
      });
    }
  }

  if (specimens.length && specPills) {
    specPills.replaceChildren();
    specimens.forEach((spec, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'spec-pill';
      btn.role = 'tab';
      btn.title = spec.short_title;
      btn.textContent = spec.pill_label || spec.short_title.split('(')[0].trim();
      btn.addEventListener('click', () => showSpecimen(idx));
      specPills.appendChild(btn);
    });
    specPrev?.addEventListener('click', () => showSpecimen(specIndex - 1));
    specNext?.addEventListener('click', () => showSpecimen(specIndex + 1));
    showSpecimen(0);
  } else {
    document.getElementById('specimen-showcase')?.setAttribute('hidden', '');
  }

  // Hook extended specimens into #witness-viz without disturbing original WITNESS_DATA items.
  const witSel = /** @type {HTMLSelectElement | null} */ (document.getElementById('witness-select'));
  const witSvg = /** @type {SVGSVGElement | null} */ (document.getElementById('witness-svg'));
  const witMeta = document.getElementById('witness-meta');
  const witSummary = document.getElementById('witness-summary');

  function syncExtendedWitness() {
    if (!witSel || !witSvg || !witSel.value.startsWith('ob:')) return;
    const pid = witSel.value.slice(3);
    const spec = specimens.find(s => s.id === pid);
    if (!spec) return;
    renderSpecimenSvg(witSvg, spec, 760, 280);
    if (witMeta) {
      witMeta.replaceChildren();
      const s1 = document.createElement('span');
      const strong = document.createElement('strong');
      strong.textContent = spec.short_title;
      s1.append(strong, ` (${fmtNum(spec.baseline)} → ${fmtNum(spec.best)})`);
      witMeta.appendChild(s1);
      if (spec.holder_display) {
        const s2 = document.createElement('span');
        s2.textContent = `Record: ${spec.holder_display}`;
        witMeta.appendChild(s2);
      }
      const s3 = document.createElement('span');
      const a = document.createElement('a');
      a.href = `problems/${encodeURIComponent(spec.id)}/`;
      a.textContent = 'Benchmark & verifier →';
      s3.appendChild(a);
      witMeta.appendChild(s3);
    }
    if (witSummary) {
      witSummary.replaceChildren();
      const p = document.createElement('p');
      p.textContent = `${spec.label} — ${spec.metric_name}.`;
      witSummary.appendChild(p);
    }
  }

  if (witSel) {
    witSel.addEventListener('change', syncExtendedWitness);
    syncExtendedWitness();
  }

  /* =========================================================================
   * 3. Collective Velocity Sparkline / Area Chart
   * ========================================================================= */

  const velSvg = /** @type {SVGSVGElement | null} */ (document.getElementById('velocity-svg'));
  const velReadout = document.getElementById('velocity-readout');
  const timeline = DATA.collective.timeline || [];

  if (velSvg && timeline.length) {
    const W = 320, H = 76, padL = 10, padR = 10, padT = 12, padB = 18;
    const uw = W - padL - padR;
    const uh = H - padT - padB;
    const maxCum = Math.max(1, timeline[timeline.length - 1].cum);
    const n = timeline.length;

    const defs = svgEl('defs');
    const grad = svgEl('linearGradient', { id: 'vel-grad', x1: '0', y1: '0', x2: '0', y2: '1' });
    grad.appendChild(svgEl('stop', { offset: '0%', 'stop-color': 'var(--accent-2)', 'stop-opacity': '0.32' }));
    grad.appendChild(svgEl('stop', { offset: '100%', 'stop-color': 'var(--accent-2)', 'stop-opacity': '0.02' }));
    defs.appendChild(grad);
    velSvg.appendChild(defs);

    const pts = timeline.map((pt, i) => ({
      ...pt,
      x: padL + (n === 1 ? uw / 2 : (i / (n - 1)) * uw),
      y: padT + uh - (pt.cum / maxCum) * uh,
    }));

    const lineD = pts.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');
    const baseY = padT + uh;
    const areaD = `${lineD} L ${pts[pts.length - 1].x.toFixed(1)} ${baseY} L ${pts[0].x.toFixed(1)} ${baseY} Z`;

    velSvg.appendChild(svgEl('line', { x1: padL, y1: baseY, x2: W - padR, y2: baseY, stroke: 'var(--border)', 'stroke-width': 1 }));
    velSvg.appendChild(svgEl('path', { d: areaD, fill: 'url(#vel-grad)' }));
    velSvg.appendChild(svgEl('path', { d: lineD, fill: 'none', stroke: 'var(--accent-2)', 'stroke-width': 2, 'stroke-linejoin': 'round' }));

    const defaultLabel = `${DATA.collective.verified_beats} cumulative beats`;
    for (const pt of pts) {
      const dot = svgEl('circle', {
        cx: pt.x.toFixed(1), cy: pt.y.toFixed(1), r: 3.1,
        fill: 'var(--panel)', stroke: 'var(--accent-2)', 'stroke-width': 1.6,
        class: 'vel-dot',
      });
      dot.appendChild(svgEl('title', {}, `${pt.d}: ${pt.cum} cumulative (+${pt.n})`));
      const showPt = () => {
        if (velReadout) velReadout.textContent = `${pt.d} · ${pt.cum} total (+${pt.n})`;
      };
      dot.addEventListener('mouseenter', showPt);
      dot.addEventListener('focus', showPt);
      velSvg.appendChild(dot);
    }
    velSvg.addEventListener('mouseleave', () => {
      if (velReadout) velReadout.textContent = defaultLabel;
    });

    // Start and end date labels along axis.
    velSvg.appendChild(svgEl('text', { x: padL, y: H - 4, fill: 'var(--muted)', 'font-size': 9, 'font-family': 'var(--mono)' }, timeline[0].d));
    if (timeline.length > 1) {
      velSvg.appendChild(svgEl('text', { x: W - padR, y: H - 4, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': 9, 'font-family': 'var(--mono)' }, timeline[timeline.length - 1].d));
    }
  }

  /* =========================================================================
   * 4. Frontier Wall Mosaic + Live Inspector Bar
   * ========================================================================= */

  const mosaic = document.getElementById('frontier-mosaic');
  const inspector = document.getElementById('frontier-inspector');
  const groupButtons = Array.from(document.querySelectorAll('.fgroup-btn'));
  const labHighlightWrap = document.getElementById('lab-highlight-wrap');
  const labHighlightToggle = /** @type {HTMLInputElement | null} */ (document.getElementById('lab-highlight-toggle'));

  let activeGroup = 'all';
  let activeLabSlug = '';
  /** @type {Set<string>} */
  let labDethronedSet = new Set();

  const STATUS_ORDER = { closed: 0, beaten: 1, open_accessible: 2, open: 3 };
  const FIELD_ORDER = [
    'Combinatorics',
    'Geometry & Packing',
    'Coding & Info Theory',
    'Number Theory',
    'CS & Complexity',
    'Physics & Optimization',
  ];

  /** @param {Benchmark} bm */
  function statusRank(bm) {
    if (bm.status === 'closed') return STATUS_ORDER.closed;
    if (bm.status === 'beaten') return STATUS_ORDER.beaten;
    if (bm.diff === 'accessible') return STATUS_ORDER.open_accessible;
    return STATUS_ORDER.open;
  }

  /** @param {Benchmark} bm */
  function inspectBenchmark(bm) {
    if (!inspector) return;
    inspector.replaceChildren();

    const titleLink = document.createElement('a');
    titleLink.className = 'insp-title';
    titleLink.href = `problems/${encodeURIComponent(bm.id)}/`;
    titleLink.textContent = bm.label;

    const statusBadge = document.createElement('span');
    statusBadge.className = `insp-badge insp-${bm.status === 'open' && bm.diff === 'accessible' ? 'starter' : bm.status}`;
    statusBadge.textContent =
      bm.status === 'closed'
        ? 'Exact Closed'
        : bm.status === 'beaten'
          ? 'Beaten'
          : bm.diff === 'accessible'
            ? 'Starter Open'
            : 'Frontier Open';

    const vals = document.createElement('span');
    vals.className = 'insp-vals';
    let boundText = `${fmtNum(bm.base)} → ${fmtNum(bm.best)}`;
    if (bm.opp !== null && bm.best !== null && !bm.exact) {
      const gap = Math.abs(bm.opp - bm.best);
      boundText += ` (gap ${fmtNum(gap)})`;
    }
    vals.textContent = boundText;

    const holderWrap = document.createElement('span');
    holderWrap.className = 'insp-holder';
    if (bm.holder && bm.holder_display) {
      holderWrap.append('Held by ');
      const a = document.createElement('a');
      a.href = `contributors/${encodeURIComponent(bm.holder)}/`;
      a.textContent = bm.holder_display;
      holderWrap.appendChild(a);
    } else if (bm.holder_display) {
      holderWrap.textContent = bm.holder_display;
    } else {
      holderWrap.textContent = 'Unbeaten · open target';
    }

    const hint = document.createElement('span');
    hint.className = 'insp-hint';
    hint.textContent = 'Click tile to inspect';

    inspector.append(statusBadge, titleLink, vals, holderWrap, hint);
  }

  function resetInspector() {
    if (!inspector) return;
    inspector.replaceChildren();
    const span = document.createElement('span');
    span.textContent = `Hover or focus any of the ${DATA.collective.total} tiles to inspect bounds, gap, and record holder. Click a tile to jump to its card.`;
    inspector.appendChild(span);
  }

  /** @param {Benchmark} bm */
  function createTile(bm) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.dataset.pid = bm.id;

    let cls = 'ftile ';
    if (bm.status === 'closed') {
      cls += 'ftile-closed';
    } else if (bm.status === 'beaten') {
      cls += bm.progress !== null ? 'ftile-beaten' : 'ftile-beaten ftile-onesided';
    } else if (bm.diff === 'accessible') {
      cls += 'ftile-starter';
    } else {
      cls += 'ftile-open';
    }

    const highlightOn = Boolean(activeLabSlug && (!labHighlightToggle || labHighlightToggle.checked));
    if (highlightOn && bm.holder === activeLabSlug) {
      cls += ' ftile-mine';
    } else if (highlightOn && labDethronedSet.has(bm.id)) {
      cls += ' ftile-challenged';
    }

    btn.className = cls;
    btn.setAttribute(
      'aria-label',
      `${bm.label}, ${bm.status}, ${fmtNum(bm.base)} to ${fmtNum(bm.best)}${bm.holder_display ? ', held by ' + bm.holder_display : ''}`
    );

    if (bm.status === 'beaten' && bm.progress !== null) {
      const fill = document.createElement('span');
      fill.className = 'ftile-fill';
      fill.style.height = `${Math.max(16, Math.round(bm.progress * 100))}%`;
      btn.appendChild(fill);
    }

    btn.addEventListener('mouseenter', () => inspectBenchmark(bm));
    btn.addEventListener('focus', () => inspectBenchmark(bm));
    btn.addEventListener('click', () => {
      inspectBenchmark(bm);
      location.hash = `paper-${bm.id}`;
    });
    return btn;
  }

  function renderMosaic() {
    if (!mosaic) return;
    mosaic.replaceChildren();
    const list = [...DATA.benchmarks];

    if (activeGroup === 'all') {
      list.sort((a, b) => statusRank(a) - statusRank(b) || (b.progress ?? -1) - (a.progress ?? -1) || a.id.localeCompare(b.id));
      const grid = document.createElement('div');
      grid.className = 'ftile-grid';
      for (const bm of list) grid.appendChild(createTile(bm));
      mosaic.appendChild(grid);
      return;
    }

    /** @type {Array<{title: string, items: Benchmark[]}>} */
    const groups = [];
    if (activeGroup === 'field') {
      for (const f of FIELD_ORDER) {
        const items = list.filter(b => b.field === f);
        if (items.length) {
          items.sort((a, b) => statusRank(a) - statusRank(b) || a.id.localeCompare(b.id));
          groups.push({ title: f, items });
        }
      }
    } else {
      const buckets = [
        { title: 'Closed Exact', items: list.filter(b => b.status === 'closed') },
        { title: 'Beaten Frontier', items: list.filter(b => b.status === 'beaten') },
        { title: 'Accessible Open (Starters)', items: list.filter(b => b.status === 'open' && b.diff === 'accessible') },
        { title: 'Open Frontier & Stretch', items: list.filter(b => b.status === 'open' && b.diff !== 'accessible') },
      ];
      for (const g of buckets) {
        if (g.items.length) groups.push(g);
      }
    }

    const wrap = document.createElement('div');
    wrap.className = 'fgroup-list';
    for (const g of groups) {
      const sec = document.createElement('div');
      sec.className = 'fgroup-block';
      const head = document.createElement('div');
      head.className = 'fgroup-head';
      const name = document.createElement('span');
      name.className = 'fgroup-name';
      name.textContent = g.title;
      const beatenInGroup = g.items.filter(b => b.status !== 'open').length;
      const count = document.createElement('span');
      count.className = 'fgroup-meta';
      count.textContent = activeGroup === 'field' ? `${beatenInGroup}/${g.items.length} beaten/exact` : `${g.items.length}`;
      head.append(name, count);
      const grid = document.createElement('div');
      grid.className = 'ftile-grid';
      for (const bm of g.items) grid.appendChild(createTile(bm));
      sec.append(head, grid);
      wrap.appendChild(sec);
    }
    mosaic.appendChild(wrap);
  }

  for (const btn of groupButtons) {
    btn.addEventListener('click', () => {
      activeGroup = btn.getAttribute('data-fgroup') || 'all';
      for (const b of groupButtons) {
        const on = b === btn;
        b.classList.toggle('active', on);
        b.setAttribute('aria-pressed', String(on));
      }
      renderMosaic();
    });
  }
  labHighlightToggle?.addEventListener('change', renderMosaic);

  /* =========================================================================
   * 5. Zero-Backend Lab Mode (localStorage + ?lab=<handle>)
   * ========================================================================= */

  const labNavBtn = document.getElementById('lab-nav-btn');
  const labStrip = document.getElementById('lab-strip');
  const labModal = /** @type {HTMLDialogElement | null} */ (document.getElementById('lab-modal'));
  const labModalClose = document.getElementById('lab-modal-close');
  const labForm = /** @type {HTMLFormElement | null} */ (document.getElementById('lab-handle-form'));
  const labInput = /** @type {HTMLInputElement | null} */ (document.getElementById('lab-handle-input'));
  const labError = document.getElementById('lab-handle-error');
  const labPicker = document.getElementById('lab-picker-list');
  const labUnpinBtn = document.getElementById('lab-unpin-btn');
  const labStarterCta = document.getElementById('lab-starter-cta');

  const contribBySlug = new Map(DATA.contributors.map(c => [c.slug.toLowerCase(), c]));
  let activeLabHandle = '';
  let livePrsInFlight = 0;

  /** @param {string} raw @param {boolean} persist */
  function setLab(raw, persist) {
    const cleaned = cleanHandle(raw);
    activeLabHandle = cleaned;
    activeLabSlug = cleaned.toLowerCase();
    const known = contribBySlug.get(activeLabSlug);
    if (known) activeLabHandle = known.handle;
    labDethronedSet = new Set((known?.dethroned || []).map(d => d.id));

    if (persist) {
      try {
        if (activeLabHandle) {
          localStorage.setItem(LAB_KEY, activeLabHandle);
        } else {
          localStorage.removeItem(LAB_KEY);
        }
      } catch (_) {}
    }

    renderNavPill();
    renderLabStrip();
    if (labHighlightWrap) labHighlightWrap.hidden = !activeLabSlug;
    if (labUnpinBtn) labUnpinBtn.hidden = !activeLabSlug;
    renderMosaic();
    scanLivePrsForLab();
  }

  function renderNavPill() {
    if (!labNavBtn) return;
    labNavBtn.replaceChildren();
    labNavBtn.classList.toggle('is-pinned', Boolean(activeLabSlug));
    if (!activeLabSlug) {
      const dot = document.createElement('span');
      dot.className = 'lab-dot';
      dot.setAttribute('aria-hidden', 'true');
      const label = document.createElement('span');
      label.id = 'lab-nav-label';
      label.textContent = 'Your Lab';
      labNavBtn.append(dot, label);
      return;
    }
    if (isSafeHandle(activeLabHandle)) {
      labNavBtn.appendChild(createAvatarImg(activeLabHandle, 'lab-nav-avatar', 18));
    }
    const label = document.createElement('span');
    label.id = 'lab-nav-label';
    label.textContent = `@${activeLabHandle} · Lab`;
    labNavBtn.appendChild(label);
  }

  function renderLabStrip() {
    if (!labStrip) return;
    if (!activeLabSlug) {
      labStrip.hidden = true;
      labStrip.replaceChildren();
      return;
    }
    labStrip.hidden = false;
    labStrip.replaceChildren();

    const known = contribBySlug.get(activeLabSlug);
    const displayName = known ? known.name : `@${activeLabHandle}`;

    const top = document.createElement('div');
    top.className = 'lab-strip-top';

    const who = document.createElement('div');
    who.className = 'lab-strip-who';
    if (isSafeHandle(activeLabHandle)) {
      who.appendChild(createAvatarImg(activeLabHandle, 'lab-strip-avatar', 40));
    }
    const whoText = document.createElement('div');
    whoText.className = 'lab-strip-titles';
    const kicker = document.createElement('span');
    kicker.className = 'lab-strip-kicker';
    kicker.textContent = 'Pinned Lab';
    const h = document.createElement('div');
    h.className = 'lab-strip-name';
    if (known?.has_page) {
      const a = document.createElement('a');
      a.href = `contributors/${encodeURIComponent(known.slug)}/`;
      a.textContent = displayName;
      h.appendChild(a);
    } else {
      h.textContent = displayName;
    }
    const handleSpan = document.createElement('span');
    handleSpan.className = 'lab-strip-handle';
    handleSpan.textContent = `@${activeLabHandle}`;
    h.append(' ', handleSpan);
    whoText.append(kicker, h);
    who.appendChild(whoText);

    const actions = document.createElement('div');
    actions.className = 'lab-strip-actions';

    const wallBtn = document.createElement('button');
    wallBtn.type = 'button';
    wallBtn.className = 'lab-action-btn';
    wallBtn.textContent = 'Highlight on Wall';
    wallBtn.addEventListener('click', () => {
      if (labHighlightToggle) {
        labHighlightToggle.checked = true;
        renderMosaic();
      }
      document.getElementById('frontier-wall')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
    actions.appendChild(wallBtn);

    if (known && known.records > 0) {
      const catBtn = document.createElement('button');
      catBtn.type = 'button';
      catBtn.className = 'lab-action-btn';
      catBtn.textContent = `My records (${known.records})`;
      catBtn.addEventListener('click', () => {
        window.dispatchEvent(new CustomEvent('onebetter:filter-holder', { detail: { holder: known.slug } }));
      });
      actions.appendChild(catBtn);
    }

    if (known?.has_page) {
      const pageLink = document.createElement('a');
      pageLink.className = 'lab-action-btn lab-action-primary';
      pageLink.href = `contributors/${encodeURIComponent(known.slug)}/`;
      pageLink.textContent = 'Full Lab page →';
      actions.appendChild(pageLink);
    } else {
      const startLink = document.createElement('a');
      startLink.className = 'lab-action-btn lab-action-primary';
      startLink.href = '?status=open&difficulty=accessible&view=compact#catalog';
      startLink.textContent = 'Explore starter problems →';
      actions.appendChild(startLink);
    }

    const switchBtn = document.createElement('button');
    switchBtn.type = 'button';
    switchBtn.className = 'lab-action-btn lab-action-ghost';
    switchBtn.textContent = 'Switch';
    switchBtn.addEventListener('click', openLabModal);
    actions.appendChild(switchBtn);

    top.append(who, actions);
    labStrip.appendChild(top);

    // Stats row.
    const statsRow = document.createElement('div');
    statsRow.className = 'lab-strip-stats';
    if (known) {
      const metrics = [
        { k: 'Records Held', v: String(known.records), tone: known.records > 0 ? 'emerald' : '' },
        { k: 'Benchmarks Beaten', v: String(known.beaten), tone: '' },
        { k: 'First Bloods', v: String(known.first_bloods), tone: '' },
        { k: 'Curated & Lit', v: String(known.curated + known.literature), tone: '' },
      ];
      for (const m of metrics) {
        const pill = document.createElement('div');
        pill.className = `lab-stat${m.tone ? ' lab-stat-' + m.tone : ''}`;
        const v = document.createElement('strong');
        v.textContent = m.v;
        const l = document.createElement('span');
        l.textContent = m.k;
        pill.append(v, l);
        statsRow.appendChild(pill);
      }
    } else {
      const welcome = document.createElement('p');
      welcome.className = 'lab-new-note';
      welcome.textContent = `No verified records yet for @${activeLabHandle}. Pick an open accessible benchmark below and share your first witness.`;
      statsRow.appendChild(welcome);
    }

    const prBadge = document.createElement('span');
    prBadge.id = 'lab-live-pr-badge';
    prBadge.className = 'lab-pr-badge';
    prBadge.hidden = livePrsInFlight === 0;
    if (livePrsInFlight > 0) {
      prBadge.textContent = `${livePrsInFlight} open PR${livePrsInFlight !== 1 ? 's' : ''} in flight`;
    }
    statsRow.appendChild(prBadge);
    labStrip.appendChild(statsRow);

    // Dethroned / Challenged callout if any.
    if (known && known.dethroned.length > 0) {
      const chal = document.createElement('div');
      chal.className = 'lab-challenged';
      const lbl = document.createElement('span');
      lbl.className = 'lab-challenged-label';
      lbl.textContent = `Challenged (${known.dethroned.length}):`;
      chal.appendChild(lbl);

      const shown = known.dethroned.slice(0, 4);
      for (const item of shown) {
        const a = document.createElement('a');
        a.className = 'lab-challenged-chip';
        a.href = `#paper-${encodeURIComponent(item.id)}`;
        a.textContent = `${item.label} (${fmtNum(item.yours)} → ${fmtNum(item.best)} by ${item.holder_display})`;
        chal.appendChild(a);
      }
      if (known.dethroned.length > shown.length) {
        const more = document.createElement('span');
        more.className = 'lab-challenged-more';
        more.textContent = `+${known.dethroned.length - shown.length} more`;
        chal.appendChild(more);
      }
      labStrip.appendChild(chal);
    }
  }

  /** @param {string} [filter] */
  function renderLabPicker(filter = '') {
    if (!labPicker) return;
    labPicker.replaceChildren();
    const q = filter.trim().toLowerCase().replace(/^@+/, '');
    const matches = DATA.contributors.filter(c =>
      !q || c.slug.includes(q) || c.handle.toLowerCase().includes(q) || c.name.toLowerCase().includes(q)
    );
    for (const c of matches) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `lab-pick-item${c.slug === activeLabSlug ? ' is-selected' : ''}`;
      btn.setAttribute('role', 'listitem');
      if (isSafeHandle(c.handle)) {
        btn.appendChild(createAvatarImg(c.handle, 'lab-pick-avatar', 28));
      }
      const info = document.createElement('span');
      info.className = 'lab-pick-info';
      const nm = document.createElement('strong');
      nm.textContent = c.name;
      const hd = document.createElement('span');
      hd.className = 'lab-pick-handle';
      hd.textContent = `@${c.handle}`;
      info.append(nm, hd);

      const meta = document.createElement('span');
      meta.className = 'lab-pick-meta';
      if (c.records > 0) {
        meta.textContent = `${c.records} record${c.records !== 1 ? 's' : ''}`;
      } else if (c.total_beats > 0) {
        meta.textContent = `${c.total_beats} beat${c.total_beats !== 1 ? 's' : ''}`;
      } else if (c.audits > 0) {
        meta.textContent = `${c.audits} audit${c.audits !== 1 ? 's' : ''}`;
      } else {
        meta.textContent = 'Contributor';
      }

      btn.append(info, meta);
      btn.addEventListener('click', () => {
        setLab(c.handle, true);
        labModal?.close();
      });
      labPicker.appendChild(btn);
    }
    if (!matches.length) {
      const empty = document.createElement('p');
      empty.className = 'lab-pick-empty';
      empty.textContent = `No existing contributor matches "${filter}". Press Pin Lab to pin @${cleanHandle(filter)} anyway.`;
      labPicker.appendChild(empty);
    }
  }

  function setLabError(msg) {
    if (!labError) return;
    labError.textContent = msg;
    labError.hidden = !msg;
  }

  function openLabModal() {
    if (!labModal) return;
    setLabError('');
    if (labInput) labInput.value = activeLabHandle ? `@${activeLabHandle}` : '';
    renderLabPicker('');
    labModal.showModal();
    labInput?.focus();
    labInput?.select();
  }

  labNavBtn?.addEventListener('click', openLabModal);
  labModalClose?.addEventListener('click', () => labModal?.close());
  labModal?.addEventListener('click', evt => {
    if (evt.target === labModal) labModal.close();
  });
  labInput?.addEventListener('input', () => {
    setLabError('');
    renderLabPicker(labInput.value);
  });
  labForm?.addEventListener('submit', evt => {
    evt.preventDefault();
    const val = cleanHandle(labInput?.value || '');
    if (!val) {
      setLabError('');
      setLab('', true);
      labModal?.close();
      return;
    }
    if (!isSafeHandle(val)) {
      setLabError('Use a valid GitHub handle (letters, numbers, and single hyphens, up to 39 characters).');
      labInput?.focus();
      return;
    }
    setLabError('');
    setLab(val, true);
    labModal?.close();
  });
  labUnpinBtn?.addEventListener('click', () => {
    setLab('', true);
    labModal?.close();
  });
  labStarterCta?.addEventListener('click', () => labModal?.close());

  // Observe existing #pr-feed (zero duplicate GitHub fetches; works cleanly offline).
  const prFeed = document.getElementById('pr-feed');
  function scanLivePrsForLab() {
    if (!prFeed || !activeLabSlug) {
      livePrsInFlight = 0;
      return;
    }
    let count = 0;
    for (const item of prFeed.querySelectorAll('.pr-item')) {
      const txt = (item.textContent || '').toLowerCase();
      if (txt.includes(`@${activeLabSlug}`) && txt.includes('· open ·')) {
        count += 1;
      }
    }
    livePrsInFlight = count;
    const badge = document.getElementById('lab-live-pr-badge');
    if (badge) {
      badge.hidden = count === 0;
      if (count > 0) badge.textContent = `${count} open PR${count !== 1 ? 's' : ''} in flight`;
    }
  }
  if (prFeed) {
    new MutationObserver(scanLivePrsForLab).observe(prFeed, { childList: true, subtree: true });
  }

  // Initialize Lab from ?lab=<handle> or localStorage.
  const urlLab = cleanHandle(new URLSearchParams(location.search).get('lab') || '');
  let savedLab = '';
  try {
    savedLab = cleanHandle(localStorage.getItem(LAB_KEY) || '');
  } catch (_) {}

  if (urlLab && isSafeHandle(urlLab)) {
    setLab(urlLab, true);
  } else if (savedLab && isSafeHandle(savedLab)) {
    setLab(savedLab, false);
  } else {
    renderNavPill();
    renderMosaic();
    resetInspector();
  }

  window.addEventListener('storage', evt => {
    if (evt.key === LAB_KEY) {
      setLab(evt.newValue || '', false);
    }
  });
})();
