/* Tetris art player: plays a tiling made by tetris_art.py as a game of Tetris.
 *
 *   const player = TetrisPlayer.mount(element, pictures, options);
 *
 * pictures: an array of tilings, each { caption, w, h, a, p: [[type, rot, x, y, colour], ...] }
 *           (exactly what tetris_art.py writes to <name>.json)
 * options:  caption   show the caption once the picture is finished (default true)
 *           loop      after `hold` ms, clear the board and play the next picture (default true)
 *           hold      ms a finished picture stays up before it is cleared (default 10000)
 *           speed     1 is normal, 2 twice as fast (default 1)
 *           start     index of the first picture (default 0)
 *           onDone    called with the picture's index when it is finished
 * player:   finish(), next(), prev(), replay(), show(i), pause(), play(), togglePause(),
 *           setSpeed(x), and the read-only properties index and phase ('play', 'done', 'clear').
 *
 * The element should have a size (the canvas fills it). No dependencies.
 */
(function (global) {
  'use strict';

  const BG = '#0b0c0a', WELL = '#121410', LINE = '#e8e5d8', TEXT = '#c9c7bb';
  const PACE = 1.2;   // >1 makes pieces fall slower

  // tetromino shapes; must match tetris_solver.py
  const BASE = {
    I: { n: 4, c: [[0, 1], [1, 1], [2, 1], [3, 1]] },
    O: { n: 2, c: [[0, 0], [1, 0], [0, 1], [1, 1]] },
    T: { n: 3, c: [[1, 0], [0, 1], [1, 1], [2, 1]] },
    S: { n: 3, c: [[1, 0], [2, 0], [0, 1], [1, 1]] },
    Z: { n: 3, c: [[0, 0], [1, 0], [1, 1], [2, 1]] },
    J: { n: 3, c: [[0, 0], [0, 1], [1, 1], [2, 1]] },
    L: { n: 3, c: [[2, 0], [0, 1], [1, 1], [2, 1]] },
  };
  const ROT = {};
  for (const t in BASE) {
    const { n, c } = BASE[t], rots = [c];
    for (let r = 1; r < 4; r++) rots.push(rots[r - 1].map(([x, y]) => [n - 1 - y, x]));
    ROT[t] = rots;
  }
  const cellsOf = (t, r, bx, by) => ROT[t][r].map(([x, y]) => [x + bx, y + by]);
  const rand = Math.random;

  function mount(el, pictures, options) {
    const opt = Object.assign({ caption: true, loop: true, hold: 10000, speed: 1, start: 0, onDone: null }, options);
    if (!Array.isArray(pictures)) pictures = [pictures];
    const canvas = document.createElement('canvas');
    canvas.style.cssText = 'display:block;width:100%;height:100%';
    el.appendChild(canvas);
    const ctx = canvas.getContext('2d');
    let VW = 0, VH = 0;
    function resize() {
      const r = el.getBoundingClientRect(), dpr = global.devicePixelRatio || 1;
      VW = r.width; VH = r.height;
      canvas.width = Math.max(1, Math.round(VW * dpr)); canvas.height = Math.max(1, Math.round(VH * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    if (global.ResizeObserver) new ResizeObserver(resize).observe(el); else global.addEventListener('resize', resize);
    resize();

    let g = null, idx = 0, paused = false, speed = opt.speed;

    /* ---------- one game ---------- */
    function load(i) {
      idx = ((i % pictures.length) + pictures.length) % pictures.length;
      const pic = pictures[idx];
      g = {
        W: pic.w, H: pic.h, aspect: pic.a || pic.w / pic.h, caption: pic.caption || '',
        pieces: pic.p.map(([t, r, bx, by, color]) => {
          const cells = cellsOf(t, r, bx, by), low = {};
          for (const [x, y] of cells) if (low[x] === undefined || y > low[x]) low[x] = y;
          return { t, r, bx, by, color, cells, low, lowest: Math.max(...cells.map(c => c[1])) };
        }),
        owner: new Int32Array(pic.w * pic.h).fill(-1), top: new Int32Array(pic.w).fill(pic.h),
        active: null, flashes: [], phase: 'play', t: 0, capA: 0,
      };
      g.remaining = g.pieces.map((_, k) => k);
    }

    function pickNext() {   // a piece whose underside fits the stack exactly, preferring low ones
      let best = -1, bestK = -Infinity;
      for (let j = 0; j < g.remaining.length; j++) {
        const p = g.pieces[g.remaining[j]];
        let fits = true;
        for (const x in p.low) if (p.low[x] !== g.top[x] - 1) { fits = false; break; }
        if (!fits) continue;
        const k = p.lowest * 0.9 + rand() * 3;
        if (k > bestK) { bestK = k; best = j; }
      }
      return best < 0 ? -1 : g.remaining.splice(best, 1)[0];
    }

    function free(cells) {
      for (const [x, y] of cells) {
        if (x < 0 || x >= g.W || y >= g.H) return false;
        if (y >= 0 && g.owner[y * g.W + x] >= 0) return false;
      }
      return true;
    }

    // spawn near the top centre, rotate and shift toward the target while sinking, then drop
    function plan(i) {
      const p = g.pieces[i], n = BASE[p.t].n, W = g.W, states = [];
      let r = (p.r + (rand() * 4 | 0)) % 4;
      let bx = Math.max(0, Math.min(W - n, (W / 2 | 0) - Math.ceil(n / 2) + (rand() * 3 | 0) - 1));
      let by = -n, ok = true, step = 0;
      states.push({ r, bx, by, d: 40 });
      while (r !== p.r || bx !== p.bx) {
        let nr = r, nbx = bx;
        if (r !== p.r && (bx === p.bx || rand() < 0.5)) nr = ((p.r - r + 4) % 4) === 3 ? (r + 3) % 4 : (r + 1) % 4;
        else nbx = bx + Math.sign(p.bx - bx);
        if (!free(cellsOf(p.t, nr, nbx, by))) { ok = false; break; }
        r = nr; bx = nbx; states.push({ r, bx, by, d: 34 });
        if (++step % 2 === 0 && by < p.by && free(cellsOf(p.t, r, bx, by + 1))) { by++; states.push({ r, bx, by, d: 30 }); }
      }
      if (!ok) { states.length = 0; r = p.r; bx = p.bx; by = -n; states.push({ r, bx, by, d: 40 }); }
      while (by < p.by) { by++; states.push({ r, bx, by, d: 9 }); }
      const pace = PACE * Math.max(1, 30 / g.H);
      let t = 0;
      for (const s of states) { t += s.d * pace; s.t = t; }
      return { i, states, t: 0, total: t + 25 };
    }

    function lock(i, quiet) {
      for (const [x, y] of g.pieces[i].cells) { g.owner[y * g.W + x] = i; if (y < g.top[x]) g.top[x] = y; }
      if (!quiet) g.flashes.push({ i, t: 0 });
    }

    function done() { g.phase = 'done'; g.t = 0; if (opt.onDone) opt.onDone(idx); }

    function finish() {   // drop every remaining piece into place at once
      if (g.phase !== 'play') return;
      (g.active ? [g.active.i] : []).concat(g.remaining).forEach(i => lock(i, true));
      g.active = null; g.remaining = []; g.flashes = [];
      done();
    }

    function step(dt) {
      g.t += dt;
      if (g.phase === 'play') {
        if (!g.active) {
          const i = pickNext();
          if (i < 0) done(); else g.active = plan(i);
        }
        if (g.active && (g.active.t += dt) >= g.active.total) { lock(g.active.i); g.active = null; }
      } else if (g.phase === 'done' && opt.loop && g.t > opt.hold) {
        g.phase = 'clear'; g.t = 0;
      } else if (g.phase === 'clear' && Math.floor(g.t / 45) > g.H + 8) {
        load(idx + 1);
      }
      g.capA += ((g.phase === 'done' ? 1 : 0) - g.capA) * Math.min(1, dt / 400);
      g.flashes = g.flashes.filter(f => (f.t += dt) < 220);
    }

    /* ---------- drawing ---------- */
    function draw() {
      ctx.fillStyle = BG; ctx.fillRect(0, 0, VW, VH);
      const pad = Math.min(VW, VH) * 0.04, capH = opt.caption ? Math.max(30, VH * 0.07) : 0;
      const h = Math.max(10, Math.min(VH - 2 * pad - capH, (VW - 2 * pad) / g.aspect)), w = h * g.aspect;
      const cs = w / g.W, ch = h / g.H, ox = (VW - w) / 2, oy = (VH - capH - h) / 2;
      const lw = Math.max(1, Math.min(cs, ch) * 0.07);
      ctx.fillStyle = WELL; ctx.fillRect(ox, oy, w, h);
      ctx.beginPath();   // faint empty grid
      for (let x = 0; x <= g.W; x++) { ctx.moveTo(ox + x * cs, oy); ctx.lineTo(ox + x * cs, oy + h); }
      for (let y = 0; y <= g.H; y++) { ctx.moveTo(ox, oy + y * ch); ctx.lineTo(ox + w, oy + y * ch); }
      ctx.strokeStyle = 'rgba(255,255,255,.035)'; ctx.lineWidth = 1; ctx.stroke();

      const outline = (cells, same) => {
        ctx.beginPath();
        for (const [x, y] of cells) {
          const X = ox + x * cs, Y = oy + y * ch;
          if (!same(x, y - 1)) { ctx.moveTo(X, Y); ctx.lineTo(X + cs, Y); }
          if (!same(x, y + 1)) { ctx.moveTo(X, Y + ch); ctx.lineTo(X + cs, Y + ch); }
          if (!same(x - 1, y)) { ctx.moveTo(X, Y); ctx.lineTo(X, Y + ch); }
          if (!same(x + 1, y)) { ctx.moveTo(X + cs, Y); ctx.lineTo(X + cs, Y + ch); }
        }
        ctx.lineWidth = lw; ctx.lineCap = 'square'; ctx.strokeStyle = LINE; ctx.stroke();
      };

      // the settled stack
      const filled = [], id = (x, y) => (x < 0 || y < 0 || x >= g.W || y >= g.H) ? -2 : g.owner[y * g.W + x];
      for (let y = 0; y < g.H; y++) for (let x = 0; x < g.W; x++) {
        const o = g.owner[y * g.W + x];
        if (o < 0) continue;
        ctx.fillStyle = g.pieces[o].color;
        ctx.fillRect(ox + x * cs - .5, oy + y * ch - .5, cs + 1, ch + 1);
        filled.push([x, y]);
      }
      if (filled.length) {
        ctx.beginPath();
        for (const [x, y] of filled) {
          const me = id(x, y), X = ox + x * cs, Y = oy + y * ch;
          if (id(x, y - 1) !== me) { ctx.moveTo(X, Y); ctx.lineTo(X + cs, Y); }
          if (id(x, y + 1) !== me) { ctx.moveTo(X, Y + ch); ctx.lineTo(X + cs, Y + ch); }
          if (id(x - 1, y) !== me) { ctx.moveTo(X, Y); ctx.lineTo(X, Y + ch); }
          if (id(x + 1, y) !== me) { ctx.moveTo(X + cs, Y); ctx.lineTo(X + cs, Y + ch); }
        }
        ctx.lineWidth = lw; ctx.lineCap = 'square'; ctx.strokeStyle = LINE; ctx.stroke();
      }

      if (g.active) {   // the falling piece
        const p = g.pieces[g.active.i];
        let s = g.active.states[0];
        for (const st of g.active.states) { s = st; if (st.t > g.active.t) break; }
        const cells = cellsOf(p.t, s.r, s.bx, s.by), set = new Set(cells.map(c => c + ''));
        ctx.save(); ctx.beginPath(); ctx.rect(ox, oy, w, h); ctx.clip();
        ctx.fillStyle = p.color;
        for (const [x, y] of cells) ctx.fillRect(ox + x * cs - .5, oy + y * ch - .5, cs + 1, ch + 1);
        outline(cells, (x, y) => set.has(x + ',' + y));
        ctx.restore();
      }
      for (const f of g.flashes) {   // a short flash when a piece lands
        ctx.fillStyle = `rgba(255,255,240,${0.35 * (1 - f.t / 220)})`;
        for (const [x, y] of g.pieces[f.i].cells) ctx.fillRect(ox + x * cs, oy + y * ch, cs, ch);
      }
      if (g.phase === 'clear') {   // Tetris-style line clear, bottom to top
        const per = 45, k = Math.floor(g.t / per);
        for (let row = 0; row < Math.min(g.H, k + 1); row++) {
          const a = Math.min(1, (g.t - row * per) / per);
          ctx.fillStyle = row < k ? WELL : `rgba(255,255,240,${0.8 * a})`;
          ctx.fillRect(ox, oy + (g.H - 1 - row) * ch, w, ch);
        }
      }
      if (opt.caption && g.capA > 0.01 && g.caption) {
        ctx.save();
        ctx.globalAlpha = g.capA; ctx.fillStyle = TEXT; ctx.textAlign = 'center'; ctx.textBaseline = 'top';
        let fs = Math.max(14, Math.min(26, capH * 0.5));
        ctx.font = `italic ${fs}px Georgia, "Times New Roman", serif`;
        const tw = ctx.measureText(g.caption).width;
        if (tw > VW - 2 * pad) { fs *= (VW - 2 * pad) / tw; ctx.font = `italic ${fs}px Georgia, "Times New Roman", serif`; }
        ctx.fillText(g.caption, VW / 2, oy + h + capH * 0.3);
        ctx.restore();
      }
    }

    /* ---------- main loop ---------- */
    let last = performance.now();
    function frame(now) {
      const dt = Math.min(100, now - last); last = now;
      if (!paused) step(dt * speed);
      draw();
      global.requestAnimationFrame(frame);
    }
    load(opt.start);
    global.requestAnimationFrame(frame);

    return {
      finish,
      next() { load(idx + 1); },
      prev() { load(idx - 1); },
      replay() { load(idx); },
      show(i) { load(i); },
      pause() { paused = true; }, play() { paused = false; }, togglePause() { paused = !paused; return paused; },
      setSpeed(x) { speed = x; },
      get index() { return idx; },
      get phase() { return g.phase; },
      get paused() { return paused; },
    };
  }

  global.TetrisPlayer = { mount };
})(typeof window !== 'undefined' ? window : this);
