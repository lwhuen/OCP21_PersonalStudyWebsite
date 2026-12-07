"""Build a static reading site from the study markdown files."""
import hashlib
import html
import html.parser
import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "site"
ASSET_V = "dev"

SOURCES = [
    ("開始", [
        ("strategy.html", "溫習策略", "溫習策略.md"),
        ("study-plan.html", "Study Plan", "OCP-Java-SE-21-study-plan.md"),
        ("coverage.html", "Exam Coverage", "OCP21-coverage.md"),
    ]),
    *[
        (
            f"第 {n} 週",
            [
                (f"Week-{n:02d}-notes.html", "筆記", f"Week-{n:02d}-notes.md"),
                (f"Week-{n:02d}-glossary.html", "詞彙", f"Week-{n:02d}-glossary.md"),
            ],
        )
        for n in range(1, 9)
    ],
]


def slugify(value, separator):
    value = re.sub(r"[^\w\u4e00-\u9fff\- ]+", "", value, flags=re.UNICODE)
    value = separator.join(value.lower().split())
    return value or "section"


def rewrite_links(text):
    names = {src: dest for _, pages in SOURCES for dest, _, src in pages}

    def repl(match):
        label, target = match.group(1), match.group(2)
        dest = names.get(target)
        if dest is None:
            return match.group(0)
        return f"[{label}]({dest})"

    return re.sub(r"\[([^\]]+)\]\(([^)]+\.md)\)", repl, text)


def render_markdown(text):
    text = rewrite_links(text)
    converter = markdown.Markdown(
        extensions=["extra", "sane_lists", "toc"],
        extension_configs={"toc": {"slugify": slugify, "toc_depth": "2-3"}},
    )
    body = converter.convert(text)
    body = re.sub(
        r"<li>\s*(?:<p>)?\[ \]\s*",
        '<li class="task"><button type="button" class="box" aria-pressed="false" aria-label="完成"></button> ',
        body,
    )
    body = re.sub(
        r"<li>\s*(?:<p>)?\[[xX]\]\s*",
        '<li class="task"><button type="button" class="box on" aria-pressed="true" aria-label="完成"></button> ',
        body,
    )
    body = re.sub(
        r'(<li class="task"><button type="button" class="box(?: on)?" aria-pressed="(?:false|true)" aria-label="完成"></button>(?:(?!</li>|</p>).)*)</p>(\s*</li>)',
        r"\1\2",
        body,
    )
    body = re.sub(
        r'(<li class="task"><button type="button" class="box(?: on)?" aria-pressed="(?:false|true)" aria-label="完成"></button>)\s*(.*?)</li>',
        r'\1<span class="task-body">\2</span></li>',
        body,
        flags=re.S,
    )
    body = body.replace("<table>", '<div class="table-wrap"><table>')
    body = body.replace("</table>", "</table></div>")
    body = enhance_plan_layout(body)
    return enhance_questions(body)


def enhance_plan_layout(body):
    def week_heading(match):
        anchor, raw = match.group(1), match.group(2)
        title = plain_text(raw)
        parts = [part.strip() for part in re.split(r"\s*·\s*", title) if part.strip()]
        if len(parts) < 3 or not parts[0].lower().startswith("week"):
            return match.group(0)
        week, date, topic = parts[0], parts[1], " · ".join(parts[2:])
        return (
            f'<h2 id="{anchor}" class="week-head">'
            f'<span class="week-head-main">'
            f'<span class="week-head-top">'
            f'<span class="week-num">{html.escape(week)}</span>'
            f'<span class="week-date">{html.escape(date)}</span>'
            f"</span>"
            f'<span class="week-topic">{html.escape(topic)}</span>'
            f"</span></h2>"
        )

    body = re.sub(
        r'<h2 id="([^"]+)">(.*?)</h2>',
        week_heading,
        body,
        flags=re.S,
    )

    def day_item(match):
        day, detail = match.group(1), match.group(2).strip()
        return (
            f'<li class="day-row">'
            f'<span class="day-tag">{html.escape(day)}</span>'
            f'<span class="day-body">{detail}</span>'
            f"</li>"
        )

    body = re.sub(
        r"<li>((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?:\s*\([^)]*\))?):\s*(.*?)</li>",
        day_item,
        body,
        flags=re.S,
    )
    body = re.sub(
        r"<ul>\s*(?=<li class=\"day-row\">)",
        '<ul class="day-plan">',
        body,
    )
    return body


class _Blocks(html.parser.HTMLParser):
    void = {"hr", "br", "img", "meta", "link", "input", "source", "col", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.blocks = []
        self.parts = []
        self.depth = 0
        self.ok = True

    def _tag(self, tag, attrs):
        bits = []
        for name, value in attrs:
            if value is None:
                bits.append(f" {name}")
            else:
                bits.append(f' {name}="{html.escape(value, quote=True)}"')
        return f"<{tag}{''.join(bits)}>"

    def handle_starttag(self, tag, attrs):
        text = self._tag(tag, attrs)
        if tag in self.void:
            if self.depth == 0:
                self.blocks.append(text)
            else:
                self.parts.append(text)
            return
        if self.depth == 0:
            self.parts = [text]
        else:
            self.parts.append(text)
        self.depth += 1

    def handle_endtag(self, tag):
        if tag in self.void:
            return
        if self.depth <= 0:
            self.ok = False
            return
        self.parts.append(f"</{tag}>")
        self.depth -= 1
        if self.depth == 0:
            self.blocks.append("".join(self.parts))
            self.parts = []

    def handle_data(self, data):
        if self.depth == 0:
            if data.strip():
                self.blocks.append(data)
            return
        self.parts.append(data)

    def handle_entityref(self, name):
        self.handle_data(f"&{name};")

    def handle_charref(self, name):
        self.handle_data(f"&#{name};")


def top_blocks(body):
    parser = _Blocks()
    parser.feed(body)
    parser.close()
    if not parser.ok or parser.depth != 0:
        return None
    return parser.blocks


_HEADING = re.compile(r"^<h([1-3]) id=\"([^\"]+)\">(.*)</h\1>$", re.S)
_QUESTION = re.compile(r"^<p><strong>((?:Q|M)\d+)\.</strong>(.*)</p>$", re.S)
_ANSWER = re.compile(
    r"^<p><strong>((?:Q|M)\d+)\s+[—–-]\s+((?:[A-H])(?:\s*,\s*[A-H])*)\.</strong>\s*(.*)</p>$",
    re.S,
)
_CHOICE = re.compile(r"(?:^|\n)\s*([A-H])\.\s*")


def heading_info(block):
    match = _HEADING.match(block.strip())
    if not match:
        return None
    return match.group(1), match.group(2), plain_text(match.group(3))


def parse_choice_block(block):
    match = re.fullmatch(r"<p>(.*)</p>", block.strip(), re.S)
    if not match:
        return None
    parts = _CHOICE.split(match.group(1).strip("\n"))
    if len(parts) < 3 or parts[0].strip():
        return None
    return [(parts[i], parts[i + 1].strip()) for i in range(1, len(parts), 2)]


def split_question_blocks(blocks):
    prefix, choices, suffix = [], [], []
    started = False
    index = 0
    while index < len(blocks):
        items = parse_choice_block(blocks[index])
        if items and ((not started and items[0][0] == "A") or started):
            started = True
            if len(items) == 1 and not items[0][1]:
                letter = items[0][0]
                index += 1
                chunks = []
                while index < len(blocks) and not parse_choice_block(blocks[index]):
                    chunks.append(blocks[index])
                    index += 1
                choices.append((letter, "".join(chunks)))
                continue
            choices.extend(items)
            index += 1
            continue
        (prefix if not started else suffix).append(blocks[index])
        index += 1
    return prefix, choices, suffix


def choice_button(letter, body):
    body = re.sub(
        r"<pre><code[^>]*>([\s\S]*?)</code></pre>",
        r'<code class="snippet">\1</code>',
        body,
    )
    return (
        f'<button type="button" class="choice" data-letter="{letter}" aria-pressed="false">'
        f'<span class="letter">{letter}</span><span class="choice-body">{body}</span></button>'
    )


def take_keys(bucket):
    keyed = {}
    leftover = []
    current = None
    parts = []

    def flush():
        nonlocal current, parts
        if current:
            keyed[current[0]] = (current[1], "".join(parts))
        current = None
        parts = []

    for block in bucket:
        match = _ANSWER.match(block.strip())
        if match:
            flush()
            letters = tuple(re.findall(r"[A-H]", match.group(2)))
            label = "、".join(letters)
            explanation = match.group(3).strip()
            current = (match.group(1), letters)
            parts = [f"<p><strong>答案：{label}。</strong> {explanation}</p>"]
        elif current:
            parts.append(block)
        else:
            leftover.append(block)
    flush()
    return keyed, leftover


def render_question(blocks, qid, answer):
    letters, answer_html = answer if answer else ((), "")
    prompt = plain_text("".join(blocks)).lower()
    multi = "1" if len(letters) > 1 or "choose all" in prompt else "0"
    prefix, choices, suffix = split_question_blocks(blocks)
    key = ",".join(letters)
    parts = [
        f'<section class="q" id="{html.escape(qid)}" data-qid="{html.escape(qid)}" data-multi="{multi}" data-key="{html.escape(key)}">'
    ]
    parts.extend(prefix)
    if choices:
        labels = "可選多項" if multi == "1" else "選一項"
        parts.append(f'<div class="choices" role="group" aria-label="{labels}">')
        parts.extend(choice_button(letter, body) for letter, body in choices)
        parts.append("</div>")
    if answer_html:
        parts.append(reveal_button())
        parts.append(f'<div class="answer" hidden>{answer_html}</div>')
    parts.extend(suffix)
    parts.append("</section>")
    return "".join(parts)


def reveal_button():
    return (
        '<button type="button" class="reveal" aria-expanded="false" aria-label="揭曉答案">'
        '<svg class="icon-show" viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/>'
        '<circle cx="12" cy="12" r="3"/></svg>'
        '<svg class="icon-hide" viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/>'
        '<circle cx="12" cy="12" r="3"/>'
        '<path d="M4 4l16 16"/></svg>'
        '<span class="reveal-label">揭曉答案</span></button>'
    )


def reveal_panel(heading, blocks, qid):
    return (
        heading
        + f'<div class="kept" data-qid="{html.escape(qid)}">'
        + reveal_button()
        + f'<div class="answer" hidden>{"".join(blocks)}</div></div>'
    )


def rebuild_section(section, section_id):
    preamble = []
    questions = []
    current = None
    answer_map = {}
    extras = []
    index = 0
    while index < len(section):
        info = heading_info(section[index])
        if info and info[0] == "3" and "answer" in info[2].lower():
            if current:
                questions.append(current)
                current = None
            heading = section[index]
            index += 1
            bucket = []
            while index < len(section):
                nxt = heading_info(section[index])
                if nxt and nxt[0] == "3":
                    break
                bucket.append(section[index])
                index += 1
            keyed, leftover = take_keys(bucket)
            answer_map.update(keyed)
            if leftover or not keyed:
                extras.append((heading, leftover or bucket, info[1]))
            continue
        if _QUESTION.match(section[index].strip()):
            if current:
                questions.append(current)
            current = [section[index]]
            index += 1
            continue
        if current is not None:
            current.append(section[index])
        else:
            preamble.append(section[index])
        index += 1
    if current:
        questions.append(current)
    rendered = list(preamble)
    for blocks in questions:
        match = _QUESTION.match(blocks[0].strip())
        qid = f"{section_id}-{match.group(1)}"
        rendered.append(render_question(blocks, qid, answer_map.get(match.group(1))))
    for heading, blocks, qid in extras:
        rendered.append(reveal_panel(heading, blocks, qid))
    return rendered


def enhance_questions(body):
    if "<strong>Q1.</strong>" not in body and "<strong>M1.</strong>" not in body:
        return body
    blocks = top_blocks(body)
    if not blocks:
        return body
    output = []
    index = 0
    while index < len(blocks):
        info = heading_info(blocks[index])
        if info and info[0] in {"1", "2"}:
            heading = blocks[index]
            index += 1
            section = []
            while index < len(blocks):
                nxt = heading_info(blocks[index])
                if nxt and nxt[0] in {"1", "2"}:
                    break
                section.append(blocks[index])
                index += 1
            if any(_QUESTION.match(block.strip()) for block in section):
                output.append(heading)
                output.extend(rebuild_section(section, info[1]))
            else:
                output.append(heading)
                output.extend(section)
            continue
        output.append(blocks[index])
        index += 1
    return "\n".join(output)


def plain_text(fragment):
    text = re.sub(r"<[^>]+>", " ", fragment)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def toc_skip_title(title):
    text = title.strip().lower()
    if text == "what you must know":
        return True
    if text.endswith(" answers"):
        return True
    return False


def toc_label_html(title):
    day = re.match(
        r"^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s*[—–-]\s*(.+)$",
        title,
        flags=re.I,
    )
    if day:
        return (
            f'<span class="toc-rest">{html.escape(day.group(2))}</span>'
            f'<span class="toc-kicker">{html.escape(day.group(1))}</span>'
        )
    chapter = re.match(r"^(Chapter\s+\d+)\s*[—–-]\s*(.+)$", title, flags=re.I)
    if chapter:
        return (
            f'<span class="toc-rest">{html.escape(chapter.group(2))}</span>'
            f'<span class="toc-kicker">{html.escape(chapter.group(1))}</span>'
        )
    return f'<span class="toc-rest">{html.escape(title)}</span>'


def page_toc(body):
    heads = []
    for match in re.finditer(r"<h([123]) id=\"([^\"]+)\">(.*?)</h\1>", body, flags=re.S):
        title = plain_text(match.group(3))
        if title:
            heads.append((match.group(1), match.group(2), title))
    if heads and heads[0][0] == "1":
        heads = heads[1:]
    heads = [(level, anchor, title) for level, anchor, title in heads if not toc_skip_title(title)]
    if not heads:
        return ""
    parts = ['<ul class="toc-list">']
    open_chapter = False
    for level, anchor, title in heads:
        link = f'<a href="#{html.escape(anchor)}">{toc_label_html(title)}</a>'
        if level == "1":
            if open_chapter:
                parts.append("</ul></li>")
            parts.append(f'<li class="chapter">{link}<ul>')
            open_chapter = True
        else:
            kind = "topic" if level == "3" else "section"
            parts.append(f'<li class="{kind}">{link}</li>')
    if open_chapter:
        parts.append("</ul></li>")
    parts.append("</ul>")
    chapters = sum(1 for level, _, title in heads if level == "1" and re.match(r"Chapter \d", title))
    sections = sum(1 for level, _, _ in heads if level != "3")
    count = f"{chapters} 章" if chapters else f"{sections} 節"
    return (
        '<details class="toc" id="page-toc">'
        f'<summary>本頁章節<span class="toc-count">{count}</span></summary>'
        f'{"".join(parts)}'
        "</details>"
    )


def title_of(body, fallback):
    match = re.search(r"<h1[^>]*>(.*?)</h1>", body, flags=re.S)
    return plain_text(match.group(1)) if match else fallback


FLAT = [(dest, label, src) for _, pages in SOURCES for dest, label, src in pages]


def place_name(dest):
    for name, pages in SOURCES:
        for href, label, _ in pages:
            if href == dest:
                return f"{name} · {label}"
    return ""


def shell(dest, title, body, lang):
    index = FLAT.index(next(item for item in FLAT if item[0] == dest))
    prev_link = next_link = ""
    if index > 0:
        href, _, _ = FLAT[index - 1]
        prev_link = f'<a class="prev" href="{href}"><small>上一篇</small>{html.escape(place_name(href))}</a>'
    if index < len(FLAT) - 1:
        href, _, _ = FLAT[index + 1]
        next_link = f'<a class="next" href="{href}"><small>下一篇</small>{html.escape(place_name(href))}</a>'
    place = ""
    for name, pages in SOURCES:
        for href, label, _ in pages:
            if href == dest:
                place = f'<p class="crumb">{html.escape(name)} · {html.escape(label)}</p>'
    nav = sidebar(dest)
    toc = page_toc(body)
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<script>try{{if(localStorage.getItem("ocp-nav")==="0"&&matchMedia("(min-width:861px)").matches)document.documentElement.classList.add("nav-collapsed")}}catch(e){{}}</script>
<title>{html.escape(title)} · OCP Java 21</title>
{head_links()}
<link rel="stylesheet" href="style.css?v={ASSET_V}">
</head>
<body>
<a class="skip" href="#content">跳到本文</a>
<div class="layout">
{nav}
<main id="content">
<div class="sheet">
{place}
{toc}
<article>
{body}
</article>
<nav class="pager" aria-label="前後篇">
{prev_link}
{next_link}
</nav>
</div>
</main>
</div>
<nav id="jump" class="jump" hidden aria-label="本頁章節"></nav>
<script src="search.js?v={ASSET_V}"></script>
</body>
</html>
"""


def sidebar(current):
    groups = []
    for name, pages in SOURCES:
        links = []
        for dest, label, _ in pages:
            current_attr = ' aria-current="page"' if dest == current else ""
            links.append(
                f'<a href="{dest}"{current_attr}>{html.escape(label)}</a>'
            )
        kind = "pair" if name.startswith("第") else "stack"
        if kind == "pair":
            groups.append(
                f'<section class="pair" data-week="{html.escape(name)}">'
                f'<div class="pair-top"><h2>{html.escape(name)}</h2>'
                f'<button type="button" class="week-done" aria-pressed="false" '
                f'aria-label="標記{html.escape(name)}完成" title="完成本週">'
                f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.2 4.2L19 7"/></svg>'
                f'</button></div>'
                f'<div class="links">{"".join(links)}</div></section>'
            )
        else:
            if name == "開始":
                review_attr = ' aria-current="page"' if current == "review.html" else ""
                stats_attr = ' aria-current="page"' if current == "stats.html" else ""
                links.append(
                    f'<a href="review.html"{review_attr}>溫習題目<span class="due-count" hidden></span></a>'
                )
                links.append(f'<a href="stats.html"{stats_attr}>進度與錯題本</a>')
            groups.append(
                f'<section class="{kind}"><h2>{html.escape(name)}</h2>'
                f'<div class="links">{"".join(links)}</div></section>'
            )
    mark = ' aria-current="page"' if current == "index.html" else ""
    return f"""<aside class="side">
<div class="side-head">
<a class="brand" href="index.html"{mark}><img src="favicon.svg" alt="" width="22" height="22">OCP Java 21</a>
<div class="head-tools">
<button type="button" class="place-btn" aria-expanded="false" aria-controls="place" aria-label="收藏" title="收藏"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h10a1 1 0 0 1 1 1v15l-6-4-6 4V5a1 1 0 0 1 1-1z"/></svg><span class="place-badge" hidden></span></button>
<button type="button" class="fold" aria-expanded="true" aria-controls="nav" aria-label="收起目錄"><svg class="icon-open" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v14H4zM9 5v14"/><path d="M14 9l-3 3 3 3"/></svg><svg class="icon-shut" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v14H4zM9 5v14"/><path d="M13 9l3 3-3 3"/></svg></button>
</div>
</div>
<div id="week-progress" class="week-progress" hidden></div>
<div id="nav">
<label class="find">搜尋
<input id="q" type="search" placeholder="詞、題目、規則" autocomplete="off">
</label>
<div id="results" hidden></div>
<nav aria-label="全部筆記">
{"".join(groups)}
</nav>
</div>
</aside>
<div id="place" class="place" role="dialog" aria-label="收藏" hidden></div>"""


HOME_NOTE = {
    "開始": "先看溫習方法，再對每一天",
    "第 1 週": "型別、運算、流程",
    "第 2 週": "方法、文字、陣列",
    "第 3 週": "類別與記憶體",
    "第 4 週": "繼承到模式比對",
    "第 5 週": "例外與日期時間 API",
    "第 6 週": "集合與泛型",
    "第 7 週": "lambda 與 stream",
    "第 8 週": "輸入輸出、模組、執行緒",
}


def home():
    cards = []
    for name, pages in SOURCES:
        links = "".join(
            f'<a href="{dest}">{html.escape(label)}</a>' for dest, label, _ in pages
        )
        note = html.escape(HOME_NOTE.get(name, ""))
        week_attr = f' data-week="{html.escape(name)}"' if name.startswith("第") else ""
        notes = next((dest for dest, _, _ in pages if dest.endswith("-notes.html")), "")
        read = ""
        if notes:
            week_attr += f' data-notes="{notes}"'
            read = '<div class="read-line" hidden></div>'
        cards.append(
            f"<li{week_attr}><h2>{html.escape(name)}<span class=\"done-badge\" hidden>已完成</span></h2>"
            f"<p class=\"when\">{note}</p>{read}<p class=\"go\">{links}</p></li>"
        )
    body = f"""<div class="home">
<header class="hero">
<p class="kicker">1Z0-830 · 個人溫習站</p>
<h1>OCP Java SE 21 備考</h1>
<p>跟八週筆記覆蓋 1Z0-830 考綱，用 Java 心智模型理解考試規則，再用計時 mock 驗證準備程度。</p>
<p>睇 <a href="strategy.html">溫習策略</a>了解幾時深究、點記筆記，再跟 <a href="study-plan.html">Study Plan</a>打開當週內容。</p>
<div class="home-status">
<a id="resume" class="resume" hidden></a>
<a id="due" class="resume due-card" href="review.html" hidden></a>
<div id="overall" class="overall" hidden></div>
</div>
<p id="offline-state" class="offline-state" hidden></p>
</header>
<ol class="weeks">
{"".join(cards)}
</ol>
</div>"""
    nav = sidebar("index.html")
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<script>try{{if(localStorage.getItem("ocp-nav")==="0"&&matchMedia("(min-width:861px)").matches)document.documentElement.classList.add("nav-collapsed")}}catch(e){{}}</script>
<title>OCP Java 21</title>
{head_links()}
<link rel="stylesheet" href="style.css?v={ASSET_V}">
</head>
<body>
<a class="skip" href="#content">跳到本文</a>
<div class="layout">
{nav}
<main id="content">
{body}
</main>
</div>
<script src="search.js?v={ASSET_V}"></script>
</body>
</html>
"""


CSS = r"""
:root {
  --bg: #f3efe7;
  --paper: #fffcf7;
  --ink: #241f1c;
  --muted: #6a635c;
  --line: #e2d9cc;
  --accent: #0d4845;
  --accent-soft: #e7f4f2;
  --accent-mid: #cfe4e1;
  --code: #f3eee6;
  --code-ink: #241f1c;
  --side: 16.25rem;
  --radius: 14px;
  --shadow: 0 1px 2px rgba(36, 31, 28, 0.04), 0 8px 24px rgba(36, 31, 28, 0.05);
}
* { box-sizing: border-box; }
html {
  scroll-behavior: smooth;
  -webkit-text-size-adjust: 100%;
  text-size-adjust: 100%;
}
h1, h2, h3 { scroll-margin-top: 1.4rem; }
body {
  margin: 0;
  color: var(--ink);
  background: var(--bg);
  font-family: "Segoe UI", "Microsoft JhengHei", "PingFang TC", sans-serif;
  font-size: 17px;
  line-height: 1.65;
  min-height: 100vh;
  min-height: 100dvh;
  overflow-x: clip;
  -webkit-tap-highlight-color: rgba(14, 74, 72, 0.12);
}
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.skip { position: absolute; left: 1rem; top: -3rem; background: var(--ink); color: white; padding: 0.4rem 0.7rem; }
.skip:focus { top: 0.5rem; }
.layout { display: flex; min-height: 100vh; min-height: 100dvh; align-items: flex-start; }
.side {
  width: var(--side);
  flex: none;
  position: sticky;
  top: 0;
  height: 100vh;
  height: 100dvh;
  overflow: auto;
  -webkit-overflow-scrolling: touch;
  background: linear-gradient(180deg, #f8f5ef 0%, #f4f0e8 100%);
  border-right: 1px solid var(--line);
  padding: 1rem 0.8rem 2rem;
}
.side-head { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; padding: 0.1rem 0.2rem 0.35rem; }
.brand { display: inline-flex; align-items: center; gap: 0.5rem; color: var(--ink); font-weight: 750; letter-spacing: -0.01em; text-decoration: none; }
.brand img { width: 1.45rem; height: 1.45rem; display: block; border-radius: 6px; }
button, .choice, .mark, .reveal, .fold, .jump-fab, .box, .week-done { touch-action: manipulation; }
.fold {
  width: 2.1rem;
  height: 2.1rem;
  padding: 0;
  display: inline-grid;
  place-items: center;
  border: 1px solid var(--line);
  background: var(--paper);
  color: var(--ink);
  border-radius: 10px;
  cursor: pointer;
  box-shadow: 0 1px 0 rgba(36, 31, 28, 0.04);
}
.fold svg { width: 1.15rem; height: 1.15rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.fold .icon-shut { display: none; }
.fold[aria-expanded="false"] .icon-open { display: none; }
.fold[aria-expanded="false"] .icon-shut { display: block; }
html.nav-collapsed .side { width: 3.5rem; padding: 0.85rem 0; overflow: hidden; display: flex; justify-content: center; align-items: flex-start; }
html.nav-collapsed .brand, html.nav-collapsed #nav { display: none; }
html.nav-collapsed .side-head { justify-content: center; align-items: flex-start; padding: 0; height: auto; }
html.nav-collapsed .fold { background: var(--accent); color: white; border-color: var(--accent); }
.find { display: block; margin: 0.95rem 0.1rem 0.4rem; font-size: 0.72rem; color: var(--muted); font-weight: 650; letter-spacing: 0.03em; }
.find input {
  display: block;
  width: 100%;
  margin-top: 0.3rem;
  border: 1px solid var(--line);
  background: var(--paper);
  color: var(--ink);
  border-radius: 11px;
  padding: 0.6rem 0.75rem;
  font: inherit;
  font-size: 16px;
  line-height: 1.4;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.7);
}
.find input:focus {
  outline: none;
  border-color: #b7d0cc;
  box-shadow: 0 0 0 3px rgba(14, 74, 72, 0.12);
}
#results {
  border: 1px solid var(--line);
  border-radius: 8px;
  margin: 0.35rem 0 0.5rem;
  background: white;
  max-height: 16rem;
  overflow: auto;
}
#results a { display: block; padding: 0.5rem 0.65rem; color: inherit; text-decoration: none; border-bottom: 1px solid var(--line); }
#results a:last-child { border-bottom: 0; }
#results a:hover, #results a:focus { background: var(--accent-soft); }
#results strong { display: block; font-size: 0.86rem; line-height: 1.35; }
#results small { display: block; color: var(--muted); font-size: 0.78rem; line-height: 1.4; margin-top: 0.15rem; }
#results mark { background: #f6e3a1; color: inherit; padding: 0 0.05em; border-radius: 2px; }
#results .empty { margin: 0; padding: 0.55rem 0.65rem; color: var(--muted); font-size: 0.86rem; }
.side section { margin-top: 0.35rem; }
.side .stack { margin-top: 0.55rem; padding: 0.15rem 0.1rem 0.35rem; }
.side h2 { margin: 0.85rem 0 0.25rem; padding: 0 0.4rem; font-size: 0.7rem; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); font-weight: 700; }
.side .stack h2 { margin-top: 0.2rem; }
.side .links a { display: block; padding: 0.4rem 0.55rem; color: var(--ink); text-decoration: none; border-radius: 9px; font-size: 0.9rem; transition: background 0.15s ease, color 0.15s ease; }
.side .links a:hover, .side .links a:focus { background: rgba(255, 253, 247, 0.9); }
.side .links a[aria-current="page"] { background: var(--accent-soft); color: var(--accent); font-weight: 700; }
.pair {
  display: flex;
  flex-direction: column;
  gap: 0.28rem;
  margin-top: 0.4rem;
  padding: 0.55rem 0.55rem 0.55rem;
  border: 1px solid transparent;
  border-radius: 12px;
  background: rgba(255, 252, 247, 0.55);
  transition: background 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}
.pair:hover {
  background: var(--paper);
  border-color: #ebe3d7;
}
.pair-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.45rem;
  min-height: 1.7rem;
}
.pair h2 {
  margin: 0;
  padding: 0;
  font-size: 0.9rem;
  letter-spacing: -0.01em;
  text-transform: none;
  color: var(--ink);
  line-height: 1.25;
  font-weight: 750;
}
.pair .links { display: flex; flex-wrap: wrap; gap: 0.28rem; padding: 0; }
.pair .links a {
  background: #f1ebe2;
  border: 0;
  padding: 0.22rem 0.58rem;
  font-size: 0.74rem;
  font-weight: 650;
  color: var(--muted);
  border-radius: 999px;
  line-height: 1.3;
}
.pair .links a:hover, .pair .links a:focus {
  background: #e7e0d5;
  color: var(--ink);
}
.pair .links a[aria-current="page"] {
  background: var(--accent);
  color: white;
}
.pair:has(a[aria-current="page"]) {
  background: var(--accent-soft);
  border-color: var(--accent-mid);
  box-shadow: inset 0 0 0 1px rgba(13, 72, 69, 0.04);
}
.pair:has(a[aria-current="page"]) h2 { color: var(--accent); }
.week-done {
  flex: none;
  width: 1.75rem;
  height: 1.75rem;
  margin: 0;
  padding: 0;
  display: inline-grid;
  place-items: center;
  border: 1.5px solid #d2c8bb;
  border-radius: 999px;
  background: var(--paper);
  color: transparent;
  cursor: pointer;
  transition: background 0.18s ease, border-color 0.18s ease, color 0.18s ease, transform 0.18s ease;
}
.week-done svg {
  width: 0.9rem;
  height: 0.9rem;
  fill: none;
  stroke: currentColor;
  stroke-width: 2.4;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.week-done:hover, .week-done:focus-visible {
  border-color: var(--accent);
  background: white;
  color: var(--accent);
  outline: none;
  transform: scale(1.04);
}
.week-done:focus-visible { box-shadow: 0 0 0 3px rgba(14, 74, 72, 0.14); }
.week-done[aria-pressed="true"] {
  background: var(--accent);
  border-color: var(--accent);
  color: white;
}
.pair.done {
  background: #f3f6f4;
  border-color: #d7e3df;
}
.pair.done h2 { color: #7a8581; }
.pair.done .links a { background: #e6ece9; color: #8a928e; }
.pair.done:has(a[aria-current="page"]) {
  background: #eef5f3;
  border-color: var(--accent-mid);
}
.pair.done:has(a[aria-current="page"]) h2 { color: var(--accent); }
main {
  flex: 1;
  min-width: 0;
  width: 100%;
  max-width: 100%;
  padding: clamp(0.85rem, 2vw, 1.75rem);
  display: flex;
  flex-direction: column;
  align-items: center;
  box-sizing: border-box;
}
.home { width: min(100%, 68rem); max-width: 100%; }
.sheet {
  width: 100%;
  max-width: min(100%, 54rem);
  min-width: 0;
  box-sizing: border-box;
  overflow-x: hidden;
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: clamp(1.25rem, 3vw, 2.1rem) clamp(1.15rem, 3vw, 2.25rem);
  box-shadow: var(--shadow);
}
article { max-width: 100%; min-width: 0; overflow-wrap: break-word; }
.crumb { margin: 0 0 0.85rem; color: var(--muted); font-size: 0.85rem; }
.head-tools { display: flex; align-items: center; gap: 0.4rem; }
html.nav-collapsed .head-tools { flex-direction: column; }
.place-btn {
  position: relative;
  width: 2.1rem;
  height: 2.1rem;
  padding: 0;
  display: inline-grid;
  place-items: center;
  border: 1px solid var(--line);
  background: var(--paper);
  color: var(--ink);
  border-radius: 10px;
  cursor: pointer;
  touch-action: manipulation;
  box-shadow: 0 1px 0 rgba(36, 31, 28, 0.04);
}
.place-btn svg { width: 1.05rem; height: 1.05rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linejoin: round; }
.place-btn.has svg { fill: currentColor; color: var(--accent); }
.place-btn[aria-expanded="true"] { background: var(--accent-soft); border-color: var(--accent-mid); color: var(--accent); }
.place-badge {
  position: absolute;
  top: -0.35rem;
  right: -0.35rem;
  min-width: 1.05rem;
  height: 1.05rem;
  padding: 0 0.25rem;
  box-sizing: border-box;
  display: grid;
  place-items: center;
  border-radius: 999px;
  background: var(--accent);
  color: white;
  font-size: 0.62rem;
  font-weight: 750;
  line-height: 1;
}
.place {
  position: fixed;
  z-index: 80;
  max-height: min(60vh, 26rem);
  overflow: auto;
  overscroll-behavior: contain;
  box-sizing: border-box;
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 0.65rem 0.7rem;
  box-shadow: 0 14px 36px rgba(36, 31, 28, 0.16);
  font-size: 0.82rem;
}
.place-head { display: flex; align-items: center; justify-content: space-between; gap: 0.35rem; }
.place p { margin: 0; color: var(--accent); font-weight: 650; font-size: 0.75rem; }
.place .place-empty { margin-top: 0.35rem; color: var(--muted); font-weight: 500; font-size: 0.8rem; line-height: 1.5; }
.place-list { list-style: none; margin: 0.35rem 0 0; padding: 0; display: flex; flex-direction: column; gap: 0.25rem; }
.place-item { display: flex; align-items: center; gap: 0.25rem; }
.place-item a {
  flex: 1;
  min-width: 0;
  display: block;
  font-weight: 650;
  text-decoration: none;
  color: var(--ink);
  line-height: 1.35;
  font-size: 0.84rem;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.place-item a:hover, .place-item a:focus { color: var(--accent); }
.place-clear, .place-item-clear {
  flex: none;
  width: 1.55rem;
  height: 1.55rem;
  margin: 0;
  padding: 0;
  display: inline-grid;
  place-items: center;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
}
.place-clear:hover, .place-clear:focus,
.place-item-clear:hover, .place-item-clear:focus { background: white; color: var(--ink); }
.place-clear svg, .place-item-clear svg { width: 0.95rem; height: 0.95rem; fill: none; stroke: currentColor; stroke-width: 1.9; stroke-linecap: round; }
.week-progress {
  margin: 0.55rem 0.1rem 0.15rem;
  padding: 0.42rem 0.55rem 0.48rem;
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 10px;
  box-shadow: var(--shadow);
}
.week-progress p { display: flex; justify-content: space-between; gap: 0.4rem; margin: 0; font-size: 0.7rem; font-weight: 700; }
.week-progress .pct { color: var(--accent); font-variant-numeric: tabular-nums; }
.track { margin-top: 0.28rem; height: 0.22rem; background: #efe8dc; border-radius: 999px; overflow: hidden; }
.track span { display: block; height: 100%; width: 0; background: linear-gradient(90deg, #0d4845, #1a6b66); border-radius: inherit; }
.week-progress small { display: block; margin-top: 0.22rem; color: var(--muted); font-size: 0.66rem; line-height: 1.3; }
.week-progress .where { display: block; color: var(--ink); font-weight: 650; }
html.nav-collapsed .week-progress { display: none; }
.mark {
  width: 1.7rem;
  height: 1.7rem;
  margin: 0;
  padding: 0;
  display: inline-grid;
  place-items: center;
  vertical-align: middle;
  border: 1px solid var(--line);
  background: #fffdf9;
  color: var(--muted);
  border-radius: 999px;
  cursor: pointer;
  box-shadow: none;
  transition: color 0.15s ease, background 0.15s ease, border-color 0.15s ease, opacity 0.15s ease;
}
.mark svg { width: 0.92rem; height: 0.92rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.mark .icon-on { display: none; }
.mark:hover, .mark:focus-visible {
  color: var(--ink);
  border-color: #cfc4b4;
  background: white;
  outline: none;
}
.mark:focus-visible { box-shadow: 0 0 0 3px rgba(14, 74, 72, 0.14); }
.mark[aria-pressed="true"] { background: var(--accent); color: white; border-color: var(--accent); }
.mark[aria-pressed="true"] .icon-off { display: none; }
.mark[aria-pressed="true"] .icon-on { display: block; fill: currentColor; stroke: none; }
@media (hover: hover) and (pointer: fine) {
  article :is(h1, h2, h3) .mark { opacity: 0.42; }
  article :is(h1, h2, h3):hover .mark,
  article :is(h1, h2, h3):focus-within .mark,
  article .mark:hover,
  article .mark:focus-visible,
  article .mark[aria-pressed="true"] { opacity: 1; }
}
article :is(h1, h2, h3) {
  display: block;
  position: relative;
  max-width: 100%;
}
article :is(h1, h2, h3) .mark {
  position: static;
  margin-left: 0.4rem;
  transform: translateY(-0.06em);
}
article .q,
article > blockquote {
  position: relative;
  padding-right: 2.4rem;
}
article .q .mark,
article > blockquote .mark {
  position: absolute;
  top: 0.35rem;
  right: 0.15rem;
  left: auto;
  z-index: 2;
}
article :is(h1, h2, h3).reached {
  box-shadow: inset 3px 0 0 var(--accent);
  padding-left: 0.55rem;
}
article .q.reached,
article > blockquote.reached {
  outline: 1px solid #c5d9d5;
  background: #f7faf9;
  border-radius: 10px;
}
.hero h1, article h1 { font-size: 1.85rem; line-height: 1.25; margin: 0 0 0.7rem; font-weight: 700; }
.kicker { margin: 0 0 0.35rem; color: var(--accent); font-weight: 650; font-size: 0.92rem; }
article { font-size: 1.0625rem; line-height: 1.8; text-wrap: pretty; }
article p { margin: 1.05em 0; }
article blockquote { margin: 0.2rem 0 1.15rem; padding: 0.35rem 2.4rem 0.35rem 0.85rem; border-left: 3px solid var(--accent); border-radius: 0 8px 8px 0; background: #fbf8f3; }
article blockquote p { margin: 0.28em 0; }
article ul, article ol { margin: 0.85em 0; padding-left: 1.3rem; }
article li { margin: 0.4em 0; }
article h1 ~ h1 { font-size: 1.5rem; margin-top: 0.15rem; padding-top: 0; border-top: 0; }
hr { border: 0; height: 0; margin: 2.1rem 0 1.35rem; border-top: 1px solid var(--line); }
article h2 { margin: 1.9rem 0 0.45rem; font-size: 1.25rem; line-height: 1.4; color: inherit; }
article h1 + h2 { margin-top: 1.1rem; }
article h3 { margin: 1.35rem 0 0.3rem; font-size: 1.05rem; line-height: 1.45; }
a { color: var(--accent); }
code, pre { font-family: Consolas, "Cascadia Mono", monospace; }
:is(p, li, td, h1, h2, h3, blockquote) code {
  font-size: 0.92em;
  color: inherit;
  background: #f3eee6;
  padding: 0.04em 0.28em;
  border-radius: 4px;
  white-space: nowrap;
  overflow-wrap: normal;
  word-break: normal;
}
pre {
  background: var(--code);
  color: var(--code-ink);
  border: 1px solid #e6dfd2;
  padding: 0.8rem 1rem;
  overflow: auto;
  max-width: 100%;
  border-radius: 8px;
  line-height: 1.65;
  font-size: 0.98rem;
  margin: 0.85rem 0 1rem;
  -webkit-overflow-scrolling: touch;
  overscroll-behavior-x: contain;
}
pre code { background: transparent; color: inherit; padding: 0; font-size: inherit; }
.q {
  margin: 1.5rem 0 1.8rem;
  padding: 0.85rem 2.4rem 0.85rem 0.85rem;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fffdf9;
}
.choices { display: flex; flex-direction: column; gap: 0.45rem; margin: 0.75rem 0 0.55rem; }
.choice { display: flex; align-items: flex-start; gap: 0.7rem; width: 100%; text-align: left; font: inherit; color: inherit; background: #fbf8f3; border: 1px solid var(--line); border-radius: 10px; padding: 0.55rem 0.75rem; cursor: pointer; line-height: 1.5; }
.choice:hover { border-color: #cfc4b4; }
.choice[aria-pressed="true"] { background: #eef4f3; border-color: #b7d0cc; }
.letter { flex: none; width: 1.65rem; height: 1.65rem; display: grid; place-items: center; border-radius: 999px; background: white; border: 1px solid var(--line); font-size: 0.8rem; font-weight: 650; }
.choice[aria-pressed="true"] .letter { background: var(--accent); color: white; border-color: var(--accent); }
.choice-body { min-width: 0; padding-top: 0.12rem; }
.choice-body code { background: transparent; padding: 0; color: inherit; }
.choice-body .snippet { display: block; white-space: pre-wrap; font-size: 0.92rem; line-height: 1.55; }
.reveal {
  display: inline-flex;
  flex-direction: row;
  flex-wrap: nowrap;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  width: fit-content;
  max-width: 100%;
  min-height: 2.45rem;
  margin: 0.35rem 0 1rem;
  padding: 0.45rem 1rem 0.45rem 0.8rem;
  border: 1px solid var(--line);
  background: white;
  color: var(--ink);
  border-radius: 999px;
  font: inherit;
  font-size: 0.9rem;
  font-weight: 650;
  line-height: 1.2;
  white-space: nowrap;
  cursor: pointer;
}
.reveal svg {
  flex: none;
  width: 1.1rem;
  height: 1.1rem;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.reveal .icon-hide { display: none; }
.reveal[aria-expanded="true"] {
  background: var(--accent-soft);
  border-color: #b7d0cc;
  color: var(--accent);
}
.reveal[aria-expanded="true"] .icon-show { display: none; }
.reveal[aria-expanded="true"] .icon-hide { display: inline; }
.reveal:hover, .reveal:focus-visible { background: var(--accent-soft); border-color: #b7d0cc; outline: none; }
.reveal-label { flex: none; white-space: nowrap; line-height: 1.2; }
.answer { margin-top: 0.55rem; margin-bottom: 0.35rem; padding: 0.75rem 0.9rem; background: #f6f3ec; border: 1px solid var(--line); border-radius: 10px; }
.answer > :first-child { margin-top: 0; }
.answer > :last-child { margin-bottom: 0; }
.q.shown .choice.right { background: #f3f7f6; border-color: #9bbfb8; }
.q.shown .choice.right .letter { background: var(--accent); color: white; border-color: var(--accent); }
.q.shown .choice.wrong { background: #f8f4f1; border-color: #e0d0c6; }
.q.shown .choice.wrong .letter,
.q.shown .choice.wrong[aria-pressed="true"] .letter { background: #f3e6de; color: #6b5348; border-color: #d9c2b6; }
.kept { margin: 0.35rem 0 1.2rem; }
[hidden] { display: none !important; }
.q-status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
  margin: -0.5rem 0 0.75rem;
  font-size: 0.85rem;
}
.q-status .verdict { font-weight: 750; padding: 0.15rem 0.6rem; border-radius: 999px; }
.q-status.ok .verdict { color: var(--accent); background: var(--accent-soft); }
.q-status.bad .verdict { color: #8a4b33; background: #f6e7df; }
.q-status .when-next { color: var(--muted); }
.redo {
  margin-left: auto;
  font: inherit;
  font-size: 0.8rem;
  font-weight: 650;
  color: var(--ink);
  background: white;
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 0.25rem 0.75rem;
  cursor: pointer;
}
.redo:hover, .redo:focus-visible { border-color: var(--accent); color: var(--accent); }
.due-count {
  margin-left: 0.45rem;
  min-width: 1.25rem;
  padding: 0.05rem 0.4rem;
  border-radius: 999px;
  background: var(--accent);
  color: white;
  font-size: 0.7rem;
  font-weight: 750;
  text-align: center;
  line-height: 1.4;
}
.due-count[hidden] { display: none; }
.due-card { background: #2c5f5a; }
.due-card.quiet { background: var(--paper); color: var(--ink); border: 1px solid var(--line); }
.due-card.quiet:hover, .due-card.quiet:focus { background: var(--accent-soft); }
.review h1 { margin-bottom: 0.4rem; }
.review-lead { color: var(--muted); margin: 0 0 1rem; }
.review-modes { display: flex; flex-wrap: wrap; gap: 0.45rem; margin-bottom: 1rem; }
.mode {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  font: inherit;
  font-size: 0.88rem;
  font-weight: 650;
  color: var(--ink);
  background: #f1ebe2;
  border: 1px solid transparent;
  border-radius: 999px;
  padding: 0.4rem 0.9rem;
  cursor: pointer;
}
.mode span { font-size: 0.75rem; font-variant-numeric: tabular-nums; color: var(--muted); }
.mode[aria-selected="true"] { background: var(--accent); color: white; }
.mode[aria-selected="true"] span { color: rgba(255, 255, 255, 0.8); }
.mode:disabled { opacity: 0.45; cursor: default; }
.review-bar { margin-bottom: 0.4rem; }
.review-bar p { display: flex; justify-content: space-between; gap: 0.75rem; margin: 0; font-size: 0.8rem; font-weight: 700; }
.review-bar a { color: var(--muted); font-weight: 600; text-decoration: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.review-bar a:hover { color: var(--accent); }
.review-bar .track { height: 0.28rem; }
.review-deck .q { margin-top: 0.75rem; padding-right: 0.85rem; }
.review-empty { display: flex; flex-direction: column; gap: 0.35rem; padding: 1.4rem 1.2rem; border: 1px dashed var(--line); border-radius: 12px; background: #fbf8f3; }
.review-empty span { color: var(--muted); font-size: 0.9rem; }
.review-next { display: flex; justify-content: flex-end; margin: -0.6rem 0 1rem; }
.next-q {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  font: inherit;
  font-weight: 700;
  color: white;
  background: var(--accent);
  border: 0;
  border-radius: 999px;
  padding: 0.6rem 1.2rem;
  cursor: pointer;
}
kbd { font-family: inherit; font-size: 0.72rem; padding: 0.05rem 0.35rem; border-radius: 5px; background: rgba(255, 255, 255, 0.2); }
.review-keys { color: var(--muted); font-size: 0.75rem; margin-top: 1.4rem; }
.review-clear { margin-top: 1.6rem; padding-top: 0.9rem; border-top: 1px solid var(--line); }
.review-clear summary { cursor: pointer; color: var(--muted); font-size: 0.85rem; font-weight: 650; width: fit-content; }
.review-clear[open] summary { color: #8a4b33; margin-bottom: 0.3rem; }
.review-clear label { display: flex; align-items: center; gap: 0.45rem; font-size: 0.9rem; margin: 0.35rem 0; cursor: pointer; }
.review-clear .clear-go { margin-top: 0.6rem; background: #8a4b33; }
.review-clear .clear-go:disabled { opacity: 0.45; cursor: not-allowed; }
.q-actions { margin-left: auto; display: inline-flex; gap: 0.4rem; }
.q-actions .redo { margin-left: 0; }
.note-toggle, .self-ok, .self-bad {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  font: inherit;
  font-size: 0.8rem;
  font-weight: 650;
  color: var(--ink);
  background: white;
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 0.25rem 0.75rem;
  cursor: pointer;
}
.note-toggle[aria-expanded="true"] { border-color: var(--accent); color: var(--accent); }
.self-ok { background: var(--accent); color: white; border-color: var(--accent); }
.self-bad { color: #8a4b33; border-color: #e0c6b8; }
.q-status kbd { background: rgba(0, 0, 0, 0.08); }
.self-ok kbd { background: rgba(255, 255, 255, 0.22); }
.q-note { flex-basis: 100%; display: flex; flex-direction: column; gap: 0.3rem; }
.q-note textarea {
  width: 100%;
  box-sizing: border-box;
  min-height: 5.5rem;
  resize: vertical;
  font-family: Consolas, "Cascadia Mono", monospace;
  font-size: 0.88rem;
  line-height: 1.5;
  color: var(--ink);
  background: #fffef9;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 0.6rem 0.7rem;
}
.q-note textarea:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px rgba(14, 74, 72, 0.12); }
.q-note small { color: var(--muted); font-size: 0.72rem; }
.card-q {
  margin: 0.75rem 0 1.5rem;
  padding: 1.1rem 1rem 0.9rem;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fffdf9;
}
.card-label { margin: 0 0 0.6rem; color: var(--accent); font-size: 0.75rem; font-weight: 700; letter-spacing: 0.02em; }
.card-term { font-size: 1.35rem; font-weight: 750; line-height: 1.35; margin-bottom: 0.9rem; overflow-wrap: anywhere; }
.card-term code { font-size: 1em; background: #f3eee6; padding: 0.05em 0.3em; border-radius: 5px; white-space: normal; }
.card-q .answer { font-size: 1rem; line-height: 1.7; }
.review-deck.mock .reveal, .review-deck.mock .q-status { display: none !important; }
.review-deck .q[data-mock-no]::before {
  content: "第 " attr(data-mock-no) " 題";
  display: block;
  margin-bottom: 0.25rem;
  color: var(--accent);
  font-size: 0.75rem;
  font-weight: 750;
}
.review-bar.sticky {
  position: sticky;
  top: 0;
  z-index: 30;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem 0.9rem;
  margin: 0 -0.25rem 0.5rem;
  padding: 0.6rem 0.25rem;
  background: var(--paper);
  border-bottom: 1px solid var(--line);
}
.review-bar.sticky p { flex: 1; min-width: 12rem; }
.review-bar.sticky .track { flex-basis: 100%; order: 3; margin-top: 0; }
.review-bar.sticky .next-q { padding: 0.45rem 1.1rem; }
.mock-clock { font-variant-numeric: tabular-nums; color: var(--accent); }
.mock-clock.low { color: #b4532f; }
.mock-result { display: flex; flex-direction: column; gap: 0.25rem; padding: 0.9rem 1rem; border-radius: 12px; margin-bottom: 0.5rem; }
.mock-result.pass { background: var(--accent-soft); }
.mock-result.fail { background: #f6e7df; }
.mock-result strong { font-size: 1.35rem; }
.mock-result span { font-size: 0.85rem; color: var(--muted); }
.only-wrong { display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.85rem; font-weight: 650; margin-top: 0.3rem; cursor: pointer; }
.review-empty .next-q { align-self: flex-start; margin-top: 0.5rem; }
.gloss-tools { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem; margin: 0.6rem 0 0.4rem; }
.gloss-tools span { color: var(--muted); font-size: 0.8rem; display: none; }
.gloss-hide .gloss-tools span { display: inline; }
.gloss-quiz {
  font: inherit;
  font-size: 0.85rem;
  font-weight: 650;
  color: var(--ink);
  background: white;
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 0.4rem 0.95rem;
  cursor: pointer;
}
.gloss-quiz[aria-pressed="true"] { background: var(--accent); color: white; border-color: var(--accent); }
.gloss-hide article td:nth-child(2) { cursor: pointer; transition: filter 0.15s ease; }
.gloss-hide article td:nth-child(2):not(.peek) { filter: blur(6px); user-select: none; }
.stats h2 { margin: 2rem 0 0.7rem; font-size: 1.15rem; }
.stat-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 9.5rem), 1fr)); gap: 0.6rem; margin-top: 1rem; }
.stat { display: flex; flex-direction: column; gap: 0.15rem; padding: 0.8rem 0.9rem; border: 1px solid var(--line); border-radius: 12px; background: #fbf8f3; }
.stat small { color: var(--muted); font-size: 0.75rem; font-weight: 650; }
.stat strong { font-size: 1.35rem; font-variant-numeric: tabular-nums; }
.stat span { color: var(--muted); font-size: 0.75rem; }
.week-rows { display: flex; flex-direction: column; gap: 0.45rem; }
.week-row { display: grid; grid-template-columns: 4.2rem 1fr 3rem 5rem; align-items: center; gap: 0.6rem; font-size: 0.88rem; }
.week-row .wk { font-weight: 700; }
.week-row .track { margin: 0; height: 0.5rem; }
.week-row.low .track span { background: linear-gradient(90deg, #c66a3d, #dd8d5f); }
.week-row .num { font-weight: 750; text-align: right; font-variant-numeric: tabular-nums; }
.week-row small { color: var(--muted); font-size: 0.75rem; }
.week-row.none { opacity: 0.55; }
.read-rows .week-row { grid-template-columns: 4.2rem 1fr 3rem; row-gap: 0.1rem; }
.read-rows .week-row small { grid-column: 2 / -1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.read-rows .week-row small a { color: var(--muted); }
.read-line { margin-top: 0.6rem; }
.read-line p { margin: 0; display: flex; justify-content: space-between; font-size: 0.75rem; font-weight: 700; color: var(--muted); }
.read-line .pct { color: var(--accent); font-variant-numeric: tabular-nums; }
.weeks .read-line a.read-at { display: block; margin-top: 0.3rem; padding: 0; background: none; border-radius: 0; color: var(--muted); font-size: 0.75rem; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.weeks .read-line a.read-at:hover, .weeks .read-line a.read-at:focus { background: none; color: var(--accent); text-decoration: underline; }
.read-pct { margin-left: 0.3rem; font-size: 0.68rem; font-weight: 700; opacity: 0.7; font-variant-numeric: tabular-nums; }
.read-toast {
  position: fixed;
  left: 50%;
  bottom: calc(1rem + env(safe-area-inset-bottom));
  transform: translateX(-50%);
  z-index: 60;
  display: flex;
  align-items: center;
  gap: 0.6rem;
  width: max-content;
  max-width: calc(100vw - 2rem);
  padding: 0.55rem 0.55rem 0.55rem 1rem;
  border-radius: 14px;
  background: var(--ink);
  color: white;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.22);
  animation: toast-in 0.25s ease;
}
.read-toast span { display: flex; flex-direction: column; min-width: 0; }
.read-toast small { font-size: 0.7rem; opacity: 0.75; font-weight: 650; }
.read-toast strong { font-size: 0.9rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.read-toast button { font: inherit; border: 0; cursor: pointer; border-radius: 999px; }
.read-go { background: white; color: var(--ink); font-weight: 750; padding: 0.4rem 0.95rem; flex-shrink: 0; }
.read-x { background: transparent; color: white; opacity: 0.7; font-size: 1.2rem; line-height: 1; width: 2rem; height: 2rem; flex-shrink: 0; }
.read-x:hover { opacity: 1; }
@keyframes toast-in { from { opacity: 0; transform: translate(-50%, 0.6rem); } }
.stats-hint { color: var(--muted); font-size: 0.85rem; margin: 0.5rem 0; }
.weak-list { margin: 0; padding-left: 1.3rem; display: flex; flex-direction: column; gap: 0.4rem; }
.weak-list li { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.5rem; }
.weak-list span { color: #8a4b33; font-weight: 700; font-variant-numeric: tabular-nums; }
.mock-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.4rem; }
.mock-list li { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem 0.9rem; padding: 0.55rem 0.8rem; border: 1px solid var(--line); border-radius: 10px; background: #fbf8f3; font-size: 0.88rem; }
.mock-list small { color: var(--muted); margin-left: auto; }
.badge { font-size: 0.72rem; font-weight: 750; padding: 0.1rem 0.55rem; border-radius: 999px; }
.badge.pass { color: var(--accent); background: var(--accent-soft); }
.badge.fail { color: #8a4b33; background: #f6e7df; }
.note-card { margin: 0 0 0.7rem; padding: 0.7rem 0.85rem; border: 1px solid var(--line); border-radius: 10px; background: #fffdf9; }
.note-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 0.4rem; font-size: 0.85rem; font-weight: 650; margin-bottom: 0.4rem; }
.note-card pre { margin: 0; white-space: pre-wrap; font-size: 0.86rem; line-height: 1.55; padding: 0.55rem 0.7rem; }
.sync { display: flex; flex-wrap: wrap; gap: 0.6rem; align-items: center; }
.file-btn {
  display: inline-flex;
  align-items: center;
  font-weight: 700;
  color: var(--accent);
  background: white;
  border: 1px solid var(--accent-mid);
  border-radius: 999px;
  padding: 0.6rem 1.2rem;
  cursor: pointer;
}
.file-btn:hover { background: var(--accent-soft); }
@media (max-width: 860px) {
  .review-bar.sticky { top: 3.6rem; margin: 0 -1rem 0.5rem; padding: 0.55rem 1rem; }
  .week-row { grid-template-columns: 3.8rem 1fr 2.6rem; }
  .week-row small { display: none; }
  .read-rows .week-row:not(.none) small { display: block; }
  .q-actions { margin-left: 0; }
}
@media (hover: none) { .review-keys, kbd { display: none; } }
.table-wrap { overflow-x: auto; max-width: 100%; margin: 1rem 0 1.2rem; border: 1px solid var(--line); border-radius: 8px; }
table { border-collapse: collapse; width: 100%; font-size: 0.95rem; line-height: 1.5; }
th, td { padding: 0.55rem 0.7rem; text-align: left; vertical-align: top; border-bottom: 1px solid var(--line); }
tr:last-child td { border-bottom: 0; }
th { background: #f6f1e8; font-weight: 650; }
tbody tr:nth-child(even) { background: #fbf8f3; }
article ul:has(> .task) {
  list-style: none;
  margin: 0.85em 0;
  padding: 0;
  max-width: 100%;
}
.task {
  list-style: none;
  margin: 0.45em 0;
  padding: 0.42rem 0.55rem 0.42rem 0.35rem;
  display: flex;
  align-items: flex-start;
  gap: 0.7rem;
  max-width: 100%;
  min-width: 0;
  box-sizing: border-box;
  border-radius: 10px;
  transition: background 0.18s ease;
}
.task-body {
  flex: 1;
  min-width: 0;
  overflow-wrap: break-word;
  word-break: normal;
}
.task:has(.box.on) { background: #f2f6f5; }
.task:has(.box.on) { color: #5c5854; }
.box {
  flex: none;
  width: 1.28rem;
  height: 1.28rem;
  margin: 0.18rem 0 0;
  padding: 0;
  display: inline-grid;
  place-items: center;
  border: 1.5px solid #cfc4b4;
  border-radius: 7px;
  background: white;
  color: white;
  cursor: pointer;
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}
.box:hover, .box:focus-visible {
  border-color: var(--accent);
  background: var(--accent-soft);
  outline: none;
}
.box:focus-visible { box-shadow: 0 0 0 3px rgba(14, 74, 72, 0.16); }
.box.on {
  background: var(--accent);
  border-color: var(--accent);
  animation: tick-pop 0.28s ease;
}
.box.on:hover, .box.on:focus-visible { background: #0c3f3d; border-color: #0c3f3d; }
.box::after {
  content: "";
  width: 0.34rem;
  height: 0.62rem;
  border: solid currentColor;
  border-width: 0 2px 2px 0;
  transform: scale(0.4) rotate(45deg);
  opacity: 0;
  transition: transform 0.16s ease, opacity 0.16s ease;
}
.box.on::after {
  opacity: 1;
  transform: scale(1) rotate(45deg);
}
@keyframes tick-pop {
  0% { transform: scale(0.86); }
  55% { transform: scale(1.08); }
  100% { transform: scale(1); }
}
.toc {
  margin: 0 0 1.75rem;
  padding: 1rem 1.05rem 1.1rem;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: #fbf8f3;
  box-shadow: var(--shadow);
}
.toc summary {
  cursor: pointer;
  list-style: none;
  font-weight: 700;
  font-size: 0.78rem;
  color: var(--muted);
  letter-spacing: 0.04em;
  padding: 0.15rem 0.15rem 0.75rem;
}
.toc summary::-webkit-details-marker { display: none; }
.toc summary::before {
  content: "";
  display: inline-block;
  width: 0.38rem;
  height: 0.38rem;
  margin-right: 0.5rem;
  border-right: 1.5px solid currentColor;
  border-bottom: 1.5px solid currentColor;
  transform: rotate(45deg) translate(-0.05rem, -0.05rem);
  vertical-align: 0.1rem;
}
.toc:not([open]) summary::before { transform: rotate(-45deg) translate(0.05rem, -0.05rem); }
.toc:not([open]) { padding: 0.7rem 1.05rem; box-shadow: none; }
.toc:not([open]) summary { padding-bottom: 0.15rem; }
.toc summary:hover { color: var(--accent); }
.toc-count { margin-left: 0.5rem; font-weight: 600; color: var(--muted); opacity: 0.75; }
.toc ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.55rem; }
.toc li { margin: 0; line-height: 1.45; }
.toc .chapter > ul {
  margin: 0.45rem 0 0.2rem;
  padding: 0.2rem 0.15rem 0.25rem 0.85rem;
  border-left: 2px solid #e7dfd3;
  gap: 0.28rem;
}
.toc a {
  text-decoration: none;
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 0.65rem;
  padding: 0.85rem 0.95rem;
  border-radius: 12px;
  background: var(--paper);
  border: 1px solid transparent;
  color: var(--ink);
  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}
.toc a:hover, .toc a:focus {
  border-color: var(--accent-mid);
  background: var(--accent-soft);
  color: var(--accent);
}
.toc .chapter > a { font-weight: 700; }
.toc .section > a, .toc .topic > a {
  background: transparent;
  padding: 0.55rem 0.7rem;
}
.toc .topic > a { color: var(--muted); font-weight: 550; }
.toc-kicker {
  flex: none;
  display: inline-flex;
  align-items: center;
  font-size: 0.68rem;
  font-weight: 750;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--accent);
  background: var(--accent-soft);
  border-radius: 999px;
  padding: 0.2rem 0.55rem;
  line-height: 1.25;
  white-space: nowrap;
}
.toc-rest {
  flex: 1;
  min-width: 0;
  font-size: 0.92rem;
  font-weight: 650;
  line-height: 1.45;
}
.toc .topic .toc-rest { font-size: 0.88rem; font-weight: 550; }
.week-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.7rem;
  margin: 2rem 0 0.7rem;
  padding: 0.85rem 0.9rem;
  background: #f7f2ea;
  border: 1px solid var(--line);
  border-radius: 14px;
}
.week-head-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}
.week-head-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem 0.55rem;
}
.week-num {
  font-size: 0.95rem;
  font-weight: 750;
  letter-spacing: -0.01em;
  color: var(--accent);
}
.week-date {
  font-size: 0.78rem;
  font-weight: 650;
  color: var(--muted);
  background: var(--paper);
  border-radius: 999px;
  padding: 0.18rem 0.55rem;
  line-height: 1.25;
}
.week-topic {
  font-size: 1.18rem;
  font-weight: 750;
  line-height: 1.35;
  letter-spacing: -0.015em;
}
.day-plan {
  list-style: none;
  margin: 0.95rem 0 1.15rem;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}
.day-row {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  margin: 0;
  min-height: 3.1rem;
  padding: 0.7rem 0.85rem;
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 12px;
}
.day-tag {
  flex: none;
  min-width: 2.85rem;
  text-align: center;
  font-size: 0.72rem;
  font-weight: 750;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--accent);
  background: var(--accent-soft);
  border-radius: 999px;
  padding: 0.28rem 0.45rem;
  line-height: 1.2;
}
.day-body {
  flex: 1;
  min-width: 0;
  font-size: 0.95rem;
  font-weight: 550;
  line-height: 1.45;
}
.jump {
  position: fixed;
  top: 4.5rem;
  right: 0.75rem;
  z-index: 5;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 0.55rem;
}
.jump-fab {
  order: 2;
  width: 3rem;
  height: 3rem;
  padding: 0;
  display: inline-grid;
  place-items: center;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--paper);
  color: var(--ink);
  cursor: pointer;
  box-shadow: var(--shadow);
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease, transform 0.15s ease;
}
.jump-fab svg { width: 1.25rem; height: 1.25rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.jump-fab:hover, .jump-fab:focus-visible {
  background: var(--accent-soft);
  border-color: #b7d0cc;
  outline: none;
  transform: translateY(-1px);
}
.jump.open .jump-fab {
  background: var(--accent);
  color: white;
  border-color: var(--accent);
}
.jump-panel {
  order: 1;
  display: none;
  width: min(21rem, calc(100vw - 1.35rem));
  max-height: min(72dvh, calc(100vh - 8rem));
  overflow: auto;
  -webkit-overflow-scrolling: touch;
  background: rgba(255, 252, 247, 0.96);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 0.9rem 0.9rem 0.95rem;
  box-shadow: 0 18px 40px rgba(36, 31, 28, 0.14);
  backdrop-filter: blur(10px);
}
.jump.open .jump-panel { display: block; }
.jump-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.35rem;
  margin: 0 0.2rem 0.7rem;
  padding-bottom: 0.55rem;
  border-bottom: 1px solid #efe7db;
}
.jump-head p {
  margin: 0;
  color: var(--muted);
  font-size: 0.7rem;
  font-weight: 750;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.jump ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.4rem; }
.jump li { margin: 0; line-height: 1.45; }
.jump .chapter > ul {
  margin: 0.4rem 0 0.25rem;
  padding: 0.15rem 0.1rem 0.2rem 0.7rem;
  border-left: 2px solid #e7dfd3;
  gap: 0.22rem;
}
.jump a {
  text-decoration: none;
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: space-between;
  gap: 0.55rem;
  padding: 0.75rem 0.8rem;
  border-radius: 12px;
  border: 1px solid transparent;
  background: #f7f2ea;
  color: var(--ink);
  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease, transform 0.15s ease;
}
.jump .chapter > a { font-weight: 700; }
.jump .section > a,
.jump .topic > a {
  background: transparent;
  padding: 0.55rem 0.65rem;
}
.jump .topic > a { color: var(--muted); }
.jump a:hover, .jump a:focus {
  background: var(--accent-soft);
  border-color: var(--accent-mid);
  color: var(--accent);
}
.jump a[aria-current="true"] {
  background: var(--accent-soft);
  border-color: var(--accent-mid);
  color: var(--accent);
  box-shadow: inset 3px 0 0 var(--accent);
}
.jump .toc-kicker {
  font-size: 0.64rem;
  padding: 0.16rem 0.48rem;
}
.jump .toc-rest { font-size: 0.84rem; font-weight: 650; line-height: 1.4; }
.jump .topic .toc-rest { font-size: 0.78rem; font-weight: 550; }
.pager { display: flex; gap: 0.7rem; margin-top: 2rem; }
.pager a { flex: 1; display: flex; flex-direction: column; gap: 0.15rem; text-decoration: none; color: var(--ink); background: #fbf8f3; border: 1px solid var(--line); border-radius: 10px; padding: 0.7rem 0.85rem; font-weight: 650; }
.pager a.next { text-align: right; align-items: flex-end; margin-left: auto; }
.pager a:only-child { max-width: 50%; }
.pager small { color: var(--muted); font-size: 0.75rem; }
.pager a:hover, .pager a:focus { background: var(--accent-soft); }
.hero { max-width: none; }
.hero p { max-width: 46rem; }
.weeks { list-style: none; padding: 0; margin: 1.35rem 0 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: clamp(0.55rem, 1.2vw, 0.85rem); }
.weeks li {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 1rem 1.05rem 1.05rem;
  display: flex;
  flex-direction: column;
  min-height: 8.2rem;
  box-shadow: var(--shadow);
  transition: border-color 0.18s ease, transform 0.18s ease;
}
.weeks li:hover { border-color: #b7d4cf; transform: translateY(-1px); }
.weeks h2 { margin: 0; font-size: 1.05rem; letter-spacing: -0.01em; font-weight: 750; }
.when { margin: 0.35rem 0 0; color: var(--muted); font-size: 0.86rem; line-height: 1.4; }
.go { margin: auto 0 0; padding-top: 0.85rem; display: flex; gap: 0.4rem; }
.weeks a { text-decoration: none; background: #f1ebe2; color: var(--ink); border-radius: 999px; padding: 0.28rem 0.78rem; font-size: 0.88rem; font-weight: 650; }
.weeks a:hover, .weeks a:focus { background: var(--accent); color: white; }
.weeks h2 { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.done-badge { font-size: 0.7rem; font-weight: 700; color: var(--accent); background: var(--accent-soft); border-radius: 999px; padding: 0.15rem 0.55rem; }
.weeks li.done { border-color: var(--accent-mid); background: linear-gradient(180deg, #f3f9f8 0%, var(--paper) 60%); }
.offline-state { margin: 0.7rem 0 0; font-size: 0.78rem; font-weight: 650; color: var(--muted); display: flex; align-items: center; gap: 0.4rem; }
.offline-state::before { content: ""; width: 0.5rem; height: 0.5rem; border-radius: 50%; background: #d39a4a; flex-shrink: 0; }.home-status { display: flex; flex-wrap: wrap; gap: 0.65rem; margin-top: 1rem; }
.home-status:not(:has(:not([hidden]))) { display: none; }
.resume {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
  min-width: min(100%, 16rem);
  padding: 0.7rem 1rem;
  border-radius: 12px;
  background: var(--accent);
  color: white;
  text-decoration: none;
  box-shadow: var(--shadow);
}
.resume small { font-size: 0.72rem; opacity: 0.8; font-weight: 650; letter-spacing: 0.03em; }
.resume strong { font-size: 0.98rem; }
.resume span { font-size: 0.8rem; opacity: 0.85; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.resume:hover, .resume:focus { background: #0b3d3b; }
.overall {
  flex: 1;
  min-width: min(100%, 14rem);
  padding: 0.7rem 1rem;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--paper);
  box-shadow: var(--shadow);
}
.overall p { margin: 0; display: flex; justify-content: space-between; font-size: 0.82rem; font-weight: 700; }
.overall .pct { color: var(--accent); font-variant-numeric: tabular-nums; }
.overall .track { height: 0.32rem; margin-top: 0.45rem; }
.overall small { display: block; margin-top: 0.35rem; color: var(--muted); font-size: 0.75rem; }
@media (max-width: 1100px) {
  :root { --side: 13.5rem; }
  .pair .links { padding: 0 0.15rem 0.1rem; }
}
@media (max-width: 860px) {
  html { scroll-padding-top: 5.5rem; }
  html.nav-collapsed .week-progress:not([hidden]) { display: block; }
  body { overflow-x: clip; }
  .layout {
    display: block;
    width: 100%;
    max-width: 100%;
    overflow-x: clip;
  }
  .side {
    position: sticky;
    top: 0;
    width: 100%;
    max-width: 100%;
    height: auto;
    max-height: none;
    z-index: 40;
    border-right: 0;
    border-bottom: 1px solid var(--line);
    padding: 0.55rem max(0.75rem, env(safe-area-inset-right)) 0.55rem max(0.75rem, env(safe-area-inset-left));
    padding-top: max(0.55rem, env(safe-area-inset-top));
    overflow: visible;
    box-sizing: border-box;
    background: rgba(248, 245, 239, 0.97);
    backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px);
  }
  html.nav-collapsed .side {
    width: 100%;
    max-width: 100%;
    height: auto;
    padding: 0.55rem max(0.75rem, env(safe-area-inset-right)) 0.55rem max(0.75rem, env(safe-area-inset-left));
    padding-top: max(0.55rem, env(safe-area-inset-top));
    overflow: visible;
    display: block;
  }
  html.nav-collapsed .brand { display: inline-flex; }
  html.nav-collapsed .fold { background: white; color: var(--ink); border-color: var(--line); }
  html.nav-collapsed #nav { display: none; }
  .week-progress:not([hidden]) {
    margin: 0.35rem 0 0;
    padding: 0.32rem 0.5rem 0.36rem;
    border-radius: 8px;
    box-shadow: none;
  }
  .week-progress p { font-size: 0.65rem; }
  .track { margin-top: 0.2rem; height: 0.16rem; }
  .week-progress small {
    display: flex;
    align-items: baseline;
    gap: 0.3rem;
    margin-top: 0.14rem;
    font-size: 0.6rem;
    line-height: 1.25;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .week-progress .where {
    display: inline;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .week-progress .where::after { content: "·"; margin-left: 0.3rem; color: var(--muted); font-weight: 500; }
  .fold, .place-btn { width: 2.5rem; height: 2.5rem; }
  #nav {
    display: none;
    max-height: min(70dvh, calc(100dvh - 5rem));
    overflow: auto;
    -webkit-overflow-scrolling: touch;
    overscroll-behavior: contain;
    padding-bottom: 0.6rem;
    margin-top: 0.35rem;
  }
  #nav.open { display: block; }
  .pair {
    margin-top: 0.5rem;
    padding: 0.65rem 0.7rem 0.7rem;
    border-radius: 14px;
  }
  .pair h2 { font-size: 0.98rem; }
  .pair .links { gap: 0.35rem; }
  .pair .links a {
    min-height: 2.15rem;
    padding: 0.4rem 0.75rem;
    display: inline-flex;
    align-items: center;
    font-size: 0.8rem;
  }
  .week-done { width: 2.2rem; height: 2.2rem; }
  .week-done svg { width: 1.05rem; height: 1.05rem; }
  .side .links a { padding: 0.55rem 0.55rem; min-height: 2.4rem; }
  main {
    width: 100%;
    max-width: 100%;
    min-width: 0;
    padding: 0 0 calc(4.25rem + env(safe-area-inset-bottom));
    box-sizing: border-box;
  }
  .home { padding: 1rem max(0.85rem, env(safe-area-inset-right)) 0 max(0.85rem, env(safe-area-inset-left)); box-sizing: border-box; }
  .sheet {
    width: 100%;
    max-width: 100%;
    min-width: 0;
    padding: 1rem max(1rem, env(safe-area-inset-right)) 1.35rem max(1rem, env(safe-area-inset-left));
    border: 0;
    border-radius: 0;
    box-shadow: none;
    overflow-x: hidden;
  }
  .weeks { grid-template-columns: 1fr; }
  .hero h1, article h1 { font-size: 1.4rem; line-height: 1.3; }
  article {
    font-size: 1.08rem;
    line-height: 1.75;
    max-width: 100%;
    min-width: 0;
  }
  article p { margin: 0.95em 0; }
  article h2 { margin-top: 1.6rem; }
  .week-head {
    margin: 1.5rem 0 0.85rem;
    padding: 0.95rem 0.9rem;
    gap: 0.55rem;
  }
  .week-topic { font-size: 1.12rem; }
  .week-date { font-size: 0.74rem; }
  .day-plan { gap: 0.55rem; margin: 1rem 0 1.3rem; }
  .day-row {
    padding: 0.85rem 0.9rem;
    gap: 0.8rem;
  }
  .day-tag {
    min-width: 3rem;
    font-size: 0.74rem;
    padding: 0.32rem 0.5rem;
  }
  .day-body { font-size: 1.02rem; line-height: 1.6; }
  .task {
    margin: 0.6em 0;
    padding: 0.7rem 0.75rem 0.7rem 0.55rem;
    gap: 0.8rem;
  }
  .task-body { line-height: 1.6; }
  :is(p, li, td, h1, h2, h3, blockquote, .task-body, .day-body) code {
    white-space: normal;
    overflow-wrap: anywhere;
    word-break: break-word;
  }
  .mark { width: 1.6rem; height: 1.6rem; }
  .mark svg { width: 0.8rem; height: 0.8rem; }
  article .mark:not([aria-pressed="true"]) { opacity: 0.45; border-color: transparent; background: transparent; }
  .week-head .mark { margin-top: 0.1rem; }
  article .q,
  article > blockquote { padding-right: 2rem; max-width: 100%; box-sizing: border-box; }
  .table-wrap {
    margin: 1rem 0 1.2rem;
    width: 100%;
    max-width: 100%;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
  }
  table { font-size: 0.88rem; }
  th, td { padding: 0.45rem 0.55rem; }
  .reveal {
    min-height: 2.7rem;
    padding: 0.55rem 1.1rem 0.55rem 0.9rem;
    font-size: 0.95rem;
    margin-bottom: 1.15rem;
  }
  .choice { padding: 0.7rem 0.8rem; }
  .pager { flex-direction: column; }
  .pager a:only-child { max-width: none; }
  .pager a.next { text-align: left; align-items: flex-start; margin-left: 0; }
  pre {
    font-size: 0.86rem;
    padding: 0.7rem 0.75rem;
    max-width: 100%;
  }
  .jump {
    top: auto;
    right: max(0.75rem, env(safe-area-inset-right));
    bottom: max(0.85rem, calc(0.75rem + env(safe-area-inset-bottom)));
  }
  .jump-fab { width: 3rem; height: 3rem; }
  .jump-panel {
    width: min(20rem, calc(100vw - 1.5rem - env(safe-area-inset-left) - env(safe-area-inset-right)));
    max-height: min(70dvh, calc(100dvh - 7rem));
  }
}
"""

SEARCH_JS = r"""
if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  const hadWorker = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.register("sw.js").then((reg) => {
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") reg.update().catch(() => {});
    });
  }).catch(() => {});
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (!hadWorker || document.querySelector(".update-toast")) return;
    const toast = document.createElement("div");
    toast.className = "read-toast update-toast";
    toast.setAttribute("role", "status");
    toast.innerHTML = `<span><small>已下載新版本</small><strong>重新整理就用新版</strong></span><button type="button" class="read-go">重新整理</button><button type="button" class="read-x" aria-label="關閉">×</button>`;
    document.body.append(toast);
    toast.querySelector(".read-go").addEventListener("click", () => location.reload());
    toast.querySelector(".read-x").addEventListener("click", () => toast.remove());
  });
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});

  const offlineState = document.querySelector("#offline-state");
  let offlineTries = 0;
  const paintOffline = async () => {
    if (!offlineState || !window.caches) return;
    const css = document.querySelector('link[rel="stylesheet"]')?.href;
    const js = [...document.scripts].find((script) => /search\.js/.test(script.src))?.src;
    const pages = [...new Set(["index.html", ...[...document.querySelectorAll('nav a[href$=".html"]')].map((link) => link.getAttribute("href"))])];
    const urls = [css, js, ...pages].filter(Boolean);
    const hits = await Promise.all(urls.map((url) => caches.match(url, { ignoreSearch: !/\?v=/.test(url) })));
    const have = hits.filter(Boolean).length;
    const ready = have === urls.length;
    offlineState.textContent = ready ? "" : `離線版下載緊（${have} / ${urls.length}），請保持連線`;
    offlineState.hidden = ready;
    if (!ready && offlineTries++ < 30) setTimeout(paintOffline, 2000);
  };
  navigator.serviceWorker.ready.then(paintOffline).catch(() => {});
}

const input = document.querySelector("#q");
const box = document.querySelector("#results");
const fold = document.querySelector(".fold");
const nav = document.querySelector("#nav");
const wide = () => matchMedia("(min-width: 861px)").matches;
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const DAY_MS = 86400000;
const SRS_GAPS = [1, 3, 7, 14, 30];

function readSrs() {
  try { return JSON.parse(localStorage.getItem("ocp-srs") || "{}") || {}; } catch (error) { return {}; }
}

function writeSrs(map) {
  try { localStorage.setItem("ocp-srs", JSON.stringify(map)); } catch (error) {}
}

function dayStart(time) {
  const date = new Date(time);
  date.setHours(0, 0, 0, 0);
  return date.getTime();
}

function srsCounts() {
  const map = readSrs();
  const until = dayStart(Date.now()) + DAY_MS;
  let due = 0;
  let wrong = 0;
  let seen = 0;
  Object.values(map).forEach((entry) => {
    if (entry.k === "p") return;
    seen++;
    if (entry.d < until) due++;
    if (entry.w > 0) wrong++;
  });
  return { due, wrong, seen };
}

function readNotes() {
  try { return JSON.parse(localStorage.getItem("ocp-notes") || "{}") || {}; } catch (error) { return {}; }
}

function saveNote(id, text) {
  const map = readNotes();
  if (text.trim()) map[id] = text;
  else delete map[id];
  try { localStorage.setItem("ocp-notes", JSON.stringify(map)); } catch (error) {}
}

function paintDueBadges() {
  const { due } = srsCounts();
  document.querySelectorAll(".due-count").forEach((badge) => {
    badge.hidden = !due;
    badge.textContent = due ? String(due) : "";
  });
}

function paintFold() {
  if (!fold) return;
  if (wide()) {
    const closed = document.documentElement.classList.contains("nav-collapsed");
    fold.setAttribute("aria-label", closed ? "目錄" : "收起目錄");
    fold.setAttribute("aria-expanded", closed ? "false" : "true");
  } else {
    const open = nav && nav.classList.contains("open");
    fold.setAttribute("aria-label", open ? "收起目錄" : "目錄");
    fold.setAttribute("aria-expanded", open ? "true" : "false");
  }
}

if (fold && nav) {
  paintFold();
  fold.addEventListener("click", () => {
    if (wide()) {
      const closed = document.documentElement.classList.toggle("nav-collapsed");
      try { localStorage.setItem("ocp-nav", closed ? "0" : "1"); } catch (error) {}
    } else {
      nav.classList.toggle("open");
      if (nav.classList.contains("open")) setJumpOpen(false);
    }
    paintFold();
  });
  nav.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => {
      if (!wide() && nav.classList.contains("open")) {
        nav.classList.remove("open");
        paintFold();
      }
    });
  });
  matchMedia("(min-width: 861px)").addEventListener("change", () => {
    if (wide()) nav.classList.remove("open");
    paintFold();
  });
}

const side = document.querySelector(".side");
const here = side && !document.documentElement.classList.contains("nav-collapsed") && side.querySelector("[aria-current='page']");
if (side && here) {
  const frame = side.getBoundingClientRect();
  const item = here.getBoundingClientRect();
  if (item.top < frame.top || item.bottom > frame.bottom) {
    side.scrollTop += item.top - frame.top - side.clientHeight / 3;
  }
}

function snippet(hay, q) {
  const lower = hay.toLowerCase();
  const at = lower.indexOf(q);
  if (at < 0) return esc(hay.slice(0, 80));
  let start = Math.max(0, at - 28);
  const space = hay.lastIndexOf(" ", start + 16);
  if (space >= 0 && space < at) start = space + 1;
  let end = Math.min(hay.length, at + q.length + 46);
  const endSpace = hay.indexOf(" ", end);
  if (endSpace !== -1 && endSpace < end + 14) end = endSpace;
  const lead = start > 0 ? "…" : "";
  const tail = end < hay.length ? "…" : "";
  return lead + esc(hay.slice(start, at)) + "<mark>" + esc(hay.slice(at, at + q.length)) + "</mark>" + esc(hay.slice(at + q.length, end)) + tail;
}

if (input && box && window.SEARCH) {
  const show = () => {
    const q = input.value.trim().toLowerCase();
    if (q.length < 2) {
      box.hidden = true;
      box.innerHTML = "";
      return;
    }
    const hits = window.SEARCH.filter((page) => page.title.toLowerCase().includes(q) || page.hay.toLowerCase().includes(q)).slice(0, 8);
    box.hidden = false;
    box.innerHTML = hits.length
      ? hits.map((page) => `<a href="${page.href}"><strong>${esc(page.title)}</strong><small>${snippet(page.hay, q)}</small></a>`).join("")
      : '<p class="empty">沒有相符的筆記</p>';
  };
  input.addEventListener("input", show);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      input.value = "";
      box.hidden = true;
      box.innerHTML = "";
    }
  });
}

try {
  document.querySelectorAll("li.task .box").forEach((button) => {
    const line = button.closest("li").textContent.trim().slice(0, 96);
    const key = "ocp-check:" + location.pathname + ":" + line;
    const saved = localStorage.getItem(key);
    if (saved === "1") {
      button.classList.add("on");
      button.setAttribute("aria-pressed", "true");
    } else if (saved === "0") {
      button.classList.remove("on");
      button.setAttribute("aria-pressed", "false");
    }
    button.addEventListener("click", () => {
      const on = button.classList.toggle("on");
      button.setAttribute("aria-pressed", on ? "true" : "false");
      localStorage.setItem(key, on ? "1" : "0");
    });
  });
} catch (error) {}

try {
  document.querySelectorAll(".pair[data-week]").forEach((section) => {
    const week = section.dataset.week;
    const key = "ocp-week-done:" + week;
    const button = section.querySelector(".week-done");
    if (!button) return;
    const paint = (on) => {
      section.classList.toggle("done", on);
      button.setAttribute("aria-pressed", on ? "true" : "false");
      button.title = on ? "取消完成本週" : "完成本週";
      button.setAttribute("aria-label", on ? "取消" + week + "完成" : "標記" + week + "完成");
    };
    paint(localStorage.getItem(key) === "1");
    button.addEventListener("click", () => {
      const on = button.getAttribute("aria-pressed") !== "true";
      localStorage.setItem(key, on ? "1" : "0");
      paint(on);
      paintHome();
    });
  });
} catch (error) {}

const LAST_KEY = "ocp-last";

function saveLast(hash, where) {
  const label = document.querySelector(".crumb")?.textContent?.trim();
  if (!label || document.querySelector("#review-deck")) return;
  try {
    localStorage.setItem(LAST_KEY, JSON.stringify({
      href: decodeURIComponent(location.pathname.split("/").pop() || "index.html") + (hash ? "#" + hash : ""),
      label,
      where: where || ""
    }));
  } catch (error) {}
}

const READ_KEY = "ocp-read";

function readRead() {
  try { return JSON.parse(localStorage.getItem(READ_KEY) || "{}") || {}; } catch (error) { return {}; }
}

function readPct(page) {
  return page ? page.p ?? page.max ?? 0 : 0;
}

function saveRead(file, pct, spot) {
  const map = readRead();
  const prev = map[file] || { max: 0, id: "", title: "" };
  const next = { p: pct, max: Math.max(prev.max || 0, pct), id: spot.id, title: spot.title, t: Date.now() };
  if (next.p === prev.p && next.id === prev.id) return;
  map[file] = next;
  try { localStorage.setItem(READ_KEY, JSON.stringify(map)); } catch (error) {}
  paintReadBadges();
}

function paintReadBadges() {
  const map = readRead();
  document.querySelectorAll('.pair .links a[href$="-notes.html"]').forEach((link) => {
    const page = map[link.getAttribute("href")];
    let badge = link.querySelector(".read-pct");
    if (!page) {
      badge?.remove();
      return;
    }
    if (!badge) {
      badge = document.createElement("span");
      badge.className = "read-pct";
      link.append(badge);
    }
    badge.textContent = readPct(page) + "%";
    link.title = "讀到 " + readPct(page) + "%";
  });
}

function paintHome() {
  const resume = document.querySelector("#resume");
  const overall = document.querySelector("#overall");
  if (!resume && !overall) return;
  try {
    const last = JSON.parse(localStorage.getItem(LAST_KEY) || "null");
    if (resume && last && last.href) {
      const page = readRead()[last.href.split("#")[0]];
      const read = page ? ` · 讀到 ${readPct(page)}%` : "";
      resume.href = last.href;
      resume.innerHTML = `<small>繼續上次${read}</small><strong>${esc(last.label)}</strong>${last.where ? `<span>${esc(last.where)}</span>` : ""}`;
      resume.hidden = false;
    }
  } catch (error) {}
  const cards = [...document.querySelectorAll(".weeks li[data-week]")];
  const reads = readRead();
  let done = 0;
  cards.forEach((card) => {
    const on = localStorage.getItem("ocp-week-done:" + card.dataset.week) === "1";
    if (on) done++;
    card.classList.toggle("done", on);
    const badge = card.querySelector(".done-badge");
    if (badge) badge.hidden = !on;
    const line = card.querySelector(".read-line");
    const page = line && reads[card.dataset.notes];
    if (!line) return;
    line.hidden = !page;
    if (!page) return;
    const href = card.dataset.notes + (page.id ? "#" + page.id : "");
    line.innerHTML = `<p><span>筆記讀到</span><span class="pct">${readPct(page)}%</span></p><div class="track"><span style="width:${readPct(page)}%"></span></div>${page.title ? `<a class="read-at" href="${esc(href)}">上次：${esc(page.title)}</a>` : ""}`;
  });
  const dueCard = document.querySelector("#due");
  if (dueCard) {
    const { due, wrong, seen } = srsCounts();
    if (seen) {
      dueCard.innerHTML = `<small>今日溫習</small><strong>${due ? due + " 題到期" : "今日冇到期題目"}</strong><span>錯過嘅題 ${wrong} 題 · 做過 ${seen} 題</span>`;
      dueCard.classList.toggle("quiet", !due);
      dueCard.hidden = false;
    }
  }
  if (overall && cards.length) {
    const pct = Math.round((done / cards.length) * 100);
    overall.innerHTML = `<p><span>八週進度</span><span class="pct">${done} / ${cards.length}</span></p><div class="track"><span style="width:${pct}%"></span></div><small>${done === cards.length ? "八週溫完，入 mock 月" : done ? "仲有 " + (cards.length - done) + " 週" : "喺目錄撳每週嘅圓圈標記完成"}</small>`;
    overall.hidden = false;
  }
}

saveLast("", "");
paintHome();
paintDueBadges();
paintReadBadges();

const PLACE_KEY = "ocp-place";
const PLACES_KEY = "ocp-places";
const placeBox = document.querySelector("#place");
const placeBtn = document.querySelector(".place-btn");

function positionPlace() {
  if (!placeBox || !placeBtn || placeBox.hidden) return;
  const rect = placeBtn.getBoundingClientRect();
  const width = Math.min(320, window.innerWidth - 16);
  let left = rect.right - width;
  if (left < 8) left = Math.min(rect.left, window.innerWidth - width - 8);
  placeBox.style.width = width + "px";
  placeBox.style.left = Math.max(8, left) + "px";
  placeBox.style.top = rect.bottom + 8 + "px";
}

function setPlaceOpen(open) {
  if (!placeBox || !placeBtn) return;
  placeBox.hidden = !open;
  placeBtn.setAttribute("aria-expanded", open ? "true" : "false");
  positionPlace();
}

if (placeBox && placeBtn) {
  placeBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    setPlaceOpen(placeBox.hidden);
  });
  placeBox.addEventListener("click", (event) => {
    if (event.target.closest("a")) setPlaceOpen(false);
  });
  document.addEventListener("click", (event) => {
    const path = event.composedPath();
    if (!placeBox.hidden && !path.includes(placeBox) && !path.includes(placeBtn)) setPlaceOpen(false);
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !placeBox.hidden) {
      setPlaceOpen(false);
      placeBtn.focus();
    }
  });
  window.addEventListener("resize", positionPlace);
  window.addEventListener("scroll", positionPlace, { passive: true });
}

function readPlaces() {
  try {
    const multi = localStorage.getItem(PLACES_KEY);
    if (multi) {
      const list = JSON.parse(multi);
      return Array.isArray(list) ? list.filter((item) => item && item.href) : [];
    }
    const legacy = localStorage.getItem(PLACE_KEY);
    if (!legacy) return [];
    const one = JSON.parse(legacy);
    return one && one.href ? [one] : [];
  } catch (error) {
    return [];
  }
}

function writePlaces(list) {
  localStorage.setItem(PLACES_KEY, JSON.stringify(list));
  localStorage.removeItem(PLACE_KEY);
}

function fileName() {
  return decodeURIComponent(location.pathname.split("/").pop() || "index.html");
}

function cleanText(node) {
  const copy = node.cloneNode(true);
  copy.querySelectorAll("button, .mark").forEach((button) => button.remove());
  return copy.textContent.replace(/\s+/g, " ").trim();
}

function headingText(heading) {
  return cleanText(heading);
}

function ensureId(el, base) {
  if (el.id) return el.id;
  let id = base.replace(/[^a-zA-Z0-9\u4e00-\u9fff\-]+/g, "-").replace(/-+/g, "-").replace(/^-|-$/g, "") || "spot";
  let n = 2;
  let candidate = id;
  while (document.getElementById(candidate)) {
    candidate = id + "-" + n;
    n += 1;
  }
  el.id = candidate;
  return candidate;
}

function headsBefore(el) {
  return [...document.querySelectorAll("article :is(h1, h2, h3)[id]")].filter(
    (heading) => heading === el || !!(heading.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)
  );
}

function placePath(el) {
  const before = headsBefore(el).filter((heading) => heading !== el);
  let chapter = "";
  let section = "";
  let topic = "";
  for (let i = before.length - 1; i >= 0; i--) {
    const heading = before[i];
    if (!topic && heading.matches("h3")) topic = headingText(heading);
    if (!section && heading.matches("h2")) section = headingText(heading);
    if (!chapter && heading.matches("h1")) {
      chapter = headingText(heading);
      break;
    }
  }
  if (el.matches("h1")) return "";
  if (el.matches("h2")) return chapter;
  if (el.matches("h3")) return [chapter, section].filter(Boolean).join(" · ");
  return [chapter, section, topic].filter(Boolean).join(" · ");
}

function targetLabel(el) {
  if (el.matches("h1, h2, h3")) return headingText(el);
  if (el.matches(".q")) {
    const line = el.querySelector(":scope > p")?.textContent || el.dataset.qid || "題目";
    return line.replace(/\s+/g, " ").trim().slice(0, 72);
  }
  if (el.matches("blockquote")) {
    const line = cleanText(el);
    if (line.startsWith("必睇")) return "書 · 必睇";
    if (line.startsWith("略讀")) return "書 · 略讀";
    if (line.startsWith("唔使睇")) return "書 · 唔使睇";
    return "書備註";
  }
  return el.id;
}

function targetSnippet(el) {
  if (el.matches(".q")) {
    const pre = el.querySelector(":scope > pre");
    if (pre) return pre.textContent.replace(/\s+/g, " ").trim().slice(0, 88);
    const p = el.querySelector(":scope > p");
    return (p?.textContent || "").replace(/\s+/g, " ").trim().slice(0, 88);
  }
  if (el.matches("blockquote")) return cleanText(el).slice(0, 88);
  let next = el.nextElementSibling;
  while (next && next.matches("button, .mark")) next = next.nextElementSibling;
  if (!next || next.matches("h1, h2, h3, .q")) return "";
  return next.textContent.replace(/\s+/g, " ").trim().slice(0, 88);
}

function placeItemHtml(item) {
  return `<li class="place-item" data-href="${esc(item.href)}">
    <a href="${esc(item.href)}" title="${esc(item.heading)}">${esc(item.heading)}</a>
    <button type="button" class="place-item-clear" aria-label="移除收藏" title="移除">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>
    </button>
  </li>`;
}

function paintPlace() {
  const list = readPlaces();
  const badge = placeBtn?.querySelector(".place-badge");
  if (badge) {
    badge.hidden = !list.length;
    badge.textContent = list.length > 99 ? "99+" : String(list.length);
  }
  placeBtn?.classList.toggle("has", list.length > 0);
  [placeBox].forEach((box) => {
    if (!box) return;
    if (!list.length) {
      box.innerHTML = `<div class="place-head"><p>收藏</p></div><p class="place-empty">未有收藏。撳標題或者題目旁邊嘅書籤圖示就會收埋喺度。</p>`;
      return;
    }
    const clearAll = list.length > 1
      ? `<button type="button" class="place-clear" aria-label="清除全部收藏" title="清除全部"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>`
      : "";
    box.innerHTML = `<div class="place-head"><p>收藏 ${list.length}</p>${clearAll}</div><ul class="place-list">${list.map(placeItemHtml).join("")}</ul>`;
    box.querySelector(".place-clear")?.addEventListener("click", () => {
      writePlaces([]);
      paintPlace();
    });
    box.querySelectorAll(".place-item-clear").forEach((button) => {
      button.addEventListener("click", () => {
        const href = button.closest(".place-item")?.dataset.href;
        writePlaces(readPlaces().filter((item) => item.href !== href));
        paintPlace();
      });
    });
  });
  paintMarks();
}

function markHost(button) {
  return button.closest("h1, h2, h3, .q, blockquote");
}

function paintMarks() {
  const hrefs = new Set(readPlaces().map((item) => item.href));
  document.querySelectorAll("article .mark").forEach((button) => {
    const host = markHost(button);
    if (!host || !host.id) return;
    const on = hrefs.has(fileName() + "#" + host.id);
    host.classList.toggle("reached", on);
    button.setAttribute("aria-label", on ? "已收藏，再撳取消" : "收藏");
    button.setAttribute("aria-pressed", on ? "true" : "false");
    button.title = on ? "已收藏 · 再撳取消" : "收藏";
  });
}

function isMarked(el) {
  if (!el?.id) return false;
  const href = fileName() + "#" + el.id;
  return readPlaces().some((item) => item.href === href);
}

function saveMark(el) {
  if (!el?.id) return;
  const href = fileName() + "#" + el.id;
  const list = readPlaces().filter((item) => item.href !== href);
  const where = document.querySelector(".crumb")?.textContent?.trim() || document.title.replace(/ · OCP Java 21$/, "");
  list.unshift({
    href,
    heading: targetLabel(el),
    path: placePath(el),
    snippet: targetSnippet(el),
    where
  });
  writePlaces(list);
  paintPlace();
}

function clearMark(el) {
  if (!el?.id) return;
  const href = fileName() + "#" + el.id;
  const list = readPlaces();
  const next = list.filter((item) => item.href !== href);
  if (next.length === list.length) return;
  writePlaces(next);
  paintPlace();
}

function toggleMark(el) {
  if (isMarked(el)) clearMark(el);
  else saveMark(el);
}

function attachMark(el) {
  if (!el || el.querySelector(":scope > .mark")) return;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "mark";
  button.setAttribute("aria-label", "收藏");
  button.title = "收藏";
  button.innerHTML = '<svg class="icon-off" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h10v16l-5-3-5 3z"/></svg><svg class="icon-on" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h10v16l-5-3-5 3z"/></svg>';
  button.addEventListener("click", () => toggleMark(el));
  el.appendChild(button);
}

const markTargets = [
  ...document.querySelectorAll("article :is(h1, h2, h3)[id]"),
  ...document.querySelectorAll("article section.q[id]")
];
document.querySelectorAll("article > blockquote").forEach((quote, index) => {
  const prev = quote.previousElementSibling;
  const base = prev?.id ? prev.id + "-note" : "note-" + (index + 1);
  ensureId(quote, base);
  markTargets.push(quote);
});
markTargets.forEach(attachMark);

paintPlace();

function chapterSpots(week) {
  const flat = [];
  week.chapters.forEach((chapter, index) => {
    flat.push({ id: chapter.id, chapter: index, title: chapter.title, kind: chapter.kind });
    chapter.parts.forEach((id) => flat.push({ id, chapter: index, title: chapter.title, kind: chapter.kind }));
  });
  return flat;
}

function scrollSpotIndex(flat) {
  if (!flat.length) return -1;
  const doc = document.documentElement;
  if (window.scrollY + window.innerHeight >= doc.scrollHeight - 12) return flat.length - 1;
  const line = Math.min(160, window.innerHeight * 0.28);
  let at = -1;
  for (let i = 0; i < flat.length; i++) {
    const el = document.getElementById(flat[i].id);
    if (!el) continue;
    if (el.getBoundingClientRect().top <= line) at = i;
  }
  return at;
}

let progressKey = "";

function paintProgress() {
  const box = document.querySelector("#week-progress");
  const weeks = window.OUTLINE || [];
  if (!box) return;
  const week = weeks.find((item) => item.file === fileName());
  if (!week || !week.chapters.length) {
    progressKey = "";
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  const flat = chapterSpots(week);
  const at = scrollSpotIndex(flat);
  const chapterTotal = week.chapters.filter((chapter) => chapter.kind === "chapter").length;
  const doc = document.documentElement;
  const room = doc.scrollHeight - window.innerHeight;
  const bottom = window.scrollY >= room - 12;
  const pct = bottom ? 100 : room > 0 ? Math.min(99, Math.round((window.scrollY / room) * 100)) : 0;
  const spot = at < 0 ? null : flat[at];
  let where = "";
  let status = "一共 " + chapterTotal + " 章";
  if (spot) {
    const later = week.chapters.filter((chapter, index) => chapter.kind === "chapter" && index > spot.chapter).length;
    where = spot.title;
    if (pct === 100) {
      where = "";
      status = "呢週溫完";
    } else if (spot.kind !== "chapter" && later === 0) status = "章節溫完";
    else if (later === 0) status = "最後一章";
    else status = "仲有 " + later + " 章";
  }
  const key = week.file + "|" + at + "|" + pct + "|" + where + "|" + status;
  if (key === progressKey && !box.hidden) return;
  progressKey = key;
  saveLast(spot ? spot.id : "", spot ? spot.title : "");
  if (spot) saveRead(week.file, pct, spot);
  const whereHtml = where ? `<span class="where">${esc(where)}</span>` : "";
  box.hidden = false;
  box.innerHTML = `<p><span>${esc(week.week)}</span><span class="pct">${pct}%</span></p><div class="track" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" aria-label="${esc(week.week)}進度"><span></span></div><small>${whereHtml}${esc(status)}</small>`;
  box.querySelector(".track span").style.width = pct + "%";
}

let progressTick = 0;
function queueProgress() {
  if (progressTick) return;
  progressTick = requestAnimationFrame(() => {
    progressTick = 0;
    paintProgress();
    paintJump();
  });
}

const pageToc = document.querySelector("#page-toc");
const jump = document.querySelector("#jump");

function setJumpOpen(open) {
  if (!jump) return;
  jump.classList.toggle("open", open);
  const fab = jump.querySelector(".jump-fab");
  if (fab) fab.setAttribute("aria-expanded", open ? "true" : "false");
  if (open) paintJump();
}

function paintJump() {
  if (!jump || jump.hidden || !jump.classList.contains("open")) return;
  const links = [...jump.querySelectorAll('.jump-panel a[href^="#"]')];
  if (!links.length) return;
  const line = Math.min(160, window.innerHeight * 0.28);
  let current = "";
  links.forEach((link) => {
    const el = document.getElementById(decodeURIComponent(link.getAttribute("href").slice(1)));
    if (el && el.getBoundingClientRect().top <= line) current = link.getAttribute("href");
  });
  links.forEach((link) => {
    const on = link.getAttribute("href") === current;
    if (on) link.setAttribute("aria-current", "true");
    else link.removeAttribute("aria-current");
  });
}

if (pageToc && jump) {
  const list = pageToc.querySelector(".toc-list");
  if (list) {
    jump.innerHTML = `
<div class="jump-panel">
  <div class="jump-head"><p>本頁章節</p></div>
  ${list.outerHTML}
</div>
<button type="button" class="jump-fab" aria-expanded="false" aria-controls="jump-panel" aria-label="本頁章節" title="本頁章節">
  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></svg>
</button>`;
    const panel = jump.querySelector(".jump-panel");
    panel.id = "jump-panel";
    const fab = jump.querySelector(".jump-fab");
    fab.addEventListener("click", () => setJumpOpen(!jump.classList.contains("open")));
    jump.querySelectorAll('.jump-panel a[href^="#"]').forEach((link) => {
      link.addEventListener("click", () => setJumpOpen(false));
    });
    document.addEventListener("click", (event) => {
      if (jump.hidden || !jump.classList.contains("open")) return;
      if (!jump.contains(event.target)) setJumpOpen(false);
    });
    const watch = new IntersectionObserver(([entry]) => {
      jump.hidden = entry.isIntersecting;
      if (entry.isIntersecting) setJumpOpen(false);
      else paintJump();
    }, { threshold: 0, rootMargin: "0px 0px -40% 0px" });
    watch.observe(pageToc);
  }
}

function offerResume() {
  const week = (window.OUTLINE || []).find((item) => item.file === fileName());
  if (!week || location.hash) return;
  const saved = readRead()[week.file];
  const flat = chapterSpots(week);
  if (!saved || !saved.id || !flat.length || flat[0].id === saved.id) return;
  const target = document.getElementById(saved.id);
  if (!target) return;
  const toast = document.createElement("div");
  toast.className = "read-toast";
  toast.setAttribute("role", "status");
  toast.innerHTML = `<span><small>上次讀到 · ${readPct(saved)}%</small><strong>${esc(saved.title)}</strong></span><button type="button" class="read-go">繼續</button><button type="button" class="read-x" aria-label="關閉">×</button>`;
  document.body.append(toast);
  const close = () => {
    toast.remove();
    window.removeEventListener("scroll", onScroll);
  };
  const onScroll = () => { if (window.scrollY > 400) close(); };
  toast.querySelector(".read-go").addEventListener("click", () => {
    close();
    history.replaceState(null, "", "#" + saved.id);
    const side = document.querySelector(".side");
    const offset = side && getComputedStyle(side).position === "sticky" ? side.getBoundingClientRect().height + 12 : 24;
    window.scrollTo({ top: target.getBoundingClientRect().top + window.scrollY - offset, behavior: "smooth" });
  });
  toast.querySelector(".read-x").addEventListener("click", close);
  setTimeout(() => {
    if (!toast.isConnected) return;
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }, 800);
}

offerResume();
window.addEventListener("scroll", queueProgress, { passive: true });
window.addEventListener("resize", queueProgress);
paintProgress();

function questionStore(host) {
  const path = host.dataset.href ? location.pathname.replace(/[^/]*$/, host.dataset.href) : location.pathname;
  return "ocp-q:" + path + ":" + host.dataset.qid;
}

function srsId(host) {
  return (host.dataset.href || fileName()) + "|" + host.dataset.qid;
}

function isCorrect(q) {
  const key = (q.dataset.key || "").split(",").filter(Boolean).sort().join(",");
  const picks = [...q.querySelectorAll('.choice[aria-pressed="true"]')].map((button) => button.dataset.letter).sort().join(",");
  return !!key && picks === key;
}

function isSelf(host) {
  return !host.classList.contains("q");
}

function isOpen(host) {
  const panel = host.querySelector(".answer");
  return !!panel && !panel.hidden;
}

function hostKind(host) {
  if (host.classList.contains("q")) return "q";
  if (host.classList.contains("card-q")) return "c";
  return "p";
}

function recordResult(q, ok) {
  const map = readSrs();
  const id = srsId(q);
  const prev = map[id] || { b: 0, w: 0, n: 0 };
  const box = ok ? Math.min(prev.n ? prev.b + 1 : 1, SRS_GAPS.length - 1) : 0;
  map[id] = {
    b: box,
    d: dayStart(Date.now()) + SRS_GAPS[box] * DAY_MS,
    w: prev.w + (ok ? 0 : 1),
    r: ok ? 1 : 0,
    n: prev.n + 1,
    k: hostKind(q)
  };
  writeSrs(map);
  paintDueBadges();
}

function dueText(entry) {
  const days = Math.round((entry.d - dayStart(Date.now())) / DAY_MS);
  if (days <= 0) return "今日再溫";
  if (days === 1) return "聽日再溫";
  return days + " 日後再溫";
}

function statusBox(host) {
  let box = host.querySelector(":scope > .q-status");
  if (!box) {
    box = document.createElement("div");
    box.className = "q-status";
    const anchor = host.querySelector(":scope > .reveal");
    if (anchor) anchor.after(box);
    else host.append(box);
  }
  return box;
}

function fitArea(area) {
  area.style.height = "auto";
  area.style.height = Math.max(area.scrollHeight, 88) + "px";
}

function paintStatus(host, openNote) {
  const existing = host.querySelector(":scope > .q-status");
  if (!isOpen(host)) {
    if (existing) existing.hidden = true;
    return;
  }
  if (isSelf(host) && host.dataset.done !== "1") {
    const box = statusBox(host);
    box.hidden = false;
    box.className = "q-status ask";
    const prompt = host.classList.contains("card-q") ? "諗到嘅意思啱唔啱？" : "對完答案，自己評分：";
    box.innerHTML = `<span class="when-next">${prompt}</span><span class="q-actions"><button type="button" class="self-ok">我答啱<kbd>1</kbd></button><button type="button" class="self-bad">我答錯<kbd>2</kbd></button></span>`;
    box.querySelector(".self-ok").addEventListener("click", () => gradeSelf(host, true));
    box.querySelector(".self-bad").addEventListener("click", () => gradeSelf(host, false));
    return;
  }
  const entry = readSrs()[srsId(host)];
  if (!entry) {
    if (existing) existing.hidden = true;
    return;
  }
  const box = statusBox(host);
  const ok = entry.r === 1;
  const miss = entry.w > 0 ? ` · 錯過 ${entry.w} 次` : "";
  const note = readNotes()[srsId(host)] || "";
  box.hidden = false;
  box.className = "q-status " + (ok ? "ok" : "bad");
  box.innerHTML = `<span class="verdict">${ok ? "答啱" : "答錯"}</span><span class="when-next">${dueText(entry)}${miss}</span><span class="q-actions"><button type="button" class="note-toggle" aria-expanded="false">${note ? "筆記 ✓" : "寫筆記"}</button><button type="button" class="redo">重做</button></span><div class="q-note" hidden><textarea rows="3" placeholder="規則（一句）：&#10;五行程式："></textarea><small>自動儲存 · 喺「進度與錯題本」睇晒所有筆記</small></div>`;
  const area = box.querySelector("textarea");
  const wrap = box.querySelector(".q-note");
  const toggle = box.querySelector(".note-toggle");
  area.value = note;
  const showNote = (on) => {
    wrap.hidden = !on;
    toggle.setAttribute("aria-expanded", on ? "true" : "false");
    if (on) fitArea(area);
  };
  if (note || openNote) showNote(true);
  toggle.addEventListener("click", () => {
    showNote(wrap.hidden);
    if (!wrap.hidden) area.focus();
  });
  area.addEventListener("input", () => {
    saveNote(srsId(host), area.value);
    toggle.textContent = area.value.trim() ? "筆記 ✓" : "寫筆記";
    fitArea(area);
  });
  box.querySelector(".redo").addEventListener("click", () => resetQuestion(host));
}

function gradeSelf(host, ok) {
  if (host.dataset.done === "1") return;
  host.dataset.done = "1";
  recordResult(host, ok);
  paintStatus(host, !ok);
  saveQuestion(host);
  host.dispatchEvent(new CustomEvent("q:graded", { bubbles: true, detail: { ok } }));
}

function setAnswerOpen(host, show, quiet) {
  const panel = host.querySelector(".answer");
  const button = host.querySelector(".reveal");
  if (!panel) return;
  panel.hidden = !show;
  if (button) paintReveal(button, show);
  if (!isSelf(host)) {
    host.classList.toggle("shown", show);
    grade(host);
    if (show && host.dataset.done !== "1") {
      host.dataset.done = "1";
      const ok = isCorrect(host);
      recordResult(host, ok);
      paintStatus(host, !ok && !quiet);
      saveQuestion(host);
      host.dispatchEvent(new CustomEvent("q:graded", { bubbles: true, detail: { ok } }));
      return;
    }
  }
  paintStatus(host);
  saveQuestion(host);
}

function resetQuestion(q) {
  q.querySelectorAll(".choice").forEach((button) => button.setAttribute("aria-pressed", "false"));
  q.dataset.done = "";
  setAnswerOpen(q, false);
  q.dataset.done = "";
}

function grade(q) {
  const key = (q.dataset.key || "").split(",").filter(Boolean);
  const shown = q.classList.contains("shown");
  q.querySelectorAll(".choice").forEach((button) => {
    const picked = button.getAttribute("aria-pressed") === "true";
    const correct = key.includes(button.dataset.letter);
    button.classList.toggle("right", shown && correct);
    button.classList.toggle("wrong", shown && picked && !correct);
  });
}

function saveQuestion(host) {
  if (!host || !host.dataset.qid) return;
  const picks = [...host.querySelectorAll('.choice[aria-pressed="true"]')].map((button) => button.dataset.letter);
  const open = host.classList.contains("shown") || !!host.querySelector(".answer:not([hidden])");
  try { localStorage.setItem(questionStore(host), JSON.stringify({ picks, open })); } catch (error) {}
}

function paintReveal(button, open) {
  const label = open ? "收起答案" : "揭曉答案";
  button.setAttribute("aria-label", label);
  button.setAttribute("aria-expanded", open ? "true" : "false");
  button.title = label;
  const text = button.querySelector(".reveal-label");
  if (text) text.textContent = label;
}

document.querySelectorAll(".q").forEach((q) => {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(questionStore(q)) || "null"); } catch (error) {}
  q.querySelectorAll(".choice").forEach((button) => {
    if (saved && saved.picks && saved.picks.includes(button.dataset.letter)) {
      button.setAttribute("aria-pressed", "true");
    }
    button.addEventListener("click", () => {
      const on = button.getAttribute("aria-pressed") === "true";
      if (q.dataset.multi !== "1") {
        q.querySelectorAll(".choice").forEach((other) => {
          if (other !== button) other.setAttribute("aria-pressed", "false");
        });
      }
      button.setAttribute("aria-pressed", on ? "false" : "true");
      grade(q);
      saveQuestion(q);
    });
  });
  if (saved && saved.open) {
    q.classList.add("shown");
    q.dataset.done = "1";
    const panel = q.querySelector(".answer");
    if (panel) panel.hidden = false;
  }
  grade(q);
  paintStatus(q);
});

document.querySelectorAll(".reveal").forEach((button) => {
  const host = button.closest(".q, .kept, .card-q");
  const panel = host ? host.querySelector(".answer") : null;
  if (!panel) return;
  paintReveal(button, !panel.hidden);
  button.addEventListener("click", () => setAnswerOpen(host, panel.hidden));
});

const deck = document.querySelector("#review-deck");
if (deck) {
  const cards = [...deck.querySelectorAll(".q, .card-q")];
  const bar = document.querySelector("#review-bar");
  const empty = document.querySelector("#review-empty");
  const nextWrap = document.querySelector("#review-next");
  const modes = [...document.querySelectorAll(".review-modes .mode")];
  let queue = [];
  let pos = 0;
  let right = 0;
  let mode = "";
  let mock = null;

  const shuffle = (list) => {
    const copy = list.slice();
    for (let i = copy.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    return copy;
  };

  function pools() {
    const map = readSrs();
    const until = dayStart(Date.now()) + DAY_MS;
    const weeks = new Set();
    cards.forEach((q) => {
      if (localStorage.getItem("ocp-week-done:" + q.dataset.week) === "1" || map[srsId(q)]) weeks.add(q.dataset.week);
    });
    const questions = cards.filter((q) => q.classList.contains("q"));
    const mix = questions.filter((q) => weeks.has(q.dataset.week));
    return {
      due: cards.filter((q) => map[srsId(q)] && map[srsId(q)].d < until),
      wrong: cards.filter((q) => map[srsId(q)] && map[srsId(q)].w > 0),
      mix,
      flash: cards.filter((q) => q.classList.contains("card-q") && weeks.has(q.dataset.week)),
      mock: mix
    };
  }

  function paintModes() {
    const sets = pools();
    modes.forEach((button) => {
      const name = button.dataset.mode;
      const count = name === "mock" ? Math.min(50, sets.mock.length) : sets[name].length;
      button.querySelector("span").textContent = count;
      button.disabled = !count;
      button.setAttribute("aria-selected", name === mode ? "true" : "false");
    });
    return sets;
  }

  function hideAll() {
    cards.forEach((q) => {
      q.hidden = true;
      delete q.dataset.mockNo;
    });
    deck.classList.remove("mock");
    bar.classList.remove("sticky");
  }

  function showMessage(text) {
    hideAll();
    bar.hidden = true;
    nextWrap.hidden = true;
    empty.innerHTML = text;
    empty.hidden = false;
  }

  function show(index) {
    hideAll();
    empty.hidden = true;
    nextWrap.hidden = true;
    if (index >= queue.length) {
      paintModes();
      showMessage(`<strong>完成一輪：答啱 ${right} / ${queue.length}</strong><span>答錯嘅題已排喺聽日。揀上面一個模式再嚟。</span>`);
      return;
    }
    const q = queue[index];
    resetQuestion(q);
    q.hidden = false;
    const pct = Math.round((index / queue.length) * 100);
    const href = q.classList.contains("q") ? `${q.dataset.href}#${q.dataset.qid}` : q.dataset.href;
    bar.innerHTML = `<p><span>${index + 1} / ${queue.length}</span><a href="${esc(href)}">${esc(q.dataset.where)}</a></p><div class="track"><span style="width:${pct}%"></span></div>`;
    bar.hidden = false;
    if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function stopMock() {
    if (!mock) return;
    clearInterval(mock.timer);
    mock = null;
  }

  function start(next) {
    if (mock && mock.timer && !confirm("放棄今次模擬考？")) return;
    stopMock();
    mode = next;
    const sets = paintModes();
    if (mode === "mock") {
      mockIntro(sets.mock);
      return;
    }
    let list = shuffle(sets[mode] || []);
    if (mode === "mix") list = list.slice(0, 10);
    if (mode === "flash") list = list.slice(0, 20);
    queue = list;
    pos = 0;
    right = 0;
    if (!queue.length) {
      showMessage("<strong>未有題目</strong><span>喺筆記做幾題，或者喺目錄標記完成一週，呢度就會有題目。</span>");
      return;
    }
    show(0);
  }

  function mockIntro(pool) {
    queue = [];
    const list = shuffle(pool).slice(0, 50);
    if (!list.length) {
      showMessage("<strong>未有題目</strong><span>喺目錄標記完成一週，或者喺筆記做幾題，就可以考模擬試。</span>");
      return;
    }
    const minutes = Math.max(1, Math.round(list.length * 2.4));
    const short = list.length < 50 ? `<span>已學範圍得 ${list.length} 題，時間按真考試比例計。</span>` : "";
    showMessage(`<strong>模擬考：${list.length} 題，${minutes} 分鐘</strong><span>題目由已學範圍抽。中途唔顯示答案，交卷先一次過改分。合格線係 68%。</span>${short}<button type="button" class="next-q mock-go">開始計時</button>`);
    empty.querySelector(".mock-go").addEventListener("click", () => runMock(list, minutes));
  }

  function runMock(list, minutes) {
    hideAll();
    empty.hidden = true;
    nextWrap.hidden = true;
    deck.classList.add("mock");
    list.forEach((q, index) => {
      resetQuestion(q);
      q.dataset.mockNo = String(index + 1);
      q.hidden = false;
      deck.append(q);
    });
    mock = { list, end: Date.now() + minutes * 60000, started: Date.now(), timer: 0 };
    bar.innerHTML = `<p><span class="mock-clock"></span><span class="mock-count"></span></p><div class="track"><span></span></div><button type="button" class="next-q mock-submit">交卷</button>`;
    bar.classList.add("sticky");
    bar.hidden = false;
    bar.querySelector(".mock-submit").addEventListener("click", () => submitMock(false));
    mock.tick = () => {
      if (!mock || !mock.timer) return;
      const left = Math.max(0, mock.end - Date.now());
      const answered = mock.list.filter((q) => q.querySelector('.choice[aria-pressed="true"]')).length;
      const clock = bar.querySelector(".mock-clock");
      clock.textContent = `剩餘 ${Math.floor(left / 60000)}:${String(Math.floor((left % 60000) / 1000)).padStart(2, "0")}`;
      clock.classList.toggle("low", left < 300000);
      bar.querySelector(".mock-count").textContent = `已答 ${answered} / ${mock.list.length}`;
      bar.querySelector(".track span").style.width = Math.round((answered / mock.list.length) * 100) + "%";
      if (!left) submitMock(true);
    };
    mock.timer = setInterval(mock.tick, 1000);
    mock.tick();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function submitMock(auto) {
    if (!mock || !mock.timer) return;
    const unanswered = mock.list.filter((q) => !q.querySelector('.choice[aria-pressed="true"]')).length;
    if (!auto && unanswered && !confirm(`仲有 ${unanswered} 題未答，確定交卷？`)) return;
    clearInterval(mock.timer);
    mock.timer = 0;
    deck.classList.remove("mock");
    bar.classList.remove("sticky");
    let score = 0;
    mock.list.forEach((q) => {
      if (isCorrect(q)) score++;
      setAnswerOpen(q, true, true);
    });
    const total = mock.list.length;
    const rate = Math.round((score / total) * 100);
    const pass = score / total >= 0.68;
    const used = Math.max(1, Math.round((Date.now() - mock.started) / 60000));
    let history = [];
    try { history = JSON.parse(localStorage.getItem("ocp-mocks") || "[]"); } catch (error) {}
    history.push({ t: Date.now(), s: score, n: total, m: used });
    try { localStorage.setItem("ocp-mocks", JSON.stringify(history)); } catch (error) {}
    const need = Math.ceil(total * 0.68);
    bar.innerHTML = `<div class="mock-result ${pass ? "pass" : "fail"}"><strong>${score} / ${total}（${rate}%）</strong><span>${pass ? "過咗 68% 合格線" : `未過 68% 合格線，要 ${need} 題`} · 用咗 ${used} 分鐘${auto ? " · 時間到自動交卷" : ""}</span><label class="only-wrong"><input type="checkbox"> 只睇錯題</label></div>`;
    const list = mock.list;
    bar.querySelector(".only-wrong input").addEventListener("change", (event) => {
      list.forEach((q) => { q.hidden = event.target.checked && isCorrect(q); });
    });
    paintModes();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  deck.addEventListener("click", () => { if (mock && mock.tick) mock.tick(); });
  window.addEventListener("beforeunload", (event) => {
    if (mock && mock.timer) {
      event.preventDefault();
      event.returnValue = "";
    }
  });

  deck.addEventListener("q:graded", (event) => {
    if (event.target !== queue[pos]) return;
    if (event.detail.ok) right++;
    nextWrap.hidden = false;
  });

  nextWrap.querySelector(".next-q").addEventListener("click", () => {
    pos++;
    show(pos);
  });

  modes.forEach((button) => button.addEventListener("click", () => start(button.dataset.mode)));

  const clearBox = document.querySelector(".review-clear");
  const clearGo = clearBox?.querySelector(".clear-go");
  const clearPicks = () => [...clearBox.querySelectorAll("input:checked")];
  clearBox?.addEventListener("change", () => { clearGo.disabled = !clearPicks().length; });
  clearGo?.addEventListener("click", () => {
    const picks = clearPicks();
    if (!picks.length) return;
    const names = picks.map((input) => input.parentElement.textContent.trim().replace(/（.*）/, ""));
    if (mock && mock.timer && !confirm("模擬考進行緊，清除紀錄會放棄今次模擬考。繼續？")) return;
    if (!confirm(`確定清除：${names.join("、")}？清咗冇得還原。`)) return;
    stopMock();
    const values = picks.map((input) => input.value);
    try {
      if (values.includes("srs")) {
        localStorage.removeItem("ocp-srs");
        Object.keys(localStorage).filter((key) => key.startsWith("ocp-q:")).forEach((key) => localStorage.removeItem(key));
      }
      if (values.includes("mocks")) localStorage.removeItem("ocp-mocks");
      if (values.includes("notes")) localStorage.removeItem("ocp-notes");
      if (values.includes("read")) {
        localStorage.removeItem("ocp-read");
        localStorage.removeItem("ocp-last");
      }
      sessionStorage.setItem("ocp-cleared", names.join("、"));
    } catch (error) {}
    location.reload();
  });

  document.addEventListener("keydown", (event) => {
    if (event.target.closest("input, textarea") || event.metaKey || event.ctrlKey || event.altKey) return;
    const q = queue[pos];
    if (!q || q.hidden) return;
    const key = event.key.toUpperCase();
    if (isSelf(q) && isOpen(q) && q.dataset.done !== "1" && (event.key === "1" || event.key === "2")) {
      gradeSelf(q, event.key === "1");
      event.preventDefault();
    } else if (/^[A-H]$/.test(key) && !isOpen(q)) {
      q.querySelector(`.choice[data-letter="${key}"]`)?.click();
      event.preventDefault();
    } else if (event.key === "Enter" && !event.target.closest(".mode, .next-q, .redo, .note-toggle, .self-ok, .self-bad, a")) {
      if (!isOpen(q)) q.querySelector(".reveal")?.click();
      else if (!nextWrap.hidden) nextWrap.querySelector(".next-q").click();
      event.preventDefault();
    } else if (event.key === "ArrowRight" && !nextWrap.hidden) {
      nextWrap.querySelector(".next-q").click();
      event.preventDefault();
    }
  });

  let cleared = "";
  try {
    cleared = sessionStorage.getItem("ocp-cleared") || "";
    sessionStorage.removeItem("ocp-cleared");
  } catch (error) {}
  const sets = paintModes();
  if (cleared) showMessage(`<strong>已清除：${esc(cleared)}</strong><span>揀上面一個模式重新開始。</span>`);
  else start(sets.due.length ? "due" : sets.wrong.length ? "wrong" : sets.mix.length ? "mix" : "flash");
}

document.querySelectorAll(".kept").forEach((host) => {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(questionStore(host)) || "null"); } catch (error) {}
  if (!saved || !saved.open) return;
  const panel = host.querySelector(".answer");
  const button = host.querySelector(".reveal");
  if (panel) panel.hidden = false;
  if (button) paintReveal(button, true);
  if (readSrs()[srsId(host)]) host.dataset.done = "1";
  paintStatus(host);
});

if (/-glossary\.html$/.test(fileName())) {
  const firstHead = document.querySelector("article h2");
  if (firstHead) {
    const tools = document.createElement("div");
    tools.className = "gloss-tools";
    tools.innerHTML = `<button type="button" class="gloss-quiz" aria-pressed="false"></button><span>撳一格解釋就睇到，再撳收返</span>`;
    firstHead.before(tools);
    const button = tools.querySelector("button");
    const root = document.documentElement;
    const paint = (on) => {
      root.classList.toggle("gloss-hide", on);
      button.setAttribute("aria-pressed", on ? "true" : "false");
      button.textContent = on ? "顯示全部解釋" : "遮住解釋自測";
      document.querySelectorAll("article td.peek").forEach((cell) => cell.classList.remove("peek"));
    };
    paint(localStorage.getItem("ocp-gloss-hide") === "1");
    button.addEventListener("click", () => {
      const on = !root.classList.contains("gloss-hide");
      try { localStorage.setItem("ocp-gloss-hide", on ? "1" : "0"); } catch (error) {}
      paint(on);
    });
    document.querySelector("article").addEventListener("click", (event) => {
      if (!root.classList.contains("gloss-hide")) return;
      const cell = event.target.closest("td:nth-child(2)");
      if (cell) cell.classList.toggle("peek");
    });
  }
}

const statsMeta = window.STATS_META;
if (statsMeta && document.querySelector("#stats-overview")) {
  const map = readSrs();
  const notes = readNotes();
  const qs = statsMeta.filter((item) => item.k === "q");
  const flash = statsMeta.filter((item) => item.k === "c");
  const tried = qs.filter((item) => map[item.id]);
  const right = tried.filter((item) => map[item.id].r === 1);
  const flashTried = flash.filter((item) => map[item.id]);
  const flashRight = flashTried.filter((item) => map[item.id].r === 1);
  const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0);
  const { due, wrong } = srsCounts();
  const tile = (label, value, sub) => `<div class="stat"><small>${label}</small><strong>${value}</strong><span>${sub}</span></div>`;
  document.querySelector("#stats-overview").innerHTML = [
    tile("做過題目", `${tried.length} / ${qs.length}`, `覆蓋 ${pct(tried.length, qs.length)}%`),
    tile("最近正確率", tried.length ? pct(right.length, tried.length) + "%" : "—", "每題計最近一次"),
    tile("今日到期", String(due), `錯過嘅題 ${wrong} 題`),
    tile("詞彙卡", `${flashTried.length} / ${flash.length}`, flashTried.length ? `識 ${pct(flashRight.length, flashTried.length)}%` : "未開始")
  ].join("");

  const reads = readRead();
  document.querySelector("#stats-read").innerHTML = `<div class="week-rows read-rows">${(window.OUTLINE || []).map((week) => {
    const page = reads[week.file];
    const max = readPct(page);
    const at = page && page.title ? `<a href="${esc(week.file + (page.id ? "#" + page.id : ""))}">上次：${esc(page.title)}</a>` : "未開始";
    return `<div class="week-row ${page ? "good" : "none"}"><span class="wk">${esc(week.week)}</span><div class="track"><span style="width:${max}%"></span></div><span class="num">${page ? max + "%" : "—"}</span><small>${at}</small></div>`;
  }).join("")}</div><p class="stats-hint">百分比係每週筆記上次停低嘅位置。</p>`;

  const weeks = [...new Set(qs.map((item) => item.w))];
  document.querySelector("#stats-weeks").innerHTML = `<div class="week-rows">${weeks.map((week) => {
    const all = qs.filter((item) => item.w === week);
    const done = all.filter((item) => map[item.id]);
    const ok = done.filter((item) => map[item.id].r === 1);
    const rate = pct(ok.length, done.length);
    const cls = !done.length ? "none" : rate >= 70 ? "good" : "low";
    return `<div class="week-row ${cls}"><span class="wk">${esc(week)}</span><div class="track"><span style="width:${done.length ? rate : 0}%"></span></div><span class="num">${done.length ? rate + "%" : "—"}</span><small>${done.length} / ${all.length} 題</small></div>`;
  }).join("")}</div><p class="stats-hint">綠色係到咗每週 70% 門檻，橙色係未到。</p>`;

  const groups = new Map();
  qs.forEach((item) => {
    if (!map[item.id]) return;
    const key = item.w + " · " + item.c;
    const group = groups.get(key) || { key, href: item.h.split("#")[0], n: 0, ok: 0 };
    group.n++;
    if (map[item.id].r === 1) group.ok++;
    groups.set(key, group);
  });
  const weak = [...groups.values()].filter((group) => group.n >= 3).sort((a, b) => a.ok / a.n - b.ok / b.n || b.n - a.n).slice(0, 3);
  document.querySelector("#stats-weak").innerHTML = weak.length
    ? `<ol class="weak-list">${weak.map((group) => `<li><a href="${esc(group.href)}">${esc(group.key)}</a><span>${group.ok} / ${group.n}（${pct(group.ok, group.n)}%）</span></li>`).join("")}</ol>`
    : `<p class="stats-hint">每章做夠 3 題先有排名。</p>`;

  let mocks = [];
  try { mocks = JSON.parse(localStorage.getItem("ocp-mocks") || "[]"); } catch (error) {}
  document.querySelector("#stats-mocks").innerHTML = mocks.length
    ? `<ul class="mock-list">${mocks.slice().reverse().map((item) => {
        const rate = pct(item.s, item.n);
        const pass = item.s / item.n >= 0.68;
        return `<li><span>${new Date(item.t).toLocaleDateString("zh-HK")}</span><strong>${item.s} / ${item.n}（${rate}%）</strong><span class="badge ${pass ? "pass" : "fail"}">${pass ? "合格" : "未合格"}</span><small>${item.m} 分鐘</small></li>`;
      }).join("")}</ul>`
    : `<p class="stats-hint">未做過。去「溫習題目」揀「模擬考」。</p>`;

  const known = new Map(statsMeta.map((item) => [item.id, item]));
  const noteIds = Object.keys(notes).sort((a, b) => {
    const ia = statsMeta.findIndex((item) => item.id === a);
    const ib = statsMeta.findIndex((item) => item.id === b);
    return (ia < 0 ? 1e9 : ia) - (ib < 0 ? 1e9 : ib);
  });
  document.querySelector("#stats-notes").innerHTML = noteIds.length
    ? noteIds.map((id) => {
        const item = known.get(id);
        const label = item ? `<a href="${esc(item.h)}">${esc(item.l)}</a>` : esc(id);
        const entry = map[id];
        const miss = entry && entry.w ? `<span class="badge fail">錯過 ${entry.w} 次</span>` : "";
        return `<div class="note-card"><div class="note-head">${label}${miss}</div><pre>${esc(notes[id])}</pre></div>`;
      }).join("")
    : `<p class="stats-hint">答錯一題之後喺題目下面撳「寫筆記」，筆記會集中喺呢度。</p>`;
}

document.querySelector("#export")?.addEventListener("click", () => {
  const data = {};
  for (let i = 0; i < localStorage.length; i++) {
    const key = localStorage.key(i);
    if (key && key.startsWith("ocp-")) data[key] = localStorage.getItem(key);
  }
  const blob = new Blob([JSON.stringify({ app: "ocp21", v: 1, at: new Date().toISOString(), data })], { type: "application/json" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "ocp21-progress-" + new Date().toISOString().slice(0, 10) + ".json";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
});

document.querySelector("#import")?.addEventListener("change", async (event) => {
  const file = event.target.files && event.target.files[0];
  if (!file) return;
  try {
    const json = JSON.parse(await file.text());
    if (!json || json.app !== "ocp21" || !json.data) throw new Error("bad file");
    if (confirm("匯入會用檔案入面嘅記錄覆蓋呢部機嘅記錄，確定？")) {
      Object.keys(localStorage).filter((key) => key.startsWith("ocp-")).forEach((key) => localStorage.removeItem(key));
      Object.entries(json.data).forEach(([key, value]) => localStorage.setItem(key, value));
      alert("匯入完成");
      location.reload();
    }
  } catch (error) {
    alert("唔係有效嘅進度檔");
  }
  event.target.value = "";
});
"""


FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">
  <rect width="32" height="32" rx="7" fill="#0e4a48"/>
  <path fill="#fffdf8" d="M9 8h9l6 6v10.2c0 .9-.7 1.6-1.6 1.6H9.6C8.7 25.8 8 25.1 8 24.2V9.6C8 8.7 8.7 8 9.6 8H9z"/>
  <path fill="#d5e6e2" d="M18 8v6h6z"/>
  <path fill="none" stroke="#0e4a48" stroke-width="1.4" stroke-linecap="round" d="M11.2 17.2h8.4M11.2 20.4h5.4"/>
</svg>
"""


def extract_questions(dest, body):
    week = place_name(dest).split(" · ")[0]
    heads = [
        (match.start(), plain_text(match.group(1)))
        for match in re.finditer(r'<h1 id="[^"]+">(.*?)</h1>', body, flags=re.S)
    ]
    found = []
    meta = []
    for match in re.finditer(r'<section class="q" id="([^"]+)"(.*?)</section>', body, flags=re.S):
        chapter = ""
        for start, title in heads:
            if start < match.start():
                chapter = title
        chapter = re.sub(r"^Chapter\s+\d+\s*[—–-]\s*", "", chapter)
        qid = match.group(1)
        number = qid.rsplit("-", 1)[-1]
        where = f"{week} · {chapter} · {number}"
        section = (
            f'<section class="q" id="r-{html.escape(dest[:-5])}-{html.escape(qid)}" '
            f'data-href="{html.escape(dest)}" data-week="{html.escape(week)}" '
            f'data-where="{html.escape(where)}"'
            f"{match.group(2)}</section>"
        )
        found.append(section)
        meta.append({"id": f"{dest}|{qid}", "k": "q", "w": week, "c": chapter, "h": f"{dest}#{qid}", "l": where})
    for match in re.finditer(r'<h3 id="([^"]+)">(.*?)</h3><div class="kept" data-qid="([^"]+)"', body, flags=re.S):
        meta.append({
            "id": f"{dest}|{match.group(3)}",
            "k": "p",
            "w": week,
            "c": "練習",
            "h": f"{dest}#{match.group(1)}",
            "l": f"{week} · {plain_text(match.group(2))}",
        })
    return found, meta


def extract_cards(dest, body):
    week = place_name(dest).split(" · ")[0]
    token = re.compile(
        r'<h2 id="[^"]+">(.*?)</h2>|<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>',
        flags=re.S,
    )
    section = ""
    seen = set()
    found = []
    meta = []
    for match in token.finditer(body):
        if match.group(1) is not None:
            section = plain_text(match.group(1))
            continue
        term_html, meaning = match.group(2), match.group(3)
        term = plain_text(term_html)
        base = "term-" + slugify(term, "-")
        slug = base
        count = 2
        while slug in seen:
            slug = f"{base}-{count}"
            count += 1
        seen.add(slug)
        where = f"{week} · 詞彙 · {term}"
        found.append(
            f'<section class="card-q" id="r-{html.escape(dest[:-5])}-{html.escape(slug)}" '
            f'data-href="{html.escape(dest)}" data-qid="{html.escape(slug)}" '
            f'data-week="{html.escape(week)}" data-where="{html.escape(where)}">'
            f'<p class="card-label">詞彙卡 · {html.escape(section)}</p>'
            f'<div class="card-term">{term_html}</div>'
            f'{reveal_button()}<div class="answer" hidden><p>{meaning}</p></div></section>'
        )
        meta.append({"id": f"{dest}|{slug}", "k": "c", "w": week, "c": "詞彙", "h": dest, "l": where})
    return found, meta


def head_links():
    return (
        '<link rel="icon" href="favicon.svg" type="image/svg+xml">\n'
        '<link rel="manifest" href="manifest.webmanifest">\n'
        '<link rel="apple-touch-icon" href="icon-192.png">\n'
        '<meta name="theme-color" content="#0e4a48">\n'
        '<meta name="apple-mobile-web-app-capable" content="yes">\n'
        '<meta name="apple-mobile-web-app-title" content="OCP 21">'
    )


def plain_page(dest, title, body, extra=""):
    nav = sidebar(dest)
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<script>try{{if(localStorage.getItem("ocp-nav")==="0"&&matchMedia("(min-width:861px)").matches)document.documentElement.classList.add("nav-collapsed")}}catch(e){{}}</script>
<title>{html.escape(title)} · OCP Java 21</title>
{head_links()}
<link rel="stylesheet" href="style.css?v={ASSET_V}">
</head>
<body>
<a class="skip" href="#content">跳到本文</a>
<div class="layout">
{nav}
<main id="content">
{body}
</main>
</div>
{extra}<script src="search.js?v={ASSET_V}"></script>
</body>
</html>
"""


def stats_page(meta):
    import json
    body = """<div class="sheet stats">
<p class="crumb">開始 · 進度與錯題本</p>
<h1>進度與錯題本</h1>
<div id="stats-overview" class="stat-grid"></div>
<h2>筆記閱讀進度</h2>
<div id="stats-read"></div>
<h2>按週正確率</h2>
<div id="stats-weeks"></div>
<h2>最弱三個章節</h2>
<div id="stats-weak"></div>
<h2>模擬考紀錄</h2>
<div id="stats-mocks"></div>
<h2>錯題本</h2>
<div id="stats-notes"></div>
<h2>備份同搬機</h2>
<p class="stats-hint">記錄只儲喺呢個瀏覽器。匯出成檔案，再喺另一部機匯入，就可以搬記錄。清瀏覽器資料之前記得匯出。</p>
<div class="sync"><button type="button" id="export" class="next-q">匯出進度</button><label class="file-btn">匯入進度<input id="import" type="file" accept="application/json,.json" hidden></label></div>
</div>"""
    data = json.dumps(meta, ensure_ascii=False).replace("</", "<\\/")
    return plain_page("stats.html", "進度與錯題本", body, f"<script>window.STATS_META = {data};</script>\n")


def review_page(questions):
    body = f"""<div class="sheet review">
<p class="crumb">開始 · 溫習題目</p>
<h1>溫習題目</h1>
<p class="review-lead">一次一題。先揀答案，再揭曉。答錯嘅題聽日再出，答啱就隔耐啲先再出。</p>
<div class="review-modes" role="tablist" aria-label="溫習模式">
<button type="button" class="mode" data-mode="due">今日到期<span></span></button>
<button type="button" class="mode" data-mode="wrong">錯題<span></span></button>
<button type="button" class="mode" data-mode="mix">已學範圍隨機<span></span></button>
<button type="button" class="mode" data-mode="flash">詞彙卡<span></span></button>
<button type="button" class="mode" data-mode="mock">模擬考<span></span></button>
</div>
<div id="review-bar" class="review-bar" hidden></div>
<div id="review-empty" class="review-empty" hidden></div>
<div id="review-deck" class="review-deck">
{"".join(questions)}
</div>
<div id="review-next" class="review-next" hidden><button type="button" class="next-q">下一題<kbd>→</kbd></button></div>
<p class="review-keys">鍵盤：A–H 揀答案 · Enter 揭曉 · 1／2 自評 · → 下一題</p>
<details class="review-clear">
<summary>清除紀錄</summary>
<p class="stats-hint">揀要清嘅項目。收藏同「完成一週」標記會保留。清咗冇得還原，想保險可以先去<a href="stats.html">進度頁</a>匯出。</p>
<label><input type="checkbox" value="srs" checked> 答題紀錄（到期、錯題、正確率、已揀答案）</label>
<label><input type="checkbox" value="mocks" checked> 模擬考紀錄</label>
<label><input type="checkbox" value="notes"> 錯題筆記</label>
<label><input type="checkbox" value="read"> 閱讀進度（讀到邊、上次位置）</label>
<button type="button" class="next-q clear-go">清除</button>
</details>
</div>"""
    return plain_page("review.html", "溫習題目", body)


def notes_outline(body):
    chapters = []
    current = None
    seen_h1 = 0
    for match in re.finditer(r"<h([123]) id=\"([^\"]+)\">(.*?)</h\1>", body, flags=re.S):
        level, anchor, raw = match.group(1), match.group(2), match.group(3)
        title = plain_text(raw)
        if level == "1":
            seen_h1 += 1
            if seen_h1 == 1:
                current = None
                continue
            current = {
                "id": anchor,
                "title": title,
                "kind": "chapter" if title.startswith("Chapter") else "extra",
                "parts": [],
            }
            chapters.append(current)
        elif current is not None and title and not toc_skip_title(title):
            current["parts"].append(anchor)
    return chapters


def main():
    global ASSET_V
    sources = "".join((ROOT / src).read_text(encoding="utf-8") for _, _, src in FLAT)
    ASSET_V = hashlib.sha1((CSS + SEARCH_JS + sources).encode("utf-8")).hexdigest()[:10]
    OUT.mkdir(exist_ok=True)
    (OUT / "favicon.svg").write_text(FAVICON, encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    (OUT / "style.css").write_text(CSS, encoding="utf-8")
    index = []
    outline = []
    questions = []
    flashcards = []
    meta = []
    for dest, label, src in FLAT:
        text = (ROOT / src).read_text(encoding="utf-8")
        body = render_markdown(text)
        if dest.endswith("-notes.html"):
            found, found_meta = extract_questions(dest, body)
            questions.extend(found)
            meta.extend(found_meta)
        if dest.endswith("-glossary.html"):
            found, found_meta = extract_cards(dest, body)
            flashcards.extend(found)
            meta.extend(found_meta)
        title = title_of(body, label)
        lang = "zh-Hant" if dest == "strategy.html" else "en"
        (OUT / dest).write_text(shell(dest, title, body, lang), encoding="utf-8")
        visible = re.sub(r'<div class="answer" hidden>.*?</div>', " ", body, flags=re.S)
        index.append({
            "href": dest,
            "title": title,
            "hay": plain_text(visible),
        })
        print(dest, title)
        if dest.endswith("-notes.html"):
            week = place_name(dest).split(" · ")[0]
            if week.startswith("第"):
                outline.append({
                    "week": week,
                    "file": dest,
                    "glossary": dest.replace("-notes.html", "-glossary.html"),
                    "chapters": notes_outline(body),
                })
    import json
    data = json.dumps(
        [{"href": item["href"], "title": item["title"], "hay": item["hay"]} for item in index],
        ensure_ascii=False,
    )
    outline_data = json.dumps(outline, ensure_ascii=False)
    (OUT / "search.js").write_text(
        "window.SEARCH = " + data + ";\nwindow.OUTLINE = " + outline_data + ";\n" + SEARCH_JS,
        encoding="utf-8",
    )
    (OUT / "index.html").write_text(home(), encoding="utf-8")
    (OUT / "review.html").write_text(review_page(questions + flashcards), encoding="utf-8")
    (OUT / "stats.html").write_text(stats_page(meta), encoding="utf-8")
    write_app_files()
    print("questions", len(questions), "cards", len(flashcards))
    print("pages", len(FLAT) + 3)


def write_icons():
    from PIL import Image, ImageDraw

    for size in (192, 512):
        scale = 4
        big = size * scale
        image = Image.new("RGB", (big, big), "#0e4a48")
        draw = ImageDraw.Draw(image)
        unit = big / 32 * 0.95

        def at(x, y):
            return (big / 2 + (x - 16) * unit, big / 2 + (y - 16.9) * unit)

        draw.polygon([at(8, 8), at(18, 8), at(24, 14), at(24, 25.8), at(8, 25.8)], fill="#fffdf8")
        draw.polygon([at(18, 8), at(18, 14), at(24, 14)], fill="#d5e6e2")
        width = max(1, round(1.4 * unit))
        draw.line([at(11.2, 17.2), at(19.6, 17.2)], fill="#0e4a48", width=width)
        draw.line([at(11.2, 20.4), at(16.6, 20.4)], fill="#0e4a48", width=width)
        image.resize((size, size), Image.LANCZOS).save(OUT / f"icon-{size}.png")


def write_app_files():
    import json

    write_icons()
    manifest = {
        "name": "OCP Java 21 溫習站",
        "short_name": "OCP 21",
        "start_url": "./index.html",
        "scope": "./",
        "display": "standalone",
        "background_color": "#f4f0e8",
        "theme_color": "#0e4a48",
        "lang": "zh-Hant",
        "icons": [
            {"src": "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    (OUT / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    pages = sorted(path.name for path in OUT.glob("*.html"))
    core = ["./", "index.html", f"style.css?v={ASSET_V}", f"search.js?v={ASSET_V}"]
    assets = core + [name for name in pages if name != "index.html"] + [
        "favicon.svg", "icon-192.png", "icon-512.png", "manifest.webmanifest"]
    digest = hashlib.sha1()
    for name in pages + ["search.js", "style.css"]:
        digest.update((OUT / name).read_bytes())
    worker = SW_JS.replace("__CACHE__", "ocp21-" + digest.hexdigest()[:10]).replace(
        "__ASSETS__", json.dumps(assets, ensure_ascii=False)
    ).replace("__CORE_COUNT__", str(len(core)))
    (OUT / "sw.js").write_text(worker, encoding="utf-8")


SW_JS = r"""const CACHE = "__CACHE__";
const ASSETS = __ASSETS__;
const CORE_COUNT = __CORE_COUNT__;

const CORE = ASSETS.slice(0, CORE_COUNT);

self.addEventListener("install", (event) => {
  const fresh = (url) => new Request(url, { cache: "reload" });
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(CORE.map(fresh)).then(() =>
        Promise.all(ASSETS.slice(CORE_COUNT).map((url) => cache.add(fresh(url)).catch(() => {})))
      ))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== location.origin) return;
  const keep = (response) => {
    if (response.ok) {
      const copy = response.clone();
      caches.open(CACHE).then((cache) => cache.put(request, copy));
    }
    return response;
  };
  if (request.mode === "navigate") {
    event.respondWith(
      caches.match(request, { ignoreSearch: true }).then((hit) =>
        hit || fetch(request).then(keep).catch(() => caches.match("index.html"))
      )
    );
    return;
  }
  event.respondWith(caches.match(request).then((hit) => hit || fetch(request).then(keep)));
});
"""


if __name__ == "__main__":
    main()
