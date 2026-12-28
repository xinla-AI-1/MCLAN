"""程序化生成 MCLAN 图标：像素风立体红石块（原创绘制，非官方素材）。

输出 assets/redstone_block.png 与 assets/MCLAN.ico
"""
from pathlib import Path
from PIL import Image, ImageDraw
import random

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
OUT.mkdir(exist_ok=True)

N = 12                 # 每面 12x12 像素格
A = (8, 4)             # 顶面 +u 方向
B = (-8, 4)            # 顶面 +v 方向
C = (0, 8)             # 侧面向下
O = (128, 20)          # 顶面原点
SIZE = 256

BASE = (198, 46, 40)
DARK = (125, 24, 22)
LITE = (238, 96, 78)
SPARK = (255, 150, 120)

rng = random.Random(20261228)
tex = []
for _ in range(N):
    row = []
    for _ in range(N):
        r = rng.random()
        if r < 0.14:
            c = DARK
        elif r < 0.24:
            c = LITE
        elif r < 0.26:
            c = SPARK
        else:
            c = tuple(max(0, min(255, v + rng.randint(-12, 12))) for v in BASE)
        row.append(c)
    tex.append(row)


def shade(c, f):
    return tuple(int(v * f) for v in c)


def add(p, q, n=1):
    return (p[0] + q[0] * n, p[1] + q[1] * n)


def quad(draw, p, u, v, color):
    pts = [p, add(p, u), add(add(p, u), v), add(p, v)]
    draw.polygon(pts, fill=color)


img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 顶面
for i in range(N):
    for j in range(N):
        p = add(add(O, A, i), B, j)
        quad(d, p, A, B, tex[i][j])

# 右侧面（沿 A 边，向 B 与 C）
OR = add(O, A, N)
for j in range(N):
    for k in range(N):
        p = add(add(OR, B, j), C, k)
        quad(d, p, B, C, shade(tex[N - 1][j], 0.72 if k % 3 else 0.68))

# 左侧面（沿 B 边，向 A 与 C）
OL = add(O, B, N)
for i in range(N):
    for k in range(N):
        p = add(add(OL, A, i), C, k)
        quad(d, p, A, C, shade(tex[i][N - 1], 0.55 if k % 3 else 0.50))

# 像素描边，增强方块轮廓
outline = (88, 18, 18, 255)
d.line([O, add(O, A, N), add(add(O, A, N), B, N), add(O, B, N), O], fill=outline, width=2)
d.line([add(O, B, N), add(add(O, B, N), C, N),
        add(add(add(O, B, N), A, N), C, N), add(add(O, A, N), C, N),
        add(O, A, N)], fill=outline, width=2)

img.save(OUT / "redstone_block.png")
img.save(OUT / "MCLAN.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon written:", OUT / "redstone_block.png", OUT / "MCLAN.ico")
