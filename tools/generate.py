#!/usr/bin/env python3
"""Generate the Vanguard Orbit watch face (Watch Face Format v2).

Writes:
  app/src/main/res/raw/watchface.xml   the watch face
  app/src/main/res/drawable/*.png      star, 28 moon phases, preview
  build/preview.svg                    the SVG the preview PNG is rendered from

Needs rsvg-convert on PATH for the PNGs. Run from anywhere:
  python3 tools/generate.py
"""
import math
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "app", "src", "main", "res")
BUILD = os.path.join(ROOT, "build")

# ---- design tokens --------------------------------------------------------
INK = "#F4F5F7"
ACCENT = "#C72138"      # 12 marker, minute tip, low battery
FLARE = "#E06236"       # planet ring, star trail, level marks
GOLD = "#D7A64B"        # moon, steps ticks
NAVY = "#304C7A"        # planet, orbit
GROUND = "#0B111C"      # dial background
GRAY = "#A3A8B0"        # small labels
MINOR = "#4A4F57"       # minor ticks
PLANET_EMPTY = "#1B2638"
MOON_DARK = "#3A3122"
AOD_GRAY = "#8A8F98"

SOUTHERN_HEMISPHERE = True   # moon lit side as seen from the south

FONT_NUM = "barlow_condensed_semibold"
FONT_MONO = "jetbrains_mono_regular"

W = 450                     # WFF coordinate space
C = W / 2
S = W / 438                 # the design was drawn at 438 px
ORBIT_R = 140 * S           # star orbit radius
MOON_POS = (C + 13.4 * 1.3 * S, C - 13.4 * 1.3 * S)


def f(v):
    """Compact float for XML attributes."""
    return ("%.2f" % v).rstrip("0").rstrip(".")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


AMBIENT_HIDE = '<Variant mode="AMBIENT" target="alpha" value="0"/>'
AMBIENT_SHOW = '<Variant mode="AMBIENT" target="alpha" value="255"/>'


def group(name, body, x=0, y=0, w=W, h=W, extra=""):
    return f'<Group name="{name}" x="{x}" y="{y}" width="{w}" height="{h}" {extra}>\n{body}\n</Group>'


def text(name, x, y, w, h, fonts, extra_children="", extra_attrs=""):
    return (f'<PartText name="{name}" x="{x}" y="{y}" width="{w}" height="{h}" {extra_attrs}>'
            f'{extra_children}<Text align="CENTER">{fonts}</Text></PartText>')


def font(content, family, size, color, spacing=None):
    sp = f' letterSpacing="{spacing}"' if spacing is not None else ""
    return f'<Font family="{family}" size="{f(size)}" color="{color}"{sp}>{content}</Font>'


def tmpl(fmt, *exprs):
    params = "".join(f'<Parameter expression="{esc(e)}"/>' for e in exprs)
    return f"<Template>{fmt}{params}</Template>"


# ---- ticks ----------------------------------------------------------------
def tick(i, color, extra=""):
    major = i % 5 == 0
    w = 3.1 if major else 1.6
    h = 14.4 if major else 7.2
    # a 4-wide strip from the edge to the centre, rotated about its bottom end
    return (f'<PartDraw name="tick{i}" x="223" y="5" width="4" height="220" '
            f'pivotX="0.5" pivotY="1" angle="{i * 6}">{extra}'
            f'<Rectangle x="{f((4 - w) / 2)}" y="0" width="{f(w)}" height="{f(h)}">'
            f'<Fill color="{color}"/></Rectangle></PartDraw>')


def ticks():
    minors = "\n".join(tick(i, MINOR) for i in range(60) if i % 5)
    majors = "\n".join(tick(i, INK) for i in range(5, 60, 5))
    # steps: tick i lights gold once the goal is past i/60
    steps = "\n".join(
        tick(i, GOLD, f'<Transform target="alpha" value="{esc(f"[STEP_PERCENT] * 0.6 >= {i - 0.5} ? 255 : 0")}"/>')
        for i in range(1, 60))
    return "\n".join([
        group("ticks-minor", AMBIENT_HIDE + minors),
        group("ticks-major", '<Variant mode="AMBIENT" target="alpha" value="120"/>' + majors),
        group("ticks-steps", AMBIENT_HIDE + steps),
        tick(0, ACCENT),
    ])


# ---- numerals, level marks, readouts -------------------------------------
def numerals():
    r = 176 * S
    body = ""
    for label, deg in (("12", 0), ("6", 180)):
        cx = C + r * math.sin(math.radians(deg))
        cy = C - r * math.cos(math.radians(deg))
        body += text(f"num{label}", round(cx - 30), round(cy - 21), 60, 42,
                     font(label, FONT_NUM, 35, INK))
    return group("numerals", AMBIENT_HIDE + body)


def level_marks():
    # two bars at 3 and 9 that counter-rotate with wrist roll
    def bar(x):
        return (f'<PartDraw x="{x}" y="223" width="27" height="4">'
                f'<RoundRectangle x="0" y="0" width="27" height="4" cornerRadiusX="2" cornerRadiusY="2">'
                f'<Fill color="{FLARE}"/></RoundRectangle></PartDraw>')
    # about a third of the wrist tilt, capped at +-10 deg, so small arm movements only nudge them
    gyro = '<Gyro angle="clamp((0 - [ACCELEROMETER_ANGLE_X]) * 0.33, -10, 10)"/>'
    return group("level", AMBIENT_HIDE + gyro + bar(31) + bar(392),
                 extra='pivotX="0.5" pivotY="0.5"')


def value_or_dash(name, avail_expr, value_fmt, *exprs):
    """Big number that falls back to '--' when the data isn't there."""
    big = lambda content: text(name, 0, 18, 80, 36, font(content, FONT_NUM, 31, INK))
    return (f'<Condition><Expressions><Expression name="ok">{esc(avail_expr)}</Expression></Expressions>'
            f'<Compare expression="ok">{big(tmpl(value_fmt, *exprs))}</Compare>'
            f'<Default>{big("--")}</Default></Condition>')


# Tap targets. HEALTH_HEART_RATE is a WFF system shortcut; Weather has none, so it is opened by
# its activity (found on the watch with `cmd package resolve-activity`).
LAUNCH_HEART_RATE = "HEALTH_HEART_RATE"
LAUNCH_WEATHER = "com.samsung.android.watch.weather/com.samsung.android.watch.weather.ui.WeatherActivity"


def readouts():
    # each pod is an 80 x 72 group, so a tap anywhere on it opens its app;
    # pods are centred at x=141 (9 o'clock) and x=309 (3 o'clock)
    small = lambda content: font(content, FONT_MONO, 10.3, GRAY, 0.14)

    def pod(name, x, launch, body):
        return group(name, f'<Launch target="{launch}"/>' + body, x=x, y=185, w=80, h=72)

    hr = pod("hr", 101, LAUNCH_HEART_RATE,
             text("hr-label", 0, 4, 80, 16, small("BIO"))
             + value_or_dash("hr-value", "[HEART_RATE] > 0", "%d", "[HEART_RATE]")
             + text("hr-unit", 0, 53, 80, 16, small("BPM")))
    wx = pod("wx", 269, LAUNCH_WEATHER,
             text("wx-label", 0, 4, 80, 16, small("ATM"))
             + value_or_dash("wx-value", "[WEATHER.IS_AVAILABLE]", "%d°", "[WEATHER.TEMPERATURE]")
             + f'<Condition><Expressions><Expression name="ok">[WEATHER.IS_AVAILABLE]</Expression></Expressions>'
               f'<Compare expression="ok">'
             + text("wx-range", 0, 53, 80, 16,
                    small(tmpl("H%d L%d", "[WEATHER.TEMPERATURE_HIGH]", "[WEATHER.TEMPERATURE_LOW]")))
             + "</Compare></Condition>")
    return group("readouts", AMBIENT_HIDE + hr + wx)


def orbit_lines():
    d = ORBIT_R * 2
    inner = 64 * S
    return (f'<PartDraw name="orbit" x="0" y="0" width="{W}" height="{W}">{AMBIENT_HIDE}'
            f'<Ellipse x="{f(C - ORBIT_R)}" y="{f(C - ORBIT_R)}" width="{f(d)}" height="{f(d)}">'
            f'<Stroke color="{NAVY}" thickness="1" dashIntervals="2.1 6.2"/></Ellipse>'
            f'<Ellipse x="{f(C - inner)}" y="{f(C - inner)}" width="{f(inner * 2)}" height="{f(inner * 2)}">'
            f'<Stroke color="#2E3238" thickness="1"/></Ellipse></PartDraw>')


def date():
    # three pieces so the gaps around the slash survive (the runtime drops spaces between fonts);
    # the slash sits a little left of centre because the date part is longer than the day part
    sz, slash_x = 13.4, 210
    dim = '<Variant mode="AMBIENT" target="alpha" value="170"/>'

    def piece(name, x, w, align, content):
        return (f'<PartText name="{name}" x="{x}" y="316" width="{w}" height="22">{dim}'
                f'<Text align="{align}">{content}</Text></PartText>')

    return (piece("date-day", slash_x - 8 - 90, 90, "END",
                  font("<Upper>" + tmpl("%s", "[DAY_OF_WEEK_S]") + "</Upper>", FONT_MONO, sz, GRAY, 0.14))
            + piece("date-slash", slash_x - 8, 16, "CENTER", font("/", FONT_MONO, sz, ACCENT, 0.14))
            + piece("date-day-month", slash_x + 8, 120, "START",
                    font("<Upper>" + tmpl("%d %s", "[DAY]", "[MONTH_S]") + "</Upper>", FONT_MONO, sz, INK, 0.14)))


# ---- hands ----------------------------------------------------------------
HOUR_ANGLE = "([HOUR_0_11] + [MINUTE] / 60) * 30"
MINUTE_ANGLE = "([MINUTE] + [SECOND] / 60) * 6"


def hand(name, x, y, w, h, angle, shapes):
    pivot_y = (C - y) / h
    return (f'<PartDraw name="{name}" x="{x}" y="{y}" width="{w}" height="{h}" '
            f'pivotX="0.5" pivotY="{f(pivot_y)}">'
            f'<Transform target="angle" value="{angle}"/>{shapes}</PartDraw>')


def rr(x, y, w, h, r, style):
    return (f'<RoundRectangle x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" '
            f'cornerRadiusX="{f(r)}" cornerRadiusY="{f(r)}">{style}</RoundRectangle>')


def hands():
    fill = lambda c: f'<Fill color="{c}"/>'
    line = f'<Stroke color="{AOD_GRAY}" thickness="1.5"/>'
    active = (hand("hour", 220, 122, 10, 113, HOUR_ANGLE, rr(0, 0, 10, 113, 5, fill(INK)))
              + hand("minute", 222, 91, 6, 144, MINUTE_ANGLE,
                     rr(0, 0, 6, 144, 3, fill(INK)) + rr(0, 0, 6, 23, 3, fill(ACCENT))))
    ambient = (hand("hour-aod", 220, 122, 10, 113, HOUR_ANGLE, rr(0.75, 0.75, 8.5, 111.5, 4.25, line))
               + hand("minute-aod", 222, 91, 6, 144, MINUTE_ANGLE, rr(0.75, 0.75, 4.5, 142.5, 2.25, line)))
    return (group("hands", AMBIENT_HIDE + active) + "\n"
            + group("hands-aod", AMBIENT_SHOW + ambient, extra='alpha="0"'))


# ---- hub: planet = battery, ring, live moon -------------------------------
def circle_draw(name, cx, cy, r, style, extra=""):
    x, y, size = math.floor(cx - r - 2), math.floor(cy - r - 2), math.ceil(2 * r + 4)
    return (f'<PartDraw name="{name}" x="{x}" y="{y}" width="{size}" height="{size}">{extra}'
            f'<Ellipse x="{f(cx - r - x)}" y="{f(cy - r - y)}" width="{f(2 * r)}" height="{f(2 * r)}">'
            f'{style}</Ellipse></PartDraw>')


def hub():
    ring = circle_draw("ring", C, C, 25.4, f'<Stroke color="{FLARE}" thickness="2.1"/>')
    empty = circle_draw("planet-empty", C, C, 16, f'<Fill color="{PLANET_EMPTY}"/>')
    level_y = esc("32 - 32 * clamp([BATTERY_PERCENT], 0, 100) / 100")

    def level(name, color, alpha_expr):
        return (f'<PartDraw name="{name}" x="0" y="0" width="32" height="32">'
                f'<Transform target="y" value="{level_y}"/>'
                f'<Transform target="alpha" value="{esc(alpha_expr)}"/>'
                f'<Rectangle x="0" y="0" width="32" height="32"><Fill color="{color}"/></Rectangle></PartDraw>')

    battery = group(
        "battery",
        '<PartDraw name="planet-mask" x="0" y="0" width="32" height="32" renderMode="MASK">'
        '<Ellipse x="0" y="0" width="32" height="32"><Fill color="#FFFFFF"/></Ellipse></PartDraw>'
        + level("battery-ok", NAVY, "[BATTERY_PERCENT] >= 15 ? 255 : 0")
        + level("battery-low", ACCENT, "[BATTERY_PERCENT] >= 15 ? 0 : 255"),
        x=209, y=209, w=32, h=32)

    mx, my = MOON_POS
    moon_cut = circle_draw("moon-cut", mx, my, 7.5, f'<Fill color="{GROUND}"/>')
    exprs = "".join(f'<Expression name="p{k}">[MOON_PHASE_POSITION] == {k}</Expression>' for k in range(28))
    compares = "".join(
        f'<Compare expression="p{k}"><PartImage name="moon{k}" x="{round(mx - 6)}" y="{round(my - 6)}" '
        f'width="12" height="12"><Image resource="moon_{k:02d}"/></PartImage></Compare>'
        for k in range(28))
    moon = f"<Condition><Expressions>{exprs}</Expressions>{compares}</Condition>"

    pct = lambda name, color, alpha_expr: text(
        name, 195, 267, 60, 16, font(tmpl("%d%%", "[BATTERY_PERCENT]"), FONT_MONO, 11.3, color, 0.08),
        extra_children=f'<Transform target="alpha" value="{esc(alpha_expr)}"/>')
    labels = (pct("battery-pct", GRAY, "[BATTERY_PERCENT] >= 15 ? 255 : 0")
              + pct("battery-pct-low", ACCENT, "[BATTERY_PERCENT] >= 15 ? 0 : 255"))

    aod_dot = circle_draw("hub-aod", C, C, 7.2,
                          f'<Fill color="#000000"/><Stroke color="{ACCENT}" thickness="1.5"/>')
    return (group("hub", AMBIENT_HIDE + ring + empty + battery + moon_cut + moon + labels) + "\n"
            + group("hub-aod", AMBIENT_SHOW + aod_dot, extra='alpha="0"'))


# ---- the orbiting star ------------------------------------------------------
def star():
    cy = C - ORBIT_R
    trail = ""
    for k in range(1, 6):
        size = (7 - k) * S
        alpha = round((0.6 - k * 0.1) * 255)
        dot = circle_draw(f"trail{k}", C, cy, size / 2, f'<Fill color="{FLARE}"/>', extra="")
        dot = dot.replace("<PartDraw ", f'<PartDraw alpha="{alpha}" ', 1)
        trail += group(f"trail-{k}", dot, extra=f'pivotX="0.5" pivotY="0.5" angle="{-6 * k}"')
    img = (f'<PartImage name="star" x="{round(C - 22)}" y="{round(cy - 22)}" width="44" height="44">'
           f'<Image resource="star"/></PartImage>')
    spin = ('<Transform target="angle" value="[SECOND] * 6">'
            '<Animation duration="0.4" interpolation="OVERSHOOT" angleDirection="CLOCKWISE" fps="30"/>'
            '</Transform>')
    return group("star-orbit", AMBIENT_HIDE + spin + trail + img, extra='pivotX="0.5" pivotY="0.5"')


def watchface():
    ground = (f'<PartDraw name="ground" x="0" y="0" width="{W}" height="{W}">{AMBIENT_HIDE}'
              f'<Ellipse x="0" y="0" width="{W}" height="{W}"><Fill color="{GROUND}"/></Ellipse></PartDraw>')
    scene = "\n".join([ground, ticks(), numerals(), level_marks(), readouts(), orbit_lines(),
                       date(), hands(), hub(), star()])
    return (f'<?xml version="1.0" encoding="utf-8"?>\n'
            f'<WatchFace width="{W}" height="{W}" clipShape="CIRCLE">\n'
            f'<Metadata key="CLOCK_TYPE" value="ANALOG"/>\n'
            f'<Metadata key="PREVIEW_TIME" value="10:08:36"/>\n'
            f'<Scene backgroundColor="#FF000000">\n{scene}\n</Scene>\n</WatchFace>\n')


# ---- images -----------------------------------------------------------------
def render(svg, out_png, size):
    os.makedirs(BUILD, exist_ok=True)
    tmp = os.path.join(BUILD, os.path.basename(out_png) + ".svg")
    with open(tmp, "w") as fh:
        fh.write(svg)
    subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", out_png, tmp], check=True)


STAR_PATH = "M0 -11.5 Q1.6 -1.6 11.5 0 Q1.6 1.6 0 11.5 Q-1.6 1.6 -11.5 0 Q-1.6 -1.6 0 -11.5 Z"


def star_svg():
    # star body ~2/3 of the canvas, soft white glow around it
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-18 -18 36 36" width="132" height="132">
<defs><filter id="g" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="1.6"/></filter></defs>
<path d="{STAR_PATH}" fill="{INK}" opacity="0.75" filter="url(#g)"/>
<path d="{STAR_PATH}" fill="{INK}" stroke="{INK}" stroke-width="0.8" stroke-linejoin="round"/>
</svg>'''


def moon_path(frac, r):
    """Lit part of the moon. frac: 0 new, 0.5 full. Lit on the right while waxing (north view)."""
    k = math.cos(2 * math.pi * frac)
    rx = r * abs(k)
    if frac < 0.5:
        return f"M0 {-r} A{r} {r} 0 0 1 0 {r} A{f(rx)} {r} 0 0 {0 if k > 0 else 1} 0 {-r} Z"
    return f"M0 {-r} A{r} {r} 0 0 0 0 {r} A{f(rx)} {r} 0 0 {1 if k > 0 else 0} 0 {-r} Z"


def moon_svg(pos):
    r = 5.6
    flip = ' transform="scale(-1 1)"' if SOUTHERN_HEMISPHERE else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-6 -6 12 12" width="48" height="48">
<circle r="{r}" fill="{MOON_DARK}"/>
<path d="{moon_path(pos / 28, r)}" fill="{GOLD}"{flip}/>
</svg>'''


def preview_svg():
    """Static picture of the active face at 10:08:36 with sample data (Play-store style preview)."""
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {W}" width="{W}" height="{W}">',
           f'<circle cx="{C}" cy="{C}" r="{C}" fill="{GROUND}"/>']
    lit = round(0.84 * 60)
    for i in range(60):
        major = i % 5 == 0
        w, h = (3.1, 14.4) if major else (1.6, 7.2)
        col = ACCENT if i == 0 else GOLD if 0 < i <= lit else INK if major else MINOR
        out.append(f'<rect x="{f(C - w / 2)}" y="5" width="{w}" height="{h}" fill="{col}" '
                   f'transform="rotate({i * 6} {C} {C})"/>')
    num = f'font-family="Barlow Condensed, Arial Narrow, sans-serif" font-weight="600" fill="{INK}" text-anchor="middle"'
    mono = f'font-family="JetBrains Mono, Menlo, monospace" text-anchor="middle"'
    out.append(f'<text x="{C}" y="{f(C - 176 * S + 12)}" font-size="35" {num}>12</text>')
    out.append(f'<text x="{C}" y="{f(C + 176 * S + 12)}" font-size="35" {num}>6</text>')
    for x in (31, 392):
        out.append(f'<rect x="{x}" y="223" width="27" height="4" rx="2" fill="{FLARE}"/>')
    for cx, label, value, unit in ((141, "BIO", "72", "BPM"), (309, "ATM", "18°", "H22 L11")):
        out.append(f'<text x="{cx}" y="201" font-size="10.3" fill="{GRAY}" letter-spacing="1.4" {mono}>{label}</text>')
        out.append(f'<text x="{cx}" y="232" font-size="31" {num}>{value}</text>')
        out.append(f'<text x="{cx}" y="250" font-size="10.3" fill="{GRAY}" letter-spacing="1.4" {mono}>{unit}</text>')
    out.append(f'<circle cx="{C}" cy="{C}" r="{f(ORBIT_R)}" fill="none" stroke="{NAVY}" stroke-dasharray="2.1 6.2"/>')
    out.append(f'<circle cx="{C}" cy="{C}" r="{f(64 * S)}" fill="none" stroke="#2E3238"/>')
    out.append(f'<text x="{C}" y="333" font-size="13.4" letter-spacing="1.9" xml:space="preserve" {mono}>'
               f'<tspan fill="{GRAY}">THU</tspan><tspan fill="{ACCENT}"> / </tspan><tspan fill="{INK}">10 DEC</tspan></text>')
    hour_a, min_a = (10 + 8 / 60) * 30, (8 + 36 / 60) * 6
    out.append(f'<g transform="rotate({f(hour_a)} {C} {C})"><rect x="220" y="122" width="10" height="113" rx="5" fill="{INK}"/></g>')
    out.append(f'<g transform="rotate({f(min_a)} {C} {C})"><rect x="222" y="91" width="6" height="144" rx="3" fill="{INK}"/>'
               f'<rect x="222" y="91" width="6" height="23" rx="3" fill="{ACCENT}"/></g>')
    out.append(f'<circle cx="{C}" cy="{C}" r="25.4" fill="none" stroke="{FLARE}" stroke-width="2.1"/>')
    out.append(f'<clipPath id="p"><circle cx="{C}" cy="{C}" r="16"/></clipPath>')
    out.append(f'<circle cx="{C}" cy="{C}" r="16" fill="{PLANET_EMPTY}"/>')
    out.append(f'<rect x="209" y="{f(209 + 32 * 0.24)}" width="32" height="32" fill="{NAVY}" clip-path="url(#p)"/>')
    mx, my = MOON_POS
    flip = ' transform="scale(-1 1)"' if SOUTHERN_HEMISPHERE else ""
    out.append(f'<circle cx="{f(mx)}" cy="{f(my)}" r="7.5" fill="{GROUND}"/>')
    out.append(f'<g transform="translate({f(mx)} {f(my)})"><circle r="5.6" fill="{MOON_DARK}"/>'
               f'<path d="{moon_path(8 / 28, 5.6)}" fill="{GOLD}"{flip}/></g>')
    out.append(f'<text x="{C}" y="279" font-size="11.3" fill="{GRAY}" {mono}>76%</text>')
    sec_a = 36 * 6
    cy = C - ORBIT_R
    out.append(f'<g transform="rotate({sec_a} {C} {C})">')
    for k in range(1, 6):
        out.append(f'<circle cx="{C}" cy="{f(cy)}" r="{f((7 - k) * S / 2)}" fill="{FLARE}" '
                   f'opacity="{f(0.6 - 0.1 * k)}" transform="rotate({-6 * k} {C} {C})"/>')
    out.append(f'<g transform="translate({C} {f(cy)}) scale(1.22)">'
               f'<path d="{STAR_PATH}" fill="{INK}" stroke="{INK}" stroke-width="0.8" stroke-linejoin="round"/></g></g>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    with open(os.path.join(RES, "raw", "watchface.xml"), "w") as fh:
        fh.write(watchface())
    drawable = os.path.join(RES, "drawable")
    render(star_svg(), os.path.join(drawable, "star.png"), 132)
    for k in range(28):
        render(moon_svg(k), os.path.join(drawable, f"moon_{k:02d}.png"), 48)
    render(preview_svg(), os.path.join(drawable, "preview.png"), 450)
    print("wrote watchface.xml, star.png, 28 moon phases, preview.png")


if __name__ == "__main__":
    main()
