"""Solver: the tetromino tiling whose single-colour pieces best reproduce a picture.

Minimises the total squared colour error (Lab colour space) between each cell of the
downscaled picture and the colour of the piece covering it (each piece gets the mean colour
of its 4 cells), over all tilings that can be played as real Tetris: every piece must be able
to drop straight down onto the stack. Solved as an integer program with HiGHS (scipy);
small boards like 10x20 are solved to proven optimality in a few seconds.
Used by tetris_art.py.
"""
import sys, time
import cv2
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import coo_matrix, csr_matrix

BASE = {
    'I': (4, [(0,1),(1,1),(2,1),(3,1)]),
    'O': (2, [(0,0),(1,0),(0,1),(1,1)]),
    'T': (3, [(1,0),(0,1),(1,1),(2,1)]),
    'S': (3, [(1,0),(2,0),(0,1),(1,1)]),
    'Z': (3, [(0,0),(1,0),(1,1),(2,1)]),
    'J': (3, [(0,0),(0,1),(1,1),(2,1)]),
    'L': (3, [(2,0),(0,1),(1,1),(2,1)]),
}

def rotations():
    """All distinct (type, rotation, cells) with cells in the same order as the page's ROT table."""
    out = []
    for t, (n, c) in BASE.items():
        rots = [c]
        for _ in range(3):
            rots.append([(n - 1 - y, x) for x, y in rots[-1]])
        seen = set()
        for r, cells in enumerate(rots):
            mx, my = min(x for x, _ in cells), min(y for _, y in cells)
            key = tuple(sorted((x - mx, y - my) for x, y in cells))
            if key not in seen:
                seen.add(key)
                out.append((t, r, cells))
    return out

def cell_colours(img_bgr, W, H):
    small = cv2.resize(img_bgr[:, :, ::-1], (W, H), interpolation=cv2.INTER_AREA)  # RGB, area-averaged
    return cv2.cvtColor(small.astype(np.float32) / 255, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float64)

def find_cycle(places, sel, W, H):
    """A set of pieces that block each other (A above B in one column, B above A in another), or None."""
    own = np.full(W * H, -1)
    for k, i in enumerate(sel):
        own[places[i][3]] = k
    adj = [set() for _ in sel]
    for y in range(H - 1):
        for x in range(W):
            a, b = own[y * W + x], own[(y + 1) * W + x]
            if a != b:
                adj[b].add(a)  # b is below a, so b must be dropped first
    state = [0] * len(sel)
    for s in range(len(sel)):
        if state[s]:
            continue
        stack, path = [(s, iter(adj[s]))], [s]
        state[s] = 1
        while stack:
            u, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                state[u] = 2; stack.pop(); path.pop()
            elif state[nxt] == 1:
                return [sel[k] for k in path[path.index(nxt):]]
            elif state[nxt] == 0:
                state[nxt] = 1; stack.append((nxt, iter(adj[nxt]))); path.append(nxt)
    return None

def solve(lab, W, H, time_limit):
    places = []  # (type, rot, (bx, by), cell indices, cost)
    for t, r, cells in rotations():
        for by in range(-4, H):
            for bx in range(-4, W):
                xy = [(x + bx, y + by) for x, y in cells]
                if all(0 <= x < W and 0 <= y < H for x, y in xy):
                    idx = [y * W + x for x, y in xy]
                    c = lab[idx]
                    places.append((t, r, (bx, by), idx, float(((c - c.mean(0)) ** 2).sum())))
    n = len(places)
    rows = [c for p in places for c in p[3]]
    cols = [i for i, p in enumerate(places) for _ in range(4)]
    A = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(W * H, n)).tocsr()
    cost = np.array([p[4] for p in places])
    cuts = []
    for rnd in range(100):
        cons = [LinearConstraint(A, 1, 1)]  # every cell covered exactly once
        if cuts:  # forbid each piece combination that couldn't be dropped
            C = csr_matrix((np.ones(sum(map(len, cuts))),
                            (np.repeat(np.arange(len(cuts)), [len(c) for c in cuts]), np.concatenate(cuts))),
                           shape=(len(cuts), n))
            cons.append(LinearConstraint(C, 0, np.array([len(c) - 1 for c in cuts])))
        res = milp(cost, constraints=cons, integrality=np.ones(n), bounds=Bounds(0, 1),
                   options={'time_limit': time_limit, 'mip_rel_gap': 1e-6})
        if res.x is None:
            sys.exit(f'{W}x{H}: no tiling found (W*H must be divisible by 4)')
        sel = [i for i in range(n) if res.x[i] > 0.5]
        cyc = find_cycle(places, sel, W, H)
        if not cyc:
            return places, sel, res.status == 0
        cuts.append(np.array(cyc))

def board(img, W, H, time_limit):
    lab = cell_colours(img, W, H)
    t0 = time.time()
    places, sel, optimal = solve(lab, W, H, time_limit)
    pieces = []
    for i in sel:
        t, r, (bx, by), idx, _ = places[i]
        m = lab[idx].mean(0).reshape(1, 1, 3).astype(np.float32)
        rgb = np.clip(cv2.cvtColor(m, cv2.COLOR_LAB2RGB)[0, 0] * 255 + .5, 0, 255).astype(int)
        pieces.append([t, r, bx, by, '#%02x%02x%02x' % tuple(rgb)])
    err = sum(places[i][4] for i in sel)
    print(f'{W}x{H}: {len(pieces)} pieces, error {err:.0f}, '
          f'{"proven optimal" if optimal else "best found within time limit"} ({time.time() - t0:.1f}s)')
    ih, iw = img.shape[:2]
    return {'w': W, 'h': H, 'a': round(iw / ih, 4), 'p': pieces, 'error': round(err, 1), 'optimal': bool(optimal)}
