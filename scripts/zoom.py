"""One continuous zoom through every scale: a glowing 1.7 m person doubled (or halved) n times, next to real objects at true relative size.
draw(S, n, hud) draws one frame. Used by special.py."""
import math, random, skia
from pathlib import Path
import scenes as sc
from scenes import col, mix, ease, CYAN, GOLD, WHITE, RED, BLUE, GREEN, VIOLET, PINK

LY, AU = 9.461e15, 1.496e11
FONT = None


def font(size):
    global FONT
    if FONT is None:
        FONT = skia.Typeface.MakeFromFile(str(Path(__file__).resolve().parent.parent / "remotion/public/fonts/Montserrat.ttf")) or skia.Typeface("DejaVu Sans", skia.FontStyle.Bold())
        try:  # variable font: ask for the heavy weight
            C = skia.FontArguments.VariationPosition.Coordinate; q = skia.FontArguments.VariationPosition.Coordinates([C(0x77676874, 800.0)])
            a = skia.FontArguments(); a.setVariationDesignPosition(skia.FontArguments.VariationPosition(q)); FONT = FONT.makeClone(a) or FONT
        except Exception as e:
            print("font weight:", e); FONT = skia.Typeface.MakeFromFile("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf") or FONT
    f = skia.Font(FONT, size); f.setEmbolden(True); return f


def text(s, t, x, y, size, c, a=1, right=False):
    f = font(size); w = f.measureText(t); x = x - w if right else x
    s.c.drawString(t, x + 2, y + 3, f, skia.Paint(AntiAlias=True, Color=col((0, 0, 0), a * .7))); s.c.drawString(t, x, y, f, skia.Paint(AntiAlias=True, Color=col(c, a)))


def size_label(m):
    def f(v):
        return f"{v:,.0f}" if v >= 100 or abs(v - round(v)) < .04 else (f"{v:.0f}" if v >= 10 else f"{v:.1f}")
    for lim, div, u in ((1e9 * LY, 1e9 * LY, "billion light-years"), (1e6 * LY, 1e6 * LY, "million light-years"), (.5 * LY, LY, "light-years"), (.9 * AU, AU, "x Earth-Sun distance"), (1e9, 1e9, "million km"),
                        (1e3, 1e3, "km"), (1, 1, "m"), (1e-2, 1e-2, "cm"), (1e-3, 1e-3, "mm"), (1e-4, 1e-3, "mm"), (1e-6, 1e-6, "micrometers"), (1e-9, 1e-9, "nanometers"), (1e-10, 1e-9, "nanometers")):
        if m >= lim:
            return f"{f(m / div) if m / div >= 1 else round(m / div, 2)} {u}"
    e = math.floor(math.log10(m)); return f"{m / 10 ** e:.1f} x 10", str(e), "m"


def person(s, x, base, h, a=1.0):
    """A standing human figure (smooth outline), glowing."""
    u = h / 100; sway = math.sin(s.t * 1.3) * .5
    R = [(2.6, 85), (3.0, 82.5), (9.5, 80.8), (13.2, 78), (14.6, 70), (15.6, 60), (16.6, 50), (17.4, 43.5), (15.2, 41.5), (13.6, 45), (12.6, 54), (11.0, 63), (9.9, 70), (9.0, 62), (8.3, 57), (9.4, 50), (10.2, 45), (9.9, 36), (8.6, 26), (8.4, 19), (6.6, 8), (6.4, 3.2), (9.2, 1.0), (9.0, 0), (2.6, 0), (2.6, 6), (2.2, 18), (2.0, 27), (.7, 43)]
    P = [(x + (q + (sway if 40 < y < 66 and q > 11 else 0)) * u, base - y * u) for q, y in R] + [(x - (q + (sway if 40 < y < 66 and q > 11 else 0)) * u, base - y * u) for q, y in reversed(R)]
    p = skia.Path(); p.moveTo(*P[0]); [p.lineTo(*q) for q in P[1:]]; p.close()
    hd = skia.Path(); hd.addOval(skia.Rect.MakeLTRB(x - 5.0 * u, base - 100 * u, x + 5.0 * u, base - 86.2 * u)); nk = skia.Rect.MakeLTRB(x - 2.7 * u, base - 89 * u, x + 2.7 * u, base - 80 * u)
    cr = skia.CornerPathEffect.Make(3.4 * u)
    g = skia.Paint(AntiAlias=True, Color=col(CYAN, .60 * a), BlendMode=skia.BlendMode.kPlus, MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, h * .032), PathEffect=cr)
    s.c.drawPath(p, g); s.c.drawPath(hd, skia.Paint(AntiAlias=True, Color=col(CYAN, .60 * a), BlendMode=skia.BlendMode.kPlus, MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, h * .032)))
    sh = skia.GradientShader.MakeLinear([skia.Point(x, base - h), skia.Point(x, base)], [col((230, 253, 255), a), col((86, 200, 250), a), col((18, 132, 228), a)], [0, .5, 1])
    pt = skia.Paint(AntiAlias=True, PathEffect=cr); pt.setShader(sh); q = skia.Paint(AntiAlias=True); q.setShader(sh)
    s.c.drawPath(p, pt); s.c.drawRect(nk, q); s.c.drawPath(hd, q)


# ---- objects: (size in metres, name for the small label, draw(s, x, y, r)) with (x, y) the centre and r half the size in pixels
def o_planet(kind):
    def f(s, x, y, r):
        if kind == "saturn":
            r = r / 2.3; sc.rings(s, x, y, r, False); sc.planet(s, x, y, r, kind); sc.rings(s, x, y, r, True)
        else:
            sc.planet(s, x, y, r, kind)
    return f


def o_star(c1, c2):
    def f(s, x, y, r):
        g = tuple(v / 255 for v in c1), tuple(v / 255 for v in c2)
        ox, oy = s.x, s.y; s.x, s.y = x, y
        s.glow(x, y, r * 1.7, c1, .55); s.shader(STARDISC, R=r / s.u, a=g[0], b=g[1]); s.x, s.y = ox, oy
    return f


STARDISC = "uniform float R; uniform float3 a; uniform float3 b; half4 main(float2 q){float2 p=uv(q);float d=length(p);if(d>R)return half4(0);float z=sqrt(R*R-d*d)/R;float2 s=p/R/(0.55+z*0.6);" \
           "float n=fb(s*4.0+float2(t*0.10,t*0.05));float m=fb(s*9.0-float2(t*0.16,0.0)+n*2.0);float3 c=mix(a,b,smoothstep(0.25,0.75,m*0.65+n*0.45))*(0.55+0.65*z)*1.2;float al=smoothstep(R,R*0.985,d);return half4(half3(min(c,1.0)*al),al);}"


def o_tower(s, x, y, r):
    b = y + r
    for i, (w, h) in enumerate(((.30, .34), (.23, .52), (.16, .70), (.10, .84), (.035, 1.0))):
        s.rect(x - r * w, b - 2 * r * h, 2 * r * w, 2 * r * h, (150 - i * 8, 185 - i * 5, 225), 1, r * .02, (48, 72, 118))
    for k in range(26):
        s.line([(x - r * .28, b - k * r * .045), (x + r * .28, b - k * r * .045)] if k < 15 else [(x - r * .14, b - k * r * .05), (x + r * .14, b - k * r * .05)], (255, 220, 150), max(1, r * .006), .35)


def o_house(s, x, y, r):
    b = y + r; w = r * 1.05
    s.rect(x - w, b - r * 1.25, 2 * w, r * 1.25, (222, 196, 160), 1, 3, (160, 122, 92)); p = skia.Path(); p.moveTo(x - w * 1.15, b - r * 1.22); p.lineTo(x, b - 2 * r); p.lineTo(x + w * 1.15, b - r * 1.22); p.close(); s.c.drawPath(p, skia.Paint(AntiAlias=True, Color=col((168, 66, 52))))
    for (i, j) in ((-.62, .92), (.36, .92), (.36, .36), (-.62, .36)):
        s.rect(x + i * w, b - j * r - r * .22, w * .30, r * .26, (255, 224, 140), 1, 3)
    s.rect(x - w * .13, b - r * .5, w * .28, r * .5, (92, 58, 42), 1, 3)


def o_tree(s, x, y, r):
    s.rect(x - r * .07, y, r * .14, r, (110, 74, 48), 1, 4)
    for (a, b_, k) in ((0, -.55, .45), (-.35, -.2, .40), (.35, -.2, .40), (0, .02, .45), (-.2, -.45, .36), (.22, -.45, .36)):
        s.ball(x + a * r, y + b_ * r, k * r, (52, 142, 74), glow=0)


def o_rocket(s, x, y, r):
    b = y + r; w = r * .10
    s.rect(x - w, b - r * 1.05, 2 * w, r * 1.05, (240, 242, 248), 1, 3, (150, 158, 175)); s.rect(x - w * .78, b - r * 1.55, w * 1.56, r * .52, (240, 242, 248), 1, 3, (150, 158, 175)); s.rect(x - w * .42, b - r * 1.8, w * .84, r * .27, (225, 230, 240), 1, 3, (140, 150, 170))
    s.line([(x, b - 2 * r), (x, b - r * 1.78)], WHITE, max(2, r * .012))
    for k in (.30, .98, 1.5):
        s.rect(x - w, b - k * r, 2 * w if k < 1 else 2 * w, r * .045, (30, 34, 48))


def o_mountain(s, x, y, r):
    b = y + r; R = random.Random(4)
    for (dx, k, c) in ((-.75, .62, (62, 78, 112)), (.85, .70, (70, 86, 122)), (0, 1.0, (98, 114, 150))):
        L = [(x + dx * r - 1.5 * r * k, b)] + [(x + dx * r + (i / 10 - 1) * 1.5 * r * k, b - 2 * r * k * (i / 10) ** 1.15 + R.uniform(-.05, .05) * r * k * (i < 10)) for i in range(1, 11)]
        L += [(x + dx * r + i / 10 * 1.5 * r * k, b - 2 * r * k * (1 - i / 10) ** 1.15 + R.uniform(-.05, .05) * r * k) for i in range(1, 10)] + [(x + dx * r + 1.5 * r * k, b)]
        p = skia.Path(); p.moveTo(*L[0]); [p.lineTo(*q) for q in L[1:]]; p.close(); pt = skia.Paint(AntiAlias=True)
        pt.setShader(skia.GradientShader.MakeLinear([skia.Point(x, b - 2 * r * k), skia.Point(x, b)], [col((248, 252, 255)), col((205, 220, 240)), col(c), col(mix(c, (0, 0, 0), .5))], [0, .28, .42, 1])); s.c.drawPath(p, pt)


def o_orbits(rs, cs, star=(255, 200, 80)):
    def f(s, x, y, r):
        for i, (k, c) in enumerate(zip(rs, cs)):
            s.c.drawOval(skia.Rect.MakeLTRB(x - r * k, y - r * k * .42, x + r * k, y + r * k * .42), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.5, Color=col(c, .6)))
            g = s.t * .5 / (k ** 1.5 + .12) + i * 2; s.ball(x + math.cos(g) * r * k, y + math.sin(g) * r * k * .42, max(4, s.u * .012), c, glow=.6)
        s.glow(x, y, max(24, r * .16), star, .9); s.ball(x, y, max(4, r * .02), star, glow=0)
    return f


def o_earthmoon(s, x, y, r):
    s.line([(x - r, y), (x + r, y)], WHITE, 2.5, .4)
    if getattr(s, "lineup", False):  # every other planet at true relative size, side by side in the gap
        X = x - r + r * .035
        for kind, d in (("rock", 4879), ("venus", 12104), ("mars", 6779), ("jupiter", 139820), ("saturn", 116460), ("ice", 50724), ("ice", 49244)):
            k = d / 384400 * r; X += k; sc.planet(s, X, y, max(k, 2.5), kind); X += k
    for sg, k, kind in ((-1, .033, "earth"), (1, .009, "moon")):  # true size when lined up, a little larger otherwise so they can be seen
        k = k if getattr(s, "lineup", False) else k * 3.2; s.glow(x + sg * r, y, max(26, r * k * 2.6), BLUE if sg < 0 else WHITE, .6); sc.planet(s, x + sg * r, y, max(4, r * k), kind)


def o_pair(c1, c2, k):
    def f(s, x, y, r):
        s.line([(x - r, y), (x + r, y)], WHITE, 2, .25)
        for sg, c in ((-1, c1), (1, c2)):
            s.glow(x + sg * r, y, max(40, r * k), c, .9); s.ball(x + sg * r, y, max(5, r * k * .1), c, glow=0)
    return f


def o_voyager(s, x, y, r):
    s.glow(x - r, y + r * .3, 46, (255, 205, 90), 1); X, Y = x + r, y - r * .25; s.line([(x - r, y + r * .3), (X, Y)], CYAN, 3, .45, .5)
    s.glow(X, Y, 60, CYAN, .6); s.c.save(); s.c.translate(X, Y); s.c.rotate(-20); k = s.u * .022
    s.rect(-k * .5, -k * .4, k, k * .8, (215, 200, 150), 1, 3); s.line([(-k * 3.4, k * .3), (k * 3.6, k * .5)], (200, 205, 220), 3); s.c.drawOval(skia.Rect.MakeLTRB(-k * 1.4, -k * 1.5, k * 1.4, -k * .4), skia.Paint(AntiAlias=True, Color=col((238, 242, 250)))); s.c.restore()


def o_oort(s, x, y, r):
    for (a, b, c_, d) in sc.rnds(s, 700, 9):
        g = a * math.tau + s.t * .02; q = r * (.55 + .45 * b ** .6); s.c.drawCircle(x + math.cos(g) * q, y + math.sin(g) * q * (2 * c_ - 1), 1.8, skia.Paint(AntiAlias=True, Color=col((170, 205, 255), .3 + .4 * d)))
    s.glow(x, y, 40, (255, 210, 110), .9)


def o_bubble(s, x, y, r):
    for i in range(7):
        k = (i / 7 + s.t * .07) % 1; s.c.drawCircle(x, y, r * k, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3, Color=col(GREEN, .55 * (1 - k) + .1)))
    s.c.drawCircle(x, y, r, skia.Paint(AntiAlias=True, Color=col(GREEN, .10))); s.c.drawCircle(x, y, r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4, Color=col(GREEN, .9)))
    s.glow(x, y, max(16, r * .08), WHITE, .9)


def o_galaxy(s, x, y, r):
    sc._gal(s, x, y, r, s.t * .12, -.25, BLUE, (140, 190, 255), 1, 1500 if r > 120 else 500)
    if r > s.u * .15:
        s.c.drawCircle(x + r * .38, y + r * .16, 7, skia.Paint(AntiAlias=True, Color=col(GREEN))); s.glow(x + r * .38, y + r * .16, 26, GREEN, .8)


def o_two(s, x, y, r):
    sc._gal(s, x - r, y + r * .1, max(30, r * .22), s.t * .1, -.4, BLUE, (140, 190, 255), 1, 260); sc._gal(s, x + r, y - r * .1, max(40, r * .34), 1 - s.t * .1, .5, VIOLET, (255, 200, 220), 2, 300); s.line([(x - r * .92, y + r * .1), (x + r * .9, y - r * .1)], WHITE, 2, .25)


def _web(s, x, y, r, n, seed, c1, c2, rim=False):
    R = random.Random(seed); N = []
    while len(N) < n:
        a, b = R.uniform(-1, 1), R.uniform(-1, 1)
        if a * a + b * b < .97:
            N.append((x + a * r, y + b * r))
    for i, q in enumerate(N):
        for j in sorted(range(n), key=lambda k: math.dist(q, N[k]))[1:4]:
            m = N[j]; s.line([q, ((q[0] + m[0]) / 2 + math.sin(i * 3 + j) * r * .02, (q[1] + m[1]) / 2 + math.cos(i * 5 + j) * r * .02), m], mix(c1, c2, (i % 7) / 6), max(1.2, r * .004), .45, .25)
        s.glow(*q, r * (.022 + .035 * ((i * 37) % 10) / 10), mix(c2, WHITE, .4), .8)


def o_laniakea(s, x, y, r):
    R = random.Random(8)
    for i in range(110):
        g = R.uniform(0, math.tau); L = r * R.uniform(.55, 1); bend = R.uniform(-.7, .7)
        s.line([(x + math.cos(g + bend * (1 - k / 9)) * L * (1 - k / 9) , y + math.sin(g + bend * (1 - k / 9)) * L * .72 * (1 - k / 9)) for k in range(10)], mix(GOLD, PINK, R.random()), max(1.5, r * .005), .4, .3)
        s.glow(x + math.cos(g + bend) * L, y + math.sin(g + bend) * L * .72, max(6, r * .02), (255, 225, 180), .7)
    s.glow(x, y, r * .3, (255, 220, 160), .8); s.glow(x + r * .62, y + r * .34, max(12, r * .035), GREEN, 1)


def o_universe(s, x, y, r):
    p = skia.Path(); p.addCircle(x, y, r); s.glow(x, y, r * 1.25, (255, 130, 70), .5); s.c.save(); s.c.clipPath(p, skia.ClipOp.kIntersect, True)
    s.rect(x - r, y - r, 2 * r, 2 * r, (10, 14, 40)); _web(s, x, y, r, 150, 3, (90, 90, 220), (180, 150, 255)); s.c.restore()
    for k, a in ((1, .95), (.965, .5), (.93, .25)):
        s.c.drawCircle(x, y, r * k, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=max(2, r * .025), Color=col((255, 150, 80), a)))


def o_web(s, x, y, r):
    _web(s, x, y, r, 130, 5, (70, 110, 235), (190, 140, 255))


def o_fruit(s, x, y, r):
    s.ball(x, y, r, (250, 150, 60), glow=.1); R = random.Random(2)
    for _ in range(150):
        g, q = R.uniform(0, math.tau), r * .93 * R.random() ** .5; s.c.drawCircle(x + math.cos(g) * q, y + math.sin(g) * q, r * .012, skia.Paint(AntiAlias=True, Color=col((190, 95, 25), .45)))
    s.line([(x, y - r * .97), (x + r * .08, y - r * 1.15)], (90, 120, 50), r * .06)


def o_coin(s, x, y, r):
    s.ball(x, y, r, (212, 168, 74), glow=.15)
    for k in (.90, .80):
        s.c.drawCircle(x, y, r * k, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=r * .03, Color=col((255, 226, 150), .9)))
    s.glow(x - r * .35, y - r * .4, r * .5, WHITE, .35)


def o_ant(s, x, y, r):
    c = (176, 74, 44); y += r * .1
    for i, dx in enumerate((-.32, .0, .3)):
        for sg in (-1, 1):
            w = math.sin(s.t * 7 + i * 2 + sg) * r * .06; s.line([(x + dx * r * .5, y), (x + dx * r * 1.1 + w, y + sg * r * .30), (x + dx * r * 1.8 + w, y + sg * r * .52)], mix(c, (0, 0, 0), .35), r * .045)
    for (dx, a, b) in ((.52, .42, .27), (0, .27, .16), (-.45, .24, .20)):
        s.c.save(); s.c.translate(x + dx * r, y); s.c.scale(1, b / a); s.ball(0, 0, a * r, c, glow=0); s.c.restore()
    for sg in (-1, 1):
        s.line([(x - r * .62, y + sg * r * .06), (x - r * .82, y + sg * r * .26), (x - r * 1.0, y + sg * r * .16)], mix(c, (0, 0, 0), .3), r * .03)


def o_tardi(s, x, y, r):
    c = (196, 170, 138)
    for i in range(4):
        X = x + (-.55 + i * .36) * r; w = math.sin(s.t * 3 + i * 1.6) * r * .05; s.line([(X, y + r * .2), (X + w, y + r * .56)], mix(c, (90, 60, 50), .3), r * .19)
        for k in (-1, 0, 1):
            s.line([(X + w + k * r * .05, y + r * .62), (X + w + k * r * .08, y + r * .72)], (90, 60, 50), r * .025)
    for i in range(6):
        k = i / 5; s.c.save(); s.c.translate(x + (-.72 + 1.36 * k) * r, y - r * .02 * math.sin(k * 3.1)); s.c.scale(.78, 1); s.ball(0, 0, r * (.27 + .16 * math.sin(.5 + k * 2.3)), c, glow=0); s.c.restore()
    s.ball(x - r * .93, y + r * .04, r * .12, mix(c, (120, 80, 70), .4), glow=0); s.ball(x - r * .74, y - r * .10, r * .035, (30, 20, 20), glow=0)


def o_hair(s, x, y, r):
    s.rect(x - r, -10, 2 * r, s.H + 20, (120, 78, 48), 1, 0, (66, 40, 24)); k = r * .55
    for j in range(int(s.H / k) + 2):
        yy = j * k; s.line([(x - r + i * r / 5, yy + math.sin(i * 1.4 + j * 2) * k * .22) for i in range(11)], (208, 154, 104), max(2, r * .03), .75)


def o_egg(s, x, y, r):
    s.glow(x, y, r * 1.5, (255, 190, 150), .5); s.c.drawCircle(x, y, r, skia.Paint(AntiAlias=True, Color=col((255, 214, 190), .28))); s.c.drawCircle(x, y, r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=r * .03, Color=col((255, 232, 214), .9)))
    s.ball(x, y, r * .80, (246, 170, 128), glow=.2); s.ball(x + r * .18, y - r * .12, r * .24, (255, 214, 168), glow=.5)
    for i in range(60):
        g = i / 60 * math.tau + s.t * .03; s.ball(x + math.cos(g) * r * 1.09, y + math.sin(g) * r * 1.09, r * .07, (255, 206, 172), glow=0)


def o_rbc(s, x, y, r):
    s.ball(x, y, r, (214, 44, 48), glow=.25); p = skia.Paint(AntiAlias=True); p.setShader(skia.GradientShader.MakeRadial(skia.Point(x, y), r * .55, [col((112, 12, 22), .95), col((150, 20, 30), .6), col((214, 44, 48), 0)], [0, .6, 1])); s.c.drawCircle(x, y, r * .55, p)


def o_bact(s, x, y, r):
    for i in range(9):
        g = (i - 4) * .22; L = r * .9; s.line([(x + r * .82 + k / 12 * L, y + (i - 4) * r * .06 + math.sin(k * .9 - s.t * 7 + i) * r * .09 * k / 12) for k in range(13)], GREEN, max(2, r * .015), .55)
    s.rect(x - r, y - r * .36, 2 * r, r * .72, (92, 208, 120), 1, r * .36, (24, 102, 72)); s.rect(x - r * .92, y - r * .29, 1.84 * r, r * .22, WHITE, .20, r * .12)
    s.line([(x + math.sin(k * 1.9) * r * .55, y + math.cos(k * 2.7) * r * .18) for k in range(26)], (210, 255, 190), max(2, r * .02), .8)


def o_virus(s, x, y, r):
    for i in range(26):
        g = i / 26 * math.tau + s.t * .15; X, Y = x + math.cos(g) * r * .97, y + math.sin(g) * r * .97; s.line([(x + math.cos(g) * r * .7, y + math.sin(g) * r * .7), (X, Y)], (240, 110, 120), r * .035); s.ball(X, Y, r * .075, (255, 120, 110), glow=.1)
    s.ball(x, y, r * .76, (128, 118, 205), glow=.25)
    for i, (a, b, c_, d) in enumerate(sc.rnds(s, 16, 3)):
        g, q = a * math.tau + s.t * .15, r * .62 * b ** .5; s.ball(x + math.cos(g) * q, y + math.sin(g) * q, r * .07, (255, 130, 115), glow=0)


def o_dna(s, x, y, r):
    st = r * .62; n = int(s.H / st) + 3
    for j in range(-1, n):
        for k in range(1):
            yy = j * st; g = yy / (r * 1.7) * math.pi - s.t * .9; a, b = x + math.cos(g) * r, x - math.cos(g) * r; m = (a + b) / 2; c = [(RED, GREEN), (GOLD, BLUE)][j % 2]
            s.line([(a, yy), (m, yy)], c[0], r * .13, .9); s.line([(m, yy), (b, yy)], c[1], r * .13, .9)
    q = sorted([(math.sin(i * r * .16 / (r * 1.7) * math.pi - s.t * .9 + o), i, o) for i in range(int(s.H / (r * .16)) + 1) for o in (0, math.pi)])
    for z, i, o in q:
        yy = i * r * .16; g = yy / (r * 1.7) * math.pi - s.t * .9 + o; s.ball(x + math.cos(g) * r, yy, r * (.15 + .04 * z), CYAN if o else VIOLET, glow=0)


def o_water(s, x, y, r):
    sc.h2o(s, x, y - r * .2, r * .62, math.pi / 2 + .1 * math.sin(s.t * 3))


def o_atom(s, x, y, r):
    for (k, a) in ((1.0, .55), (.72, .5), (.45, .6)):
        s.glow(x, y, r * k * 1.15, CYAN, a * .55)
    for (a, b, c_, d) in sc.rnds(s, 900, 4):
        g = a * math.tau + s.t * (.3 + c_); q = r * min(1.1, abs(random.Random(int(b * 1e6)).gauss(.45, .28))); s.c.drawCircle(x + math.cos(g) * q, y + math.sin(g) * q, 1.4 + r * .006 * d, skia.Paint(AntiAlias=True, Color=col(mix(CYAN, WHITE, d), .25 + .45 * d)))
    s.glow(x, y, max(8, r * .05), GOLD, 1)


def o_nucleus(n):
    def f(s, x, y, r):
        s.glow(x, y, r * 1.8, GOLD, .5); k = r / (n ** .42)
        for i, (a, b, c_, d) in enumerate(sorted(sc.rnds(s, n, 6), key=lambda q: -q[1])):
            g, q = a * math.tau, (r - k) * b ** .5; s.ball(x + math.cos(g) * q + math.sin(s.t * 17 + i) * k * .06, y + math.sin(g) * q + math.cos(s.t * 15 + i * 2) * k * .06, k, RED if i % 5 < 2 else (120, 150, 255), glow=0)
    return f


def o_proton(s, x, y, r):
    s.glow(x, y, r * 1.5, RED, .45); s.c.drawCircle(x, y, r, skia.Paint(AntiAlias=True, Color=col((255, 120, 100), .16))); s.c.drawCircle(x, y, r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=max(2, r * .02), Color=col((255, 170, 150), .8)))
    Q = [(x + math.cos(s.t * 2.6 + i * 2.1 + math.sin(s.t * 3 + i)) * r * .48, y + math.sin(s.t * 2.9 + i * 2.1) * r * .48) for i in range(3)]
    for i in range(3):
        a, b = Q[i], Q[(i + 1) % 3]; L = [(a[0] + (b[0] - a[0]) * k / 24 + math.sin(k * 1.6 - s.t * 18) * r * .06 * math.sin(math.pi * k / 24), a[1] + (b[1] - a[1]) * k / 24 + math.cos(k * 1.6 - s.t * 18) * r * .06 * math.sin(math.pi * k / 24)) for k in range(25)]; s.line(L, GOLD, max(2, r * .025), .9, .6)
    for q, c in zip(Q, (RED, GREEN, BLUE)):
        s.ball(*q, max(5, r * .10), c, glow=.9)


def o_planck(s, x, y, r):
    s.glow(x, y, r * 1.6, VIOLET, .8); s.glow(x, y, r * .6, WHITE, 1)
    for i in range(5):
        s.line([(x + math.cos(k / 60 * math.tau) * r * (.55 + .4 * math.sin(k / 60 * math.tau * (3 + i) + s.t * (3 + i))), y + math.sin(k / 60 * math.tau) * r * (.55 + .4 * math.sin(k / 60 * math.tau * (3 + i) + s.t * (3 + i)))) for k in range(61)], mix(CYAN, PINK, i / 4), 4, .8, .7)


def o_door(s, x, y, r):
    s.rect(x - r * .48, y - r, r * .96, 2 * r, (150, 98, 62), 1, 6, (98, 60, 38))
    for j in (-.8, .1):
        s.rect(x - r * .34, y + j * r, r * .68, r * .72, (120, 76, 46), 1, 5)
    s.ball(x + r * .36, y + r * .02, r * .045, (240, 205, 110), glow=0)


def o_group(s, x, y, r):
    for i, (a, b, c_, d) in enumerate(sc.rnds(s, 34, 12)):
        X, Y = x + (a * 2 - 1) * r, y + (b * 2 - 1) * r * .6; k = r * (.012 + .02 * c_); s.glow(X, Y, max(12, k * 4), mix(BLUE, (255, 220, 180), d), .8); s.ball(X, Y, max(2, k * .5), WHITE, glow=0)
    sc._gal(s, x - r * .13, y + r * .05, max(16, r * .10), s.t * .1, -.4, BLUE, (140, 190, 255), 1, 260); sc._gal(s, x + r * .15, y - r * .06, max(18, r * .13), 1, .5, VIOLET, (255, 200, 220), 2, 300)


G = True  # stands on the ground
OBJ = [(2.05, "door", o_door, G), (6.8, "house", o_house, G), (15, "tree", o_tree, G), (111, "Moon rocket", o_rocket, G), (828, "Burj Khalifa", o_tower, G), (8849, "Mount Everest", o_mountain, G),
       (3.474e6, "Moon", o_planet("moon"), 0), (1.2742e7, "Earth", o_planet("earth"), 0), (1.4e8, "Jupiter", o_planet("jupiter"), 0), (3.844e8, "Earth to Moon", o_earthmoon, 0), (1.39e9, "Sun", o_star((255, 120, 25), (255, 228, 130)), 0),
       (2 * AU, "Earth's orbit", o_orbits((.39, .72, 1), ((190, 180, 170), (240, 210, 140), (90, 160, 255))), 0), (1.1e12, "Betelgeuse", o_star((235, 60, 20), (255, 170, 80)), 0),
       (60 * AU, "Neptune's orbit", o_orbits((.17, .32, .64, 1), ((230, 180, 130), (240, 215, 150), (160, 230, 235), (80, 120, 255))), 0), (172 * AU, "Voyager 1", o_voyager, 0), (1.2e16, "Oort cloud", o_oort, 0),
       (4.24 * LY, "Proxima Centauri", o_pair((255, 215, 110), (255, 90, 60), .07), 0), (200 * LY, "Our radio bubble", o_bubble, 0), (1e5 * LY, "Milky Way", o_galaxy, 0), (2.5e6 * LY, "Andromeda", o_two, 0),
       (1e7 * LY, "Local Group", o_group, 0), (5.2e8 * LY, "Laniakea", o_laniakea, 0), (6e9 * LY, "Cosmic web", o_web, 0), (9.3e10 * LY, "Observable universe", o_universe, 0),
       (.11, "grapefruit", o_fruit, 0), (.018, "coin", o_coin, 0), (.003, "ant", o_ant, 0), (4.2e-4, "tardigrade", o_tardi, 0), (1e-4, "human hair", o_hair, 0), (7.5e-6, "red blood cell", o_rbc, 0), (2e-6, "bacterium", o_bact, 0), (1e-7, "virus", o_virus, 0),
       (2e-9, "DNA", o_dna, 0), (2.8e-10, "water molecule", o_water, 0), (1e-10, "atom", o_atom, 0), (1.4e-14, "gold nucleus", o_nucleus(110), 0), (1.7e-15, "proton", o_proton, 0), (1.616e-35, "Planck length", o_planck, 0)]


def draw(s, n, hud=True, egg=False, person_x=.20, tall=.60):
    W, H = s.W, s.H
    # background: sky -> space, a warm micro world, then the quantum dark
    if -13 < n < 15:
        k = ease((n - 9) / 6) if n > 0 else 0; k2 = ease(-n / 7)
        sc.backdrop(s, stars=k) if k > 0 else sc.lab(s, (.05, .25, .5))
        p = skia.Paint(); a = (1 - k) * (1 - k2); p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, 0), skia.Point(0, H)], [col((18, 58, 140), a), col((72, 142, 214), a), col((206, 226, 240), a)], [0, .55, 1])); s.c.drawRect(skia.Rect.MakeWH(W, H), p)
    elif n >= 15:
        sc.backdrop(s, stars=1 if n < 58 else .35)
    else:
        d = -n; tint = (.40, .12, .16) if d < 21 else ((.05, .30, .45) if d < 36 else ((.22, .10, .50) if d < 66 else (.10, .06, .30))); sc.lab(s, tint)
    ph = H * tall; base = H * (.80 if tall < .7 else .96); mid = base - ph / 2; px = W * person_x
    v = lambda m: ph * 2 ** (math.log2(m / 1.7) - n)
    if -3 < n < 15:
        g = 1 - ease((n - 11) / 4); s.rect(0, base, W, H - base, (52, 104, 66), g * (1 - ease(-n / 3)), 0, (14, 34, 30))
    # travelling dust gives the feeling of moving through scale, also where there is nothing to see
    R = random.Random(5); vp = (px, mid)
    for i in range(230):
        a, z = R.random() * math.tau, ((R.random() * 3 - n * 1.15 + s.t * .10 * (1 if n < 0 else -1)) % 3) / 3; q = (2 ** (z * 5.2) - 1) / 36 * W * .95
        s.c.drawCircle(vp[0] + math.cos(a) * q, vp[1] + math.sin(a) * q * .62, 1 + 4.6 * z, skia.Paint(AntiAlias=True, Color=col(mix(CYAN, WHITE, R.random()), .55 * z * (1 - z) * 4 * (.5 if -3 < n < 13 else 1))))
    if -66.5 < n < -52:  # inside the quark: a bare point of energy, no size at all
        X, Y = W * .60, mid; k = ease((-n - 52) / 2); s.glow(X, Y, H * (.34 + .03 * math.sin(s.t * 2.2)), VIOLET, .55 * k); s.glow(X, Y, H * .10, WHITE, 1 * k)
        for i in range(7):
            q = (i / 7 + s.t * .16) % 1; s.c.drawCircle(X, Y, H * .46 * q, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4, Color=col(mix(CYAN, PINK, q), .7 * k * (1 - q))))
        for i in range(26):
            g = i * 2.4 + s.t * (.5 + i % 4 * .2); q = H * (.10 + .30 * ((i * 37) % 26) / 26); s.glow(X + math.cos(g) * q, Y + math.sin(g) * q * .7, 20, GOLD if i % 2 else CYAN, .8 * k)
    if -46.5 < n < -35.5 or 45 < n < 52:  # the great emptiness: faint light far away at the centre, streaks rushing past
        X, Y = W * .60, mid; s.glow(X, Y, H * .30, BLUE if n > 0 else CYAN, .30); s.glow(X, Y, 22, WHITE, .9)
        for (a, b, c_, d) in sc.rnds(s, 70, 31):
            g = a * math.tau; q = ((b + s.t * .22) % 1) ** 2 * W * .62; L = q * .16; s.line([(X + math.cos(g) * q, Y + math.sin(g) * q * .62), (X + math.cos(g) * (q + L), Y + math.sin(g) * (q + L) * .62)], mix(CYAN, WHITE, d), 1.5 + 3 * q / W, .15 + .75 * min(1, q / W * 2))
    if n < -66:  # deeper: space itself starts to boil
        dp = min(1, (-n - 64) / 48)
        for i, (a, b, c_, d) in enumerate(sc.rnds(s, 46, 41)):
            q = (s.t * (.16 + .2 * c_) + d) % 1; al = math.sin(math.pi * q) * (.35 + .65 * dp); X, Y = W * (.30 + .68 * a), H * (.06 + .72 * b); r0 = H * (.02 + .085 * c_) * (.4 + q)
            s.glow(X, Y, r0 * 1.7, mix(VIOLET, CYAN, d), .30 * al); s.c.drawCircle(X, Y, r0, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3, Color=col(mix(PINK, CYAN, d), .8 * al)))
    if n < -66:  # beyond every experiment: a restless grid
        for j in range(11):
            s.line([(X, H * (j + .5) / 11 + math.sin(X * .011 + s.t * (1 + j % 3) + j * 2) * 16 + math.sin(X * .031 - s.t * 2.3 + j) * 9 * min(3, (-n - 60) / 20)) for X in range(0, W + 24, 24)], mix(VIOLET, CYAN, j / 10), 3, .38, .5)
    if 12.5 < n < 20.7:  # the curve of the Earth, the edge of space, jets and the space station
        a = ease((n - 13.2) / 1.6) * (1 - ease((n - 20.0) / .7)); Rp = v(6.371e6); km = v(1000.0); cx = W * .5
        for k, w, c in ((1 + 90 * km / Rp, 1, (40, 110, 230)), (1 + 35 * km / Rp, 1, (90, 170, 255)), (1, 1, (34, 92, 150))):
            pt = skia.Paint(AntiAlias=True, Color=col(c, a * (.35 if k > 1 else 1))); s.c.drawCircle(cx, base + Rp, Rp * k, pt)
        if n > 14:
            for i, (b1, b2, b3, b4) in enumerate(sc.rnds(s, 40, 21)):
                X = b1 * W; Y = base + Rp - math.sqrt(max(0, Rp * Rp - (X - cx) ** 2)) + b2 * (H - base) + 8; s.c.drawOval(skia.Rect.MakeLTRB(X - 130 * b3 - 30, Y - 8, X + 130 * b3 + 30, Y + 10), skia.Paint(AntiAlias=True, Color=col(WHITE, .35 * a), MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 7)))
        yk = base - 100 * km
        if 14.6 < n < 19:
            s.line([(W * .36, yk), (W * .93, yk)], GOLD, 4, .8 * a, .5); text(s, "EDGE OF SPACE  100 KM", W * .37, yk - 18, 32, GOLD, a)
        yi = base - 420 * km
        if 17.2 < n < 20.3:
            X = W * (.42 + .06 * (s.t % 9)); k = 26; s.glow(X, yi, 70, WHITE, .5 * a)
            s.rect(X - k * .7, yi - 6, k * 1.4, 12, (235, 238, 245), a, 4)
            for sg in (-1, 1):
                s.rect(X + sg * k * 1.7 - k * .8, yi - 19, k * 1.6, 38, (70, 110, 210), a, 2)
            text(s, "SPACE STATION", min(X + 80, W * .72), yi + 10, 30, WHITE, a)
    if 11.8 < n < 14.4:
        for i in range(3):
            X = ((s.t * .045 + i * .37) % 1.1) * W; Y = base - v(11000 + i * 500); s.line([(X - 230, Y), (X - 18, Y)], WHITE, 4, .5); s.line([(X - 20, Y), (X + 14, Y)], WHITE, 7); s.line([(X - 12, Y + 11), (X, Y), (X - 12, Y - 11)], WHITE, 4)
    if 57 < n < 69.5:  # single stars run together into a glow
        k = ease((n - 57) / 9) * (1 - ease((n - 68) / 1.4)); Rr = random.Random(77)
        for i in range(int(200 + 1300 * k)):
            X, Y, b = Rr.random() * W, H * .46 + Rr.gauss(0, .30 - .16 * k) * H, Rr.random(); s.c.drawCircle(X, Y, 1 + 1.8 * b, skia.Paint(AntiAlias=True, Color=col(mix((255, 220, 180), (170, 205, 255), b), .75 * k * (.4 + .6 * b))))
        s.c.save(); s.c.translate(W * .5, H * .46); s.c.scale(1, .22); s.glow(0, 0, W * .6, (200, 190, 255), .22 * k); s.c.restore()
    objs = [o for o in OBJ if not (egg and o[1] == "human hair")] + ([(1.2e-4, "human egg cell", o_egg, 0)] if egg else [])
    vis, left = [], px + ph * .24
    for m, name, fn, ground in objs:
        d = v(m)
        if 9 < d < H * 7:
            vis.append((d, m, name, fn, ground))
    pair = next((q for q in vis if q[2] in ("Earth to Moon", "Proxima Centauri", "Andromeda", "Local Group", "Voyager 1", "Neptune's orbit", "Earth's orbit") and .45 < q[0] / ph < 2.2 and not (q[2] == "Earth to Moon" and n < 27.5) and not (q[2] == "Voyager 1" and n < 43.5) and not (q[2] == "Local Group" and n < 75)), None)
    vis = [q for q in vis if not (pair and (q[0] < pair[0] or (q[0] > pair[0] and pair[2] in ("Earth to Moon", "Andromeda", "Voyager 1")))) and not (q[2] in ("coin", "grapefruit") and n > -.7) and not (q[2] in ("house", "tree") and n < .7) and not (q[2] == "water molecule" and n < -33.4) and not (q[2] == "atom" and n > -33.5)
           and not (q[2] in ("Moon", "Earth") and n < 20.4) and not (q[2] == "door" and n > .7) and not (q[2] == "human hair" and n > -12.8) and not (q[2] == "Voyager 1" and n < 43.5)
           and not (q[2] == "Local Group" and n < 75) and not (q[2] == "Earth to Moon" and n < 27.5)]
    vis.sort(key=lambda q: -q[0]); main = min(vis, key=lambda q: abs(math.log2(q[0] / (ph * .85)))) if vis else None
    for d, m, name, fn, ground in vis:
        a = min(1, (d - 9) / 26) * (1 - ease((d / H - 1.15) / 1.5)) * ease((d / ph - .02) / .10)
        if a <= .01:
            continue
        x = left + W * .02 + d / 2 * (1.12 if ground or name in ("Mount Everest",) else 1); y = base - d / 2 if ground else mid - (d - ph) * .0
        if name == "Mount Everest":
            x = left + d * .62
        if a < .995:
            s.c.saveLayerAlpha(skia.Rect.MakeWH(W, H), int(255 * a))
        fn(s, x, y, d / 2)
        if a < .995:
            s.c.restore()
    if n > 14 or n < -3:
        s.glow(px, mid, ph * .75, CYAN, .13)
    person(s, px, base, ph)
    s.main = main
    if hud:
        draw_hud(s, n)


def draw_hud(s, n):
    """Counter, size and the name of the thing beside you, all in one corner, away from the captions."""
    W, H, main, ph = s.W, s.H, s.main, s.H * .60
    nm = main[2].upper() if main and .16 < main[0] / ph < 2.6 and abs(n) >= .5 else ""
    t = f"DOUBLING {round(n)}" if n > .5 else (f"HALVING {round(-n)}" if n < -.5 else "YOU"); s.rect(W - 640, 44, 596, 142 + (62 if nm else 0), (6, 10, 28), .62, 18)
    if nm:
        text(s, nm, W - 76, 218, 38, CYAN, 1, True)
    text(s, t, W - 76, 104, 54, GOLD if n >= -.5 else PINK, 1, True); L = size_label(1.7 * 2 ** round(n))
    if isinstance(L, tuple):
        text(s, L[2], W - 76, 160, 38, WHITE, 1, True); text(s, L[1], W - 122, 142, 26, WHITE, 1, True); text(s, L[0], W - 122 - font(26).measureText(L[1]) - 4, 160, 38, WHITE, 1, True)
    else:
        text(s, L, W - 76, 160, 38, WHITE, 1, True)
    x, y0, y1 = 58, H * .10, H * .86; Y = lambda q: y1 - (q + 117) / 206 * (y1 - y0)  # the whole ladder, with your place on it
    s.line([(x, y0), (x, y1)], WHITE, 4, .35); s.line([(x, Y(0)), (x, Y(n))], GOLD if n >= 0 else PINK, 7, 1, .6)
    for q in (89, 0, -117):
        s.line([(x - 12, Y(q)), (x + 12, Y(q))], WHITE, 4, .8)
    s.ball(x, Y(n), 13, CYAN, glow=1)
