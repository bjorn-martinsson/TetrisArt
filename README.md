# Tetris art

Turn any picture into a game of Tetris that builds it.

<p align="center"><img src="docs/demo.gif" alt="Three Tetris games building the Mona Lisa, Big Ben and the Sydney Opera House" width="900"></p>

<p align="center"><b><a href="https://bjorn-martinsson.github.io/my_tetris/examples/output/">▶ Watch it live in your browser</a></b></p>

Every piece has a single colour, and the pieces are chosen so that the finished board looks as
much like the picture as possible. The board is also one that can really be played: every piece
drops straight down onto the stack. You get the finished tiling as an image, plus a web page
that plays the game.

| Mona Lisa | Big Ben | Sydney Opera House |
|---|---|---|
| ![](examples/output/mona-lisa.png) | ![](examples/output/big-ben.png) | ![](examples/output/sydney-opera-house.png) |

Or open `examples/output/index.html` on your own computer.

## Inspiration

This project was inspired by a very cool art form that Tim Rowett shows on his YouTube channel
[Grand Illusions](https://www.youtube.com/channel/UCnmgSO_4g6QcRzy0yFeglyA), which he calls *distant viewing*.
A picture is made of a coarse mosaic of coloured squares. Up close it looks like random squares,
but from a distance (or if you squint) a famous painting appears.
[In this video](https://youtu.be/qKgeaYDgKH8?t=469) Tim shows Japanese postcards of this kind,
the ASOBIDEA CARD "Mosaic Art" series (モザイクアート), which you can also
[buy from his shop](https://www.grand-illusions.com/products/mosaic-art-cards), and
[in this video](https://youtu.be/CubB6lk3DRw?t=302) he talks more about the art form.

I really like the things Tim shows, and this one stuck with me. Tetris art is my take on it:
the squares are grouped into Tetris pieces of one colour each, and the picture builds itself as a
game of Tetris.

## Is this AI art?

No. The code in this project was written by Claude, but the pictures are not made by an AI
model: nothing is trained, learned or generated.

Each picture is the answer to a very natural mathematical problem, a least-squares problem.
Among all ways to cover the grid with Tetris pieces (in a way that could be played in a real
game), and all ways to give each piece a single colour, find the one where the total squared
difference from the picture is as small as possible. The best colour for a piece is simply the
average of its cells, and the solver proves that the tiling it returns is the best possible one.
So what you get is the mathematically optimal Tetris tiling of the picture, nothing more.

## Quick start

```
pip install -r requirements.txt
python tetris_art.py my-picture.jpg
```

This writes three files to `output/`:

| File | What it is |
|---|---|
| `my-picture.png` | the finished tiling, as an image |
| `my-picture.html` | a self-contained page that plays the Tetris game building the picture (just double-click it, no server needed) |
| `my-picture.json` | the tiling as data, for using the player on your own pages (see below) |

Solving takes a few seconds per picture. The result is usually **proven optimal**: the best
possible tiling for that grid, not just a good one.

## Options

```
python tetris_art.py photo.jpg --caption "My cat"   # caption shown when the picture is done
python tetris_art.py photo.jpg --grid 10x20         # board size: columns x rows (classic Tetris is 10x20)
python tetris_art.py photo.jpg --cells 300          # finer automatic grid (default about 200 cells)
python tetris_art.py a.jpg b.jpg c.jpg              # several pictures; also writes output/index.html
python tetris_art.py list.txt --out my-folder       # pictures from a list (see below)
python tetris_art.py photo.jpg --hide-caption       # no caption at all (for guessing games)
python tetris_art.py photo.jpg --no-loop            # stop when the picture is finished
```

Without `--grid`, the board gets about 200 cells, shaped so that the cells are roughly
square (a tall picture gets a tall board, a wide one a wide board).

**A list of pictures** is a `.txt` file with one picture per line, `filename | caption | grid`,
where the caption and grid are optional (see `examples/pictures.txt`):

```
mona-lisa.png | Mona Lisa, Leonardo da Vinci (c. 1503–1519) | 10x20
big-ben.png | Big Ben, London (1859)
```

Solved tilings are remembered in the `.json` files, so running again only solves pictures that
are new or changed.

## Tips for good pictures

With only about 200 cells, what survives is **big shapes and strong colours**: a famous
silhouette, a face against a dark background, a building against the sky. Fine detail
disappears. A few things help:

- Crop so the subject fills the frame.
- Pictures with a lot of small detail sometimes read better with a bit more contrast and colour.
- Try a few grids; `--grid` and `--cells` change the result a lot.
- Use pictures you are allowed to share. Paintings by artists who died more than 70 years ago,
  NASA photos and your own photos are safe choices.

## The player on your own page

`player/tetris-player.js` has no dependencies. Load it, give it an element with a size and one
or more tilings (the `.json` files), and it plays them:

```html
<div id="stage" style="width: 400px; height: 700px"></div>
<script src="tetris-player.js"></script>
<script>
  fetch('mona-lisa.json').then(r => r.json()).then(tiling => {
    const player = TetrisPlayer.mount(document.getElementById('stage'), [tiling], {
      caption: false,          // don't show the caption
      loop: false,             // stop when the picture is finished
      onDone: i => console.log('finished picture', i),
    });
    // player.finish(), player.next(), player.prev(), player.replay(), player.togglePause(), player.setSpeed(2)
  });
</script>
```

The comment at the top of `tetris-player.js` lists all options.

For a guessing game, remember that the `.json` files contain the caption (the answer). Remove
it before publishing (or use `--hide-caption`, which also leaves it out of the generated pages).

## How it works

1. The picture is shrunk to the grid, one colour per cell, and converted to the Lab colour
   space, where distances match how different colours look to us.
2. Every possible placement of every tetromino is a 0/1 variable. Each cell must be covered
   exactly once, and a piece's cost is how far its four cells are from their average colour.
   Minimising the total cost is an exact-cover integer program, solved with HiGHS (through
   SciPy). Each piece is then painted in the average colour of its cells.
3. The optimum might contain pieces that block each other (A is above B in one column, but
   below it in another), which could never be played in a real game. If so, that set of pieces
   is forbidden and the program is solved again, until the tiling can be played.
4. The player then plays the game: it repeatedly picks a piece that fits exactly on top of the
   stack, spawns it at the top, rotates and moves it into place on the way down, and drops it.

## Files

| File | What it is |
|---|---|
| `tetris_art.py` | the command-line tool: pictures in; image, data and web page out |
| `tetris_solver.py` | the optimiser (integer program, see above) |
| `player/tetris-player.js` | the animation, for the generated pages and your own |
| `examples/` | three example pictures, their list, and the generated output |
| `docs/` | the animation and preview image used by this README and by GitHub |

## Publishing the demo with GitHub Pages

The live demo link above is this repository served by GitHub Pages. To turn it on: in the
repository on GitHub, go to Settings → Pages, choose "Deploy from a branch", branch `main`,
folder `/ (root)`, and save. After a minute the demo is at
`https://<your-user-name>.github.io/<repository-name>/examples/output/`.

The picture shown when the repository is shared is `docs/social-preview.png`; upload it under
Settings → General → Social preview.

## Requirements

Python 3.8+ with `numpy`, `scipy` (1.9 or newer, for HiGHS) and `opencv-python-headless`:
`pip install -r requirements.txt`.
