"""Turn pictures into Tetris art.

For every picture this finds the tiling with tetrominoes (one colour per piece) that looks
most like the picture, and that can be built in a real game of Tetris, and writes

    <out>/<name>.png    the finished tiling as an image
    <out>/<name>.json   the tiling as data (for your own pages; see player/tetris-player.js)
    <out>/<name>.html   a self-contained page that plays the Tetris game building the picture

With several pictures it also writes <out>/index.html, which plays all of them in turn.

Examples:
    python tetris_art.py photo.jpg
    python tetris_art.py photo.jpg --caption "My cat" --grid 10x20
    python tetris_art.py examples/pictures.txt --out examples/output
    python tetris_art.py a.png b.png c.png --hide-caption

A .txt argument is a list of pictures, one per line:   filename | caption | grid
(caption and grid are optional; filenames are relative to the .txt file; # starts a comment).

Solved tilings are remembered (in the .json files), so running again only solves pictures that
are new or changed.

Requires: pip install -r requirements.txt   (numpy, scipy, opencv-python-headless)
"""
import argparse, hashlib, html, json, math, re, sys
from pathlib import Path
import numpy as np
import cv2

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from tetris_solver import board, rotations  # noqa: E402

PLAYER = HERE / 'player' / 'tetris-player.js'
SOLVER_VERSION = 1   # bump to force every picture to be solved again


def auto_grid(aspect, cells=200):
    """Columns x rows with about `cells` cells (a multiple of 4) and cells as square as possible."""
    best = None
    for W in range(4, 41):
        for H in range(4, 61):
            n = W * H
            if n % 4 or not 0.85 * cells <= n <= 1.2 * cells:
                continue
            score = abs(math.log(aspect * H / W)) + 0.3 * abs(math.log(n / cells))
            if best is None or score < best[0]:
                best = (score, W, H)
    return best[1], best[2]


def parse_grid(s):
    m = re.fullmatch(r'\s*(\d+)\s*[xX×]\s*(\d+)\s*', s or '')
    if not m:
        sys.exit(f'bad grid "{s}": use columns x rows, e.g. 10x20')
    W, H = int(m[1]), int(m[2])
    if (W * H) % 4:
        sys.exit(f'grid {W}x{H} has {W * H} cells, which is not divisible by 4')
    return W, H


def load_image(path):
    data = np.fromfile(str(path), dtype=np.uint8)   # works with non-ASCII paths on Windows
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        sys.exit(f'could not read image {path}')
    return img


def nice_caption(path):
    return re.sub(r'[-_]+', ' ', Path(path).stem).strip().capitalize()


def render_png(b, out, height=800):
    """The finished picture with white lines between the pieces."""
    W, H = b['w'], b['h']
    ch = max(8, height // H); cw = max(8, round(ch * H * b['a'] / W))
    img = np.zeros((H * ch, W * cw, 3), np.uint8)
    shapes = {(t, r): cells for t, r, cells in rotations()}
    own = -np.ones((H, W), int)
    for i, (t, r, bx, by, col) in enumerate(b['p']):
        rgb = tuple(int(col[k:k + 2], 16) for k in (1, 3, 5))
        for x, y in shapes[(t, r)]:
            X, Y = x + bx, y + by
            own[Y, X] = i
            img[Y * ch:(Y + 1) * ch, X * cw:(X + 1) * cw] = rgb[::-1]
    lw, line = max(1, round(min(cw, ch) * .07)), (216, 229, 232)
    for y in range(H):
        for x in range(W):
            if y == 0 or own[y - 1, x] != own[y, x]:
                img[max(0, y * ch - lw // 2):y * ch + (lw + 1) // 2, x * cw:(x + 1) * cw] = line
            if x == 0 or own[y, x - 1] != own[y, x]:
                img[y * ch:(y + 1) * ch, max(0, x * cw - lw // 2):x * cw + (lw + 1) // 2] = line
    img[-lw:, :] = line; img[:, -lw:] = line
    cv2.imencode('.png', img)[1].tofile(str(out))


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  html, body { margin: 0; height: 100%; background: #0b0c0a; overflow: hidden; }
  #stage { position: fixed; inset: 0 0 56px 0; }
  .bar { position: fixed; left: 0; right: 0; bottom: 0; height: 56px; display: flex; gap: 6px;
         align-items: center; justify-content: center; }
  .bar button { font: 15px system-ui, sans-serif; color: #c9c7bb; background: #1a1c17;
                border: 1px solid #33352d; border-radius: 8px; padding: 7px 12px; cursor: pointer; }
  .bar button:hover { background: #24271f; }
  .bar .hint { font: 12px system-ui, sans-serif; color: #6d6b62; margin-left: 10px; }
</style>
</head>
<body>
<div id="stage"></div>
<div class="bar">
  <button id="prev" title="Previous picture (←)">◀</button>
  <button id="pause" title="Pause (space)">❚❚</button>
  <button id="fwd" title="Finish the picture, then go to the next one (→)">▶▶</button>
  <button id="speed" title="Speed">1×</button>
  <button id="replay" title="Play this picture again (R)">↻</button>
  <span class="hint">← → space R</span>
</div>
<script>
__PLAYER__
</script>
<script>
const PICTURES = __DATA__;
const player = TetrisPlayer.mount(document.getElementById('stage'), PICTURES, __OPTIONS__);
const $ = id => document.getElementById(id), many = PICTURES.length > 1;
if (!many) $('prev').style.display = 'none';
const fwd = () => { if (player.phase === 'play') player.finish(); else if (many) player.next(); else player.replay(); };
const pause = () => { $('pause').textContent = player.togglePause() ? '▶' : '❚❚'; };
const speeds = [0.5, 1, 2, 4]; let si = 1;
$('prev').onclick = () => player.prev();
$('fwd').onclick = fwd;
$('pause').onclick = pause;
$('replay').onclick = () => player.replay();
$('speed').onclick = () => { si = (si + 1) % speeds.length; player.setSpeed(speeds[si]); $('speed').textContent = speeds[si] + '×'; };
addEventListener('keydown', e => {
  if (e.key === 'ArrowRight') fwd();
  else if (e.key === 'ArrowLeft' && many) player.prev();
  else if (e.key === ' ') { e.preventDefault(); pause(); }
  else if (e.key === 'r' || e.key === 'R') player.replay();
});
</script>
</body>
</html>
"""


def write_page(out, title, pics, options):
    data = [{k: p[k] for k in ('caption', 'w', 'h', 'a', 'p')} for p in pics]
    if not options['caption']:   # keep the answer out of the page source too
        for d in data:
            d['caption'] = ''
    page = (PAGE.replace('__TITLE__', html.escape(title))
                .replace('__PLAYER__', PLAYER.read_text(encoding='utf-8'))
                .replace('__OPTIONS__', json.dumps(options))
                .replace('__DATA__', json.dumps(data, ensure_ascii=False, separators=(',', ':'))))
    out.write_text(page, encoding='utf-8')


def read_list(txt):
    items = []
    for n, line in enumerate(Path(txt).read_text(encoding='utf-8').splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        parts = [p.strip() for p in line.split('|')]
        path = Path(txt).parent / parts[0]
        caption = parts[1] if len(parts) > 1 and parts[1] else None
        grid = parts[2] if len(parts) > 2 and parts[2] else None
        items.append((path, caption, grid))
    return items


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pictures', nargs='+', help='image files, or .txt lists of pictures')
    ap.add_argument('--out', default='output', help='output folder (default: output)')
    ap.add_argument('--grid', help='columns x rows, e.g. 10x20 (default: about 200 cells, '
                                   'shaped like the picture)')
    ap.add_argument('--cells', type=int, default=200, help='number of cells for the automatic grid (default 200)')
    ap.add_argument('--caption', help='caption (only with a single picture; default: from the file name)')
    ap.add_argument('--hide-caption', action='store_true', help="don't show captions in the pages (for guessing games)")
    ap.add_argument('--no-loop', action='store_true', help='stop when the picture is finished')
    ap.add_argument('--time-limit', type=float, default=120, help='max seconds per solve (default 120)')
    a = ap.parse_args()

    items = []
    for arg in a.pictures:
        if arg.lower().endswith('.txt'):
            items += read_list(arg)
        else:
            items.append((Path(arg), None, None))
    if a.caption and len(items) != 1:
        sys.exit('--caption only works with a single picture (use a .txt list for several)')
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    options = {'caption': not a.hide_caption, 'loop': not a.no_loop}

    done = []
    for path, caption, grid in items:
        if not path.exists():
            sys.exit(f'{path} not found')
        img = load_image(path)
        aspect = img.shape[1] / img.shape[0]
        W, H = parse_grid(grid or a.grid) if (grid or a.grid) else auto_grid(aspect, a.cells)
        caption = a.caption or caption or nice_caption(path)
        key = hashlib.sha1(path.read_bytes() + f'{W}x{H}|v{SOLVER_VERSION}'.encode()).hexdigest()[:16]
        name = path.stem
        js = out / f'{name}.json'
        b = None
        if js.exists():
            old = json.loads(js.read_text(encoding='utf-8'))
            if old.get('key') == key:
                b = old
                print(f'{path.name}: already solved ({W}x{H})')
        if b is None:
            print(f'{path.name}: solving {W}x{H} ...', flush=True)
            b = board(img, W, H, a.time_limit)
            b['key'] = key
        b['caption'] = caption
        js.write_text(json.dumps(b, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        render_png(b, out / f'{name}.png')
        write_page(out / f'{name}.html', caption, [b], options)
        done.append(b)
        print(f'   -> {out / name}.png, .json, .html')

    if len(done) > 1:
        write_page(out / 'index.html', 'Tetris art', done, options)
        print(f'   -> {out / "index.html"} (all {len(done)} pictures)')


if __name__ == '__main__':
    main()
