"""Rebuild the four SVG figures and the Mermaid view of the BPMN process."""
import csv
import re
import textwrap
from pathlib import Path
from xml.etree import ElementTree as ET

DIAGRAMS = Path(__file__).resolve().parents[1] / "diagrams"
INK, EDGE, TEAL = "#172f3d", "#506778", "#14665f"
SVG = "http://www.w3.org/2000/svg"


def add(parent, kind, **attrs):
    return ET.SubElement(parent, kind, {k.replace("_", "-"): str(v) for k, v in attrs.items()})


def label(svg, x, y, value, size=16, color=INK, bold=False, align="middle"):
    lines = value.split("<br/>")
    for pos, line in enumerate(lines):
        baseline = y + (pos - (len(lines) - 1) / 2) * (size + 4) + size * .34
        item = add(svg, "text", x=x, y=round(baseline, 2), text_anchor=align,
                   font_size=size, font_weight=700 if bold else 400, fill=color)
        item.text = line


def box(svg, x, y, w, h, fill, stroke="none", **extra):
    return add(svg, "rect", x=x, y=y, width=w, height=h, fill=fill, stroke=stroke, **extra)


def canvas(w, h, title, subtitle=""):
    svg = ET.Element("svg", xmlns=SVG, width=str(w), height=str(h), viewBox=f"0 0 {w} {h}",
                     attrib={"font-family": "Arial, Helvetica, sans-serif", "role": "img"})
    add(svg, "title").text = title
    if subtitle:
        add(svg, "desc").text = subtitle
    marker = add(add(svg, "defs"), "marker", id="arrow", viewBox="0 0 10 10",
                 refX=9, refY=5, markerWidth=7, markerHeight=7, orient="auto")
    add(marker, "path", d="M 0 0 L 10 5 L 0 10 z", fill=EDGE)
    box(svg, 0, 0, w, h, "white")
    box(svg, 29, 21, 5, 28, TEAL)
    label(svg, 47, 36, title, 25, bold=True, align="start")
    if subtitle:
        label(svg, 47, 73, subtitle, 16, EDGE, align="start")
    return svg


def arrow(svg, points):
    add(svg, "polyline", points=points, fill="none", stroke=EDGE, stroke_width=2,
        stroke_linejoin="round", marker_end="url(#arrow)")


def write_svg(path, svg):
    ET.indent(svg, space="  ")
    ET.ElementTree(svg).write(path.with_suffix(".svg"), encoding="utf-8", xml_declaration=True)


def render_c4(path):
    # The Mermaid comments supply print coordinates. Names and relationships live in the DSL.
    types = {"System_Ext": "Внешняя система", "Person": "Человек", "System": "Система",
             "Container": "Контейнер", "ContainerDb": "Хранилище", "Component": "Компонент"}
    meta, settings, nodes, groups, edges = {}, {}, [], [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("title "):
            settings["title"] = line[6:]
        elif line.startswith("%% "):
            key, value = line[3:].split(" ", 1)
            if key == "node":
                identifier, *coords = value.split()
                meta[identifier] = list(map(int, coords))
            else:
                settings[key] = value
        elif match := re.fullmatch(r'(\w+)\((.+)\)(?: \{)?', line):
            kind = match[1]
            args = next(csv.reader([match[2]], skipinitialspace=True))
            if kind.endswith("_Boundary"):
                groups.append((args[1], list(map(int, settings["group"].split()))))
            elif kind == "Rel":
                anchor, points = settings["edge"].split(" | ")
                edges.append((args, list(map(int, anchor.split())), points))
            else:
                nodes.append((kind, args, meta[args[0]]))
    width, height = map(int, settings["canvas"].split())
    svg = canvas(width, height + 35, settings["title"], settings["subtitle"])
    for name, (x, y, w, h) in groups:
        box(svg, x, y, w, h, "#f7fafb", "#7d95a0", rx=8, stroke_dasharray="7 5")
        label(svg, x + w/2, y + 22, "Граница · " + name, 15, bold=True)
    for args, anchor, points in edges:
        arrow(svg, points)
    for args, (x, y), _ in edges:
        caption = args[2] + ("<br/>" + args[3] if len(args) > 3 else "")
        # A white halo keeps the caption legible when it sits over a vertical connector.
        group = add(svg, "g", stroke="white", stroke_width=5, stroke_linejoin="round",
                    paint_order="stroke")
        label(group, x, y, caption, 14)
    for kind, args, (x, y, w, h) in nodes:
        external = kind in {"Person", "System_Ext"}
        edge, fill = ("#8696a1", "#f0f3f5") if external else (TEAL, "#e4f2ef")
        box(svg, x, y, w, h, fill, edge, rx=8, stroke_width=1.5)
        label(svg, x+w/2, y+18, types[kind], 13, EDGE)
        label(svg, x+w/2, y+43, args[1], 19, bold=True)
        if len(args) == 4:
            label(svg, x+w/2, y+65, args[2], 13, TEAL)
        label(svg, x+w/2, y+(h+ (74 if len(args)==4 else 54))/2-2, args[-1], 14)
    if "footer" in settings:
        label(svg, 44, height-60, settings["footer"], 16, align="start")
    label(svg, 44, height+7, "Стрелка показывает направление передачи. Тип элемента указан в каждой карточке.", 14, EDGE, align="start")
    write_svg(path, svg)


def render_bpmn(path):
    root = ET.parse(path).getroot()
    process = root.find("{*}process")
    items = {e.get("id"): e for e in root.iter() if e.get("id")}
    shapes = root.findall(".//{*}BPMNShape")
    flows = root.findall(".//{*}BPMNEdge")
    svg = canvas(960, 1252, "BPMN · " + process.get("name"))

    def bounds(element):
        return [float(element.get(k)) for k in ("x", "y", "width", "height")]

    def outside_label(di, name):
        area = di.find("{*}BPMNLabel/{*}Bounds")
        if area is not None:
            x, y, w, h = bounds(area)
            lines = textwrap.wrap(name, width=max(5, int(w / 8.6)))
            label(svg, x+w/2, y+h/2, "<br/>".join(lines), 15)

    node_specs = {}
    for shape in shapes:
        item = items[shape.get("bpmnElement")]
        kind, name = item.tag.split("}")[-1], item.get("name", "")
        x, y, w, h = bounds(shape.find("{*}Bounds"))
        if kind in {"participant", "lane"}:
            box(svg, x, y, w, h, "#fafcfc" if kind == "lane" else "#e4f2ef", "#92a4ad")
            label(svg, x+w/2, y+16, name, 16, bold=True)
        elif kind == "textAnnotation":
            note = item.findtext("{*}text")
            add(svg, "path", d=f"M{x+12},{y} H{x} V{y+h} H{x+12}", fill="none", stroke=EDGE)
            wrapped = "<br/>".join(textwrap.wrap(note, width=int((w-26)/7.8)))
            label(svg, x+14, y+h/2, wrapped, 14, align="start")
        else:
            node_specs[item.get("id")] = (kind, name, x, y, w, h, shape)
    for di in flows:
        points = " ".join(p.get("x")+","+p.get("y") for p in di.findall("{*}waypoint"))
        if items[di.get("bpmnElement")].tag.endswith("}association"):
            add(svg, "polyline", points=points, fill="none", stroke=EDGE, stroke_dasharray="3 4")
        else:
            arrow(svg, points)
        outside_label(di, items[di.get("bpmnElement")].get("name", ""))
    for kind, name, x, y, w, h, shape in node_specs.values():
        cx, cy = x+w/2, y+h/2
        if kind.endswith("Event"):
            add(svg, "circle", cx=cx, cy=cy, r=w/2, fill="white", stroke=INK,
                stroke_width=4 if kind=="endEvent" else 1.8)
        elif kind == "exclusiveGateway":
            add(svg, "polygon", points=f"{cx},{y} {x+w},{cy} {cx},{y+h} {x},{cy}",
                fill="#fff3d7", stroke="#86662b", stroke_width=1.8)
            label(svg, cx, cy, "×", 25, bold=True)
        else:
            box(svg, x, y, w, h, "#e4f2ef" if kind=="serviceTask" else "#edf2f7",
                TEAL if kind=="serviceTask" else "#627a89", rx=10, stroke_width=1.6)
            label(svg, cx, cy, "<br/>".join(textwrap.wrap(name, width=int(w/10))), 17, bold=True)
        outside_label(shape, name)
    label(svg, 35, 1214, "Тонкий круг — начало, жирный — конец. Ромб × выбирает одну ветку или объединяет пути.", 15, EDGE, align="start")
    write_svg(path, svg)

    # Companion source for Mermaid editors, derived from the same BPMN objects and flows.
    lines = ["---", "title: " + process.get("name"), "---", "flowchart TB"]
    for lane in process.findall(".//{*}lane"):
        lines.append(f'  subgraph {lane.get("id")}["{lane.get("name")}"]')
        for ref in lane.findall("{*}flowNodeRef"):
            kind, name, *_ = node_specs[ref.text]
            shape = f'("{name}")'
            if kind.endswith("Event"):
                shape = f'(("{name}"))'
            elif kind == "exclusiveGateway":
                shape = '{"' + (name or "×") + '"}'
            lines.append("    step_" + ref.text + shape)
        lines.append("  end")
    for edge in process.findall("{*}sequenceFlow"):
        name = edge.get("name")
        lines.append(f'  step_{edge.get("sourceRef")} -->' + (f'|{name}|' if name else '') + ' step_' + edge.get("targetRef"))
    for association in process.findall("{*}association"):
        target = association.get("targetRef")
        note = items[target].findtext("{*}text")
        lines.append(f'  {target}["{note}"]')
        lines.append(f'  step_{association.get("sourceRef")} -.- {target}')
    lines.append("  style step_end stroke-width:4px")
    path.with_suffix(".mmd").write_text("\n".join(lines)+"\n", encoding="utf-8")


if __name__ == "__main__":
    render_bpmn(DIAGRAMS / "01-process.bpmn")
    for source in sorted(DIAGRAMS.glob("0[234]-*.mmd")):
        render_c4(source)
