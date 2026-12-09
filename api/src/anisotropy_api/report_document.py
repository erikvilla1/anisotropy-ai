"""A kept report typeset as an engineering report (ADR-0192 amendment 5): LaTeX written from the report as it was kept, then Tectonic.

The report is the one the page shows (`ReportOutput`): the model's words, the rows, the theory with its equations, the verdict and the
limits, every one placed by the Report agent's code (report.py). This module adds no number and no word of judgement: it lays the same
content out as a stress report is laid out. A title block with the revision and lines to sign as checked and approved; a summary with the
verdict, the key results and what the reader must know; a drawing to scale where the record holds the shape (a wing's planform and its
four-digit section, a coupon's or a plate's plan); the five sections, numbered, each table captioned and each equation numbered; and at
the end where the report came from (its id, the record's digest, the runs). Every value printed is a row's value as the record prints it;
the drawings read the record's shown values only to scale their lines.

Every word the model wrote is escaped (`tex`), so nothing it writes reaches TeX as a command. The equations are our theory pages' own,
as the page typesets them with KaTeX.
"""

from __future__ import annotations

import hashlib
import math
import re
import shutil
import subprocess
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

TIMEOUT_S = 90.0
TYPESETTING = threading.Semaphore(2)  # at most two reports typeset at once on one machine
KIND_WORDS = {"wing": "Wing analysis", "coupon": "Coupon analysis", "plate": "Plate analysis"}

# Characters a report's text holds that Latin Modern has no glyph for, or that TeX reads as commands.
_SPECIAL = (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"), ("_", r"\_"), ("{", r"\{"),
            ("}", r"\}"), ("~", r"\textasciitilde{}"), ("^", r"\textasciicircum{}"))
_GREEK = {"α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "ε": r"\varepsilon", "ζ": r"\zeta", "η": r"\eta", "θ": r"\theta",
          "κ": r"\kappa", "λ": r"\lambda", "μ": r"\mu", "ν": r"\nu", "ξ": r"\xi", "π": r"\pi", "ρ": r"\rho", "σ": r"\sigma", "τ": r"\tau",
          "φ": r"\phi", "χ": r"\chi", "ψ": r"\psi", "ω": r"\omega", "Δ": r"\Delta", "Σ": r"\Sigma", "Φ": r"\Phi", "Ω": r"\Omega",
          "≤": r"\le", "≥": r"\ge", "≈": r"\approx", "±": r"\pm", "∞": r"\infty", "√": r"\surd"}
_SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def tex(text: Any) -> str:
    """Plain text as TeX prints it: every character TeX reads as a command escaped, a Greek letter or a relation set in math, a
    subscript digit as a subscript, a minus before a digit as a minus sign. Nothing in the text can reach TeX as a command."""
    text = _CONTROL.sub(" ", str(text))
    out: list[str] = []
    for i, ch in enumerate(text):
        for raw, escaped in _SPECIAL:
            if ch == raw:
                out.append(escaped)
                break
        else:
            if ch in _GREEK:
                out.append(f"${_GREEK[ch]}$")
            elif ch in "₀₁₂₃₄₅₆₇₈₉":
                out.append(r"\textsubscript{" + ch.translate(_SUBSCRIPTS) + "}")
            elif ch in "-−" and i + 1 < len(text) and text[i + 1].isdigit() and (i == 0 or not text[i - 1].isalnum()):
                out.append(r"\textminus{}")
            elif ch == "−":
                out.append(r"\textminus{}")
            else:
                out.append(ch)
    said = re.sub(r"(?<!\\)\$\$", "", "".join(out))  # two Greek letters in a row stay in one piece of math
    while (joined := re.sub(r"(\\textsubscript\{\d+)\}\\textsubscript\{", r"\1", said)) != said:  # σ₁₂: one subscript
        said = joined
    return said


def _date(written_at: str) -> str:
    try:
        when = datetime.fromisoformat(written_at)
    except ValueError:
        return tex(written_at)
    return f"{when.day} {when:%B %Y}"


def _section(report: dict[str, Any], key: str) -> dict[str, Any]:
    return next((s for s in report["sections"] if s["key"] == key), {"key": key, "heading": key, "verdict": [], "stated": [], "paragraphs": [],
                                                                       "theory": [], "rows": []})


def _facts(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {f["id"]: f for f in (report.get("record") or {}).get("facts") or [] if isinstance(f, dict) and "id" in f}


def _number(text: Any) -> float | None:
    """A shown value as a number, for scaling a drawing; None when it is not one plain positive number."""
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", str(text or ""))
    return float(match.group(1)) if match and float(match.group(1)) > 0 else None


# ------------------------------------------------------------------------------------------------------------------- tables

def _rows_table(rows: list[dict[str, Any]], caption: str) -> str:
    """A section's rows as a captioned table of quantity, value and unit, breaking across pages when it is long."""
    if not rows:
        return ""
    body = "\n".join(f"{tex(r['label'])} & {tex(r['value'])} & {tex(r['unit'])}\\\\" for r in rows)
    return (r"{\small\begin{xltabular}{\linewidth}{@{}>{\raggedright\arraybackslash}X >{\raggedright\arraybackslash}p{0.36\linewidth} l@{}}"
            f"\n\\caption{{{tex(caption)}}}\\\\\n\\toprule\n"
            r"\textsf{Quantity} & \textsf{Value} & \textsf{Unit}\\ \midrule\endfirsthead"
            "\n" r"\toprule \textsf{Quantity} & \textsf{Value} & \textsf{Unit}\\ \midrule\endhead"
            f"\n{body}\n\\bottomrule\n\\end{{xltabular}}}}")


# Captions for each section's table, by kind; a section's own words say what the rows are.
CAPTIONS = {"problem": "The problem as analysed.", "results": "The results.", "checks": "The checks of the results."}


def _key_table(report: dict[str, Any]) -> str:
    """The summary's table: the record's key results, as the record prints them."""
    keyed = [f for f in _facts(report).values() if f.get("key")]
    rows = [{"label": f["label"], "value": f["shown"], "unit": f.get("unit") or ""} for f in keyed]
    return _rows_table(rows, "Key results.")


# ------------------------------------------------------------------------------------------------------------------- equations

def equation(block: str) -> str:
    """One equation block of a theory page, as a numbered display: lines with alignment points aligned, others gathered, a long line of
    several equations set one to a line."""
    body = block.strip().rstrip(",.").strip()
    if re.match(r"\\begin\{(?:aligned|gathered|split|cases)\}", body) and body.endswith("}"):
        return f"\\begin{{equation}}\n{body}\n\\end{{equation}}"
    body = re.sub(r"\s*\n\s*", " ", body)
    outer = _outer(body)
    environment = "aligned" if re.search(r"(?<!\\)&", outer) else "gathered"
    if environment == "gathered" and len(body) > 100:
        body = _split_outer(body)
    return f"\\begin{{equation}}\n\\begin{{{environment}}}{body}\\end{{{environment}}}\n\\end{{equation}}"


def _outer(body: str) -> str:
    """An equation with every inner environment's content left out, so an alignment point or a spacing of a `cases` inside it is not
    read as the equation's own."""
    previous = None
    while previous != body:
        previous, body = body, re.sub(r"\\begin\{(\w+)\}(?:(?!\\begin\{).)*?\\end\{\1\}", " ", body)
    return body


def _split_outer(body: str) -> str:
    """A long line of several equations set one to a line: broken at each `\\qquad` outside any inner environment."""
    out, depth, i = [], 0, 0
    while i < len(body):
        if body.startswith("\\begin{", i):
            depth += 1
        elif body.startswith("\\end{", i):
            depth -= 1
        elif depth == 0 and body.startswith("\\qquad", i) and not body[i + 6:i + 7].isalpha():
            while out and out[-1] in " ,":
                out.pop()
            out.append(", \\\\ ")
            i += 6
            while i < len(body) and body[i] == " ":
                i += 1
            continue
        out.append(body[i])
        i += 1
    return "".join(out)


def _theory(theory: list[dict[str, Any]]) -> str:
    """Each theory section the method rests on: a heading named for it, where it is in our theory pages, and its equations numbered."""
    out = []
    for t in theory:
        page, _, title = str(t["cited"]).partition(", ")
        number, _, name = title.partition(". ")
        if not name:
            number, name = "", title or page
        where = f"From our {tex(page.lower())}" + (f", section {tex(number)}" if number else "") + "."
        out.append(f"\\subsection{{{tex(name)}}}\n{{\\small\\color{{muted}} {where}}}\\par")
        out += [equation(e) for e in t.get("equations") or []]
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------------------------- drawings

def _naca(code: str) -> tuple[list[tuple[float, float]], list[tuple[float, float]]] | None:
    """The upper and lower surfaces of a four-digit NACA section, chord 1, from its digits; None for any other section."""
    match = re.fullmatch(r"\s*NACA\s*(\d)(\d)(\d\d)\s*", code or "", re.IGNORECASE)
    if not match:
        return None
    m, p, t = int(match.group(1)) / 100, int(match.group(2)) / 10, int(match.group(3)) / 100
    upper, lower = [], []
    for i in range(61):
        x = (1 - math.cos(math.pi * i / 60)) / 2
        yt = 5 * t * (0.2969 * math.sqrt(x) - 0.1260 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1015 * x ** 4)
        if m and p:
            yc = m / p ** 2 * (2 * p * x - x ** 2) if x < p else m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x ** 2)
            slope = 2 * m / p ** 2 * (p - x) if x < p else 2 * m / (1 - p) ** 2 * (p - x)
        else:
            yc, slope = 0.0, 0.0
        angle = math.atan(slope)
        upper.append((x - yt * math.sin(angle), yc + yt * math.cos(angle)))
        lower.append((x + yt * math.sin(angle), yc - yt * math.cos(angle)))
    return upper, lower


def _figure(drawing: str, caption: str) -> str:
    return f"\\begin{{figure}}[H]\\centering\n{drawing}\n\\caption{{{tex(caption)}}}\n\\end{{figure}}"


def wing_drawings(facts: dict[str, dict[str, Any]]) -> list[str]:
    """A wing's planform to scale (one side, clamped at the root, with its spars and ribs) and its section when it is a four-digit NACA
    section, from the record's shown values; nothing when the record does not hold the shape."""
    span, chord = _number(facts.get("half_span", {}).get("shown")), _number(facts.get("chord", {}).get("shown"))
    front, rear = _number(facts.get("front_spar", {}).get("shown")), _number(facts.get("rear_spar", {}).get("shown"))
    rib = _number(facts.get("rib_spacing", {}).get("shown"))
    if not (span and chord and front and rear) or not (front < rear < 1):
        return []
    unit = tex(facts["half_span"].get("unit") or "")
    scale = min(12.0 / span, 5.0 / chord)
    w, h = span * scale, chord * scale
    lines = [r"\begin{tikzpicture}", f"\\fill[oursbg] (0,0) rectangle ({w:.3f},{h:.3f});", f"\\draw[ink,line width=0.7pt] (0,0) rectangle ({w:.3f},{h:.3f});"]
    if rib and span / rib <= 60:
        count = int(math.floor(span / rib + 1e-9))
        lines += [f"\\draw[muted,line width=0.4pt] ({i * rib * scale:.3f},0) -- ({i * rib * scale:.3f},{h:.3f});" for i in range(1, count + 1)]
    for share, name in ((front, "front spar"), (rear, "rear spar")):
        y = (1 - share) * h
        lines.append(f"\\draw[ours,line width=1.1pt] (0,{y:.3f}) -- ({w:.3f},{y:.3f});")
        lines.append(f"\\node[font=\\scriptsize\\sffamily,ours,anchor=south east,inner sep=1.5pt] at ({w:.3f},{y:.3f}) {{{name}}};")
    lines += [f"\\fill[pattern=north east lines,pattern color=muted] (-0.25,-0.15) rectangle (0,{h + 0.15:.3f});",
              f"\\node[font=\\scriptsize\\sffamily,muted,rotate=90] at (-0.5,{h / 2:.3f}) {{root, clamped}};",
              f"\\node[font=\\scriptsize\\sffamily,muted,above] at ({w / 2:.3f},{h:.3f}) {{leading edge}};",
              f"\\draw[|<->|,muted] (0,-0.45) -- ({w:.3f},-0.45) node[midway,below,font=\\scriptsize] {{half span {tex(facts['half_span']['shown'])} {unit}}};",
              f"\\draw[|<->|,muted] ({w + 0.3:.3f},0) -- ({w + 0.3:.3f},{h:.3f}) node[midway,right,font=\\scriptsize] {{chord {tex(facts['chord']['shown'])} {unit}}};",
              r"\end{tikzpicture}"]
    figures = [_figure("\n".join(lines), "The wing as analysed: one side, clamped at the root, with its spars and ribs, to scale.")]
    surfaces = _naca(str(facts.get("airfoil", {}).get("shown") or ""))
    if surfaces is not None:
        upper, lower = surfaces
        size = 12.0
        outline = " -- ".join(f"({x * size:.3f},{y * size:.3f})" for x, y in upper + list(reversed(lower))) + " -- cycle"

        def surface(points: list[tuple[float, float]], share: float) -> float:
            return min(points, key=lambda p: abs(p[0] - share))[1] * size

        section = [r"\begin{tikzpicture}", f"\\fill[oursbg] {outline};", f"\\draw[ink,line width=0.8pt] {outline};"]
        for share, name in ((front, "front spar"), (rear, "rear spar")):
            x = share * size
            section.append(f"\\draw[ours,line width=1.6pt] ({x:.3f},{surface(lower, share):.3f}) -- ({x:.3f},{surface(upper, share):.3f});")
            section.append(f"\\node[font=\\scriptsize\\sffamily,ours,below] at ({x:.3f},{surface(lower, share) - 0.05:.3f}) {{{name}}};")
        section.append(r"\end{tikzpicture}")
        figures.append(_figure("\n".join(section), f"The section, {facts['airfoil']['shown']}, with the spars at "
                                                   f"{facts['front_spar']['shown']} and {facts['rear_spar']['shown']} of the chord, to scale."))
    return figures


def plan_drawing(facts: dict[str, dict[str, Any]], kind: str) -> list[str]:
    """A coupon's or a plate's plan to scale, with its tabs and its hole where the record holds them; nothing without a length and a
    width."""
    length, width = _number(facts.get("length", {}).get("shown")), _number(facts.get("width", {}).get("shown"))
    if not (length and width):
        return []
    unit = tex(facts["length"].get("unit") or "")
    scale = min(13.0 / length, 6.0 / width)
    w, h = length * scale, width * scale
    lines = [r"\begin{tikzpicture}", f"\\fill[oursbg] (0,0) rectangle ({w:.3f},{h:.3f});"]
    tab = _number(facts.get("tab_length", {}).get("shown"))
    if tab and 2 * tab < length:
        t = tab * scale
        lines += [f"\\fill[pattern=north east lines,pattern color=muted] (0,0) rectangle ({t:.3f},{h:.3f});",
                  f"\\fill[pattern=north east lines,pattern color=muted] ({w - t:.3f},0) rectangle ({w:.3f},{h:.3f});",
                  f"\\node[font=\\scriptsize\\sffamily,muted,above] at ({t / 2:.3f},{h:.3f}) {{tab}};",
                  f"\\node[font=\\scriptsize\\sffamily,muted,above] at ({w - t / 2:.3f},{h:.3f}) {{tab}};"]
    hole = _number(facts.get("hole_diameter", {}).get("shown"))
    if hole and hole < width:
        lines.append(f"\\draw[ink,fill=white,line width=0.7pt] ({w / 2:.3f},{h / 2:.3f}) circle ({hole * scale / 2:.3f});")
    lines += [f"\\draw[ink,line width=0.7pt] (0,0) rectangle ({w:.3f},{h:.3f});",
              f"\\draw[|<->|,muted] (0,-0.4) -- ({w:.3f},-0.4) node[midway,below,font=\\scriptsize] {{length {tex(facts['length']['shown'])} {unit}}};",
              f"\\draw[|<->|,muted] ({w + 0.3:.3f},0) -- ({w + 0.3:.3f},{h:.3f}) node[midway,right,font=\\scriptsize] {{width {tex(facts['width']['shown'])} {unit}}};",
              r"\end{tikzpicture}"]
    return [_figure("\n".join(lines), f"The {kind} as analysed, in plan, to scale.")]


# ------------------------------------------------------------------------------------------------------------------- the document

PREAMBLE = r"""\usepackage{fontspec}
\usepackage[letterpaper,margin=0.95in,headheight=14pt]{geometry}
\usepackage{microtype,amsmath,amssymb,booktabs,array,xltabular,graphicx,float,enumitem,fancyhdr,lastpage}
\usepackage{xcolor}
\usepackage[most]{tcolorbox}
\usetikzlibrary{patterns}
\usepackage[nobottomtitles*]{titlesec}
\usepackage[font=small,labelfont={bf,sf},skip=5pt]{caption}
\usepackage{hyperref}
\linespread{1.08}
\setlength{\parskip}{5pt}\setlength{\parindent}{0pt}\setlength{\emergencystretch}{3em}
\definecolor{ink}{HTML}{1C1F22}\definecolor{muted}{HTML}{5D636A}\definecolor{rule}{HTML}{D5D8DC}
\definecolor{ours}{HTML}{2563B0}\definecolor{oursbg}{HTML}{EAF1FA}
\hypersetup{colorlinks=true,linkcolor=ink,urlcolor=ink,pdfauthor={Anisotropy}}
\titleformat{\section}{\sffamily\large\bfseries\color{ink}}{\textcolor{muted}{\thesection}}{0.8em}{}
\titleformat{\subsection}{\sffamily\normalsize\bfseries\color{ink}}{\textcolor{muted}{\thesubsection}}{0.6em}{}
\titlespacing*{\section}{0pt}{16pt}{6pt}
\setlist{itemsep=2pt,topsep=3pt,leftmargin=*}
\renewcommand{\arraystretch}{1.2}
\numberwithin{equation}{section}
\newtcolorbox{verdictbox}{enhanced,colback=oursbg,colframe=oursbg,boxrule=0pt,arc=2pt,borderline west={3pt}{0pt}{ours},left=10pt,right=8pt,top=6pt,bottom=6pt}
"""


def _list(items: list[str]) -> str:
    return "\\begin{itemize}\n" + "\n".join(f"\\item {tex(s)}" for s in items) + "\n\\end{itemize}" if items else ""


def _paragraphs(section: dict[str, Any]) -> str:
    return "\n\n".join(tex(p) for p in section.get("paragraphs") or [])


def _runs(report: dict[str, Any]) -> str:
    said = []
    for run in report.get("runs") or []:
        what = str(run.get("what") or "run")
        ids = [str(run[k]) for k in ("job", "run") if run.get(k)]
        said.append(what + (f" ({', '.join(i[:8] for i in ids)})" if ids else ""))
    return tex("; ".join(said) or "none recorded")


def document(report: dict[str, Any]) -> str:
    """The report as one LaTeX document, from the report as it was kept (`ReportOutput` as a dict)."""
    kind, title = report["kind"], report["title"]
    facts = _facts(report)
    results, limits = _section(report, "results"), _section(report, "limits")
    verdict = results.get("verdict") or (report.get("record") or {}).get("verdict") or []
    stated = limits.get("stated") or []
    drawings = wing_drawings(facts) if kind == "wing" else plan_drawing(facts, kind)
    subject = KIND_WORDS[kind] + (f": {facts['test']['shown']}" if kind == "coupon" and "test" in facts else "")
    written_by = "the Report agent's template, from the record alone" if report.get("writer") == "template" else "the Report agent, from the project's runs"

    parts = [r"\documentclass[11pt,letterpaper]{article}", PREAMBLE,
             f"\\hypersetup{{pdftitle={{{tex(title)}: analysis report}}}}",
             r"\pagestyle{fancy}\fancyhf{}",
             f"\\fancyhead[L]{{\\sffamily\\footnotesize\\color{{muted}} Analysis report \\textperiodcentered{{}} {tex(title)}}}",
             r"\fancyhead[R]{\sffamily\footnotesize\color{muted} Revision A}",
             r"\fancyfoot[L]{\sffamily\footnotesize\color{muted} Written from the project's runs. Every number is the analysis's own.}",
             r"\fancyfoot[R]{\sffamily\footnotesize\color{muted} Page \thepage\ of \pageref*{LastPage}}",
             r"\renewcommand{\headrulewidth}{0.4pt}\renewcommand{\headrule}{\color{rule}\hrule}",
             r"\begin{document}",
             r"\thispagestyle{fancy}",
             f"{{\\sffamily\\footnotesize\\color{{muted}} ANALYSIS REPORT \\hfill {tex(KIND_WORDS[kind].upper())}}}\\par\\vspace{{2pt}}",
             r"{\color{rule}\hrule height 0.6pt}\vspace{10pt}",
             f"{{\\sffamily\\fontsize{{20}}{{24}}\\selectfont\\bfseries\\color{{ink}} {tex(title)}}}\\par\\vspace{{3pt}}",
             f"{{\\sffamily\\large\\color{{muted}} {tex(subject)}}}\\par\\vspace{{10pt}}",
             r"{\small\begin{tabularx}{\linewidth}{@{}l X l X@{}}",
             f"\\textsf{{\\color{{muted}} Revision}} & A, first issue & \\textsf{{\\color{{muted}} Date}} & {_date(report.get('written_at') or '')}\\\\",
             f"\\textsf{{\\color{{muted}} Prepared}} & Written by {tex(written_by)} & \\textsf{{\\color{{muted}} Checked}} & \\rule{{3.4cm}}{{0.4pt}}\\\\",
             f"\\textsf{{\\color{{muted}} Runs}} & {_runs(report)} & \\textsf{{\\color{{muted}} Approved}} & \\rule{{3.4cm}}{{0.4pt}}\\\\",
             r"\end{tabularx}}",
             r"\vspace{4pt}{\color{rule}\hrule height 0.4pt}",
             r"\section*{Summary}"]
    if verdict:
        parts.append("\\begin{verdictbox}\n{\\sffamily\\bfseries " + tex(verdict[0]) + "}\\par\n"
                     + "\n".join(tex(v) + "\\par" for v in verdict[1:]) + "\n\\end{verdictbox}")
    parts.append(_key_table(report))
    if stated:
        parts.append("\\textbf{What the reader must know.}\n" + _list(stated))
    parts += drawings[:1]

    number = 0
    for key in ("problem", "method", "results", "checks", "limits"):
        section = _section(report, key)
        number += 1
        parts.append(f"\\section{{{tex(section['heading'])}}}")
        if key == "problem":
            parts.append(_paragraphs(section))
            parts += drawings[1:]
            parts.append(_rows_table(section.get("rows") or [], CAPTIONS["problem"]))
        elif key == "method":
            parts.append(_paragraphs(section))
            parts.append(_theory(section.get("theory") or []))
            parts.append(_rows_table(section.get("rows") or [], "The method's quantities."))
        elif key == "results":
            if verdict:
                parts.append("\\begin{verdictbox}\n" + " ".join(tex(v) for v in verdict) + "\n\\end{verdictbox}")
            parts.append(_paragraphs(section))
            parts.append(_rows_table(section.get("rows") or [], CAPTIONS["results"]))
        elif key == "checks":
            parts.append(_paragraphs(section))
            parts.append(_rows_table(section.get("rows") or [], CAPTIONS["checks"]))
        else:
            parts.append(_list(stated))
            parts.append(_paragraphs(section))
            parts.append(_rows_table(section.get("rows") or [], "The limits' quantities."))
            if not stated and not section.get("paragraphs"):
                parts.append("No limits are recorded for this report.")

    parts += [r"\section*{Record of this report}",
              r"{\small\begin{tabularx}{\linewidth}{@{}l X@{}}",
              f"Report & {tex(report['id'])}\\\\",
              f"Record digest & {tex(str(report.get('record_sha256') or '')[:16])}\\\\",
              f"Report agent & version {tex(report.get('agent_version') or '')}\\\\",
              f"Words & {tex(written_by)}" + (r" (the model's words were set aside)" if report.get("withheld") else "") + "\\\\",
              r"\end{tabularx}}",
              r"\end{document}", ""]
    return "\n\n".join(p for p in parts if p)


# ------------------------------------------------------------------------------------------------------------------- typesetting

def typesetter() -> str | None:
    """Tectonic, which typesets the coupon package too (coupon_jobs.typesetter) and is in the solver image; XeLaTeX where a machine has
    a TeX installation and no Tectonic (a laptop, a test); None when neither is on PATH."""
    return shutil.which("tectonic") or shutil.which("xelatex")


class NotTypeset(RuntimeError):
    """The report's PDF could not be typeset: no typesetter here, or the typesetter failed."""


_CACHE = Path(tempfile.gettempdir()) / "anisotropy-reports"


def pdf(report: dict[str, Any], *, compiler: str | None = None) -> bytes:
    """The report's PDF, typeset once and kept by the report's id and its source's digest (a kept report never changes, so its PDF is
    made once on a machine). Raises NotTypeset when there is no typesetter or it fails."""
    source = document(report)
    digest = hashlib.sha256(source.encode()).hexdigest()[:16]
    kept = _CACHE / f"{re.sub(r'[^0-9a-f-]', '', report['id'])}-{digest}.pdf"
    if kept.is_file():
        return kept.read_bytes()
    compiler = compiler or typesetter()
    if compiler is None:
        raise NotTypeset("no typesetter on this machine")
    with TYPESETTING, tempfile.TemporaryDirectory(prefix="report-") as folder:
        path = Path(folder) / "report.tex"
        path.write_text(source, encoding="utf-8")
        command = [compiler, "--outdir", folder, str(path)] if Path(compiler).name.startswith("tectonic") else \
            [compiler, "-interaction=nonstopmode", "-halt-on-error", f"-output-directory={folder}", str(path)]
        for _ in range(1 if command[1] == "--outdir" else 2):  # a TeX engine runs twice for the page count; Tectonic reruns itself
            try:
                done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=folder,
                                      timeout=TIMEOUT_S, check=False)
            except subprocess.TimeoutExpired as exc:
                raise NotTypeset(f"the typesetter took longer than {TIMEOUT_S:.0f} s") from exc
        made = path.with_suffix(".pdf")
        if done.returncode != 0 or not made.is_file():
            last = ((done.stderr or done.stdout).strip().splitlines() or ["no message"])[-1]
            raise NotTypeset(f"the typesetter exited with code {done.returncode}: {last[:300]}")
        _CACHE.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(made, kept)
        return kept.read_bytes()


def main(argv: list[str] | None = None) -> int:
    """Typeset a kept report from its JSON (a report as the API answers it, or the report fixture's `{"written": ...}`) into a folder:
    the solver image's build fills Tectonic's cache with it, and its check typesets it again with the network off."""
    import argparse
    import json

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    loaded = json.loads(args.report.read_text(encoding="utf-8"))
    written = loaded.get("written", loaded)
    global _CACHE
    _CACHE = args.out  # the PDF lands in the folder asked for
    made = pdf(written)
    target = args.out / "report.pdf"
    target.write_bytes(made)
    print(f"report_document: {target} is {len(made)} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
