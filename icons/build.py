"""Build OTIUM launcher icons: each app's own logo, every colour swapped for the nearest palette colour, on the clay tile."""
import colorsys
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).parent / "src"
ASSETS = Path(sys.argv[1])
A = "{http://schemas.android.com/apk/res/android}"
AAPT = "{http://schemas.android.com/aapt}"

PALETTE = {
    "light": {"terracotta": "#B4543C", "gold": "#9A671D", "bronze": "#C08A3E", "umber": "#7A5233", "aegean": "#2F6690",
              "verdigris": "#2B7A71", "tyrian": "#6E3B6E", "laurel": "#56713A"},
    "dark": {"terracotta": "#D2694D", "gold": "#D4A253", "bronze": "#C08A3E", "umber": "#B88D66", "aegean": "#74A8D1",
             "verdigris": "#62B7AC", "tyrian": "#B585B5", "laurel": "#9AB76E"},
}
PAPER, INK = "#F7F2E8", "#1F1C16"


def rgb(h: str) -> tuple[float, float, float, float]:
    """#RGB/#RRGGBB/#AARRGGBB -> r,g,b,a in 0..1."""
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    a = 1.0
    if len(h) == 8:
        a, h = int(h[:2], 16) / 255, h[2:]
    return int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a


def hexs(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{round(max(0, min(1, x)) * 255):02X}" for x in (r, g, b))


def remap(color: str, mode: str) -> tuple[str, float]:
    """Nearest palette hue, keeping the source's lightness so shading inside the logo survives."""
    r, g, b, a = rgb(color)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.18 or l > 0.93 or l < 0.08:
        # Reason: neutrals stay neutral but warm, so white/black/grey parts read as paper and ink
        pr, pg, pb, _ = rgb(PAPER)
        ir, ig, ib, _ = rgb(INK)
        return hexs(ir + (pr - ir) * l, ig + (pg - ig) * l, ib + (pb - ib) * l), a

    def hue_gap(p: str) -> float:
        ph = colorsys.rgb_to_hls(*rgb(p)[:3])[0]
        return min(abs(ph - h), 1 - abs(ph - h))

    target = min(PALETTE[mode].values(), key=hue_gap)
    th, tl, ts = colorsys.rgb_to_hls(*rgb(target)[:3])
    return hexs(*colorsys.hls_to_rgb(th, tl * 0.5 + l * 0.5, ts)), a


def recolor_svg(svg: str, mode: str) -> str:
    """Swap every hex colour (fill, stroke, stop-color, style) in an SVG string."""
    def sub(m: re.Match) -> str:
        c, a = remap(m.group(0), mode)
        return c
    return re.sub(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", sub, svg)


def vector_to_svg(xml: str, colors: dict[str, str], crop: bool) -> str:
    """Android VectorDrawable -> SVG. crop=True keeps the adaptive-icon safe zone (centre 72 of 108)."""
    root = ET.fromstring(xml)
    vw, vh = float(root.get(A + "viewportWidth")), float(root.get(A + "viewportHeight"))
    defs: list[str] = []

    def col(v: str | None) -> str | None:
        if v is None:
            return None
        return colors.get(v.split("/")[-1], v) if v.startswith("@") else v

    def paint(node: ET.Element, attr: str, kind: str) -> str:
        v = col(node.get(A + attr))
        for at in node.findall(AAPT + "attr"):
            if at.get("name") == "android:" + attr:
                gr = at.find("gradient")
                gid = f"g{len(defs)}"
                stops = "".join(f'<stop offset="{i.get(A + "offset")}" stop-color="{hexs(*rgb(i.get(A + "color"))[:3])}" stop-opacity="{rgb(i.get(A + "color"))[3]:.3f}"/>' for i in gr.findall("item"))
                if gr.get(A + "type") == "radial":
                    defs.append(f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="{gr.get(A + "centerX")}" cy="{gr.get(A + "centerY")}" r="{gr.get(A + "gradientRadius")}">{stops}</radialGradient>')
                else:
                    defs.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{gr.get(A + "startX")}" y1="{gr.get(A + "startY")}" x2="{gr.get(A + "endX")}" y2="{gr.get(A + "endY")}">{stops}</linearGradient>')
                return f' {kind}="url(#{gid})"'
        if not v:
            return f' {kind}="none"' if kind == "fill" else ""
        r, g, b, a = rgb(v)
        return f' {kind}="{hexs(r, g, b)}"' + (f' {kind}-opacity="{a:.3f}"' if a < 1 else "")

    def walk(node: ET.Element) -> str:
        out = ""
        for ch in node:
            if ch.tag == "group":
                px, py = float(ch.get(A + "pivotX", 0)), float(ch.get(A + "pivotY", 0))
                tx, ty = float(ch.get(A + "translateX", 0)), float(ch.get(A + "translateY", 0))
                sx, sy = float(ch.get(A + "scaleX", 1)), float(ch.get(A + "scaleY", 1))
                rot = float(ch.get(A + "rotation", 0))
                tf = f"translate({tx + px} {ty + py}) rotate({rot}) scale({sx} {sy}) translate({-px} {-py})"
                out += f'<g transform="{tf}">{walk(ch)}</g>'
            elif ch.tag == "path":
                attrs = paint(ch, "fillColor", "fill") + paint(ch, "strokeColor", "stroke")
                if ch.get(A + "strokeWidth"):
                    attrs += f' stroke-width="{ch.get(A + "strokeWidth")}"'
                if ch.get(A + "fillAlpha"):
                    attrs += f' fill-opacity="{ch.get(A + "fillAlpha")}"'
                if ch.get(A + "fillType") == "evenOdd":
                    attrs += ' fill-rule="evenodd"'
                out += f'<path d="{ch.get(A + "pathData")}"{attrs}/>'
        return out

    body = walk(root)
    vb = f"{vw * 18 / 108:g} {vh * 18 / 108:g} {vw * 72 / 108:g} {vh * 72 / 108:g}" if crop else f"0 0 {vw:g} {vh:g}"
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}"><defs>{"".join(defs)}</defs>{body}</svg>'


def adaptive(bg: str, fg_svg: str) -> str:
    """Adaptive icon as a rounded square: background colour + cropped foreground."""
    inner = re.search(r"<svg[^>]*>(.*)</svg>", fg_svg, re.S).group(1)
    vb = re.search(r'viewBox="([^"]+)"', fg_svg).group(1)
    x, y, w, h = map(float, vb.split())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{w * .24:g}" fill="{bg}"/>'
            f"{inner}</svg>")


def on_tile(logo_svg: str, mode: str) -> str:
    """Place a logo SVG on this mode's clay tile (tile template = the mind avatar with its glyph swapped out)."""
    tpl = (ASSETS / "avatars" / mode / "mind.svg").read_text()
    vb = re.search(r'viewBox="([^"]+)"', logo_svg).group(1)
    inner = re.search(r"<svg[^>]*>(.*)</svg>", logo_svg, re.S).group(1)
    # Reason: ids from different logos would collide once inlined, so prefix them
    inner = re.sub(r'id="([^"]+)"', r'id="l-\1"', inner)
    inner = re.sub(r"url\(#([^)]+)\)", r"url(#l-\1)", inner)
    inner = re.sub(r'href="#([^"]+)"', r'href="#l-\1"', inner)
    glyph = f'<svg x="-4" y="-4" width="72" height="72" viewBox="{vb}" xmlns:xlink="http://www.w3.org/1999/xlink">{inner}</svg>'
    return re.sub(r'(<g filter="url\(#emboss\)" transform="[^"]*">).*(</g>\n</svg>)', lambda m: m.group(1) + glyph + m.group(2), tpl, flags=re.S)


def shade(h: str, k: float) -> str:
    """k>0 lightens toward white, k<0 darkens toward black."""
    r, g, bl, _ = rgb(h)
    f = (lambda x: x + (1 - x) * k) if k > 0 else (lambda x: x * (1 + k))
    return hexs(f(r), f(g), f(bl))


def filled_tile(tile: str, logo_svg: str, mode: str) -> str:
    """Squircle filled with the app colour; logo mark on top, recoloured."""
    s = on_tile(logo_svg, mode)
    base = tile if mode == "light" else shade(tile, -.18)
    top, bot = shade(base, .14), shade(base, -.14)
    s = re.sub(r'(<linearGradient id="tile"[^>]*>)<stop offset="0" stop-color="#\w+"/><stop offset="1" stop-color="#\w+"/>',
               lambda m: m.group(1) + f'<stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bot}"/>', s)
    return s.replace('flood-opacity=".9"', 'flood-opacity=".5"')


def strip(svg: str, drop: list[int]) -> str:
    """Remove the container shapes (by index) so only the mark is left."""
    shapes = list(re.finditer(r"<(?:path|circle|rect|ellipse)\b[^>]*/>", svg))
    for i in sorted(drop, reverse=True):
        m = shapes[i]
        svg = svg[:m.start()] + svg[m.end():]
    return svg


def mono(svg: str, color: str) -> str:
    """Whole mark in one colour (the paper tone)."""
    svg = re.sub(r'fill="(?!none)[^"]+"', f'fill="{color}"', svg)
    return re.sub(r'stroke="(?!none)[^"]+"', f'stroke="{color}"', svg)


OPTICAL = {"phone": 1.07}
ON_CLAY = ("lissen",)


def normalize(marks: dict[str, str], fill: float = .70) -> dict[str, str]:
    """Measure each mark's drawn bounds in Chromium, then re-frame its viewBox so every mark is the same size."""
    import json
    import subprocess
    import tempfile
    page = "".join(f'<svg id="{a}" xmlns="http://www.w3.org/2000/svg" viewBox="{re.search(r'viewBox="([^"]+)"', s).group(1)}" width="200" height="200">'
                   f'{re.search(r"<svg[^>]*>(.*)</svg>", s, re.S).group(1)}</svg>' for a, s in marks.items())
    js = ("<script>const o={};document.querySelectorAll('body>svg').forEach(s=>{const b=s.getBBox();o[s.id]=[b.x,b.y,b.width,b.height]});"
          "document.body.insertAdjacentHTML('beforeend','<pre id=out>'+JSON.stringify(o)+'</pre>')</script>")
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
        f.write(f"<!doctype html><body>{page}{js}</body>")
    dom = subprocess.run(["chromium", "--headless=new", "--disable-gpu", "--virtual-time-budget=3000", "--dump-dom", f"file://{f.name}"],
                         capture_output=True, text=True).stdout
    boxes = json.loads(re.search(r'<pre id="out">(.*?)</pre>', dom, re.S).group(1))
    out = {}
    for a, s in marks.items():
        x, y, w, h = boxes[a]
        # Reason: size by visual area so compact and wide marks carry the same weight; cap the long side so nothing touches the edge
        side = max(max(w, h) / .94, (w * h) ** .5 / fill)
        # Reason: eye-check corrections on top of the area rule (>1 shrinks the mark)
        side *= OPTICAL.get(a, 1)
        cx, cy = x + w / 2, y + h / 2
        out[a] = re.sub(r'viewBox="[^"]+"', f'viewBox="{cx - side / 2:g} {cy - side / 2:g} {side:g} {side:g}"', s, count=1)
    return out


def main() -> None:
    X = HERE / "xml"
    src = {a: (HERE / f).read_text() for a, f in {
        "jellyfin": "jellyfin.svg", "newpipe": "newpipe.svg",
        "home-assistant": "home-assistant.svg", "element": "element.svg", "paperless": "paperless-ngx.svg",
        "wger": "wger.svg", "lissen": "lissen.svg", "immich": "immich.svg", "bitwarden": "bitwarden.svg",
        "kromite": "kromite.svg", "food": "food.svg", "music": "music.svg", "insurer": "insurer.svg"}.items()}
    k9c = {"app_logo_main": "#ff1744", "app_logo_highlight_light": "#ff4569", "app_logo_highlight_dark": "#d81a3d"}
    cmc = {"fg_app_icon_white": "#fefdf6", "fg_app_icon_release": "#ccdfca"}
    cat_fg = re.search(r"<svg[^>]*>(.*)</svg>", (X / "catima-fg.svg").read_text(), re.S).group(1)
    P = PALETTE["light"]
    paper = "#F7F2E8"
    # app -> (tile colour, mark svg, keep logo colours?)
    spec = {
        "home-assistant": (P["aegean"], mono(strip(src["home-assistant"], [0]), paper), False),
        "catima": (P["aegean"], f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="18 18 72 72">{cat_fg}</svg>', True),
        "newpipe": (P["terracotta"], mono(src["newpipe"], paper), False),
        # Reason: not mono(), which would paint over the mask that cuts the ring out; the source is already in paper
        "kromite": (P["bronze"], src["kromite"], False),
        # What Mercury does outside our apps; drawn in paper already
        "food": (P["terracotta"], src["food"], False),
        "music": (P["gold"], src["music"], False),
        "insurer": (P["umber"], src["insurer"], False),
        "wger": (P["aegean"], mono(strip(src["wger"], [0]), paper), False),
        "jellyfin": (shade(P["tyrian"], -.55), src["jellyfin"], True),
        "paperless": (P["laurel"], mono(src["paperless"], paper), False),
        # Reason: these two colour their shapes with style attributes, which mono() doesn't see
        "bitwarden": (P["umber"], mono(strip(src["bitwarden"], [0]).replace('style="fill:', 'fill="'), paper), False),
        "immich": (P["terracotta"], mono(src["immich"].replace('style="fill:', 'fill="'), paper), False),
        "k9-mail": (shade(P["terracotta"], .72), vector_to_svg((X / "k9-logo.xml").read_text(), k9c, crop=False), True),
        "element": (P["verdigris"], mono(strip(src["element"], [0]), paper), False),
        "comaps": (P["laurel"], vector_to_svg((X / "comaps-fg.xml").read_text(), cmc, crop=True), True),
        "tempus": (P["terracotta"], strip(vector_to_svg((X / "tempus-fg.xml").read_text(), {}, crop=True), [0]), True),
    }
    for a, (repo, c) in {"phone": ("Phone", P["laurel"]), "contacts": ("Contacts", P["terracotta"]),
                         "calendar": ("Calendar", P["tyrian"]), "gallery": ("Gallery", P["gold"]),
                         "messages": ("Messages", P["aegean"])}.items():
        spec[a] = (c, mono(vector_to_svg((X / f"fossify-{repo}-fg.xml").read_text(), {}, crop=True), paper), False)
    for mode in ("light", "dark"):
        out = ASSETS / "icons" / mode
        for old in out.glob("*.svg"):
            old.unlink()
        # Reason: Lissen keeps its own colours on the plain clay tile, by owner request
        marks = {a: (recolor_svg(svg, mode) if keep else svg) for a, (tile, svg, keep) in spec.items()}
        for a in ON_CLAY:
            marks[a] = recolor_svg(src[a], mode)
        marks = normalize(marks)
        for a, (tile, _, _) in spec.items():
            (out / f"{a}.svg").write_text(filled_tile(tile, marks[a], mode))
        for a in ON_CLAY:
            (out / f"{a}.svg").write_text(on_tile(marks[a], mode))


if __name__ == "__main__":
    main()
