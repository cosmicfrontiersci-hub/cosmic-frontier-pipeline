"""Animated science scenes, drawn in code (Skia): atoms, orbits, black holes, waves, molecules ... never text.
Used whenever no real footage clearly shows what the narrator is saying, so every shot is a moving picture of the actual science.

  render(path, {"type": "atom", "mode": "..."}, seconds, W, H, seed)   -> silent H.264 clip
  pick(text)                                                        -> scene for a sentence by keywords (when the LLM gives none)
  python3 scripts/scenes.py sheet out.jpg [W H]                     -> one frame of every scene, for checking
"""
import math, random, re, subprocess, sys
import numpy as np
import skia

NAVY, CYAN, GOLD, WHITE = (6, 10, 28), (0, 229, 255), (255, 158, 0), (255, 255, 255)
RED, BLUE, GREEN, VIOLET, PINK = (255, 84, 72), (70, 130, 255), (90, 230, 150), (165, 110, 255), (255, 110, 190)
FPS = 30
TAU = math.tau

# type -> modes (first = default). The LLM may only choose from this menu.
MENU = {
    "atom": ["steady"], "gas": ["cold", "hot", "pressure"], "wave": ["light", "sound", "gravity"], "orbit": ["steady", "drift_away", "fall_in"],
    "blackhole": ["still", "infall"], "spacetime": ["steady"], "scale": ["zoom_out", "zoom_in"], "impact": ["asteroid", "particles", "merge"],
    "water": ["liquid", "ice", "steam", "microwave"], "charge": ["spark", "attract", "repel"], "spin": ["pull_in", "steady"], "prism": ["split"],
    "doubleslit": ["steady"], "clocks": ["different"], "fall": ["steady"], "star": ["burn", "explode", "pulsar", "neutron"], "neurons": ["steady"],
    "heat": ["flow"], "expansion": ["bang", "stretch"], "magnet": ["steady"], "stream": ["through"], "entangled": ["pair"],
    "planet": ["earth", "mars", "jupiter", "saturn", "moon", "ice", "venus"], "bubbles": ["steady"], "touch": ["repel"], "tunnel": ["steady"],
    "crystal": ["steady"], "galaxy": ["spiral", "collide"], "comet": ["steady"], "laser": ["moon"], "vacuum": ["steady"], "scatter": ["blue", "red"],
    "bond": ["join", "break"], "decay": ["steady"],
    "solar": ["planets", "helix"], "turning": ["earth"], "sunpath": ["steady"], "pendulum": ["steady"], "train": ["steady"],
}
GUIDE = ("atom (electrons around a nucleus); gas (molecules flying: cold, hot, pressure); wave (light, sound, gravity); orbit (a moon or planet circling: steady, "
         "drift_away, fall_in); blackhole (still, infall = an object stretched as it falls in); spacetime (mass bending a grid); scale (zoom_out or zoom_in between tiny and "
         "enormous); impact (asteroid hits a planet, particles collide, merge = two stars merge); water (molecules: liquid, ice, steam, microwave); charge (static "
         "electricity: spark, attract, repel); spin (pull_in = spins faster as arms come in, steady); prism (white light splits to colours); doubleslit (particles build "
         "stripes); clocks (two clocks tick at different rates, time dilation); fall (object falls, gravity, air drag); star (burn, explode, pulsar, neutron); neurons (brain "
         "signals); heat (heat flows hot to cold); expansion (bang, stretch = universe expands); magnet (field lines); stream (neutrinos or rays passing through matter); "
         "entangled (two linked particles); planet (earth, mars, jupiter, saturn, moon, ice, venus); bubbles (gas rising in liquid, boiling, fizz); touch (electron clouds "
         "repel, nothing really touches); tunnel (quantum tunnelling through a wall); crystal (solid lattice vibrating); galaxy (spiral, collide); comet (tail blown by "
         "sunlight); laser (beam bounced off the Moon, measuring distance); vacuum (empty space flickering, two plates pushed together); scatter (sunlight scattered by air: "
         "blue, red). Use scale ONLY when the sentence compares sizes, spin ONLY when something rotates, vacuum ONLY for empty space; bond (molecules join or break: glue, soap, chemistry); decay (radioactive atom shoots out a particle); solar (planets = planets circling the Sun, helix = the Sun flies on and the planets wind around its path); "
         "turning (the Earth spinning with a person marked on it); sunpath (the Sun circling the Milky Way); pendulum (a swinging pendulum whose plane turns); train (relative motion: a passenger in a moving train)")

KEYS = [  # (pattern, type, mode): first match wins
    (r"spaghett|stretch.*black hole|fall.*(into|in) a black hole|tidal", "blackhole", "infall"), (r"black hole|event horizon", "blackhole", "still"),
    (r"laser", "laser", "moon"), (r"neutrino|muon|cosmic ray|pass(es|ing)? through", "stream", "through"),
    (r"entangl", "entangled", "pair"), (r"double.?slit|interference", "doubleslit", "steady"), (r"tunnel", "tunnel", "steady"),
    (r"casimir|vacuum|empty space|nothingness", "vacuum", "steady"), (r"clock|time (slows|runs|dilat)|slower time|age(s)? slower|relativity|gps", "clocks", "different"),
    (r"spacetime|space-time|curv|bends? space", "spacetime", "steady"), (r"pulsar|metronome|lighthouse", "star", "pulsar"), (r"neutron star", "star", "neutron"),
    (r"supernova|star.*(explod|died|dies)|explod.*star", "star", "explode"), (r"big bang", "expansion", "bang"), (r"expand|universe", "expansion", "stretch"),
    (r"andromeda|galax.*(collid|merge)", "galaxy", "collide"), (r"galax|milky way", "galaxy", "spiral"), (r"comet", "comet", "steady"),
    (r"planck|smallest (distance|length)|physics breaks", "atom", "steady"), (r"asteroid|impact|crater|dinosaur|meteor", "impact", "asteroid"), (r"collid|smash", "impact", "particles"),
    (r"saturn", "planet", "saturn"), (r"jupiter", "planet", "jupiter"), (r"\bmars\b", "planet", "mars"), (r"venus", "planet", "venus"),
    (r"moon.*(away|drift|reced|farther)", "orbit", "drift_away"), (r"pendulum", "pendulum", "steady"), (r"around the galaxy|center of the (galaxy|milky way)", "sunpath", "steady"), (r"around the sun|solar system|\bplanets\b", "solar", "planets"),
    (r"\btrain\b|compared to|passenger", "train", "steady"), (r"earth (turns|spins|is spinning|rotates)|equator|turning (of the )?(earth|world)", "turning", "earth"), (r"orbit|circl", "orbit", "steady"), (r"\bmoon\b|lunar", "planet", "moon"),
    (r"sky|sunset|scatter", "scatter", "blue"), (r"prism|rainbow|colou?rs? of light|spectrum|mirror", "prism", "split"),
    (r"\bsun\b|\bstars?\b|solar", "star", "burn"),
    (r"skater|spin|angular momentum|rotat", "spin", "pull_in"), (r"static|spark|lightning|shock", "charge", "spark"), (r"magnet", "magnet", "steady"),
    (r"radioact|geiger|decay|half-life", "decay", "steady"), (r"never touch|touch|repel|repuls", "touch", "repel"), (r"electric|charge", "charge", "attract"),
    (r"brain|nerve|neuron|tickle|sens(e|ation)", "neurons", "steady"), (r"microwave", "water", "microwave"), (r"steam|evaporat|vapou?r", "water", "steam"),
    (r"\bice\b|freez|frozen|snow", "water", "ice"), (r"boil|bubble|fizz|soda|carbonat", "bubbles", "steady"), (r"pressure|cooker|popcorn|kernel", "gas", "pressure"),
    (r"heat|hot|warm|cold|temperature|metal|spoon", "heat", "flow"), (r"glue|bond|soap|grease|chemical|react|stick|onion|yeast|bread|enzyme", "bond", "join"),
    (r"glass|crystal|solid|diamond|salt|steel", "crystal", "steady"), (r"water|liquid|droplet", "water", "liquid"),
    (r"sound|silent|silence|hear|hum\b|music|vibrat", "wave", "sound"), (r"gravitational wave", "wave", "gravity"), (r"fall|drop|gravity|penny", "fall", "steady"),
    (r"light|photon|flashlight|radio|laser", "wave", "light"), (r"gas|air\b|molecule|smell", "gas", "hot"), (r"\bearth\b|planet", "planet", "earth"),
    (r"planck|tiny|small|size|scale|bigger|billion|million|huge|sand", "scale", "zoom_out"), (r"atom|electron|proton|nucleus|quantum|particle|matter", "atom", "steady"),
]


# scenes that honestly illustrate the same subject: used for variety instead of unrelated filler
RELATED = {"solar": ["solar:helix", "solar:planets", "star:burn", "planet:earth"], "turning": ["planet:earth", "solar:planets"], "sunpath": ["galaxy:spiral", "solar:helix"], "pendulum": ["turning:earth", "fall:steady"],
           "train": ["clocks:different", "solar:helix"], "spin": ["turning:earth", "spin:pull_in", "solar:planets"], "clocks": ["stream:through", "spacetime:steady", "laser:moon"], "stream": ["clocks:different", "atom:steady", "star:burn"],
           "blackhole": ["blackhole:still", "blackhole:infall", "spacetime:steady", "galaxy:spiral"], "spacetime": ["orbit:steady", "clocks:different", "blackhole:still"],
           "charge": ["charge:spark", "charge:attract", "charge:repel", "atom:steady"], "touch": ["atom:steady", "charge:repel", "crystal:steady"], "star": ["star:burn", "solar:planets", "gas:hot"],
           "water": ["bond:join", "bubbles:steady", "atom:steady"], "gas": ["gas:hot", "heat:flow", "water:steam"], "heat": ["gas:hot", "crystal:steady", "gas:cold"],
           "wave": ["wave:light", "atom:steady"], "prism": ["wave:light", "scatter:blue"], "scatter": ["wave:light", "prism:split", "planet:earth"], "orbit": ["solar:planets", "spacetime:steady", "planet:earth", "turning:earth"],
           "planet": ["solar:planets", "orbit:steady"], "impact": ["orbit:fall_in", "planet:earth", "comet:steady"], "vacuum": ["wave:light", "atom:steady", "doubleslit:steady"], "atom": ["touch:repel", "wave:light", "crystal:steady"],
           "doubleslit": ["wave:light", "atom:steady"], "tunnel": ["atom:steady", "star:burn", "doubleslit:steady"], "entangled": ["wave:light", "doubleslit:steady", "atom:steady"], "bond": ["bond:join", "bond:break", "crystal:steady", "atom:steady"],
           "bubbles": ["gas:pressure", "water:liquid", "gas:hot"], "crystal": ["atom:steady", "bond:join", "gas:cold"], "neurons": ["charge:attract", "touch:repel"], "expansion": ["galaxy:spiral", "expansion:stretch", "wave:light"],
           "galaxy": ["galaxy:collide", "expansion:stretch", "star:burn"], "comet": ["star:burn", "orbit:steady"], "laser": ["orbit:drift_away", "planet:moon", "wave:light"], "magnet": ["charge:attract", "atom:steady"],
           "decay": ["atom:steady", "stream:through"], "scale": ["scale:zoom_in", "solar:planets", "galaxy:spiral"], "fall": ["spacetime:steady", "gas:cold", "planet:earth"]}


def related(sc):
    return [clean(x) for x in RELATED.get((sc or {}).get("type"), [])]


def pick(text, avoid=()):
    for rx, t, m in KEYS:
        if t not in avoid and re.search(rx, text, re.I):
            return {"type": t, "mode": m}
    return None


def clean(sc):
    """A scene the LLM proposed, checked against the menu (None if it is not on it)."""
    if isinstance(sc, str):
        parts = re.split(r"[:/ (]+", sc.strip(" )").lower(), maxsplit=1)
        sc = {"type": parts[0], "mode": parts[1].strip(" )") if len(parts) > 1 else ""}
    if not isinstance(sc, dict) or str(sc.get("type", "")).lower() not in MENU:
        return None
    t = str(sc["type"]).lower()
    m = str(sc.get("mode") or "").lower()
    return {"type": t, "mode": m if m in MENU[t] else MENU[t][0]}


# ---------- drawing helpers ----------
def col(c, a=1.0):
    return skia.Color(int(c[0]), int(c[1]), int(c[2]), int(max(0, min(1, a)) * 255))


def mix(a, b, k):
    k = max(0, min(1, k))
    return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


class S:
    """Canvas with a subject centre that stays above the captions."""
    def __init__(s, c, W, H, t, dur, rnd, seed):
        s.c, s.W, s.H, s.t, s.dur, s.r, s.seed = c, W, H, t, dur, rnd, seed
        s.p = t / dur
        s.v = H > W
        s.u = W if s.v else H * 0.92
        s.x, s.y = W / 2, H * (0.36 if s.v else 0.44)

    def glow(s, x, y, r, c, a=0.8):
        p = skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kPlus)
        p.setShader(skia.GradientShader.MakeRadial(skia.Point(x, y), max(r, 1), [col(c, a), col(c, a * 0.28), col(c, 0)], [0, 0.4, 1]))
        s.c.drawCircle(x, y, r, p)

    def ball(s, x, y, r, c, light=(-0.4, -0.45), glow=0.35):
        if glow:
            s.glow(x, y, r * 2.4, c, glow)
        p = skia.Paint(AntiAlias=True)
        p.setShader(skia.GradientShader.MakeTwoPointConical(
            skia.Point(x + light[0] * r, y + light[1] * r), r * 0.05, skia.Point(x, y), max(r, 0.5),
            [col(mix(c, WHITE, 0.75)), col(c), col(mix(c, (4, 6, 18), 0.72))], [0, 0.45, 1]))
        s.c.drawCircle(x, y, r, p)

    def line(s, pts, c, w, a=1.0, glow=0.0, close=False):
        path = skia.Path()
        path.moveTo(*pts[0])
        for q in pts[1:]:
            path.lineTo(*q)
        if close:
            path.close()
        if glow:
            s.c.drawPath(path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=w * 3.2, Color=col(c, a * glow), StrokeJoin=skia.Paint.kRound_Join,
                                          BlendMode=skia.BlendMode.kPlus, MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, w * 2)))
        s.c.drawPath(path, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=w, Color=col(c, a), StrokeCap=skia.Paint.kRound_Cap,
                                      StrokeJoin=skia.Paint.kRound_Join))

    def rect(s, x, y, w, h, c, a=1.0, r=0, c2=None):
        p = skia.Paint(AntiAlias=True, Color=col(c, a))
        if c2:
            p.setShader(skia.GradientShader.MakeLinear([skia.Point(x, y), skia.Point(x + w, y + h)], [col(c, a), col(c2, a)]))
        s.c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x, y, w, h), r, r), p)

    def shader(s, code, **un):
        s.c.drawImageRect(_shade(code, s.W, s.H, dict(un, t=s.t, cx=s.x / s.W, cy=s.y / s.H, asp=s.W / s.H, u=s.u / s.H)),
                          skia.Rect.MakeWH(s.W, s.H), skia.SamplingOptions(skia.CubicResampler.Mitchell()))


NOISE = """
uniform float2 res; uniform float t; uniform float cx; uniform float cy; uniform float asp; uniform float u;
float h1(float2 p){p=fract(p*float2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float ns(float2 p){float2 i=floor(p),f=fract(p);f=f*f*(3.0-2.0*f);return mix(mix(h1(i),h1(i+float2(1,0)),f.x),mix(h1(i+float2(0,1)),h1(i+float2(1,1)),f.x),f.y);}
float fb(float2 p){float s=0.0,a=0.5;for(int i=0;i<5;i++){s+=a*ns(p);p=p*2.03+float2(17.1,9.2);a*=0.5;}return s;}
float2 uv(float2 q){return float2((q.x/res.x-cx)*asp,q.y/res.y-cy)/u;}
"""
_fx = {}


def _shade(code, W, H, un, k=2.5):
    if code not in _fx:
        _fx[code] = skia.RuntimeEffect.MakeForShader(NOISE + code)
    e = _fx[code]
    w, h = int(W / k), int(H / k)
    names = [("res", (float(w), float(h)))] + [(n, un.pop(n)) for n in ("t", "cx", "cy", "asp", "u")] + sorted(un.items())
    b = skia.RuntimeShaderBuilder(e)
    for n, v in names:
        b.setUniform(n, list(v) if isinstance(v, tuple) else float(v))
    sf = skia.Surface(w, h)
    sf.getCanvas().drawPaint(skia.Paint(Shader=b.makeShader()))
    return sf.makeImageSnapshot()


SPACE = "uniform float3 a; uniform float3 b; uniform float sd; half4 main(float2 q){float2 p=uv(q);float n=fb(p*1.6+sd+t*0.012);float m=fb(p*3.1-sd+n);" \
        "float3 c=float3(0.018,0.03,0.085)+a*pow(n,3.0)*0.9+b*pow(m,4.0)*1.1;return half4(half3(c),1);}"
STAR = "uniform float R; uniform float3 a; uniform float3 b; half4 main(float2 q){float2 p=uv(q);float d=length(p);float3 c=float3(0.015,0.02,0.05);" \
       "float ang=atan(p.y,p.x);float cor=pow(max(0.0,R/max(d,R)),3.2)*(0.75+0.5*fb(float2(ang*3.0,t*0.25)+d*5.0));c+=a*cor*0.95;" \
       "if(d<R){float z=sqrt(R*R-d*d)/R;float2 s=p/R/(0.55+z*0.6);float n=fb(s*4.0+float2(t*0.10,t*0.05));float m=fb(s*9.0-float2(t*0.16,0.0)+n*2.0);" \
       "c=mix(a,b,smoothstep(0.25,0.75,m*0.65+n*0.45))*(0.55+0.65*z)*1.25;}return half4(half3(min(c,1.0)),1);}"
HOLE = "uniform float R; half4 main(float2 q){float2 p=uv(q);float d=length(p);float bend=R*R/max(d*d,0.0004);float2 l=p*(1.0-bend*1.1);" \
       "float n=fb(l*3.0+4.0);float st=step(0.9955,h1(floor(l*150.0)));float3 c=float3(0.02,0.03,0.08)+float3(0.25,0.18,0.5)*pow(n,3.5)+st*0.8;" \
       "float2 e=float2(p.x,p.y*4.6);float ed=length(e);float ang=atan(e.y,e.x);float sw=fb(float2(ang*2.0+t*1.4-ed*9.0,ed*16.0));" \
       "float disk=smoothstep(R*1.35,R*1.7,ed)*smoothstep(R*4.0,R*1.7,ed);float dop=1.0-0.55*p.x/(R*3.0);float3 hot=mix(float3(1.0,0.34,0.05),float3(1.0,0.9,0.7),smoothstep(R*3.4,R*1.5,ed));" \
       "float halo=smoothstep(0.20,0.0,abs(d-R*1.28)/R)*(0.7+0.5*fb(float2(atan(p.y,p.x)*3.0-t,2.0)));c+=hot*halo*1.15*dop;" \
       "if(d<R*1.12)c*=smoothstep(R*1.02,R*1.12,d);float front=step(0.0,p.y)+(1.0-step(R*1.12,d))*0.0;if(p.y>0.0||d>R*1.12)c+=hot*disk*(0.35+1.3*sw)*dop*(front>0.0?1.0:0.8);" \
       "return half4(half3(min(c,1.0)),1);}"
PLANET = "uniform float R; uniform float3 a; uniform float3 b; uniform float3 d3; uniform float kind; uniform float px; uniform float py; half4 main(float2 q){float2 p=uv(q)-float2(px,py);" \
         "float d=length(p);float edge=1.5/(res.y*u);if(d>R*1.25)return half4(0);float3 at=kind<0.5?float3(0.3,0.6,1.0):a;if(d>R){float g=pow(1.0-(d-R)/(R*0.25),3.0)*0.45*(kind==4.0?0.0:1.0);return half4(half3(at*g),g);}" \
         "float z=sqrt(R*R-d*d)/R;float3 n=float3(p/R,z);float lon=atan(n.x,n.z)+t*0.14;float lat=asin(clamp(n.y,-1.0,1.0));float3 c;" \
         "float2 s=float2(lon*1.6,lat*2.2);if(kind<0.5){float l=fb(s*1.7+3.0);c=mix(float3(0.02,0.13,0.42),mix(float3(0.10,0.38,0.14),float3(0.55,0.45,0.25),fb(s*5.0)),smoothstep(0.50,0.54,l));" \
         "c=mix(c,float3(0.95),smoothstep(0.52,0.72,fb(s*2.6+float2(t*0.03,8.0)))*0.9);c=mix(c,float3(0.95),smoothstep(1.15,1.3,abs(lat)));}" \
         "else if(kind<2.0){float y=lat*7.0+fb(s*2.5+t*0.05)*1.3;c=mix(a,b,0.5+0.5*sin(y*2.0));c=mix(c,d3,smoothstep(0.55,0.75,fb(float2(lon*3.0,lat*14.0))));" \
         "if(kind<1.5){float2 g=float2(mod(lon+3.14,6.28)-3.3,(lat-0.35)*1.9);c=mix(c,float3(0.75,0.25,0.12),smoothstep(0.34,0.2,length(g)));}}" \
         "else{float f=fb(s*3.0+7.0);c=mix(a,b,smoothstep(0.3,0.7,f));float cr=fb(s*9.0);c=mix(c,d3,smoothstep(0.52,0.62,cr)*0.7);}" \
         "float li=clamp(dot(n,normalize(float3(-0.55,-0.45,0.7))),0.0,1.0);c*=0.05+1.15*li;c+=at*pow(1.0-z,3.0)*0.5*li*(kind==4.0?0.0:1.0);" \
         "float al=smoothstep(R,R-edge*2.0,d);return half4(half3(min(c,1.0)*al),al);}"
P = {"earth": (0, BLUE, BLUE, BLUE), "jupiter": (1, (214, 170, 120), (245, 226, 196), (168, 104, 66)), "saturn": (1.7, (222, 190, 130), (248, 226, 176), (190, 150, 100)),
     "mars": (3, (178, 78, 40), (222, 128, 78), (110, 44, 26)), "moon": (4, (150, 150, 156), (205, 205, 208), (92, 92, 98)), "ice": (3, (150, 205, 240), (235, 248, 255), (90, 140, 200)),
     "venus": (1.8, (232, 190, 110), (250, 226, 160), (205, 140, 70)), "rock": (3, (120, 96, 80), (170, 142, 120), (62, 48, 42))}


def planet(s, x, y, r, kind):
    k, a, b, d = P[kind]
    f = lambda c: tuple(v / 255 for v in c)
    s.shader(PLANET, R=r / s.u, a=f(a), b=f(b), d3=f(d), kind=k, px=(x - s.x) / s.u, py=(y - s.y) / s.u)


def rings(s, x, y, r, front):
    s.c.save(); s.c.translate(x, y); s.c.rotate(-14); s.c.scale(1, 0.27)
    s.c.clipRect(skia.Rect.MakeLTRB(-9 * r, 0 if front else -9 * r, 9 * r, 9 * r if front else 0), skia.ClipOp.kIntersect, True)
    for i in range(26):
        q = 1.32 + i * 0.038
        a = 0.0 if 15 <= i <= 16 else 0.35 + 0.5 * abs(math.sin(i * 1.7))
        s.c.drawCircle(0, 0, r * q, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=r * 0.040, Color=col(mix((200, 165, 115), (250, 235, 205), (i * 0.37) % 1), a)))
    s.c.restore()


def backdrop(s, a=None, b=None, stars=1.0):
    pal = [((0.10, 0.20, 0.75), (0.0, 0.55, 0.75)), ((0.42, 0.12, 0.70), (0.1, 0.35, 0.9)), ((0.0, 0.42, 0.52), (0.15, 0.2, 0.8)), ((0.55, 0.16, 0.36), (0.25, 0.15, 0.7)), ((0.45, 0.26, 0.08), (0.1, 0.25, 0.6))]
    x = pal[s.seed % len(pal)]
    s.shader(SPACE, a=a or x[0], b=b or x[1], sd=float(s.seed % 37))
    r = random.Random(s.seed)
    for _ in range(int(150 * stars)):
        X, Y, R = r.random() * s.W, r.random() * s.H, r.choice([1, 1, 1.5, 2.2])
        s.c.drawCircle(X - s.t * R * 3, Y, R, skia.Paint(AntiAlias=True, Color=col(WHITE, 0.25 + 0.5 * abs(math.sin(s.t * 1.3 + X)))))


def lab(s, tint=(0.0, 0.32, 0.5)):
    """Deep, soft background without stars, for the micro world."""
    s.shader(SPACE, a=tint, b=(0.12, 0.14, 0.5), sd=float(s.seed % 41))


def rnds(s, n, k=0):
    r = random.Random(s.seed * 7 + k)
    return [(r.random(), r.random(), r.random(), r.random()) for _ in range(n)]


# ---------- scenes ----------
def atom(s, m):
    lab(s)
    R = s.u * 0.40 * (0.85 + 0.2 * ease(s.p))
    for (a, b, c_, d) in rnds(s, 300, 1):
        q = R * (0.35 + 0.75 * a ** 0.6); g = b * TAU + s.t * (0.4 + c_)
        s.c.drawCircle(s.x + math.cos(g) * q, s.y + math.sin(g) * q, 1.5 + 2.5 * d, skia.Paint(AntiAlias=True, Color=col(CYAN, 0.10 + 0.25 * d)))
    el = []
    for i in range(4):
        tilt = i * math.pi / 4 + 0.3 + s.t * 0.08
        pts = []
        for k in range(73):
            g = k / 72 * TAU; X, Y = math.cos(g) * R, math.sin(g) * R * 0.30
            pts.append((s.x + X * math.cos(tilt) - Y * math.sin(tilt), s.y + X * math.sin(tilt) + Y * math.cos(tilt)))
        s.line(pts, CYAN, 3, 0.35, 0.3)
        for tr in range(10):
            g = s.t * (2.2 + i * 0.35) + i * 1.7 - tr * 0.06; X, Y = math.cos(g) * R, math.sin(g) * R * 0.30
            q = (s.x + X * math.cos(tilt) - Y * math.sin(tilt), s.y + X * math.sin(tilt) + Y * math.cos(tilt))
            if tr:
                s.glow(*q, 22 - tr, CYAN, 0.3 * (1 - tr / 10))
            else:
                el.append(q)
    nr = R * 0.085
    s.glow(s.x, s.y, nr * 7, GOLD, 0.5)
    for i, (a, b, c_, d) in enumerate(rnds(s, 16, 2)):
        g, q = a * TAU + s.t * 0.5, nr * 1.35 * b ** 0.5
        s.ball(s.x + math.cos(g) * q + math.sin(s.t * 9 + i) * 2, s.y + math.sin(g) * q, nr, RED if i % 2 else (120, 150, 255), glow=0)
    for q in el:
        s.ball(*q, s.u * 0.018, CYAN, glow=0.9)


def _box(s, w=0.78, h=0.70):
    return s.x - s.u * w / 2, s.y - s.u * h / 2, s.u * w, s.u * h


def _bounce(v, span):
    v = v % (2 * span)
    return v if v < span else 2 * span - v


def gas(s, m):
    hot = {"cold": 0.15, "hot": 1.0, "pressure": 0.4 + 0.9 * s.p}[m]
    lab(s, (0.05, 0.25, 0.5) if hot < 0.4 else (0.5, 0.16, 0.05))
    x, y, w, h = _box(s)
    if m == "pressure":
        k = 1 + 0.012 * math.sin(s.t * 34) * s.p; x, y, w, h = s.x - w * k / 2, s.y - h * k / 2, w * k, h * k
    c = mix(CYAN, GOLD, hot)
    s.rect(x - 8, y - 8, w + 16, h + 16, c, 0.05, 40)
    s.c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x - 8, y - 8, w + 16, h + 16), 40, 40), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=7, Color=col(mix(c, WHITE, 0.3), 0.8)))
    r = s.u * 0.024
    for i, (a, b, c_, d) in enumerate(rnds(s, 46)):
        sp = s.u * (0.10 + 0.95 * hot) * (0.6 + 0.8 * d); g = c_ * TAU
        T = s.t if m != "pressure" else s.t * (0.4 + 0.45 * s.p)
        pos = lambda q: (x + r + _bounce(a * 2 * w + math.cos(g) * sp * q, w - 2 * r), y + r + _bounce(b * 2 * h + math.sin(g) * sp * q, h - 2 * r))
        for k in range(1, 6):
            s.glow(*pos(T - k * 0.018), r * 1.2, mix(CYAN, RED, hot), 0.16 * (1 - k / 6) * (0.3 + hot))
        s.ball(*pos(T), r, mix((90, 190, 255), (255, 120, 50), hot * (0.6 + 0.5 * d)), glow=0.3 + 0.3 * hot)


def wave(s, m):
    (backdrop if m != "sound" else lab)(s)
    if m == "sound":
        for i in range(34):
            for j in range(22):
                X0 = (i + 0.5) / 34 * s.W; Y = s.y + (j - 10.5) / 22 * s.u * 0.85
                ph = X0 / s.u * 17 - s.t * 7
                X = X0 + math.sin(ph) * s.u * 0.028; k = 0.5 + 0.5 * math.cos(ph + math.pi)
                s.c.drawCircle(X, Y, 3.5 + 5.5 * k, skia.Paint(AntiAlias=True, Color=col(mix(BLUE, GOLD, k), 0.35 + 0.65 * k)))
        return
    if m == "gravity":
        for i in range(26):
            r = ((i / 26 + s.t * 0.16) % 1)
            s.c.drawOval(skia.Rect.MakeLTRB(s.x - r * s.u * 0.95, s.y - r * s.u * 0.5, s.x + r * s.u * 0.95, s.y + r * s.u * 0.5),
                         skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3 + 5 * (1 - r), Color=col(mix(GOLD, CYAN, r), (1 - r) * 0.8)))
        for k in (0, math.pi):
            g = s.t * (4 + 3 * s.p) + k; s.ball(s.x + math.cos(g) * s.u * 0.07, s.y + math.sin(g) * s.u * 0.035, s.u * 0.035, (190, 210, 255), glow=0.8)
        return
    for j, (c, f) in enumerate(((RED, 7), (GOLD, 9), (GREEN, 11), (CYAN, 13), (VIOLET, 16))):
        y0 = s.y + (j - 2) * s.u * 0.17
        pts = [(X, y0 + math.sin(X / s.u * f * 2.2 - s.t * 9) * s.u * 0.055 * math.sin(math.pi * X / s.W) ** 0.5) for X in range(1, s.W, 7)]
        s.line(pts, c, 7, 0.95, 0.5)
        for k in range(2):
            X = ((s.t * 0.55 + k * 0.5 + j * 0.13) % 1) * s.W
            s.glow(X, y0 + math.sin(X / s.u * f * 2.2 - s.t * 9) * s.u * 0.05, s.u * 0.06, mix(c, WHITE, 0.5), 0.9)


def orbit(s, m):
    backdrop(s)
    k = {"steady": 1, "drift_away": 0.62 + 0.5 * s.p, "fall_in": 1.05 - 0.75 * ease(s.p)}[m]
    R = s.u * 0.44 * k; g = s.t * 1.25 / max(k, 0.4) ** 1.5 + 0.6
    pts = [(s.x + math.cos(a / 90 * TAU) * R, s.y + math.sin(a / 90 * TAU) * R * 0.42) for a in range(91)]
    s.line(pts, CYAN, 3, 0.45, 0.3)
    if m == "drift_away":
        for f in (0.62, 0.75, 0.88):
            if f < k:
                s.line([(s.x + math.cos(a / 90 * TAU) * s.u * 0.4 * f, s.y + math.sin(a / 90 * TAU) * s.u * 0.4 * f * 0.42) for a in range(91)], WHITE, 2, 0.18)
    X, Y = s.x + math.cos(g) * R, s.y + math.sin(g) * R * 0.42
    big = s.u * 0.185; r = s.u * 0.062 * (1 + 0.28 * math.sin(g))
    behind = math.sin(g) < 0
    if behind:
        planet(s, X, Y, r, "moon")
    planet(s, s.x, s.y, big, "earth")
    if not behind:
        planet(s, X, Y, r, "moon")


def blackhole(s, m):
    s.shader(HOLE, R=0.125 * (0.92 + 0.16 * s.p))
    if m == "infall":
        k = ease(s.p * 1.05); d = s.u * (0.46 - 0.36 * k); L = 1 + 7 * k ** 2
        ang = -0.75 + k * 0.5; X, Y = s.x + math.cos(ang) * d, s.y + math.sin(ang) * d
        s.c.save(); s.c.translate(X, Y); s.c.rotate(math.degrees(ang)); s.c.scale(L, 1 / (L ** 0.55))
        s.glow(0, 0, s.u * 0.08, GOLD, 0.5); s.ball(0, 0, s.u * 0.034, (245, 190, 70), glow=0)
        s.c.restore()
        for i, (a, b, c_, e) in enumerate(rnds(s, 26)):
            q = (a + s.t * 0.5) % 1; dd = d * (1 - q)
            s.glow(s.x + math.cos(ang + (b - .5) * 0.10) * dd, s.y + math.sin(ang + (b - .5) * 0.10) * dd, 9, GOLD, 0.7 * k)


def spacetime(s, m):
    backdrop(s, stars=0.6)
    cy = s.y + s.u * 0.05; n = 20; amp = 0.30 * (0.35 + 0.65 * ease(s.p * 1.6))
    def pt(i, j):
        a, b = i / n * 2 - 1, j / n * 2 - 1
        g = s.t * 0.12; X, Y = a * math.cos(g) - b * math.sin(g), a * math.sin(g) + b * math.cos(g)
        z = amp / (0.18 + (X * X + Y * Y) * 2.2) * 0.42; pr = 1 / (1.55 - Y * 0.42)
        return s.x + X * s.u * 0.92 * pr, cy + (Y * 0.40 + z) * s.u * 0.75 * pr
    for i in range(n + 1):
        c = mix(CYAN, VIOLET, abs(i / n - 0.5) * 2)
        s.line([pt(i, j) for j in range(n + 1)], c, 2.6, 0.7, 0.25); s.line([pt(j, i) for j in range(n + 1)], c, 2.6, 0.7, 0.25)
    s.ball(s.x, cy + s.u * amp * 0.42 / 0.18 * 0.75 / 1.55 - s.u * 0.10, s.u * 0.105, GOLD, glow=0.7)
    g = s.t * 1.5; X, Y = math.cos(g) * 0.5, math.sin(g) * 0.5; pr = 1 / (1.55 - Y * 0.42); z = amp / (0.18 + 0.25 * 2.2) * 0.42
    s.ball(s.x + X * s.u * 0.92 * pr, cy + (Y * 0.4 + z) * s.u * 0.75 * pr - s.u * 0.02, s.u * 0.026, (150, 200, 255), glow=0.6)


def scale(s, m):
    backdrop(s)
    p = s.p if m == "zoom_out" else 1 - s.p
    z = p * 5.2
    things = [("dot", 0), ("moon", 1), ("earth", 2), ("jupiter", 3), ("sun", 4), ("red", 5)]
    for name, i in reversed(things):
        r = s.u * 0.30 * 3.4 ** (i - z)
        if r < 1 or r > s.u * 6:
            continue
        off = s.u * 0.30 * 3.4 ** (i - z) * 0.98
        x, y = s.x + (off * 0.9 if i else 0), s.y + (-off * 0.55 if i else 0)
        if i:
            x += s.u * 0.16 * 3.4 ** (i - 1 - z)
        if name == "sun" or name == "red":
            c = (255, 190, 60) if name == "sun" else (255, 92, 40)
            s.glow(x, y, r * 1.7, c, 0.6); s.ball(x, y, r, c, glow=0)
        elif name == "dot":
            s.ball(x, y, r, CYAN, glow=0.6)
        else:
            planet(s, x, y, r, name)


def impact(s, m):
    if m == "asteroid":
        backdrop(s); hit = 0.5; R = s.u * 0.62; px, py = s.x, s.y + s.u * 0.62
        ix, iy = px - R * 0.10, py - R * 0.99
        sh = s.u * 0.012 * max(0, 1 - (s.p - hit) * 5) * (s.p > hit)
        s.c.save(); s.c.translate(math.sin(s.t * 70) * sh, math.cos(s.t * 60) * sh)
        planet(s, px, py, R, "earth")
        if s.p < hit:
            k = (s.p / hit) ** 1.5; X, Y = ix - (1 - k) * s.u * 0.62, iy - (1 - k) * s.u * 0.62
            for q in range(16):
                s.glow(X - q * s.u * 0.022, Y - q * s.u * 0.022, s.u * (0.075 - q * 0.004), mix(GOLD, RED, q / 16), 0.5 * (1 - q / 16) * (0.3 + 0.9 * k))
            planet(s, X, Y, s.u * 0.05, "rock")
        else:
            k = (s.p - hit) / (1 - hit)
            s.glow(ix, iy, s.u * (0.2 + 0.75 * k ** 0.5), GOLD, 1.0 * (1 - k) ** 0.7); s.glow(ix, iy, s.u * (0.12 + 0.2 * k), WHITE, (1 - k))
            for r0 in (0.0, 0.13):
                q = max(0, k - r0)
                s.c.drawOval(skia.Rect.MakeLTRB(ix - q * s.u * 0.6, iy - q * s.u * 0.15, ix + q * s.u * 0.6, iy + q * s.u * 0.15), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=9 * (1 - q) + 1, Color=col((255, 210, 150), (1 - q) * 0.9)))
            for (a, b, c_, d) in rnds(s, 130):
                g = -math.pi / 2 + (a - 0.5) * 2.5; v = s.u * (0.25 + 0.75 * b); X = ix + math.cos(g) * v * k; Y = iy + math.sin(g) * v * k + s.u * 0.42 * k * k
                s.glow(X, Y, 8 + 14 * c_, mix(GOLD, RED, d), 0.9 * (1 - k * 0.7))
        s.c.restore(); return
    (backdrop if m == "merge" else lab)(s)
    hit = 0.42; k = min(1, s.p / hit)
    if s.p < hit:
        for sg in (-1, 1):
            if m == "merge":
                d = s.u * 0.34 * (1 - k ** 2.2) + s.u * 0.03; g = s.t * (2 + 7 * k * k) + (0 if sg > 0 else math.pi); X, Y = s.x + math.cos(g) * d, s.y + math.sin(g) * d * 0.55
                s.ball(X, Y, s.u * 0.06, (170, 205, 255), glow=0.9)
            else:
                X = s.x + sg * (1 - k) * s.u * 0.6; c = CYAN if sg < 0 else PINK
                for q in range(14):
                    s.glow(X + sg * q * s.u * 0.016, s.y, s.u * (0.05 - q * 0.003), c, 0.45 * (1 - q / 14))
                s.ball(X, s.y, s.u * 0.036, c, glow=0.8)
    else:
        k = (s.p - hit) / (1 - hit)
        s.glow(s.x, s.y, s.u * (0.15 + 0.8 * k ** 0.4), mix(WHITE, GOLD if m == "merge" else CYAN, min(1, k * 2)), (1 - k) ** 0.8)
        for (a, b, c_, d) in rnds(s, 90 if m == "particles" else 220):
            g = a * TAU; v = s.u * (0.2 + 0.75 * b) * (1 - (1 - k) ** 2); c = [CYAN, GOLD, PINK, GREEN, VIOLET][int(d * 5) % 5] if m == "particles" else mix((255, 215, 120), GOLD, d)
            if m == "particles":
                cv = (c_ - 0.5) * 2.4
                s.line([(s.x + math.cos(g + cv * q * k / 9) * v * q / 9, s.y + math.sin(g + cv * q * k / 9) * v * q / 9) for q in range(10)], c, 3.5, 0.9 * (1 - k * 0.45), 0.4)
            s.glow(s.x + math.cos(g + (c_ - .5) * 2.4 * k * (m == "particles")) * v, s.y + math.sin(g + (c_ - .5) * 2.4 * k * (m == "particles")) * v, 9 + 12 * c_, c, 1 - 0.6 * k)


def h2o(s, x, y, r, ang, a=1.0):
    for sg in (-1, 1):
        g = ang + sg * 0.912
        s.ball(x + math.cos(g) * r * 0.98, y + math.sin(g) * r * 0.98, r * 0.62, (235, 242, 255), glow=0)
    s.ball(x, y, r, (240, 62, 60), glow=0.18)


def water(s, m):
    lab(s, {"ice": (0.05, 0.4, 0.6), "steam": (0.45, 0.2, 0.1), "microwave": (0.4, 0.15, 0.4)}.get(m, (0.0, 0.25, 0.6)))
    if m == "ice":
        d = s.u * 0.165; nodes = []
        for j in range(-4, 5):
            for i in range(-4, 5):
                for o in (0, 1):
                    nodes.append((s.x + (i + (j % 2) * 0.5) * d * 1.732, s.y + (j * 1.5 + (o - .5)) * d))
        for i, a in enumerate(nodes):
            for b in nodes[i + 1:]:
                if math.dist(a, b) < d * 1.05:
                    s.line([a, b], (150, 225, 255), 4, 0.55)
        for i, (X, Y) in enumerate(nodes):
            if -d < X < s.W + d and -d < Y < s.H + d:
                h2o(s, X + math.sin(s.t * 9 + i) * 3, Y + math.cos(s.t * 8 + i * 2) * 3, s.u * 0.034, i * 2.1 + 0.08 * math.sin(s.t * 6 + i))
        return
    if m == "microwave":
        for q in range(3):
            s.line([(X, s.y + (q - 1) * s.u * 0.32 + math.sin(X / s.u * 13 - s.t * 12) * s.u * 0.05) for X in range(0, s.W, 8)], PINK, 6, 0.6, 0.5)
    n = {"liquid": 48, "steam": 20, "microwave": 24}[m]; sp = {"liquid": 0.05, "steam": 0.42, "microwave": 0.04}[m]
    cols = 6 if s.v else 9
    for i, (a, b, c_, d) in enumerate(rnds(s, n)):
        g = c_ * TAU; r = s.u * (0.040 + 0.012 * d)
        if m == "steam":
            X = _bounce(a * 2 * s.W + math.cos(g) * sp * s.u * s.t, s.W); Y = s.H * 0.72 - ((b * s.H + s.t * sp * s.u) % (s.H * 0.85))
        else:
            X = s.W * ((i % cols) + 0.5 + 0.55 * (a - .5)) / cols + math.sin(s.t * 1.7 + i) * s.u * sp; Y = s.H * ((i // cols) + 0.5 + 0.5 * (b - .5)) / math.ceil(n / cols) + math.cos(s.t * 1.4 + i * 2) * s.u * sp
        rot = {"liquid": s.t * (d - .5) * 3, "steam": s.t * (d - .5) * 7, "microwave": 1.6 * math.sin(s.t * 12 + X / s.u * 6)}[m]
        h2o(s, X, Y, r, g + rot)


def _bolt(s, a, b, k, w=6, c=(190, 235, 255)):
    r = random.Random(int(s.t * 18) * 31 + k); pts = [a]
    for i in range(1, 14):
        q = i / 14; j = s.u * 0.035 * math.sin(math.pi * q)
        pts.append((a[0] + (b[0] - a[0]) * q + r.uniform(-j, j), a[1] + (b[1] - a[1]) * q + r.uniform(-j, j)))
    s.line(pts + [b], c, w, 1, 0.9)


def charge(s, m):
    lab(s, (0.12, 0.2, 0.6)); y1, y2 = s.y - s.u * 0.30, s.y + s.u * 0.30
    if m == "spark":
        s.ball(s.x, y1 - s.u * 0.10, s.u * 0.20, (130, 150, 190), glow=0.2); s.ball(s.x, y2 + s.u * 0.12, s.u * 0.20, (200, 150, 90), glow=0.2)
        for (a, b, c_, d) in rnds(s, 26):
            g = a * TAU; q = s.u * 0.19 * b ** .5; X = s.x + math.cos(g) * q; Y = y1 - s.u * 0.10 + math.sin(g) * q * 0.9 + ease(s.p * 2) * s.u * 0.03
            s.glow(X, Y, 26, CYAN, 0.8); s.rect(X - 9, Y - 2.5, 18, 5, WHITE, 0.95, 2)
        if s.p > 0.3 and math.sin(s.t * 13) > -0.45:
            A, B = (s.x, y1 + s.u * 0.10), (s.x, y2 - s.u * 0.08)
            for k in range(3):
                _bolt(s, A, B, k, 9 if k == 0 else 3)
            s.glow(*A, s.u * 0.2, CYAN, 0.8); s.glow(*B, s.u * 0.25, WHITE, 0.8)
        return
    sep = s.u * (0.33 - 0.17 * ease(s.p) if m == "attract" else 0.15 + 0.18 * ease(s.p))
    q1, q2 = (1, -1) if m == "attract" else (-1, -1)
    A, B = (s.x - sep, s.y), (s.x + sep, s.y)
    for k in range(18):
        g = k / 18 * TAU + 0.17; X, Y = A[0] + math.cos(g) * s.u * 0.07, A[1] + math.sin(g) * s.u * 0.07; pts = [(X, Y)]
        for sd in ((1,) if m == "attract" else (1, 2)):
            if sd == 2:
                s.line(pts, CYAN, 3, 0.55, 0.3); X, Y = B[0] - math.cos(g) * s.u * 0.07, B[1] + math.sin(g) * s.u * 0.07; pts = [(X, Y)]
            for _ in range(60):
                ex = ey = 0
                for (Q, sg) in ((A, 1), (B, -1 if m == "attract" else 1)):
                    dx, dy = X - Q[0], Y - Q[1]; r3 = (dx * dx + dy * dy) ** 1.5 + 1; ex += sg * dx / r3; ey += sg * dy / r3
                n = math.hypot(ex, ey) or 1; X += ex / n * s.u * 0.02; Y += ey / n * s.u * 0.02; pts.append((X, Y))
                if math.dist((X, Y), B) < s.u * 0.05:
                    break
        s.line(pts, CYAN, 3, 0.55, 0.3)
    for Q, sg in ((A, q1), (B, q2)):
        s.ball(*Q, s.u * 0.085, RED if sg > 0 else BLUE, glow=0.6); L = s.u * 0.04
        s.rect(Q[0] - L, Q[1] - L * .2, 2 * L, L * .4, WHITE, 1, 4)
        if sg > 0:
            s.rect(Q[0] - L * .2, Q[1] - L, L * .4, 2 * L, WHITE, 1, 4)


def spin(s, m):
    lab(s, (0.1, 0.3, 0.6)); k = ease((s.p - 0.2) * 1.7) if m == "pull_in" else 0.35
    arm = s.u * (0.36 - 0.25 * k); T = s.t
    if m == "pull_in":  # integrated angle: slow while the arms are out, fast when they are in
        ts = np.linspace(0, s.t, 60); ks = np.array([ease((q / s.dur - 0.2) * 1.7) for q in ts]); g = float(np.trapezoid(1.6 + 15 * ks ** 2, ts)) if s.t else 0
    else:
        g = T * 4
    fy = s.y + s.u * 0.30
    for i in range(5):
        s.c.drawOval(skia.Rect.MakeLTRB(s.x - s.u * (.12 + i * .08), fy - s.u * (.03 + i * .018), s.x + s.u * (.12 + i * .08), fy + s.u * (.03 + i * .018)), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3, Color=col(CYAN, 0.5 - i * 0.08)))
    def side(front):
        for sg in (0, math.pi):
            a = g + sg
            if (math.sin(a) >= 0) != front:
                continue
            X, Y = s.x + math.cos(a) * arm, s.y - s.u * 0.02 + math.sin(a) * arm * 0.26
            for q in range(1, 16):
                b = a - q * (0.03 + 0.07 * k); s.glow(s.x + math.cos(b) * arm, s.y - s.u * 0.02 + math.sin(b) * arm * 0.26, s.u * 0.05, GOLD, 0.28 * (1 - q / 16) * (0.3 + k))
            s.line([(s.x, s.y - s.u * 0.02), (X, Y)], (190, 225, 255), 12, 0.95, 0.2)
            s.ball(X, Y, s.u * 0.045, GOLD, glow=0.6)
    side(False)
    s.rect(s.x - s.u * .045, s.y - s.u * .13, s.u * .09, s.u * .30, (120, 190, 255), 1, s.u * .045, (40, 80, 190)); s.line([(s.x, s.y + s.u * .15), (s.x, fy)], (150, 200, 255), 10)
    s.ball(s.x, s.y - s.u * 0.20, s.u * 0.062, (190, 220, 255), glow=0.3)
    side(True)


def prism(s, m):
    lab(s, (0.05, 0.08, 0.3)); a = s.u * 0.23; k = ease(s.p * 1.8)
    A, B, C = (s.x, s.y - a), (s.x - a, s.y + a * .75), (s.x + a, s.y + a * .75)
    I, O = (s.x - a * .5, s.y - a * .1), (s.x + a * .5, s.y - a * .02); X0 = (0, s.y + s.u * 0.22)
    s.line([X0, (X0[0] + (I[0] - X0[0]) * min(1, k * 2), X0[1] + (I[1] - X0[1]) * min(1, k * 2))], WHITE, 12, 1, 0.8)
    if k > .5:
        q = (k - .5) * 2; cs = [(255, 60, 60), (255, 140, 30), (255, 225, 50), (70, 230, 110), (50, 190, 255), (80, 90, 255), (180, 80, 255)]
        for i, c in enumerate(cs):
            o = (O[0], O[1] + (i - 3) * 5); e = (s.W * 1.02, s.y - s.u * 0.02 + i * s.u * 0.062)
            s.line([(I[0], I[1]), o], c, 5, 0.4); s.line([o, (o[0] + (e[0] - o[0]) * q, o[1] + (e[1] - o[1]) * q)], c, 15, 0.9, 0.6)
    ph = skia.Path(); ph.moveTo(*A); ph.lineTo(*B); ph.lineTo(*C); ph.close()
    pt = skia.Paint(AntiAlias=True); pt.setShader(skia.GradientShader.MakeLinear([skia.Point(*A), skia.Point(*C)], [col((190, 235, 255), .38), col((60, 110, 220), .16)])); s.c.drawPath(ph, pt)
    s.line([A, B, C], (210, 240, 255), 6, .95, .4, True)


def doubleslit(s, m):
    lab(s, (0.1, 0.1, 0.5)); top = s.y + s.u * 0.42; wall = s.y + s.u * 0.10; scr = s.y - s.u * 0.40; g = s.u * 0.075
    for sg in (-1, 1):
        for i in range(12):
            r = ((i / 12 + s.t * 0.45) % 1) * s.u * 0.62
            s.c.save(); s.c.clipRect(skia.Rect.MakeLTRB(0, scr, s.W, wall)); s.c.drawCircle(s.x + sg * g, wall, r, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3, Color=col(CYAN, 0.5 * (1 - r / s.u / .7)), BlendMode=skia.BlendMode.kPlus)); s.c.restore()
    for (x0, x1) in ((0, s.x - g - 16), (s.x - g + 16, s.x + g - 16), (s.x + g + 16, s.W)):
        s.rect(x0, wall - 12, x1 - x0, 24, (120, 150, 210), 1, 6)
    for i in range(5):
        q = (i / 5 + s.t * .8) % 1; s.ball(s.x, top - q * (top - wall), s.u * .016, GOLD, glow=.9)
    s.rect(s.W * .04, scr - 10, s.W * .92, 8, (120, 150, 210), .8, 4)
    r = random.Random(s.seed); n = int(1500 * ease(s.p * .9 + .12)); c = 0
    while c < n:
        X = r.uniform(-1, 1)
        if r.random() < math.cos(X * 11) ** 2 * math.exp(-X * X * 1.6):
            s.c.drawCircle(s.x + X * s.W * .46, scr - 30 - r.random() * s.u * .15, 4, skia.Paint(AntiAlias=True, Color=col(mix(CYAN, WHITE, r.random() * .6), .85))); c += 1


def clocks(s, m):
    backdrop(s)
    dy = s.u * .28 if s.v else 0; dx = 0 if s.v else s.u * .40; R = s.u * .205
    for (X, Y, rate, c) in ((s.x - dx, s.y - dy * .82, 1.0, CYAN), (s.x + dx, s.y + dy * .82, .32, GOLD)):
        s.glow(X, Y, R * 1.7, c, .3); s.ball(X, Y, R, (24, 34, 74), glow=0)
        s.c.drawCircle(X, Y, R, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=12, Color=col(c)))
        for i in range(60):
            g = i / 60 * TAU; a = .80 if i % 5 == 0 else .87
            s.line([(X + math.cos(g) * R * a, Y + math.sin(g) * R * a), (X + math.cos(g) * R * .92, Y + math.sin(g) * R * .92)], WHITE, 6 if i % 5 == 0 else 2, .9)
        for L, w, sp in ((.52, 12, .14), (.76, 7, 1.7)):
            g = -math.pi / 2 + s.t * rate * sp * 1.6 + (.9 if L < .6 else 0); s.line([(X, Y), (X + math.cos(g) * R * L, Y + math.sin(g) * R * L)], c if L > .6 else WHITE, w, 1, .3)
        s.ball(X, Y, R * .07, c)


def fall(s, m):
    lab(s, (0.0, 0.3, .55)); r = s.u * .11
    for (a, b, c_, d) in rnds(s, 60):
        Y = s.H - ((b * s.H * 1.2 + s.t * s.u * (1.0 + 1.6 * s.p) * (.6 + d)) % (s.H * 1.2)); X = a * s.W; k = max(0, 1 - abs(X - s.x) / (r * 2.2)); X += math.copysign(k * r * 1.2, X - s.x) if Y < s.y + r * 1.4 and Y > s.y - r * 3 else 0
        s.line([(X, Y), (X, Y + s.u * (.05 + .09 * s.p))], CYAN, 4, .22 + .35 * d)
    s.c.save(); s.c.translate(s.x + math.sin(s.t * 3) * s.u * .02, s.y); s.c.rotate(math.sin(s.t * 4.5) * 24); sq = .30 + .62 * abs(math.sin(s.t * 3.4)); s.c.scale(1, sq)
    s.glow(0, 0, r * 2.4, GOLD, .35); s.ball(0, 0, r, (205, 122, 58), glow=0)
    for q in (.9, .78):
        s.c.drawCircle(0, 0, r * q, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=5, Color=col((255, 196, 130), .8)))
    s.c.restore()


def star(s, m):
    f = lambda c: tuple(v / 255 for v in c)
    if m == "explode":
        k = s.p
        if k < .3:
            s.shader(STAR, R=.24 - .1 * ease(k / .3), a=f((255, 120, 50)), b=f((255, 225, 160))); return
        q = (k - .3) / .7; backdrop(s)
        s.glow(s.x, s.y, s.u * (.3 + .8 * q ** .5), (255, 200, 140), (1 - q) ** .6); s.glow(s.x, s.y, s.u * .18, WHITE, 1 - q * .5)
        for (a, b, c_, d) in rnds(s, 420):
            g = a * TAU; v = s.u * .62 * (1 - (1 - q) ** 2) * (.72 + .28 * b) * (1 + .12 * math.sin(g * 5 + s.seed)); s.glow(s.x + math.cos(g) * v, s.y + math.sin(g) * v * .92, 9 + 26 * c_, [PINK, GOLD, CYAN, (255, 90, 60)][int(d * 4) % 4], .55 * (1 - q * .45))
        s.ball(s.x, s.y, s.u * .014, WHITE, glow=1); return
    if m in ("pulsar", "neutron"):
        backdrop(s); w = 3.2 if m == "pulsar" else .9; g = s.t * w
        s.c.save(); s.c.translate(s.x, s.y); s.c.rotate(24 + 34 * math.sin(g))
        for sg in (-1, 1):
            pt = skia.Path(); pt.moveTo(0, 0); pt.lineTo(-s.u * .085, sg * s.u * .9); pt.lineTo(s.u * .085, sg * s.u * .9); pt.close()
            p = skia.Paint(AntiAlias=True, BlendMode=skia.BlendMode.kPlus, MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 14)); p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, 0), skia.Point(0, sg * s.u * .9)], [col((170, 225, 255), .95), col(CYAN, 0)])); s.c.drawPath(pt, p)
        for i in range(1, 5):
            for sg in (-1, 1):
                s.c.drawOval(skia.Rect.MakeLTRB(min(0, sg * s.u * .11 * i), -s.u * .075 * i, max(0, sg * s.u * .11 * i), s.u * .075 * i), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=3, Color=col(VIOLET, .6 - i * .08)))
        s.c.restore(); s.glow(s.x, s.y, s.u * .3, (150, 205, 255), .8); s.ball(s.x, s.y, s.u * (.06 if m == "pulsar" else .10), (200, 228, 255), glow=.8); return
    s.shader(STAR, R=.27 + .015 * math.sin(s.t * .9) + .03 * s.p, a=f((255, 110, 25)), b=f((255, 226, 130)))


def neurons(s, m):
    lab(s, (.35, .08, .45)); r = random.Random(s.seed); N = []
    while len(N) < 17:
        q = (r.uniform(.04, .96) * s.W, s.y + r.uniform(-.62, .72) * s.u)
        if all(math.dist(q, z) > s.u * .19 for z in N):
            N.append(q)
        elif r.random() < .003:
            break
    E = [(i, j) for i in range(len(N)) for j in range(i + 1, len(N)) if math.dist(N[i], N[j]) < s.u * .36]
    for n, (i, j) in enumerate(E):
        a, b = N[i], N[j]; bx, by = (a[0] + b[0]) / 2 + math.sin(n * 2.3) * s.u * .05, (a[1] + b[1]) / 2 + math.cos(n * 1.9) * s.u * .05
        Q = lambda q: ((1 - q) ** 2 * a[0] + 2 * q * (1 - q) * bx + q * q * b[0], (1 - q) ** 2 * a[1] + 2 * q * (1 - q) * by + q * q * b[1])
        s.line([Q(k / 14) for k in range(15)], (150, 130, 255), 5, .5, .2)
        q = (s.t * .9 + n * .37) % 1.6
        if q < 1:
            for k in range(6):
                s.glow(*Q(max(0, q - k * .03)), s.u * .035 * (1 - k / 8), GOLD, .8 * (1 - k / 6))
    for i, q in enumerate(N):
        f = max(0, math.sin(s.t * 3 + i * 1.7)) ** 4
        for k in range(7):
            g = k / 7 * TAU + i; s.line([q, (q[0] + math.cos(g) * s.u * .055, q[1] + math.sin(g) * s.u * .055)], (190, 150, 255), 6, .8)
        s.ball(*q, s.u * .030, mix((150, 110, 255), GOLD, f), glow=.4 + .6 * f)


def heat(s, m):
    lab(s, (.35, .12, .1)); n, rows = 15, 7; w = s.W * .90; d = w / n; k = ease(s.p) * .75 + .12
    for j in range(rows):
        for i in range(n):
            f = 1 / (1 + math.exp((i / n - k) * 11)); amp = (2 + 17 * f) * s.u / 1080
            X = s.x - w / 2 + (i + .5) * d + math.sin(s.t * 23 + i * 5 + j * 3) * amp; Y = s.y + (j - rows / 2 + .5) * d + math.cos(s.t * 21 + i * 3 + j * 7) * amp
            s.ball(X, Y, d * .33, mix((60, 130, 255), (255, 92, 30), f), glow=.15 + .55 * f)
    for i in range(14):
        a = i / 14; h = s.u * (.10 + .05 * math.sin(s.t * 9 + i * 2)); s.glow(s.x - w / 2 - s.u * .02 + math.sin(s.t * 6 + i) * 9, s.y + (a - .5) * rows * d * 1.1, h, mix(RED, GOLD, a), .5)


def expansion(s, m):
    backdrop(s, stars=.3); k = ease(s.p) if m == "bang" else .30 + .55 * s.p
    if m == "bang":
        s.glow(s.x, s.y, s.u * (.15 + 1.1 * k), mix(WHITE, (255, 170, 90), min(1, k * 2)), max(0, 1 - k * 1.05))
    for i, (a, b, c_, d) in enumerate(rnds(s, 260 if m == "bang" else 95)):
        g, r = a * TAU, s.u * 1.05 * b ** .55 * k; X, Y = s.x + math.cos(g) * r, s.y + math.sin(g) * r; c = [CYAN, GOLD, VIOLET, PINK, WHITE][int(c_ * 5) % 5]
        if m == "bang":
            s.glow(X, Y, 8 + 22 * d, c, .85)
        else:
            s.c.save(); s.c.translate(X, Y); s.c.rotate(d * 360 + s.t * 12); s.c.scale(1, .42); s.glow(0, 0, s.u * (.03 + .045 * d), c, .8); s.glow(0, 0, s.u * .014, WHITE, 1); s.c.restore()
            r2 = r - s.u * .045; s.line([(s.x + math.cos(g) * r2, s.y + math.sin(g) * r2), (X, Y)], c, 2, .25)


def magnet(s, m):
    lab(s, (.1, .15, .55)); L, w = s.u * .17, s.u * .09
    for i in range(1, 8):
        for sg in (-1, 1):
            a, b = L * (.55 + i * .24), s.u * .068 * i
            pts = [(s.x + math.cos(q / 60 * TAU) * a, s.y + sg * (b * .55 + w * .3) + math.sin(q / 60 * TAU) * b) for q in range(61)]
            s.line(pts, CYAN, 3.5, .65 - i * .05, .35)
            for f in (0, .5):
                g = (s.t * .35 + i * .13 + f) * TAU * sg; s.glow(s.x + math.cos(g) * a, s.y + sg * (b * .55 + w * .3) + math.sin(g) * b, 18, WHITE, .8)
    s.rect(s.x - L, s.y - w, L, 2 * w, (235, 50, 50), 1, 14, (150, 20, 30)); s.rect(s.x, s.y - w, L, 2 * w, (60, 120, 255), 1, 14, (20, 50, 160))


def stream(s, m):
    lab(s, (.05, .25, .45)); d = s.u * .185; ny = 6
    for j in range(-ny, ny + 1):
        for i in range(-6, 7):
            X, Y = s.x + (i + (j % 2) * .5) * d, s.y + j * d * .87
            if -d < X < s.W + d and s.y - s.u * .75 < Y < s.y + s.u * .95:
                s.c.drawCircle(X, Y, d * .40, skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=2.5, Color=col(BLUE, .45))); s.ball(X + math.sin(s.t * 7 + i * 3 + j) * 3, Y, d * .085, (255, 120, 70), glow=.4)
    for (a, b, c_, e) in rnds(s, 34):
        q = (b + s.t * (.55 + .6 * c_)) % 1.3 - .15; X = a * s.W * 1.3 - s.W * .15 + q * s.W * .16; Y = q * s.H; L = s.u * .20
        s.line([(X - L * .10, Y - L), (X, Y)], CYAN, 4, .75, .6); s.glow(X, Y, 24, WHITE, 1)


def entangled(s, m):
    backdrop(s); D = s.u * .33; flip = 1 if s.p < .5 else -1; A, B = (s.x - D, s.y), (s.x + D, s.y)
    for k in range(4):
        s.line([(A[0] + 2 * D * q / 60, s.y + math.sin(q / 60 * math.pi * (3 + k) + s.t * (3 + k) * (1 if k % 2 else -1)) * s.u * .055 * math.sin(math.pi * q / 60)) for q in range(61)], mix(VIOLET, CYAN, k / 3), 3.5, .75, .5)
    fl = max(0, 1 - abs(s.p - .5) * 9)
    for Q, c, sg in ((A, CYAN, 1), (B, PINK, -1)):
        s.glow(*Q, s.u * (.24 + .2 * fl), c, .5 + .5 * fl); s.ball(*Q, s.u * .098, c, glow=0); o = sg * flip * math.cos(min(1, max(0, (s.p - .5) * 9 + .5)) * math.pi * 0); L = s.u * .19 * o
        s.line([(Q[0], Q[1] + L), (Q[0], Q[1] - L)], WHITE, 11, 1, .4); h = math.copysign(s.u * .05, L); s.line([(Q[0] - s.u * .035, Q[1] - L + h), (Q[0], Q[1] - L), (Q[0] + s.u * .035, Q[1] - L + h)], WHITE, 11, 1, .4)
        s.c.drawOval(skia.Rect.MakeLTRB(Q[0] - s.u * .14, Q[1] - s.u * .035, Q[0] + s.u * .14, Q[1] + s.u * .035), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4, Color=col(WHITE, .6)))


def planet_(s, m):
    backdrop(s); r = s.u * (.30 + .07 * s.p) * (.72 if m == "saturn" else 1)
    if m == "saturn":
        rings(s, s.x, s.y, r, False)
    planet(s, s.x, s.y, r, m)
    if m == "saturn":
        rings(s, s.x, s.y, r, True)


def bubbles(s, m):
    lab(s, (0, .35, .6))
    for (a, b, c_, d) in rnds(s, 70):
        q = (b + s.t * (.10 + .22 * c_)) % 1.15; Y = s.H * (1.08 - q); r = s.u * (.010 + .045 * d ** 2) * (.5 + .8 * q); X = a * s.W + math.sin(s.t * 3 + a * 40) * s.u * .018
        p = skia.Paint(AntiAlias=True); p.setShader(skia.GradientShader.MakeRadial(skia.Point(X, Y), r, [col((120, 220, 255), .04), col((150, 230, 255), .22), col((230, 250, 255), .85)], [0, .8, 1])); s.c.drawCircle(X, Y, r, p); s.c.drawCircle(X - r * .38, Y - r * .38, r * .16, skia.Paint(AntiAlias=True, Color=col(WHITE, .9)))


def touch(s, m):
    lab(s, (.1, .2, .55)); gap = s.u * (.17 - .115 * ease(s.p * 1.3)) + s.u * .006 * math.sin(s.t * 20) * s.p; d = s.u * .17
    for sg, c in ((-1, CYAN), (1, GOLD)):
        for j in range(4):
            for i in range(-4, 5):
                X, Y = s.x + (i + (j % 2) * .5) * d, s.y + sg * (gap / 2 + d * .5 + j * d * .86)
                s.glow(X, Y, d * .62, c, .40)
                for k in range(3):
                    g = s.t * (3 + k) + i * 2 + j + k * 2.1; s.c.drawCircle(X + math.cos(g) * d * .40, Y + math.sin(g) * d * .40, 5, skia.Paint(AntiAlias=True, Color=col(mix(c, WHITE, .5))))
                s.ball(X, Y, d * .085, RED, glow=.3)
    k = ease(s.p * 1.3)
    for i in range(int(s.W / 34)):
        X = i * 34 + 17; h = gap * .42 * (.6 + .4 * math.sin(s.t * 14 + i)); s.line([(X, s.y - h), (X, s.y + h)], WHITE, 3, .7 * k, .7)


def tunnel(s, m):
    lab(s, (.15, .1, .5)); bw = s.u * .13; s.rect(s.x - bw / 2, s.y - s.u * .42, bw, s.u * .84, (90, 110, 180), .75, 10, (40, 50, 110)); c0 = -.62 + 1.25 * s.p
    def psi(X):
        q = (X - s.x) / s.u; env = math.exp(-((q - c0) / .13) ** 2)
        if q > bw / s.u / 2:
            return env * .42
        if q > -bw / s.u / 2:
            return env * .5
        return env + (.65 * math.exp(-((q + c0) / .13) ** 2) if c0 > 0 else 0)
    pts = [(X, s.y - psi(X) * s.u * .26 * math.cos((X - s.x) / s.u * 75 - s.t * 12)) for X in range(0, s.W, 4)]
    up = [(X, s.y - psi(X) * s.u * .27) for X in range(0, s.W, 6)]; s.line(up, CYAN, 3, .4); s.line([(a, 2 * s.y - b) for a, b in up], CYAN, 3, .4); s.line(pts, GOLD, 6, 1, .7)
    X = s.x + c0 * s.u; s.glow(X, s.y, s.u * .10, WHITE, .5 if c0 < 0 else .8)


def crystal(s, m):
    lab(s, (.05, .3, .5)); g = .55 + s.t * .22; d = s.u * .165; pts = []
    for i in range(-2, 3):
        for j in range(-2, 3):
            for k in range(-2, 3):
                X, Z = i * math.cos(g) - k * math.sin(g), i * math.sin(g) + k * math.cos(g); Y, Z = j * .92 - Z * .38, j * .38 + Z * .92; pr = 1 / (1 + (Z + 3) * .10)
                q = i * 3 + j * 5 + k * 7; pts.append((Z, s.x + X * d * 1.25 * pr + math.sin(s.t * 14 + q) * 3, s.y + Y * d * 1.25 * pr + math.cos(s.t * 13 + q) * 3, pr, (i, j, k)))
    ix = {p[4]: p for p in pts}
    for p in pts:
        for ax in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
            q = ix.get(tuple(a + b for a, b in zip(p[4], ax)))
            if q:
                s.line([p[1:3], q[1:3]], (140, 200, 255), 3.5, .38)
    for p in sorted(pts, key=lambda p: -p[0]):
        s.ball(p[1], p[2], s.u * .034 * p[3] * 1.2, CYAN if sum(p[4]) % 2 else VIOLET, glow=.15)


def _gal(s, x, y, R, rot, tilt, c1, c2, k, n=900):
    s.c.save(); s.c.translate(x, y); s.c.rotate(math.degrees(tilt)); s.c.scale(1, .5); s.glow(0, 0, R * .95, c1, .28); s.glow(0, 0, R * .38, (255, 225, 170), .95)
    for i, (a, b, c_, d) in enumerate(rnds(s, n, k)):
        r = R * b ** .75; g = (i % 2) * math.pi + 3.6 * math.log(1 + r / R * 4) + (a - .5) * (.95 - .3 * b) + rot * (1.1 - .3 * b); X, Y = math.cos(g) * r, math.sin(g) * r
        c = mix((255, 215, 160), c2 if d > .3 else PINK, b * 1.3)
        s.c.drawCircle(X, Y, 1.2 + 3 * c_ ** 3, skia.Paint(AntiAlias=True, Color=col(c, .45 + .5 * d)))
        if i % 7 == 0:
            s.glow(X, Y, R * .06, c, .22)
    s.c.restore()


def galaxy(s, m):
    backdrop(s, stars=.8)
    if m == "spiral":
        _gal(s, s.x, s.y, s.u * (.46 + .06 * s.p), s.t * .30, -.35, BLUE, (140, 190, 255), 1, 1500)
    else:
        d = s.u * (.40 - .28 * ease(s.p)); _gal(s, s.x - d, s.y + d * .45, s.u * .30, s.t * .4, -.5, BLUE, (140, 190, 255), 1); _gal(s, s.x + d, s.y - d * .45, s.u * .25, -s.t * .45, .6, VIOLET, (255, 170, 210), 2)


def comet(s, m):
    backdrop(s); sx, sy = s.x - s.u * .55, s.y - s.u * .62; s.glow(sx, sy, s.u * .75, (255, 205, 110), .8)
    k = s.p; X, Y = s.x + s.u * (.12 - .20 * k), s.y + s.u * (.30 - .42 * k); g = math.atan2(Y - sy, X - sx)
    for (a, b, c_, d) in rnds(s, 260):
        q = (a + s.t * .5) % 1; sp = (b - .5) * (.05 + .55 * q); c = mix((190, 235, 255), (110, 150, 255), q) if d > .4 else mix((255, 235, 190), (255, 180, 110), q); gg = g + sp * .55 + (.20 * q if d <= .4 else 0)
        s.glow(X + math.cos(gg) * q * s.u * .72, Y + math.sin(gg) * q * s.u * .72, s.u * (.020 + .05 * q), c, .34 * (1 - q))
    s.glow(X, Y, s.u * .12, (190, 240, 255), .95); planet(s, X, Y, s.u * .032, "ice")


def laser(s, m):
    backdrop(s); E, M = (s.x - s.u * .22, s.y + s.u * .42), (s.x + s.u * .24, s.y - s.u * .38); R = s.u * .24; dx, dy = M[0] - E[0], M[1] - E[1]; L = math.hypot(dx, dy); ux, uy = dx / L, dy / L
    A, B = (E[0] + ux * R, E[1] + uy * R), (M[0] - ux * s.u * .125, M[1] - uy * s.u * .125); q = (s.t * .55) % 1; f = q * 2 if q < .5 else 2 - q * 2
    planet(s, *E, R, "earth"); planet(s, *M, s.u * .125, "moon"); s.line([A, B], (90, 255, 140), 5, .30, .5)
    P0 = (A[0] + (B[0] - A[0]) * f, A[1] + (B[1] - A[1]) * f); T = (A[0] + (B[0] - A[0]) * max(0, min(1, f - .22 * (1 if q < .5 else -1))), A[1] + (B[1] - A[1]) * max(0, min(1, f - .22 * (1 if q < .5 else -1))))
    s.line([T, P0], (120, 255, 160), 13, 1, .9); s.glow(*P0, s.u * .07, WHITE, 1)
    if .42 < q < .6:
        s.glow(*B, s.u * .16, (150, 255, 190), 1)


def vacuum(s, m):
    lab(s, (.12, .08, .42)); gap = s.u * (.30 - .15 * ease(s.p)); h = s.u * .38
    for i, (a, b, c_, d) in enumerate(rnds(s, 120)):
        X, Y = a * s.W, s.y + (b - .5) * s.u * 1.5
        if abs(X - s.x) < gap + 24 and abs(Y - s.y) < h and i % 4:
            continue
        q = (s.t * .8 + c_ * 5) % 1; r = s.u * .035 * math.sin(math.pi * q); g = d * TAU; al = math.sin(math.pi * q)
        for sg, c in ((1, CYAN), (-1, PINK)):
            s.glow(X + sg * math.cos(g) * r, Y + sg * math.sin(g) * r, 9 + 15 * al, c, al)
    for sg in (-1, 1):
        s.rect(s.x + sg * gap - 17, s.y - h, 34, 2 * h, (215, 225, 245), 1, 8, (100, 118, 165))
        for k in range(-2, 3):
            X = s.x + sg * (gap + s.u * .13 - s.u * .035 * ((s.t * 1.4) % 1)); Y = s.y + k * h * .36; s.line([(X + sg * s.u * .055, Y), (X, Y)], GOLD, 8, .9, .3); s.line([(X + sg * 18, Y - 18), (X, Y), (X + sg * 18, Y + 18)], GOLD, 8, .9)


def scatter(s, m):
    c0 = (.05, .28, .75) if m == "blue" else (.75, .26, .08); s.shader(SPACE, a=c0, b=tuple(v * .8 for v in c0), sd=3.0); main = (80, 160, 255) if m == "blue" else (255, 110, 50)
    s.glow(0, s.y - s.u * .5, s.u * .7, (255, 235, 180), .9)
    for i, (a, b, c_, d) in enumerate(rnds(s, 30)):
        X, Y = (a * .9 + .05) * s.W, s.y + (b - .45) * s.u * 1.25; q = (s.t * .7 + c_) % 1
        s.line([(X - s.u * .3 * (1 - min(1, q * 2)) - s.u * .06, Y - s.u * .12 * (1 - min(1, q * 2)) - s.u * .024), (X, Y)], (255, 245, 215), 3, .35)
        if q > .4:
            k = (q - .4) / .6
            for z in range(5):
                g = z / 5 * TAU + d * 6; s.line([(X + math.cos(g) * s.u * .11 * max(0, k - .3), Y + math.sin(g) * s.u * .11 * max(0, k - .3)), (X + math.cos(g) * s.u * .11 * k, Y + math.sin(g) * s.u * .11 * k)], main, 4, 1 - k, .7)
        s.ball(X - 7, Y, s.u * .013, (190, 215, 255), glow=.3); s.ball(X + 7, Y + 3, s.u * .013, (190, 215, 255), glow=0)


def bond(s, m):
    lab(s, (.05, .35, .4)); k = ease(s.p * 1.25); k = k if m == "join" else 1 - k; n = 6; d = s.u * .155
    for row, (sg, c) in enumerate(((-1, CYAN), (1, GOLD))):
        for i in range(-n // 2, n // 2 + 1):
            X = s.x + i * d + (d / 2 if row else 0); Y = s.y + sg * (s.u * .075 + s.u * .20 * (1 - k)) + math.sin(s.t * 4 + i * 2 + row) * s.u * .010
            for z in (1, 2):
                Y2 = Y + sg * z * d * .82; s.line([(X, Y + sg * (z - 1) * d * .82), (X, Y2)], (200, 225, 255), 7, .7); s.ball(X, Y2, s.u * .035, mix(c, (50, 60, 120), .25 * z), glow=.12)
            s.line([(X, Y), (X + d, Y + math.sin(s.t * 4 + i * 2 + 2 + row) * 6)], (200, 225, 255), 6, .55)
            if row == 0:
                for ox in (-d / 2, d / 2):
                    s.line([(X, Y), (X + ox, 2 * s.y - Y)], WHITE, 5, max(0, k - .45) * 1.6, .8 * k)
            s.ball(X, Y, s.u * .046, c, glow=.35 + .3 * k)


def decay(s, m):
    lab(s, (.1, .35, .15)); hit = .38; j = s.u * .006 * (1 + 3 * min(1, s.p / hit)) if s.p < hit else s.u * .004; r = s.u * .042
    if s.p >= hit:
        k = (s.p - hit) / (1 - hit); s.glow(s.x, s.y, s.u * (.2 + .6 * k), GREEN, (1 - k) * .9)
        X, Y = s.x + s.u * .75 * k, s.y - s.u * .38 * k
        for q in range(16):
            s.glow(X - q * s.u * .02 * .9, Y + q * s.u * .02 * .46, s.u * .04, GREEN, .5 * (1 - q / 16))
        for i in range(4):
            s.ball(X + (i % 2) * r * 1.1, Y + (i // 2) * r * 1.1, r * .85, RED if i in (0, 3) else (130, 160, 255), glow=.3)
        s.line([(s.x - q * s.W / 60 * k, s.y + s.u * .1 * k + math.sin(q * 1.1 - s.t * 25) * s.u * .03) for q in range(31)], (190, 255, 120), 5, .9 * (1 - k * .5), .7)
    for i, (a, b, c_, d) in enumerate(sorted(rnds(s, 44), key=lambda q: -q[1])):
        g = a * TAU; q = s.u * .165 * b ** .5; s.ball(s.x + math.cos(g) * q + math.sin(s.t * 40 + i * 3) * j, s.y + math.sin(g) * q + math.cos(s.t * 37 + i * 5) * j, r, RED if i % 2 else (120, 150, 255), glow=0)


def _dot(s, x, y, r, c=GOLD):
    s.glow(x, y, r * 4, c, .8); s.ball(x, y, r, c, glow=0)
    q = (s.t * .8) % 1; s.c.drawCircle(x, y, r * (1.4 + 3 * q), skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=4, Color=col(c, 1 - q)))


def solar(s, m):
    backdrop(s)
    PL = [("rock", .13, 4.1, .012), ("venus", .19, 2.9, .019), ("earth", .265, 2.1, .021), ("mars", .34, 1.55, .016), ("jupiter", .47, .8, .046)]
    if m == "planets":
        tilt = .36 + .10 * math.sin(s.seed); z = 1 + .22 * s.p; todo = []
        for i, (k, R, w, r) in enumerate(PL):
            R *= s.u * z; g = s.t * w * .55 + i * 1.9 + s.seed
            s.line([(s.x + math.cos(a / 90 * TAU) * R * 1.25, s.y + math.sin(a / 90 * TAU) * R * tilt) for a in range(91)], CYAN, 2.4, .35, .3)
            todo.append((math.sin(g), k, s.x + math.cos(g) * R * 1.25, s.y + math.sin(g) * R * tilt, s.u * r * z * (1.25 + .3 * math.sin(g))))
        def sun():
            s.glow(s.x, s.y, s.u * .26 * z, (255, 170, 60), .9); s.ball(s.x, s.y, s.u * .062 * z, (255, 205, 90), glow=.8)
        done = False
        for d, k, x, y, r in sorted(todo):
            if d >= 0 and not done:
                sun(); done = True
            planet(s, x, y, r, k)
        if not done:
            sun()
        return
    ux, uy = math.cos(-.42), math.sin(-.42); L = s.u * 1.15; k = -.30 + .75 * s.p; hx, hy = s.x + ux * L * k, s.y + uy * L * k
    s.line([(hx - ux * L * 1.3, hy - uy * L * 1.3), (hx, hy)], (255, 190, 80), 7, .55, .6)
    front = []
    for i, (kind, R, w, r) in enumerate(PL):
        R *= s.u * .8; pts = []
        for q in range(120):
            b = q / 119 * L * 1.25; g = s.t * w * .8 + i * 1.7 - b / s.u * w * 1.35; a = math.cos(g) * R; e = math.sin(g) * R * .28
            pts.append((hx - ux * b - uy * a + ux * e, hy - uy * b + ux * a + uy * e))
        c = [(190, 170, 150), (240, 200, 120), CYAN, (240, 120, 80), (230, 190, 140)][i]
        for q in range(0, 116, 4):
            s.line(pts[q:q + 5], c, 3.2, .85 * (1 - q / 120), .3)
        front.append((kind, pts[0], s.u * r * 1.15))
    s.glow(hx, hy, s.u * .2, (255, 170, 60), .9); s.ball(hx, hy, s.u * .055, (255, 205, 90), glow=.8)
    for kind, q, r in front:
        planet(s, *q, r, kind)


def turning(s, m):
    backdrop(s); R = s.u * (.31 + .04 * s.p); lat = [.0, .35, -.25][s.seed % 3]; g = s.t * .9 + s.seed; planet(s, s.x, s.y, R, "earth")
    ry = s.y - math.sin(lat) * R; rx = math.cos(lat) * R
    s.line([(s.x + math.cos(a / 60 * TAU) * rx, ry + math.sin(a / 60 * TAU) * rx * .22) for a in range(31)], GOLD, 4, .85, .4)
    if math.sin(g) > -.05:
        _dot(s, s.x + math.cos(g) * rx, ry + math.sin(g) * rx * .22, s.u * .014)
    for sg in (-1, 1):
        s.line([(s.x + sg * R * .30, s.y - sg * R * .98), (s.x + sg * R * .40, s.y - sg * R * 1.26)], WHITE, 5, .75)


def sunpath(s, m):
    backdrop(s, stars=.7); R = s.u * (.50 + .05 * s.p); _gal(s, s.x, s.y, R, s.t * .16, -.20, BLUE, (140, 190, 255), 1, 1600)
    ca, sa = math.cos(-.20), math.sin(-.20); g = s.t * .42 + s.seed
    pt = lambda a: (s.x + math.cos(a) * R * .62 * ca - math.sin(a) * R * .31 * sa, s.y + math.cos(a) * R * .62 * sa + math.sin(a) * R * .31 * ca)
    s.line([pt(a / 90 * TAU) for a in range(91)], GOLD, 2.5, .30)
    for q in range(24):
        s.glow(*pt(g - q * .035), s.u * (.024 - q * .0008), GOLD, .6 * (1 - q / 24))
    _dot(s, *pt(g), s.u * .013)


def pendulum(s, m):
    lab(s); px, py = s.x, s.y - s.u * .44; fy = s.y + s.u * .30; pl = s.t * .22 + s.seed; A = .30 * s.u; w = math.sin(s.t * 1.9)
    for i in range(12):
        a = i / 12 * TAU; s.line([(s.x + math.cos(a) * A * 1.16, fy + math.sin(a) * A * .36), (s.x + math.cos(a) * A * 1.26, fy + math.sin(a) * A * .39)], CYAN, 5, .8, .3)
    s.line([(s.x + math.cos(a / 60 * TAU) * A * 1.1, fy + math.sin(a / 60 * TAU) * A * .34) for a in range(61)], CYAN, 3, .5, .3)
    for q in range(9):
        b = pl - q * .16; s.line([(s.x - math.cos(b) * A, fy - math.sin(b) * A * .31), (s.x + math.cos(b) * A, fy + math.sin(b) * A * .31)], GOLD, 3, .75 * (1 - q / 9), .3)
    X, Y = s.x + math.cos(pl) * A * w, fy + math.sin(pl) * A * .31 * w - s.u * (.065 - .03 * w * w)
    s.line([(px, py), (X, Y)], (200, 215, 240), 3.5, .9); s.glow(X, Y + s.u * .05, s.u * .06, GOLD, .5); s.ball(X, Y, s.u * .045, (235, 190, 90), glow=.4)


def train(s, m):
    lab(s, (.05, .25, .55)); y = s.y + s.u * .16; w, h = s.u * .92, s.u * .24
    for (a, b, c_, d) in rnds(s, 46):
        z = .3 + .7 * d; X = (a * s.W * 1.3 - s.t * s.u * .9 * z) % (s.W * 1.3) - s.W * .15; Y = s.y - s.u * .30 + b * s.u * .22
        s.line([(X, Y), (X + s.u * .10 * z, Y)], (150, 190, 255), 3, .25 * z)
    for i in range(24):
        X = (i * s.u * .16 - s.t * s.u * 1.3) % (s.u * 3.84) - s.u * 1.6 + s.x; s.rect(X, y + s.u * .085, s.u * .09, s.u * .018, (90, 120, 170), .9, 4)
    s.line([(0, y + s.u * .075), (s.W, y + s.u * .075)], (170, 200, 240), 5, .8, .3); x0 = s.x - w / 2; bob = math.sin(s.t * 9) * s.u * .002
    s.rect(x0, y - h + bob, w, h, (120, 180, 255), 1, s.u * .05, (28, 60, 150)); s.rect(x0, y - h * .28 + bob, w, h * .07, GOLD, .95)
    for i in range(5):
        s.rect(x0 + w * (.05 + i * .188), y - h * .83 + bob, w * .15, h * .42, (190, 235, 255), .95, 10, (90, 160, 220))
    X = x0 + w * .50; s.ball(X, y - h * .68 + bob, s.u * .022, GOLD, glow=.5); s.rect(X - s.u * .022, y - h * .57 + bob, s.u * .044, h * .16, GOLD, 1, 8)
    for f in (.16, .30, .70, .84):
        s.ball(x0 + w * f, y + s.u * .035, s.u * .036, (150, 170, 205), glow=0); g = s.t * 14; s.line([(x0 + w * f - math.cos(g) * s.u * .028, y + s.u * .035 - math.sin(g) * s.u * .028), (x0 + w * f + math.cos(g) * s.u * .028, y + s.u * .035 + math.sin(g) * s.u * .028)], NAVY, 5)


FN = {n: globals()[n + "_" if n == "planet" else n] for n in MENU}


def frame(sc, t, dur, W, H, seed, hero=False):
    sf = skia.Surface(W, H); c = sf.getCanvas(); c.clear(col(NAVY)); random.seed(seed)
    k = S(c, W, H, t, dur, random, seed)
    if hero:  # thumbnail: bigger subject, right of centre
        k.x, k.y, k.u = W * 0.69, H * 0.5, H * 1.22
    elif not k.v and sc["type"] not in ("impact", "laser", "train", "scale", "pendulum"):  # the same subject never looks the same twice: closer, wider, left, right
        v = random.Random(seed * 31 + 5); k.u *= v.choice([.84, 1.0, 1.12, 1.3]); k.x += W * v.choice([-.13, -.06, 0, .06, .13])
    FN[sc["type"]](k, sc["mode"])
    return sf


def render(path, sc, seconds, W, H, seed=0):
    sc = clean(sc) or {"type": "atom", "mode": "steady"}
    n = max(2, math.ceil(seconds * FPS))
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
                          "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(frame(sc, i / FPS, n / FPS, W, H, seed).makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError("scene encoding failed")
    return path


if __name__ == "__main__" and "sheet" in sys.argv:
    import time
    from PIL import Image
    W, H = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (1080, 1920)
    allm = [(t, m) for t, ms in MENU.items() for m in ms]; ims = []; tw = 216 if H > W else 384; th = round(tw * H / W)
    for t, m in allm:
        a = time.time(); im = Image.fromarray(frame({"type": t, "mode": m}, 2.9, 5.0, W, H, len(ims) + 3).makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)).convert("RGB").resize((tw, th)); print(f"{t}:{m} {time.time() - a:.2f}s"); ims.append(im)
    cols = 10 if H > W else 6; sh = Image.new("RGB", (cols * tw, math.ceil(len(ims) / cols) * th))
    for i, im in enumerate(ims):
        sh.paste(im, (i % cols * tw, i // cols * th))
    sh.save(sys.argv[2], quality=88)
