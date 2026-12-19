# Hexcells Generator

Generates new puzzles for [Hexcells Infinite](https://store.steampowered.com/app/304410/Hexcells_Infinite/)
that can always be solved by pure logic, without guessing, and that play like the official
levels: an easy start, a short line of 0s here and there, chains where each number you
uncover gives you the next cell, and the occasional step that combines two clues.

![Hexcells Generator](Screenshot.png)

Levels come out in the plain-text `.hexcells` format used by the community editor
[SixCells](https://github.com/oprypin/sixcells). Copy one, then choose **Load Custom
Puzzle** in Hexcells Infinite to play it, or open it in SixCells to edit it.

## Features

- **Five difficulties** (Easy, Medium, Hard, Expert, Master), each a set of ranges taken from the
  official levels of [Hexcells](https://store.steampowered.com/app/265890/Hexcells/),
  [Hexcells Plus](https://store.steampowered.com/app/271900/Hexcells_Plus/) and
  [Hexcells Infinite](https://store.steampowered.com/app/304410/Hexcells_Infinite/), so
  every level is a little different. **Master** is modelled on the six biggest, hardest
  Infinite levels (3-6, 4-5, 5-3, 5-6, 6-4, 6-5): 160-240 cells and a long solve.
- **Never a guess.** Every level is checked by a solver that plays like a person, one
  deduction at a time. No step needs more than two clues combined, except one at most in
  Expert and one to three in Master (as in the hardest official levels), and the first few moves are always single-clue moves.
- **Official-style patterns:** lines of 0s as easy breaks, chains of moves that follow from
  the number just uncovered (sometimes long domino runs), `?` cells, column hints,
  `{n}` / `-n-` markers only where they are needed, and blue "flower" clues.
- **13 outline families**, from blobs, hexagons, rings and stars to separate islands, dots,
  stripes and words.
- **Check any level**, including ones made by hand in SixCells: is it solvable without
  guessing, and how hard is each step.

## Getting started

You need Python 3.10 or newer, with Tkinter (included in the standard Windows and macOS
installers). There are no other packages to install.

```
git clone https://github.com/andresdelcampo/HexcellsGenerator.git
cd HexcellsGenerator
python gui.py
```

It was developed and tested on Windows; the code is plain Python and Tkinter, so it should
also run on macOS and Linux.

**Windows shortcut (optional).** To start it with a double click and no console window,
create a shortcut whose target is `pythonw.exe "<folder>\gui.py"`, with the project folder
as *Start in* and `icon.ico` as its icon.

## Using it

The main window has only the basics:

1. **Difficulty**: click one of the five hexagons (Easy, Medium, Hard, Expert or Master).
   A short description appears below. Master levels take a few minutes to generate.
2. **Outline**: click a thumbnail to pick the shape of the level. *Surprise* picks a
   different one for every attempt; *Text* asks for a word.
3. **Generate** runs several attempts in parallel; a row of hexagons shows each one
   (orange: working, blue: made a level, grey: no level). When all are done (or you press
   Stop) they appear as cards, best first, and the best one is shown. Click any other card
   to preview it. *Show solution* reveals every cell; green outlines mark the cells
   uncovered at the start.
4. **Copy to clipboard**, then **Load Custom Puzzle** in Hexcells Infinite. Or
   **Save .hexcells** to keep it.
5. **Check level on clipboard** analyses any level text on the clipboard.

Above the board, the level panel describes the selected level: its size, its solve order
(a bar with one segment per step: blue needs one clue, orange two, red three), its longest chain,
what that attempt aimed for, and anything it missed. "Best" means closest to the targets,
not most fun, so feel free to pick another one from the list.

### Variety

A difficulty is a set of ranges, not fixed numbers. Every attempt draws its own size, share
of blue cells, number of two-clue steps, column hints, `?` cells, flower clues, lines of 0s
and longest chain. The ranges follow the spread in the official levels: for example, column
hints and `?` cells grow with difficulty, and flower clues only appear in the later levels.
The same seed and settings always give the same level.

### Advanced settings

**Advanced settings** opens a separate window with every value as a *from-to* range
(set both ends equal to fix a value). Changing anything marks the difficulty as *Custom*.
Settings are grouped in tabs (Shape, Start, Steps, Clues, Search, Run), each with a short
explanation under it.

| Setting | Meaning |
|---|---|
| Symmetry (Blob) | any (random), mirror, mirror2 (both axes), rot3, rot6. The solution is never symmetric |
| Holes | Share of cells punched out as symmetric holes (0 to 0.3) |
| Cells, Blue fraction | Size (ignored for Text, Dots and Stripes) and exact share of blue cells |
| Max cells uncovered at start | Upper bound for the starting reveal |
| Easy opening | The first N steps each need only one clue |
| 2-clue steps | Steps that need two clues combined |
| 3-clue steps (forced) | Moments where a three-clue deduction is the only way on. 0 = never |
| Optional 3-clue shortcuts | Places where a three-clue deduction lets a sharp player skip ahead; never required |
| Pacing | Average cells uncovered per step (lower = more, smaller steps) |
| Max cells in one step | Caps big chain reactions |
| Longest chain | Moves in a row where each uses the number the previous move just uncovered. Official levels: mostly 2-5, some runs of 8-12. Long runs need a lucky layout, so the search gets as close as it can |
| Chain moves using a nearby clue | Most chain moves (share of all moves) that combine the new number with a nearby clue before the score is penalised. Official levels: about 0.12; the hardest ones about 0.25 |
| Column hints, "?" cells | How many line hints and unnumbered black cells |
| Blue flower clues | Blue cells showing how many blue cells lie within two steps |
| Lines of 0s | Short lines (2-5 cells) of black 0 cells, hidden at the start: an easy break mid-solve, as in about half the official levels |
| Allow {n} / -n- | Markers are kept only where the level cannot be solved without them |
| Extra {n} / -n- markers | Share of numbers that show a marker anyway (only numbers of 2 or more can), as in the hardest official levels (about 0.08-0.16). 0 = only essential ones |
| Effort, Attempts, Seed, Author | Search iterations per attempt, attempts per run, first seed, author line in the level |

Counts are targets: the search gets as close as it can, and the level panel flags misses.

### Outlines

![Outline families](analysis/new_shapes.png)

| Outline | Looks like |
|---|---|
| Surprise me | A random family, symmetry and holes for every attempt |
| Blob | Organic grown shape, using the Symmetry setting |
| Hexagon, Diamond, Triangle, Band | Plain geometric shapes |
| Rings | Concentric hexagonal rings, sometimes joined by spokes |
| Flowers | A hexagon of small solid or hollow hexagons |
| Islands | Separate copies of one small piece, in rows or a ring |
| Dots | Cells spread out with gaps, sometimes linked |
| Stripes | Separate vertical stripes side by side |
| Star | Hexagon centre with three thick or six thin arms |
| Snowflake | Blob with six-fold mirror symmetry |
| Text | Your word in a pixel font (letters, digits, `!?-`; about 6 characters fit) |

Islands, Dots and Stripes always get blue flower clues, which reach across a one-cell gap;
that is how the official levels link separate pieces. *Surprise me* only picks these
outlines when the difficulty allows flower clues (Hard and Expert).

## Command line

```
python gen.py --preset hard --seeds 1 2 3      # writes levels/hard_1.hexcells, ...
python gen.py --preset medium --shape flowers --seeds 4
python gen.py --shape text --text "HI MOM" --seeds 1
python gen.py --shape blob --sym rot3 --holes 0.1
python gen.py --preset expert --shape dots --seeds 1 2 3
```

## How it works

1. **Outline:** `shapegen.py` builds the shape from one of the families above.
2. **Solution:** blue cells are placed at random, around any lines of 0s carved out first.
3. **Clues:** a simulated-annealing search decides which numbers are shown or hidden as
   `?`, which cells start uncovered, which column hints exist and which markers and flower
   clues to use.
4. **Checking:** every candidate is solved by `solver.py`, which only makes deductions a
   person can make from one, two or (rarely) three clues at a time. A move-by-move player
   measures the chains. The score compares the result with the attempt's targets.
5. **Final check:** the exported text is read back the way SixCells and the game read it,
   and solved again.

The targets come from a study of the 101 official levels, done with the tools in
`analysis/` (see below).

## Files

| File | Purpose |
|---|---|
| `gui.py` | Desktop interface |
| `gen.py` | Generator, presets (`PRESETS`) and help texts (`FIELD_HELP`) |
| `shapegen.py` | Outline families (`FAMILIES`, `make`) |
| `solver.py` | Logic-only solver and move-by-move player |
| `roundtrip.py` | Reads `.hexcells` text the way SixCells does |
| `state_check.py` | Rebuilds a partly played board and lists the forced moves |
| `common_io.py` | Loads extracted official levels |
| `analysis/` | Tools used to study the official levels (see below) |
| `icon.ico` | Window and shortcut icon |

### Studying the official levels

The `analysis/` scripts read the official levels straight from your own installed copy
of the games (a small Unity 5.6 scene reader, no extra packages) and report on shapes,
chains, lines of 0s, step difficulty and more. The extracted levels are **not** included in
this repository; to recreate them:

```
set HXSTEAM=C:\Program Files (x86)\Steam\steamapps\common
set HXGAME=Hexcells Infinite
set HXOUT=analysis\data\levels_hi.json
python analysis\extract.py
```

Repeat with `HXGAME=Hexcells` (`levels_h1.json`, `HXN=30`) and `HXGAME=Hexcells Plus`
(`levels_hp.json`, `HXN=36`). Then for example `python analysis/flow.py` or
`python analysis/zeros.py`.

## Credits

Hexcells, Hexcells Plus and Hexcells Infinite are by Matthew Brown. This is an unofficial
fan project, not affiliated with or endorsed by him. The `.hexcells` format comes from
[SixCells](https://github.com/oprypin/sixcells) by Oleh Prypin.

## License

[MIT](LICENSE). Generated levels are yours to share and modify.

---

For more of my projects, visit [Software Workshop](https://andresdelcampo.github.io/software-showcase/).
