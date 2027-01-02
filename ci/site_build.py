"""Public site: static HTML generated from content/. Standard library only, deterministic (no clock in the output),
so a day with nothing new produces no difference and therefore no commit."""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path

import pf

STALE_DAYS = 7
NOTE_FIELDS = ("id", "project", "title", "date", "updated", "stage", "verification", "public")
esc = lambda v: html.escape(str(v), quote=True)


def read_note(path: Path) -> dict:
    """Front matter between --- lines, then the body."""
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    match = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", text, re.S)
    if not match:
        raise ValueError(f"{path.name}: front matter missing")
    meta = {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in match.group(1).split("\n"))}
    missing = [k for k in NOTE_FIELDS if not meta.get(k)]
    if missing or not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,60}", meta.get("id", "")):
        raise ValueError(f"{path.name}: missing or invalid {missing or 'id'}")
    dt.date.fromisoformat(meta["date"]), dt.date.fromisoformat(meta["updated"])
    body = match.group(2).strip()
    return {**meta, "body": body, "hash": hashlib.sha256(re.sub(r"\s+", " ", body).encode()).hexdigest()}


PAPER_AREAS = {"Quantitative Finance": "quant", "Asset Allocation & Portfolio": "allocation", "Financial Risk Management": "risk",
               "Macro Forecasting & Nowcasting": "macro", "Market Regime Detection": "regime", "Econometrics & Time Series": "econometrics",
               "Financial Machine Learning": "ml", "News Analytics & NLP": "news", "Liquidity & Credit Risk": "credit"}
PAPER_STATUS = ("Review", "Candidate", "Pending", "Implemented", "Validated")
PAPER_FIELDS = ("title", "paper_title", "authors", "published", "revised", "venue", "peer_review", "link", "paper_id", "date", "area", "status",
                "summary", "read", "public")
PER_DAY = 5


def read_papers(folder: Path) -> list[dict]:
    """One review per file. A paper is reviewed once and a day holds at most PER_DAY of them."""
    out = []
    for path in sorted(folder.glob("*.md")):
        text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        match = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", text, re.S)
        if not match:
            raise ValueError(f"{path.name}: front matter missing")
        meta = {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in match.group(1).split("\n"))}
        bad = [k for k in PAPER_FIELDS if not meta.get(k)]
        bad += ["area"] if meta.get("area") not in PAPER_AREAS else []
        bad += ["status"] if meta.get("status") not in PAPER_STATUS else []
        bad += ["link"] if not meta.get("link", "").startswith("https://") else []
        bad += ["file name"] if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-[a-z0-9-]{2,60}", path.stem) else []
        if bad:
            raise ValueError(f"{path.name}: missing or invalid {bad}")
        dt.date.fromisoformat(meta["date"])
        out.append({**meta, "slug": path.stem, "body": match.group(2).strip()})
    ids = [p["paper_id"] for p in out]
    if len(ids) != len(set(ids)):
        raise ValueError("the same paper is reviewed twice")
    days = [p["date"] for p in out]
    if any(days.count(d) > PER_DAY for d in days):
        raise ValueError(f"more than {PER_DAY} reviews on one date")
    return sorted((p for p in out if p["public"] == "yes"), key=lambda p: (p["date"], p["slug"]), reverse=True)


def paper_pages(papers: list, write) -> None:
    """The list (by date), one list per area, the implementation candidates and the reviews themselves."""
    areas = [a for a in PAPER_AREAS if any(p["area"] == a for p in papers)]

    kind_of = lambda p: "프로젝트" if p.get("kind") == "project" else "논문"

    def menu(current):
        links = [("index.html", "전체"), ("type-paper.html", "논문"), ("type-project.html", "프로젝트"), *((f"area-{PAPER_AREAS[a]}.html", a) for a in areas), ("candidates.html", "구현 후보")]
        return '<nav class="lang" aria-label="분야">' + "".join(
            f'<a href="{href}"' + (' aria-current="page"' if href == current else "") + f">{esc(label)}</a>" for href, label in links) + "</nav>"

    def listed(rows):
        out, day = "", None
        for p in rows:
            if p["date"] != day:
                out += ("</ul>" if day else "") + f'<h2>{p["date"]}</h2><ul class="papers">'
                day = p["date"]
            out += (f'<li data-find="{esc(p["title"] + " " + p["paper_title"] + " " + p["area"])}"><a href="{p["slug"]}.html">{esc(p["title"])}</a>'
                    f'<p>{esc(p["summary"])}</p><span>{kind_of(p)} · {esc(p["area"])} · {esc(p["status"])}</span></li>')
        return out + "</ul>" if day else "<p>아직 없습니다.</p>"

    write("papers/index.html", "Paper Reviews", '<h1>Paper Reviews</h1><p class="meta">원문을 읽은 논문만 정리합니다. 읽을 만한 것이 없는 날은 비워 둡니다.</p>'
          + menu("index.html") + '<input type="search" data-filter placeholder="검색" aria-label="논문 검색">' + listed(papers), "Paper Reviews")
    for area in areas:
        name = f"area-{PAPER_AREAS[area]}.html"
        write(f"papers/{name}", area, f"<h1>{esc(area)}</h1>" + menu(name) + listed([p for p in papers if p["area"] == area]), "Paper Reviews")
    for name, label in (("type-paper.html", "논문"), ("type-project.html", "프로젝트")):
        write(f"papers/{name}", label, f"<h1>{label} 리뷰</h1>" + menu(name) + listed([p for p in papers if kind_of(p) == label]), "Paper Reviews")
    write("papers/candidates.html", "구현 후보", '<h1>구현 후보</h1><p class="meta">Candidate 계획만 있음 · Pending 보류 · Implemented 구현함 · Validated 검증함</p>'
          + menu("candidates.html") + listed([p for p in papers if p["status"] != "Review"]), "Paper Reviews")
    for p in papers:
        revised = f' · 수정 {p["revised"]}' if p["revised"] != p["published"] else ""
        # the bibliography is small, and follows the opening paragraphs when the review starts with them
        lead, mark, rest = p["body"].partition("\n## ")
        if not mark or p["body"].startswith("## "):
            lead, rest = "", p["body"]
        else:
            rest = "## " + rest
        when = (f'저장소 생성 {p["published"]} · 검토 버전 발표 {p["revised"]}' if p.get("kind") == "project" else f'최초 공개 {p["published"]}{revised}')
        biblio = (f'<div class="biblio"><a href="{esc(p["link"])}">{esc(p["paper_title"].strip(chr(34)))}</a><br>{esc(p["authors"])} · '
                  f'{when} · {esc(p["venue"])}<br>{esc(p["peer_review"])} · 읽은 범위: {esc(p["read"])}<br>'
                  f'정리 {p["date"]} · 상태 {esc(p["status"])}</div>')
        write(f"papers/{p['slug']}.html", p["title"],
              f'<p class="meta"><a href="index.html">Paper Reviews</a> · <a href="area-{PAPER_AREAS[p["area"]]}.html">{esc(p["area"])}</a></p>'
              f'<article class="review"><h1>{esc(p["title"])}</h1>{markdown(lead)}{biblio}{markdown(rest)}</article>', "Paper Reviews", p["summary"])


def diagram(lines: list[str]) -> str:
    """One chain per line: boxes separated by " > ", "title|detail"; a leading ! is a problem, + a fix, ? a plan."""
    rows = []
    for line in filter(str.strip, lines):
        boxes = []
        for part in line.split(" > "):
            part = part.strip()
            kind = {"!": " bad", "+": " good", "?": " plan"}.get(part[:1], "")
            title, _, detail = part[1 if kind else 0:].partition("|")
            boxes.append(f'<span class="bx{kind}"><b>{esc(title.strip())}</b>' + (f"<small>{esc(detail.strip())}</small>" if detail else "") + "</span>")
        rows.append('<div class="chain-row">' + '<i aria-hidden="true"></i>'.join(boxes) + "</div>")
    return '<div class="dg">' + "".join(rows) + "</div>"


def inline(text: str) -> str:
    codes: list[str] = []
    text = re.sub(r"`([^`]+)`", lambda m: codes.append(m.group(1)) or f"\x00{len(codes) - 1}\x00", text)
    maths: list[str] = []
    text = re.sub(r"\\\((.+?)\\\)", lambda m: maths.append(m.group(0)) or f"\x01{len(maths) - 1}\x01", text)
    text = esc(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[([^\]]+)\]\((https://[^)\s]+|[\w./#-]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\x01(\d+)\x01", lambda m: esc(maths[int(m.group(1))]), text)
    return re.sub(r"\x00(\d+)\x00", lambda m: f"<code>{esc(codes[int(m.group(1))])}</code>", text)


TEX_TOKEN = re.compile(r"\\(?:overset|stackrel)\{(?:[^{}]|\{[^{}]*\})*\}\{(?:=|\\l[e]q?|\\ge[q]?)\}"
                       r"|\\(?:begin|end)\{[^}]*\}|\\left(?![a-zA-Z])|\\right(?![a-zA-Z])|\\\\|\\\{|\\\}|\\[a-zA-Z]+|\\.|.", re.S)
CHAIN_MIN = 80  # visible characters; a shorter chain stays on one line


def align_chain(tex: str) -> str:
    """`a = b = c` that would run off the screen becomes `a = b` with every later `=` or bound under the first one.

    Only relations outside all brackets count, and a comma or \\quad starts a separate statement, so sets, sum limits
    and side conditions are never split.
    """
    tag = re.search(r"\s*\\tag\{[^}]*\}", tex)
    body = tex.replace(tag.group(0), "") if tag else tex
    if len(re.sub(r"\\[a-zA-Z]+|[{}_^\s]", "", body)) < CHAIN_MIN:
        return tex
    depth, position, chains, chain = 0, 0, [], []
    for match in TEX_TOKEN.finditer(body):
        token = match.group(0)
        if token in ("{", "(", "[", r"\{", r"\left") or token.startswith(r"\begin"):
            depth += 1
        elif token in ("}", ")", "]", r"\}", r"\right") or token.startswith(r"\end"):
            depth -= 1
        if depth:
            continue
        if token in ("=", r"\le", r"\ge", r"\leq", r"\geq") or token.startswith((r"\overset", r"\stackrel")):
            chain.append(match.start())
        elif token in (",", ";", r"\quad", r"\qquad", r"\iff", r"\Longrightarrow", r"\Rightarrow", r"\implies"):
            chains, chain = chains + [chain], []
        elif token in ("&", r"\\"):
            return tex  # already laid out by hand
    chains.append(chain)
    breaks = sorted(p for found in chains if len(found) > 1 for p in found[1:])
    first = sorted(found[0] for found in chains if len(found) > 1)
    if len(first) != 1:  # several chains side by side have no single column to align on
        return tex
    out, position = "", 0
    for place in [first[0], *breaks]:
        out += body[position:place].rstrip() + (" &" if place == first[0] else " \\\\\n&")
        position = place
    return "\\begin{aligned}\n" + out + body[position:] + "\n\\end{aligned}" + (tag.group(0) if tag else "")


def markdown(source: str) -> str:
    """The subset the notes use: headings, paragraphs, lists, tables, fenced code, and MathML passed through."""
    out, lines, i = [], source.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif box := re.match(r":::(def|thm|proof|ex|note|fix)\s*(.*)$", line):
            end = next((j for j in range(i + 1, len(lines)) if lines[j].strip() == ":::"), len(lines))
            kind, title = box.group(1), box.group(2) or {"proof": "Proof", "note": "참고", "fix": "교정"}.get(box.group(1), "")
            inner = markdown(chr(10).join(lines[i + 1:end]))
            out.append(f'<details class="bk proof"><summary class="bk-t">{inline(title)}</summary>{inner}</details>' if kind == "proof"  # folded until asked for
                       else f'<div class="bk {kind}"><p class="bk-t">{inline(title)}</p>{inner}</div>')
            i = end + 1
        elif line.startswith("```"):
            end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith("```")), len(lines))
            out.append(diagram(lines[i + 1:end]) if line[3:].strip() == "flow" else
                       f'<pre><code data-lang="{esc(line[3:].strip())}">{esc(chr(10).join(lines[i + 1:end]))}</code></pre>')
            i = end + 1
        elif line.strip() == "$$":  # LaTeX display block, typeset in the browser by MathJax
            end = next((j for j in range(i + 1, len(lines)) if lines[j].strip() == "$$"), len(lines))
            out.append(f'<div class="math">\\[{esc(align_chain(chr(10).join(lines[i + 1:end])))}\\]</div>')
            i = end + 1
        elif line.startswith("<math") and line.rstrip().endswith("</math>") and not re.search(r"<(script|a\s)|\son\w+=|href", line):
            out.append(f'<div class="math">{line}</div>')
            i += 1
        elif heading := re.match(r"(#{2,3}) (.+)", line):
            level = len(heading.group(1))
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            i += 1
        elif line.startswith("|"):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append(table(block[0], block[2:], raw=False))
        elif re.match(r"(- |\d+\. )", line):
            tag = "ul" if line.startswith("- ") else "ol"
            items = []
            while i < len(lines) and re.match(r"(- |\d+\. )", lines[i]):
                items.append(f"<li>{inline(re.sub(r'^(- |[0-9]+[.] )', '', lines[i]))}</li>")
                i += 1
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
        else:
            block = []
            while i < len(lines) and lines[i].strip() and not re.match(r"(```|:::|\$\$|<math|#{2,3} |\||- |\d+\. )", lines[i]):
                block.append(lines[i])
                i += 1
            out.append(f"<p>{inline(' '.join(block or [lines[i]]))}</p>")
            i += not block
    return "\n".join(out)


def table(head: list, rows: list, raw: bool = False) -> str:
    cell = (lambda v: str(v)) if raw else inline
    return ('<div class="scroll"><table><thead><tr>' + "".join(f"<th>{cell(h)}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{cell(c)}</td>" for c in row) + "</tr>" for row in rows) + "</tbody></table></div>")


# ---- data flow diagram -------------------------------------------------------------------------------------------------
BOX_W, BOX_H, COLUMN_X = 150, 46, (10, 300, 600)


def routes(system: dict) -> tuple[dict, list]:
    """Orthogonal paths: every edge gets its own lane and its own ports, so no two run along each other."""
    boxes = {n[0]: (COLUMN_X[n[3]], n[4], BOX_W, BOX_H) for n in system["flow_nodes"]}
    column = {n[0]: n[3] for n in system["flow_nodes"]}
    sides: dict = {}
    plan = []
    for index, (a, b, kind, label) in enumerate(system["flows"]):
        if column[a] == column[b] and kind == "concept":
            plan.append((index, a, b, kind, label, "bottom", "top"))
            continue
        side_a, side_b = ("left", "left") if column[a] == column[b] else ("right", "left") if column[a] < column[b] else ("left", "right")
        sides.setdefault((a, side_a), []).append((index, "a", boxes[b][1]))
        sides.setdefault((b, side_b), []).append((index, "b", boxes[a][1]))
        plan.append((index, a, b, kind, label, side_a, side_b))
    ports = {}
    for (node, side), users in sides.items():
        x, y, w, h = boxes[node]
        for slot, (index, end, _) in enumerate(sorted(users, key=lambda u: (u[2], u[0])), 1):
            ports[index, end] = (x if side == "left" else x + w, round(y + h * slot / (len(users) + 1), 1))
    lanes = {0: 0, 1: 0}
    paths = []
    for index, a, b, kind, label, side_a, side_b in plan:
        if side_a == "bottom":
            x = boxes[a][0] + BOX_W / 2
            points = [(x, boxes[a][1] + BOX_H), (x, boxes[b][1])]
        else:
            start, end = ports[index, "a"], ports[index, "b"]
            if column[a] == column[b]:  # loop through the gutter left of the column
                lane = COLUMN_X[column[a]] - 22
            else:
                gutter = min(column[a], column[b])
                lane = COLUMN_X[gutter] + BOX_W + 14 + 13 * lanes[gutter]
                lanes[gutter] += 1
            points = [start, (lane, start[1]), (lane, end[1]), end]
        paths.append({"a": a, "b": b, "kind": kind, "label": label, "points": points})
    return boxes, paths


def diagram_problems(system: dict) -> list[str]:
    """No line may cross a box, and no two lines may run along each other."""
    boxes, paths = routes(system)
    problems, segments = [], []
    for p in paths:
        for (x1, y1), (x2, y2) in zip(p["points"], p["points"][1:]):
            seg = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2), p["a"] + ">" + p["b"])
            for name, (x, y, w, h) in boxes.items():
                if seg[0] < x + w - 0.5 and seg[2] > x + 0.5 and seg[1] < y + h - 0.5 and seg[3] > y + 0.5:
                    problems.append(f"{seg[4]} crosses {name}")
            for other in segments:
                for fixed, low, high in ((0, 1, 3), (1, 0, 2)):
                    if seg[fixed] == seg[fixed + 2] and other[fixed] == other[fixed + 2] and abs(seg[fixed] - other[fixed]) < 6 \
                            and min(seg[high], other[high]) - max(seg[low], other[low]) > 1 and other[4] != seg[4]:
                        problems.append(f"{seg[4]} runs along {other[4]}")
            segments.append(seg)
    return sorted(set(problems))


def flow_svg(system: dict, root: str) -> str:
    boxes, paths = routes(system)
    nodes = {n[0]: n for n in system["flow_nodes"]}
    lines = "".join(
        f'<path class="{p["kind"]}" data-a="{p["a"]}" data-b="{p["b"]}" d="M' + " L".join(f"{x} {y}" for x, y in p["points"])
        + f'" marker-end="url(#arrow)"><title>{esc(nodes[p["a"]][1])} → {esc(nodes[p["b"]][1])}: {esc(p["label"])}</title></path>' for p in paths)
    shapes = ""
    for key, (x, y, w, h) in boxes.items():
        _, label, sub, _, _, link = nodes[key]
        body = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/><text x="{x + 10}" y="{y + 19}">{esc(label)}</text>'
                f'<text class="sub" x="{x + 10}" y="{y + 36}">{esc(sub)}</text>')
        shapes += (f'<a href="{root}projects/{link}.html" data-id="{key}">{body}</a>' if link else f'<g data-id="{key}" tabindex="0">{body}</g>')
    listed = table(["보내는 곳", "받는 곳", "내용"], [[nodes[a][1], nodes[b][1], label + ("" if kind == "data" else " (개념 연관)")] for a, b, kind, label in system["flows"]])
    return (f'<figure class="flow"><svg viewBox="-20 0 780 400" role="img" aria-label="프로젝트 데이터 흐름"><defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">'
            f'<path d="M0 0L8 4L0 8z"/></marker></defs>{lines}{shapes}</svg><figcaption>실선은 코드·설정에서 확인한 데이터 흐름, 점선은 주제 연관.</figcaption></figure>'
            f'<details class="flow-list"><summary>흐름 목록</summary>{listed}</details>')


def layer_map(system: dict, root: str) -> str:
    """Rows are layers, columns are projects. A grid has no connecting lines, so nothing can overlap."""
    cols = [(pid, name) for pid, name in system["projects"]]
    head = "".join(f'<button type="button" data-col="{pid}" aria-pressed="true" title="이 프로젝트 접기·펼치기">{esc(name)}</button>' for pid, name in cols)
    rows = ""
    for key, title in system["layers"]:
        cells = ""
        for pid, name in cols:
            found = [m[2] for m in system["modules"] if m[0] == pid and m[1] == key]
            link = f"{root}projects/{pid}.html" if pid != "shared" else f"{root}projects/index.html"
            anchor = f"#layer-{key}" if pid != "shared" else ""
            cells += (f'<div class="cell" data-col="{pid}" data-empty="{int(not found)}"><a class="who" href="{link}">{esc(name)}</a><ul>'
                      + "".join(f'<li><a href="{link}{anchor}">{esc(label)}</a></li>' for label in found) + "</ul></div>")
        rows += f'<details class="layer" open><summary>{esc(title)}</summary><div class="cells">{cells}</div></details>'
    return f'<div class="map"><div class="cols">{head}</div>{rows}</div>'


# ---- pages -------------------------------------------------------------------------------------------------------------
NAV = (("index.html", "홈"), ("notes/index.html", "일지"), ("papers/index.html", "Paper Reviews"), ("projects/index.html", "프로젝트"), ("courses/index.html", "Lecture Notes"), ("research/index.html", "연구"), ("methods.html", "방법론"), ("changelog.html", "로그"))
HOME = ("guide", "journal", "projects")  # what the first page shows unless the owner chooses otherwise


def ordered_nav(settings: dict) -> list:
    """Tabs in the order set in settings.menu_order; tabs it does not name keep their place after them."""
    order = settings.get("menu_order", [])
    return sorted(NAV, key=lambda item: order.index(item[0]) if item[0] in order else len(order))


def asset(name: str) -> str:
    """Changes with the file, so a phone does not keep showing yesterday's script and style."""
    return hashlib.sha256((pf.WS / "web" / name).read_bytes()).hexdigest()[:8]


def page(path: str, title: str, body: str, section: str, system: dict, repository: str, description: str = "") -> str:
    root = "../" * path.count("/")
    settings = system.get("settings", {})
    shown = settings.get("menu", {})
    theme = settings.get("theme", "auto")
    fallback = '(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light")' if theme not in ("dark", "light") else f'"{theme}"'
    nav = "".join(f'<a href="{root}{href}"' + (' aria-current="page"' if label == section else "") + f">{label}</a>" for href, label in ordered_nav(settings) if shown.get(href, True))
    source = f' · <a href="{repository}">GitHub</a>' if repository else ""
    typeset = '<script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"></script>\n' if r"\[" in body or r"\(" in body else ""
    full = system["title"] if path == "index.html" else f"{title} · {system['title']}"
    return (f'<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<meta name="description" content="{esc(description or system["tagline"])}">\n<title>{esc(full)}</title>\n'
            f'<script>document.documentElement.dataset.theme=localStorage.getItem("theme")||{fallback}</script>\n'
            f'{typeset}<link rel="stylesheet" href="{root}style.css?v={asset("style.css")}">\n</head>\n<body>\n<a class="skip" href="#main">본문으로</a>\n'
            f'<header><div class="visits">오늘 - / 전체 -</div>'
            f'<a class="brand" href="{root}index.html">{esc(system["title"])}</a><nav aria-label="주 메뉴">{nav}</nav><button id="theme" type="button" aria-label="밝기 전환">◐</button></header>\n'
            f'<main id="main">\n{body}\n</main>\n<footer>투자 권유가 아닙니다. 원천 데이터와 비공개 코드는 포함하지 않습니다 · 방문 통계는 GoatCounter로 쿠키 없이 집계합니다{source}</footer>\n'
            f'<script src="{root}app.js?v={asset("app.js")}"></script>\n</body>\n</html>\n')


def note_list(notes: list, root: str, names: dict) -> str:
    return '<ul class="list">' + "".join(
        f'<li data-find="{esc(n["title"] + " " + names.get(n["project"], n["project"]) + " " + n["stage"] + " " + n.get("tags", ""))}"><time>{n["date"]}</time>'
        f'<a href="{root}notes/{n["id"]}.html">{esc(n["title"])}</a><span>{esc(names.get(n["project"], n["project"]))}</span></li>' for n in notes) + "</ul>"


def started(p: dict) -> str:
    return p.get("started") or (p.get("milestones") or [{"date": "-"}])[0]["date"]


def project_doc(pid: str) -> tuple[str, str]:
    """(introduction, formulas) of one project; the formulas also make up the methods page."""
    path = pf.WS / "content" / "projects" / f"{pid}.md"
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n") if path.is_file() else ""
    intro, _, method = text.partition("\n## 방법론\n")
    return intro.strip(), method.strip()


def log_box(rows: list, root: str, names: dict, anchors: bool = False) -> str:
    """Newest first, one line each, scrolled inside its own frame."""
    lines = ""
    for date, project, text, link in rows:
        mark = link.partition("#")[2]
        body = esc(text) if mark else f'<a href="{root}{link}">{esc(text)}</a>'
        ident = f' id="{mark}"' if anchors and mark else ""
        lines += f'<li{ident} data-find="{esc(text + " " + names.get(project, project))}"><time>{date}</time><span>{esc(names.get(project, project))}</span><p>{body}</p></li>'
    return f'<ol class="log" tabindex="0">{lines}</ol>'


def read_course(folder: Path) -> dict:
    """A book: index.md (title, summary, chapter headings) and one file per section, in file-name order."""
    def doc(path):
        text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        head, _, body = text.removeprefix("---\n").partition("\n---\n")
        meta = {k.strip(): v.strip() for k, _, v in (x.partition(":") for x in head.split("\n"))}
        return {**meta, "body": body.strip(), "slug": path.stem}
    sections = [doc(p) for p in sorted(folder.glob("*.md")) if p.stem != "index"]
    # ko/<same name>.md holds the Korean text (no front matter). Offered only when the whole book has one.
    wanted = ["index", *(s["slug"] for s in sections)]
    found = {name: path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip() for name in wanted if (path := folder / "ko" / f"{name}.md").is_file()}
    return {**doc(folder / "index.md"), "id": folder.name, "sections": sections, "ko": found if len(found) == len(wanted) else {}}


def course_toc(course: dict, current: str = "") -> str:
    out, chapter = "", None
    for s in course["sections"]:
        if s.get("chapter") != chapter:
            out += ("</ol>" if chapter else "") + f'<h3>{inline(s.get("chapter", ""))}</h3><ol class="toc">'
            chapter = s.get("chapter")
        mark = ' aria-current="page"' if s["slug"] == current else ""
        out += f'<li><a href="{s["slug"]}.html"{mark}>{inline(s["title"])}</a></li>'
    return out + ("</ol>" if chapter else "")


def stale_projects(catalog: dict, pages: dict) -> dict[str, str]:
    """A description older than the code it describes (by more than a week) says so on the page."""
    export = pf.load(pf.REPORTS / "export.json", {"projects": {}})
    result = {}
    for project in catalog["projects"]:
        pid = project["project_id"]
        changed, as_of = export["projects"].get(pid, {}).get("latest_change"), pages.get(pid, {}).get("as_of")
        if changed and as_of and (dt.date.fromisoformat(changed) - dt.date.fromisoformat(as_of)).days > STALE_DAYS:
            result[pid] = as_of
    return result


def forbidden() -> dict:
    rules = {**pf.BLOCK, **pf.REVIEW, "windows_path": r"(?i)\b[C-Z]:\\", "private_address": r"\b(100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])|192\.168|10)\.\d{1,3}\.\d{1,3}(\.\d{1,3})?\b"}
    if excluded := pf.MANIFEST.get("remote_excluded"):
        rules["excluded_project"] = r"(?i)\b(" + "|".join(map(re.escape, excluded)) + r")\b"
    return rules


def data() -> tuple:
    import remote
    system = pf.load(pf.WS / "content" / "system.json")
    catalog = remote.strip("catalog.json", pf.load(pf.WS / "content" / "catalog.json"))
    pages = pf.load(pf.WS / "content" / "pages.json")
    notes = sorted((read_note(p) for p in (pf.WS / "content" / "notes").glob("*.md")), key=lambda n: (n["date"], n["id"]), reverse=True)
    hidden = {p["project_id"] for p in catalog["projects"] if p.get("hidden")}
    system["projects"] = [p for p in system["projects"] if p[0] not in hidden]
    system["modules"] = [m for m in system["modules"] if m[0] not in hidden]
    system["flow_nodes"] = [n for n in system["flow_nodes"] if n[0] not in hidden and n[5] not in hidden]
    kept = {n[0] for n in system["flow_nodes"]}
    system["flows"] = [f for f in system["flows"] if f[0] in kept and f[1] in kept]
    order = [pid for pid, _ in system["projects"]]
    catalog["projects"] = sorted((p for p in catalog["projects"] if not p.get("hidden")),
                                 key=lambda p: order.index(p["project_id"]) if p["project_id"] in order else len(order))
    ids = [n["id"] for n in notes]
    if len(ids) != len(set(ids)) or len({n["hash"] for n in notes}) != len(notes):
        raise ValueError("duplicate note id or body")
    return system, catalog, pages, [n for n in notes if n["public"] == "yes"]


def build() -> dict:
    system, catalog, pages, notes = data()
    out, docs = pf.OUT / "public", pf.OUT / "public" / "docs"
    out.mkdir(parents=True, exist_ok=True)
    for child in out.iterdir():
        if child.name != ".git":
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    remote_url = pf.load(pf.WS / "approval.json", {}).get("public", {}).get("remote", "")
    repository = remote_url.removesuffix(".git") if remote_url.startswith("https://") else ""
    projects = {p["project_id"]: p for p in catalog["projects"]}
    names = {pid: name for pid, name in system["projects"]}
    stale = stale_projects(catalog, pages)
    exported = pf.PRIVATE / "projects"
    folders = {p["id"]: p["dir"] for p in pf.MANIFEST["projects"]}
    # A box on the map exists only if its file does. A vanished file drops the box and is reported.
    missing = [f"{m[0]}/{m[3]}" for m in system["modules"]
               if m[3] and m[0] in folders and exported.is_dir() and not (exported / folders[m[0]] / m[3]).is_file()]
    system["modules"] = [m for m in system["modules"] if f"{m[0]}/{m[3]}" not in missing]
    problems = diagram_problems(system)

    def write(path, title, body, section, description=""):
        pf.save(docs / path, page(path, title, body, section, system, repository, description))

    daily = [n for n in notes if n.get("kind") == "daily"]  # everything else is one line in the log
    timeline = sorted([(n["date"], n["project"], "일지: " + n["title"], f"notes/{n['id']}.html") for n in daily]
                      + [(n["date"], n["project"], f"{n['title']} ({n['verification']})", f"changelog.html#{n['id']}") for n in notes if n not in daily]
                      + [(m["date"], p["project_id"], m["title"], f"projects/{p['project_id']}.html") for p in catalog["projects"] for m in p.get("milestones", [])]
                      + [(e["date"], e["project"], e["title"], e.get("link") or "changelog.html") for e in pf.load(pf.WS / "content" / "changelog.json", [])],
                      reverse=True)
    changes = lambda rows, root: '<ul class="list">' + "".join(
        f'<li><time>{d}</time><a href="{root}{link}">{esc(t)}</a><span>{esc(names.get(p, p))}</span></li>' for d, p, t, link in rows) + "</ul>"
    project_rows = lambda root: '<ul class="rows">' + "".join(
        f'<li data-find="{esc(" ".join([p["project_name"], p["description"], *p["technologies"], *p["methods"]]))}"><a href="{root}projects/{pid}.html">{esc(names[pid])}</a>'
        f'<p>{esc(p["description"])}</p><span>{esc(p["status"])} · {started(p)} 시작</span></li>' for pid, p in projects.items()) + "</ul>"

    papers = read_papers(pf.WS / "content" / "papers")
    books = pf.WS / "content" / "courses"
    book_titles = [(read_course(f)["title"], f"courses/{f.name}/index.html") for f in sorted(books.glob("*")) if (f / "index.md").is_file()] if books.is_dir() else []
    # one search box on the first page over everything that has its own page
    found = ([("일지", n["date"], n["title"], f"notes/{n['id']}.html", names.get(n["project"], n["project"]) + " " + n.get("tags", "")) for n in daily]
             + [("논문", p["date"], p["title"], f"papers/{p['slug']}.html", p["paper_title"] + " " + p["area"] + " " + p["summary"]) for p in papers]
             + [("프로젝트", "", names[pid], f"projects/{pid}.html", p["project_name"] + " " + p["description"]) for pid, p in projects.items()]
             + [("강의노트", "", title, link, "") for title, link in book_titles]
             + [("로그", n["date"], n["title"], f"changelog.html#{n['id']}", names.get(n["project"], n["project"])) for n in notes if n not in daily])
    search = ('<input type="search" data-site placeholder="검색: 일지, 논문, 프로젝트, 강의노트" aria-label="블로그 전체 검색"><ul class="found" hidden>'
              + "".join(f'<li data-site-item="{esc(title + " " + extra + " " + kind)}"><span>{kind}</span><a href="{link}">{esc(title)}</a><time>{date}</time></li>'
                        for kind, date, title, link, extra in found) + '<li class="none">찾는 글이 없습니다.</li></ul>')
    guide = (("papers/index.html", "Paper Reviews", f"읽은 논문과 구현 후보 {len(papers)}편"), ("notes/index.html", "일지", "연구하면서 막힌 것과 고친 것"),
             ("projects/index.html", "프로젝트", "무엇을 왜 만드는지, 전체 구조"), ("courses/index.html", "Lecture Notes", "공부한 내용을 정리한 강의노트"),
             ("methods.html", "방법론", "프로젝트에서 쓰는 계산식"), ("changelog.html", "로그", "날짜별 짧은 변경 기록"))
    recent = lambda title, more, rows: (f'<section><h2>{title}</h2><ul class="recent">' + "".join(
        f'<li><time>{date}</time><a href="{link}">{esc(text)}</a></li>' for date, text, link in rows) + f'</ul><p class="more"><a href="{more}">전체 보기</a></p></section>')

    home = {"guide": lambda: '<ul class="guide">' + "".join(f'<li><a href="{link}"><b>{label}</b><span>{esc(text)}</span></a></li>' for link, label, text in guide) + "</ul>",
            "journal": lambda: '<div class="two">' + recent("최근 일지", "notes/index.html", [(n["date"], n["title"], f"notes/{n['id']}.html") for n in daily[:5]])
            + (recent("최근 논문 리뷰", "papers/index.html", [(p["date"], p["title"], f"papers/{p['slug']}.html") for p in papers[:5]]) if papers else "") + "</div>",
            "flow": lambda: f'<h2>데이터 흐름</h2>{flow_svg(system, "")}',
            "layers": lambda: f'<h2>레이어</h2>{layer_map(system, "")}',
            "projects": lambda: f'<h2>프로젝트</h2>{project_rows("")}',
            "log": lambda: f'<h2>로그</h2>{log_box(timeline[:40], "", names)}'}
    for key, block in system.get("settings", {}).get("blocks", {}).items():  # sections written in the online editor
        home["block:" + key] = lambda block=block: f'<h2>{esc(block.get("title", ""))}</h2>{markdown(block.get("text", ""))}'
    wanted = system.get("settings", {}).get("home", list(HOME))  # an empty list means an empty home page
    write("index.html", system["title"], f'<p class="lead">{esc(system["tagline"])}</p>' + search + "".join(home[k]() for k in wanted if k in home), "홈")
    write("projects/index.html", "Projects", f'<h1>프로젝트</h1><input type="search" data-filter placeholder="검색: 방법, 기술, 프로젝트" aria-label="프로젝트 검색">{project_rows("../")}'
          f'<h2>데이터 흐름</h2>{flow_svg(system, "../")}<h2>레이어</h2>{layer_map(system, "../")}', "프로젝트")

    for pid, p in projects.items():
        extra = {"pipeline": [], "scope": [], "tests": [], "rejected": [], "as_of": "", **pages.get(pid, {})}
        chain = '<ol class="chain">' + "".join(f"<li><b>{esc(a)}</b><span>{esc(b)}</span></li>" for a, b in extra["pipeline"]) + "</ol>"
        layers = "".join(
            f'<details id="layer-{key}" class="stack" open><summary>{esc(title)}</summary><ul>' + "".join(f"<li>{esc(m[2])}</li>" for m in found) + "</ul></details>"
            for key, title in system["layers"] if (found := [m for m in system["modules"] if m[0] == pid and m[1] == key]))
        flows = [[esc(names.get(a, a) if a in names else next(n[1] for n in system["flow_nodes"] if n[0] == a)),
                  esc(names.get(b, b) if b in names else b), esc(label)] for a, b, kind, label in system["flows"] if kind == "data" and pid in (a, b)]
        items = lambda values: "<ul>" + "".join(f"<li>{inline(v)}</li>" for v in values) + "</ul>"
        compare = extra.get("compare")
        note = f'<p class="stale">이 설명은 {stale[pid]} 기준이며 이후 코드가 바뀌었습니다.</p>' if pid in stale else ""
        intro, method = project_doc(pid)
        facts = table(["항목", "내용"], [["시작", f'{p["started"]} (OpenCode 첫 작업)' if p.get("started") else f'{started(p)} (문서 기록 기준)'],
                                        ["상태", p["status"]], ["지금 하는 일", p["current_phase"]], ["사용 기술", ", ".join(p["technologies"])]])
        body = (f'<h1>{esc(names[pid])}</h1><p class="lead">{esc(p["project_name"])} · {esc(p["status"])}</p>{note}'
                f'{facts}{markdown(intro)}<h2>구조</h2>{chain}{layers}'
                + (f'<h2>데이터 흐름</h2>{table(["보내는 곳", "받는 곳", "내용"], flows, raw=True)}' if flows else "")
                + (markdown("## 방법론\n" + method) if method else f'<h2>방법</h2>{items(p["methods"])}') + (f'<h3>{esc(compare["title"])}</h3>{table(compare["head"], compare["rows"])}' if compare else "")
                + f'<h2>구현 범위</h2>{items(extra["scope"])}<h2>검증</h2>{table(["확인한 것", "결과", "날짜"], extra["tests"])}'
                + ('' if intro else f'<h2>한계</h2>{items(p["limits"])}')
                + (f'<h2>채택하지 않은 방법</h2>{table(["방법", "이유"], extra["rejected"])}' if extra["rejected"] else "")
                + ('' if intro else f'<h2>남은 과제</h2>{items(p["next"])}') + (f'<h2>연구 글</h2>{note_list(posts, "../", names)}' if (posts := [n for n in daily if n["project"] == pid]) else "")
                + '<p class="meta"><a href="../changelog.html">전체 변경 로그</a></p>')
        write(f"projects/{pid}.html", names[pid], body, "프로젝트", p["description"])

    areas = sorted({a for p in projects.values() for a in p["research"]})
    write("research/index.html", "연구", "<h1>연구</h1>" + "".join(
        f"<h2>{esc(area)}</h2>" + '<ul class="rows">' + "".join(
            f'<li><a href="../projects/{pid}.html">{esc(names[pid])}</a><p>{esc(" · ".join(p["methods"][:3]))}</p></li>' for pid, p in projects.items() if area in p["research"]) + "</ul>"
        for area in areas), "연구")
    collected = "".join(f'<h2><a href="projects/{pid}.html">{esc(names[pid])}</a></h2>' + markdown(method)
                        for pid in projects if (method := project_doc(pid)[1]))
    write("methods.html", "방법론", '<h1>방법론</h1>' + collected, "방법론")
    write("notes/index.html", "일지", f'<h1>일지</h1><p class="meta">하루에 한 편, 그날 한 일을 그림으로.</p>{note_list(daily, "../", names)}', "일지")

    for n in daily:
        series = sorted((x for x in daily if n.get("series") and x.get("series") == n["series"]), key=lambda x: (x["date"], x["id"]))
        linked = [x for x in daily if x["id"] == n.get("follows") or x.get("follows") == n["id"]]
        related = ""
        if len(series) > 1:
            related += f'<nav class="series" aria-label="시리즈"><p>{esc(n["series"])}</p><ol>' + "".join(
                f'<li><a href="{x["id"]}.html"' + (' aria-current="page"' if x is n else "") + f'>{esc(x["title"])}</a></li>' for x in series) + "</ol></nav>"
        if linked:
            related += "<p>이어지는 글: " + ", ".join(f'<a href="{x["id"]}.html">{esc(x["title"])}</a>' for x in linked) + "</p>"
        owner = f'<a href="../projects/{n["project"]}.html">{esc(names[n["project"]])}</a>' if n["project"] in projects else esc(names.get(n["project"], n["project"]))
        updated = f" · 수정 {n['updated']}" if n["updated"] != n["date"] else ""
        write(f"notes/{n['id']}.html", n["title"],
              f'<article><h1>{esc(n["title"])}</h1><p class="meta"><time>{n["date"]}</time>{updated} · {owner} · {esc(n["stage"])}<br>검증: {esc(n["verification"])}' + (f"<br>태그: {esc(n['tags'])}" if n.get("tags") else "") + '</p>'
              f'{markdown(n["body"])}{related}</article>', "일지", n["title"])
    write("changelog.html", "로그", f'<h1>로그</h1><input type="search" data-filter placeholder="검색" aria-label="로그 검색">{log_box(timeline, "", names, anchors=True)}', "로그")

    paper_pages(papers, write)

    root_courses = pf.WS / "content" / "courses"
    courses = [read_course(f) for f in sorted(root_courses.glob("*")) if (f / "index.md").is_file()] if root_courses.is_dir() else []
    # A book may name one picture (`cover:` in index.md, kept next to it); it is shown in the list and on the book page.
    cover = lambda c, root: f'<img class="cover" src="{root}{esc(c["cover"])}" alt="{esc(c["title"])} 표지">' if c.get("cover") else ""
    for c in courses:
        if c.get("cover"):
            target = docs / "courses" / c["id"] / c["cover"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root_courses / c["id"] / c["cover"], target)
    # Password-locked lecture notes: static/locked/<slug>.json holds ciphertext only; web/locked.js opens it in the browser.
    notes_locked = [(slug, title) for slug, title in (("quant-study", "Quant Study Book"), ("financial-mathematics-2", "Financial Mathematics (19.4 -)"),
                                                  ("diffusion-pde", "Diffusion Processes, Random Processes and PDE"))
                    if (pf.WS / "static" / "locked" / f"{slug}.json").is_file()]
    has_locked = bool(notes_locked)
    locked = "".join(f'<li><div><a href="{slug}/index.html">{esc(title)}</a><p>Private lecture notes. A password is required.</p><span>locked</span></div></li>'
                     for slug, title in notes_locked)
    for slug, title in notes_locked:
        viewer = (f'<link rel="stylesheet" href="../../locked.css?v={asset("locked.css")}">'
                  f'<div id="locked" data-source="../../locked/{slug}.json"><h1>{esc(title)}</h1>'
                  '<p>비밀번호를 입력해야 볼 수 있는 강의노트입니다.</p><form><input type="password" autocomplete="current-password" aria-label="비밀번호">'
                  '<button type="submit">열기</button><output></output></form></div>'
                  '<div id="book" hidden><aside id="side"><button id="menu" type="button">목차</button>'
                  '<input id="q" type="search" placeholder="본문 검색" aria-label="본문 검색"><div id="hits"></div><ul id="toc"></ul></aside>'
                  '<div id="content"></div></div>'
                  '<script>document.body.classList.add("has-book")</script>'
                  '<script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"></script>'
                  f'<script defer src="../../locked.js?v={asset("locked.js")}"></script>')
        write(f"courses/{slug}/index.html", title, viewer, "Lecture Notes")
    write("courses/index.html", "Lecture Notes", "<h1>Lecture Notes</h1><ul class=\"books\">" + locked + "".join(
        f'<li>{cover(c, c["id"] + "/")}<div><a href="{c["id"]}/index.html">{esc(c["title"])}</a><p>{inline(c.get("summary", ""))}</p><span>{len(c["sections"])}개 절</span></div></li>' for c in courses) + "</ul>", "Lecture Notes")
    for c in courses:
        # English is the original; a book with a full ko/ folder also gets the same pages in Korean.
        for folder in ["", "ko/"] if c["ko"] else [""]:
            body = lambda s: c["ko"][s["slug"]] if folder else s["body"]
            here = lambda slug: ("../" if folder else "") + ("" if folder else "ko/") + f"{slug}.html"

            def switch(slug):
                if not c["ko"]:
                    return ""
                marks = ('', ' aria-current="page"') if folder else (' aria-current="page"', '')
                english = here(slug) if folder else f"{slug}.html"
                korean = f"{slug}.html" if folder else here(slug)
                return f'<nav class="lang" aria-label="언어"><a href="{english}"{marks[0]}>영문으로 보기</a><a href="{korean}"{marks[1]}>국문으로 보기</a></nav>'

            picture = cover(c, "../" if folder else "")
            write(f'courses/{c["id"]}/{folder}index.html', c["title"], f'<h1>{esc(c["title"])}</h1>{picture}<p class="lead">{inline(c.get("summary", ""))}</p>'
                  + switch("index") + markdown(c["ko"]["index"] if folder else c["body"]) + "<h2>Contents</h2>" + course_toc(c), "Lecture Notes")
            for n, s in enumerate(c["sections"]):
                before, after = c["sections"][n - 1] if n else None, c["sections"][n + 1] if n + 1 < len(c["sections"]) else None
                turn = '<nav class="turn">' + (f'<a href="{before["slug"]}.html">← {inline(before["title"])}</a>' if before else "<span></span>") \
                    + (f'<a href="{after["slug"]}.html">{inline(after["title"])} →</a>' if after else "<span></span>") + "</nav>"
                write(f'courses/{c["id"]}/{folder}{s["slug"]}.html', s["title"],
                      f'<p class="meta"><a href="index.html">{esc(c["title"])}</a> · {inline(s.get("chapter", ""))}</p><article><h1>{inline(s["title"])}</h1>'
                      f'{switch(s["slug"])}<details class="side"><summary>Contents</summary>{course_toc(c, s["slug"])}</details>{markdown(body(s))}</article>{turn}', "Lecture Notes")
    for name in ("style.css", "app.js", *(("locked.js", "locked.css") if has_locked else ())):
        pf.save(docs / name, (pf.WS / "web" / name).read_text(encoding="utf-8"))
    pf.save(docs / ".nojekyll", "")
    pf.save(docs / "notes.json", [{k: n.get(k, "") for k in (*NOTE_FIELDS, "kind", "series", "follows", "version", "commit", "hash")} for n in notes])
    pf.save(docs / "projects.json", [{k: p[k] for k in ("project_id", "project_name", "category", "status", "technologies", "research")} for p in projects.values()])
    shutil.copytree(pf.WS / "examples", out / "examples", ignore=shutil.ignore_patterns("__pycache__"))
    for pid, p in projects.items():
        pf.save(out / "projects" / pid / "README.md", f"# {p['project_name']}\n\n{p['description']}\n\n## 방법\n" + "".join(f"- {x}\n" for x in p["methods"])
                + "\n## 한계\n" + "".join(f"- {x}\n" for x in p["limits"]) + "\n전체 코드는 비공개입니다.\n")
    pf.save(out / "README.md", f"# {system['title']}\n\n{system['tagline']}.\n\n" + "".join(f"- [{names[pid]}](projects/{pid}/README.md): {p['description']}\n" for pid, p in projects.items())
            + "\n사이트는 `docs/`입니다. 예제는 `cd examples && python -m unittest`(Python 3.11+, 외부 패키지 없음).\n")
    pf.save(out / "CHANGELOG.md", "# 변경 이력\n\n" + "".join(f"- {d} {names.get(p, p)}: {t}\n" for d, p, t, _ in timeline))
    pf.save(out / "ROADMAP.md", "# 로드맵\n\n" + "".join(f"## {names[pid]}\n" + "".join(f"- {x}\n" for x in p["next"]) + "\n" for pid, p in projects.items()))
    pf.save(out / "NOTICE.md", "# 공개 범위와 권리\n\n라이선스는 정하지 않았으며 모든 권리를 보유합니다. 원천 데이터와 제3자 자료는 없습니다. 투자 권유가 아닙니다.\n")
    pf.save(out / ".gitignore", "__pycache__/\n.env\n*.db\n")

    stamp = hashlib.sha256()
    for path in sorted(docs.rglob("*")):
        if path.is_file() and path.name != "version.txt":
            stamp.update(path.relative_to(docs).as_posix().encode() + path.read_bytes())
    pf.save(docs / "version.txt", stamp.hexdigest()[:16])
    findings = scan_public(out)
    broken = check_links(docs)
    pf.save(pf.REPORTS / "public_scan.json", {"findings": findings, "broken": broken, "diagram": problems, "missing_modules": missing, "stale": stale})
    return {"projects": len(projects), "posts": len(notes), "findings": len(findings), "broken": len(broken), "diagram": len(problems),
            "missing_modules": len(missing), "stale": len(stale), "clean": not (findings or broken or problems or missing)}  # a vanished module needs a look first


def scan_public(folder: Path) -> list[dict]:
    import sanitize
    cleaner, found = sanitize.Cleaner(), []
    rules = forbidden()
    for path in folder.rglob("*"):
        if path.is_file() and ".git" not in path.parts and path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
            text = path.read_text(encoding="utf-8", errors="replace")
            found += [{"file": path.relative_to(folder).as_posix(), "rule": r, "line": n} for r, n in pf.scan_text(text, rules)]
            if cleaner.pattern:
                found += [{"file": path.relative_to(folder).as_posix(), "rule": "holding", "line": i} for i, line in enumerate(text.split("\n"), 1)
                          if sanitize.HOLDING_CONTEXT.search(line) and cleaner.pattern.search(line)]
    return found


class Page(HTMLParser):
    VOID = {"meta", "link", "br", "input", "img", "hr", "mspace"}

    def __init__(self):
        super().__init__()
        self.open, self.links, self.ids, self.errors = [], [], set(), []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.errors += [f"duplicate id {a['id']}"] if a["id"] in self.ids else []
            self.ids.add(a["id"])
        self.links += [a[k] for k in ("href", "src") if a.get(k)]
        if tag not in self.VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.open.pop()

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.open or self.open[-1] != tag:
            self.errors.append(f"unbalanced </{tag}>")
        else:
            self.open.pop()


def check_links(docs: Path) -> list[str]:
    pages = {}
    for path in docs.rglob("*.html"):
        parser = Page()
        parser.feed(path.read_text(encoding="utf-8"))
        pages[path.resolve()] = parser
    broken = []
    for path, parser in pages.items():
        name = path.relative_to(docs.resolve()).as_posix()
        broken += [f"{name}: {e}" for e in parser.errors] + ([f"{name}: unclosed {parser.open}"] if parser.open else [])
        for link in parser.links:
            if re.match(r"https:|data:|mailto:", link):
                continue
            target, _, anchor = link.partition("#")
            target = target.partition("?")[0]
            resolved = (path.parent / target).resolve() if target else path
            if not resolved.is_file() or (anchor and resolved in pages and anchor not in pages[resolved].ids):
                broken.append(f"{name}: {link}")
    return broken
