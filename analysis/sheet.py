"""Draw shape silhouettes on a grid and save a screenshot (analysis aid)."""
import sys, os, math, json, time, subprocess, ctypes, tkinter as tk
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ctypes.windll.shcore.SetProcessDpiAwareness(1)

def draw_sheet(shapes, out, cols=12, cell=150):
    rows = math.ceil(len(shapes) / cols)
    root = tk.Tk(); W, H = cols * cell, rows * (cell + 18)
    c = tk.Canvas(root, width=W, height=H, bg='#e7e7e7', highlightthickness=0); c.pack()
    for k, (label, cells) in enumerate(shapes):
        gx, gy = (k % cols) * cell, (k // cols) * (cell + 18)
        xs = [x * 0.866 for x, y in cells]; ys = [y * 0.5 for x, y in cells]
        span = max(max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)
        sc = (cell - 12) / span
        ox = gx + cell / 2 - (min(xs) + max(xs)) / 2 * sc; oy = gy + cell / 2 - (min(ys) + max(ys)) / 2 * sc
        R = 0.55 * sc
        for x, y in cells:
            cx, cy = ox + x * 0.866 * sc, oy + y * 0.5 * sc
            c.create_polygon([v for a in range(6) for v in (cx + R * math.cos(math.radians(60 * a)), cy + R * math.sin(math.radians(60 * a)))], fill='#ffaf29', outline='')
        c.create_text(gx + cell / 2, gy + cell + 8, text=label, font=('Segoe UI', 8))
    root.attributes('-topmost', True); root.update(); time.sleep(0.6); root.update()
    x, y = c.winfo_rootx(), c.winfo_rooty()
    ps = ("Add-Type -AssemblyName System.Drawing; $b=New-Object System.Drawing.Bitmap %d,%d; $g=[System.Drawing.Graphics]::FromImage($b); "
          "$g.CopyFromScreen(%d,%d,0,0,$b.Size); $b.Save('%s')") % (W, H, x, y, out)
    subprocess.run(['powershell', '-NoProfile', '-Command', ps]); root.destroy()

if __name__ == '__main__':
    from shapes import load
    out = sys.argv[1]
    if sys.argv[2] == 'official':
        shapes = []
        for fn, g in (('levels_h1.json', 'H'), ('levels_hp.json', 'P'), ('levels_hi.json', 'I')):
            shapes += [('%s%d' % (g, i), c) for i, c in sorted(load(fn).items())]
        draw_sheet(shapes, out, cols=17, cell=118)
    else:
        import gen, random
        shapes = []
        for s in range(24):
            sh = None; rng = random.Random(s)
            while not sh: sh = gen.make_shape(rng, 48, True)
            shapes.append(('seed %d' % s, sh))
        draw_sheet(shapes, out, cols=8, cell=150)
