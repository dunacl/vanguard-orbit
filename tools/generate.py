#!/usr/bin/env python3
"""Generate the Vanguard Orbit watch face (Watch Face Format v2).

Writes:
  app/src/main/res/raw/watchface.xml   the watch face
  app/src/main/res/drawable/*.png      star, 28 moon phases per hemisphere, preview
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
# Color themes, picked on the watch under Customize. Each is (id, string resource, colors) with
# colors in role order: accent, flare, gold, navy (see the role comments below).
THEMES = [
    ("vanguard", "theme_vanguard", ("#C72138", "#E06236", "#D7A64B", "#304C7A")),
    ("nebula", "theme_nebula", ("#D6336C", "#9D6BFF", "#F2C14E", "#3B3486")),
    ("glacier", "theme_glacier", ("#E5484D", "#4CC3E0", "#E8EEF2", "#2B5D7A")),
    ("ember", "theme_ember", ("#E5383B", "#F48C06", "#FFBA08", "#7A2E1F")),
    ("mono", "theme_mono", ("#C72138", "#8A8F98", "#F4F5F7", "#3A3F46")),
]


def theme(i):
    return f"[CONFIGURATION.theme.{i}]"


ACCENT = theme(0)       # 12 marker, minute tip, low battery
FLARE = theme(1)        # planet ring, star trail, level marks
GOLD = theme(2)         # moon, steps ticks
NAVY = theme(3)         # planet, orbit
# the same roles as plain hex, from the first theme, for the preview images
P_ACCENT, P_FLARE, P_GOLD, P_NAVY = THEMES[0][2]

INK = "#F4F5F7"         # hands, numerals, star (not themed)
GROUND = "#0B111C"      # dial background
GRAY = "#A3A8B0"        # small labels
MINOR = "#4A4F57"       # minor ticks
AOD_GRAY = "#8A8F98"
EMPTY_ALPHA = 70        # the drained part of the planet and the moon's dark side: a theme color at ~27%

# On/off settings under Customize: (id, string resource, default)
SWITCHES = [
    ("tilt", "cfg_tilt", "TRUE"),          # level marks at 3 and 9 (off: numerals 3 and 9)
    ("readouts", "cfg_readouts", "TRUE"),  # heart rate and weather pods
    ("steps", "cfg_steps", "TRUE"),        # gold step ticks
    ("south", "cfg_south", "TRUE"),        # moon lit as seen from the Southern Hemisphere
]

PREVIEW_SOUTH = True    # hemisphere shown in the preview image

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


EMPTY = '<Group name="none" x="0" y="0" width="1" height="1"></Group>'


def switch(cfg_id, when_on, when_off=EMPTY):
    """Show one of two pieces depending on an on/off setting from Customize."""
    return (f'<BooleanConfiguration id="{cfg_id}">'
            f'<BooleanOption id="TRUE">{when_on}</BooleanOption>'
            f'<BooleanOption id="FALSE">{when_off}</BooleanOption>'
            f'</BooleanConfiguration>')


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
        switch("steps", group("ticks-steps", AMBIENT_HIDE + steps)),
        tick(0, ACCENT),
    ])


# ---- numerals, level marks, readouts -------------------------------------
def numerals(labels=(("12", 0), ("6", 180)), name="numerals"):
    r = 176 * S
    body = ""
    for label, deg in labels:
        cx = C + r * math.sin(math.radians(deg))
        cy = C - r * math.cos(math.radians(deg))
        body += text(f"num{label}", round(cx - 30), round(cy - 21), 60, 42,
                     font(label, FONT_NUM, 35, INK))
    return group(name, AMBIENT_HIDE + body)


def level_marks():
    # two bars at 3 and 9 that counter-rotate with wrist roll
    def bar(x):
        return (f'<PartDraw x="{x}" y="223" width="27" height="4">'
                f'<RoundRectangle x="0" y="0" width="27" height="4" cornerRadiusX="2" cornerRadiusY="2">'
                f'<Fill color="{FLARE}"/></RoundRectangle></PartDraw>')
    # about a third of the wrist tilt, capped at +-10 deg, so small arm movements only nudge them
    gyro = '<Gyro angle="clamp((0 - [ACCELEROMETER_ANGLE_X]) * 0.33, -10, 10)"/>'
    marks = group("level", AMBIENT_HIDE + gyro + bar(31) + bar(392), extra='pivotX="0.5" pivotY="0.5"')
    # with the marks switched off, the 3 and 9 numerals come back
    return switch("tilt", marks, numerals((("3", 90), ("9", 270)), name="numerals-3-9"))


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
             # today's forecast high/low. WEATHER.TEMPERATURE_HIGH/LOW pass the schema, but the
             # Samsung runtime rejects them ("Data source ... is invalid") and the Customize editor
             # then hangs; the DAYS.0 forms work.
             + f'<Condition><Expressions><Expression name="ok">[WEATHER.DAYS.0.IS_AVAILABLE]</Expression></Expressions>'
               f'<Compare expression="ok">'
             + text("wx-range", 0, 53, 80, 16,
                    small(tmpl("↑%d° ↓%d°", "[WEATHER.DAYS.0.TEMPERATURE_HIGH]", "[WEATHER.DAYS.0.TEMPERATURE_LOW]")))
             + "</Compare></Condition>")
    return switch("readouts", group("readouts", AMBIENT_HIDE + hr + wx))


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
    empty = circle_draw("planet-empty", C, C, 16, f'<Fill color="{NAVY}"/>')
    empty = empty.replace("<PartDraw ", f'<PartDraw alpha="{EMPTY_ALPHA}" ', 1)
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
    moon_dark = circle_draw("moon-dark", mx, my, 5.6, f'<Fill color="{GOLD}"/>')
    moon_dark = moon_dark.replace("<PartDraw ", f'<PartDraw alpha="{EMPTY_ALPHA}" ', 1)
    exprs = "".join(f'<Expression name="p{k}">[MOON_PHASE_POSITION] == {k}</Expression>' for k in range(28))

    def phases(prefix):
        # white lit shapes, tinted with the theme's gold on the watch
        compares = "".join(
            f'<Compare expression="p{k}"><PartImage name="moon-{prefix}{k}" x="{round(mx - 6)}" '
            f'y="{round(my - 6)}" width="12" height="12" tintColor="{GOLD}">'
            f'<Image resource="moon_{prefix}_{k:02d}"/></PartImage></Compare>'
            for k in range(28))
        return f"<Condition><Expressions>{exprs}</Expressions>{compares}</Condition>"

    moon = moon_dark + switch("south", phases("s"), phases("n"))

    def pct(name, x, align, color, alpha_expr):
        return (f'<PartText name="{name}" x="{x}" y="267" width="60" height="16">'
                f'<Transform target="alpha" value="{esc(alpha_expr)}"/>'
                f'<Text align="{align}">'
                + font(tmpl("%d%%", "[BATTERY_PERCENT]"), FONT_MONO, 11.3, color, 0.08)
                + '</Text></PartText>')

    def battery_pct(x, align):
        return (pct("battery-pct", x, align, GRAY, "[BATTERY_PERCENT] >= 15 ? 255 : 0")
                + pct("battery-pct-low", x, align, ACCENT, "[BATTERY_PERCENT] >= 15 ? 0 : 255"))

    # battery % left of centre and today's steps right of it, in the step-tick color;
    # with the step ticks switched off, the step number goes too and the battery % re-centres
    steps_number = (f'<PartText name="steps-count" x="231" y="267" width="70" height="16">'
                    f'<Text align="START">'
                    + font(tmpl("%d", "[STEP_COUNT]"), FONT_MONO, 11.3, GOLD, 0.08)
                    + '</Text></PartText>')
    labels = switch("steps",
                    group("battery-and-steps", battery_pct(159, "END") + steps_number),
                    group("battery-only", battery_pct(195, "CENTER")))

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
    colors = "".join(f'<ColorOption id="{tid}" displayName="{label}" icon="icon_theme_{tid}" '
                     f'colors="{" ".join(cols)}"/>'
                     for tid, label, cols in THEMES)
    switches = "".join(f'<BooleanConfiguration id="{sid}" displayName="{label}" icon="icon_cfg_{sid}" '
                       f'defaultValue="{default}"/>'
                       for sid, label, default in SWITCHES)
    config = (f'<UserConfigurations>\n'
              f'<ColorConfiguration id="theme" displayName="cfg_theme" icon="icon_cfg_theme" '
              f'defaultValue="{THEMES[0][0]}">'
              f'{colors}</ColorConfiguration>\n{switches}\n</UserConfigurations>\n')
    return (f'<?xml version="1.0" encoding="utf-8"?>\n'
            f'<WatchFace width="{W}" height="{W}" clipShape="CIRCLE">\n'
            f'<Metadata key="CLOCK_TYPE" value="ANALOG"/>\n'
            f'<Metadata key="PREVIEW_TIME" value="10:08:36"/>\n'
            f'{config}'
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


def moon_svg(pos, south):
    """Only the lit part, in white on transparent: the watch tints it and draws the dark side."""
    r = 5.6
    flip = ' transform="scale(-1 1)"' if south else ""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-6 -6 12 12" width="48" height="48">
<path d="{moon_path(pos / 28, r)}" fill="#FFFFFF"{flip}/>
</svg>'''


def swatch_svg(cols):
    """Theme icon: the four theme colors as quarters of a disc."""
    quarters = [("M0 0 L0 -20 A20 20 0 0 1 20 0 Z", cols[0]), ("M0 0 L20 0 A20 20 0 0 1 0 20 Z", cols[1]),
                ("M0 0 L0 20 A20 20 0 0 1 -20 0 Z", cols[2]), ("M0 0 L-20 0 A20 20 0 0 1 0 -20 Z", cols[3])]
    body = "".join(f'<path d="{d}" fill="{c}"/>' for d, c in quarters)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-24 -24 48 48" width="96" height="96">'
            f'<circle r="23" fill="{GROUND}"/>{body}<circle r="20" fill="none" stroke="{INK}" stroke-width="1.5"/></svg>')


def setting_svg(kind):
    """Setting icons: simple white line drawings on transparent."""
    st = f'fill="none" stroke="{INK}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"'
    shapes = {
        "theme": f'<circle r="16" {st}/><circle cx="-6" cy="-6" r="3" fill="{INK}"/>'
                 f'<circle cx="6" cy="-6" r="3" fill="{INK}"/><circle cx="-7" cy="6" r="3" fill="{INK}"/>',
        "tilt": f'<g transform="rotate(-12)"><line x1="-18" y1="0" x2="-7" y2="0" {st}/>'
                f'<line x1="7" y1="0" x2="18" y2="0" {st}/></g><circle r="2.5" fill="{INK}"/>',
        "readouts": f'<path d="M-18 2 L-8 2 L-4 -9 L2 12 L6 2 L18 2" {st}/>',
        # ticks round a dial, the first ones "lit" (solid) and the rest faint
        "steps": "".join(f'<line x1="0" y1="-19" x2="0" y2="-11" {st} transform="rotate({a})"'
                         f'{"" if a <= 45 else " stroke-opacity=\"0.35\""}/>'
                         for a in range(-90, 181, 45)),
        "south": f'<circle r="15" {st}/><path d="M0 -15 A15 15 0 0 0 0 15 A7 15 0 0 1 0 -15 Z" fill="{INK}"/>',
    }
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-24 -24 48 48" width="96" height="96">'
            f'{shapes[kind]}</svg>')


def preview_svg():
    """Static picture of the active face at 10:08:36 with sample data (Play-store style preview)."""
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {W}" width="{W}" height="{W}">',
           f'<circle cx="{C}" cy="{C}" r="{C}" fill="{GROUND}"/>']
    lit = round(0.84 * 60)
    for i in range(60):
        major = i % 5 == 0
        w, h = (3.1, 14.4) if major else (1.6, 7.2)
        col = P_ACCENT if i == 0 else P_GOLD if 0 < i <= lit else INK if major else MINOR
        out.append(f'<rect x="{f(C - w / 2)}" y="5" width="{w}" height="{h}" fill="{col}" '
                   f'transform="rotate({i * 6} {C} {C})"/>')
    num = f'font-family="Barlow Condensed, Arial Narrow, sans-serif" font-weight="600" fill="{INK}" text-anchor="middle"'
    mono = f'font-family="JetBrains Mono, Menlo, monospace" text-anchor="middle"'
    out.append(f'<text x="{C}" y="{f(C - 176 * S + 12)}" font-size="35" {num}>12</text>')
    out.append(f'<text x="{C}" y="{f(C + 176 * S + 12)}" font-size="35" {num}>6</text>')
    for x in (31, 392):
        out.append(f'<rect x="{x}" y="223" width="27" height="4" rx="2" fill="{P_FLARE}"/>')
    for cx, label, value, unit in ((141, "BIO", "72", "BPM"), (309, "ATM", "18°", "↑22° ↓11°")):
        out.append(f'<text x="{cx}" y="201" font-size="10.3" fill="{GRAY}" letter-spacing="1.4" {mono}>{label}</text>')
        out.append(f'<text x="{cx}" y="232" font-size="31" {num}>{value}</text>')
        out.append(f'<text x="{cx}" y="250" font-size="10.3" fill="{GRAY}" letter-spacing="1.4" {mono}>{unit}</text>')
    out.append(f'<circle cx="{C}" cy="{C}" r="{f(ORBIT_R)}" fill="none" stroke="{P_NAVY}" stroke-dasharray="2.1 6.2"/>')
    out.append(f'<circle cx="{C}" cy="{C}" r="{f(64 * S)}" fill="none" stroke="#2E3238"/>')
    out.append(f'<text x="{C}" y="333" font-size="13.4" letter-spacing="1.9" xml:space="preserve" {mono}>'
               f'<tspan fill="{GRAY}">THU</tspan><tspan fill="{P_ACCENT}"> / </tspan><tspan fill="{INK}">10 DEC</tspan></text>')
    hour_a, min_a = (10 + 8 / 60) * 30, (8 + 36 / 60) * 6
    out.append(f'<g transform="rotate({f(hour_a)} {C} {C})"><rect x="220" y="122" width="10" height="113" rx="5" fill="{INK}"/></g>')
    out.append(f'<g transform="rotate({f(min_a)} {C} {C})"><rect x="222" y="91" width="6" height="144" rx="3" fill="{INK}"/>'
               f'<rect x="222" y="91" width="6" height="23" rx="3" fill="{P_ACCENT}"/></g>')
    out.append(f'<circle cx="{C}" cy="{C}" r="25.4" fill="none" stroke="{P_FLARE}" stroke-width="2.1"/>')
    out.append(f'<clipPath id="p"><circle cx="{C}" cy="{C}" r="16"/></clipPath>')
    out.append(f'<circle cx="{C}" cy="{C}" r="16" fill="{P_NAVY}" fill-opacity="{f(EMPTY_ALPHA / 255)}"/>')
    out.append(f'<rect x="209" y="{f(209 + 32 * 0.24)}" width="32" height="32" fill="{P_NAVY}" clip-path="url(#p)"/>')
    mx, my = MOON_POS
    flip = ' transform="scale(-1 1)"' if PREVIEW_SOUTH else ""
    out.append(f'<circle cx="{f(mx)}" cy="{f(my)}" r="7.5" fill="{GROUND}"/>')
    out.append(f'<g transform="translate({f(mx)} {f(my)})"><circle r="5.6" fill="{P_GOLD}" fill-opacity="{f(EMPTY_ALPHA / 255)}"/>'
               f'<path d="{moon_path(8 / 28, 5.6)}" fill="{P_GOLD}"{flip}/></g>')
    out.append(f'<text x="219" y="279" font-size="11.3" fill="{GRAY}" text-anchor="end" '
               f'font-family="JetBrains Mono, Menlo, monospace">76%</text>')
    out.append(f'<text x="231" y="279" font-size="11.3" fill="{P_GOLD}" '
               f'font-family="JetBrains Mono, Menlo, monospace">5040</text>')
    sec_a = 36 * 6
    cy = C - ORBIT_R
    out.append(f'<g transform="rotate({sec_a} {C} {C})">')
    for k in range(1, 6):
        out.append(f'<circle cx="{C}" cy="{f(cy)}" r="{f((7 - k) * S / 2)}" fill="{P_FLARE}" '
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
    for name in os.listdir(drawable):          # moon images from older versions
        if name.startswith("moon_") and not name.startswith(("moon_s_", "moon_n_")):
            os.remove(os.path.join(drawable, name))
    for k in range(28):
        render(moon_svg(k, True), os.path.join(drawable, f"moon_s_{k:02d}.png"), 48)
        render(moon_svg(k, False), os.path.join(drawable, f"moon_n_{k:02d}.png"), 48)
    for tid, _, cols in THEMES:
        render(swatch_svg(cols), os.path.join(drawable, f"icon_theme_{tid}.png"), 96)
    for kind in ["theme"] + [sid for sid, _, _ in SWITCHES]:
        render(setting_svg(kind), os.path.join(drawable, f"icon_cfg_{kind}.png"), 96)
    render(preview_svg(), os.path.join(drawable, "preview.png"), 450)
    print("wrote watchface.xml, star.png, 56 moon phases (south + north), preview.png")


if __name__ == "__main__":
    main()
