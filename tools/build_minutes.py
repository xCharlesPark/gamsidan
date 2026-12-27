#!/usr/bin/env python3
"""회의록 원문(_minutes_src/*.md)으로 의사록 페이지와 검색 자료를 만듭니다.

사용법:
  python3 tools/build_minutes.py                 _minutes_src 전체로 다시 만들기
  python3 tools/build_minutes.py --add 폴더       폴더의 새 회의록·바뀐 회의록을 가져온 뒤 다시 만들기

원문 글자는 고치지 않습니다. 만든 페이지의 글자가 원문과 한 줄이라도 다르면
오류를 내고 아무것도 쓰지 않습니다.
"""
import argparse
import hashlib
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "_minutes_src"
PAGES = ROOT / "_minutes"
SEARCH = ROOT / "minutes" / "search"

TITLE = re.compile(r"# 제(\d+)회 (\S+) (제(\d+)차|\S+)\((\d{4})\.(\d\d)\.(\d\d)\)$")
SPEAKER = re.compile(r"\*\*○ ?([^*]+)\*\*(?: (.*))?$")
LINK = re.compile(r"- \[(.+)\]\((https://bookcouncil\.jongno\.go\.kr/[^\s)]+)\)$")
# 발언자가 아니라 회의록 끝의 참석자 명단 제목
ROSTER = re.compile(r"(출석|결석|청가|불참|기타참석자|의회사무국$|속기사$)")
VOTES = "(표결 찬반 의원 성명)"

COMMITTEES = {
    "본회의": ("plenary", 1),
    "운영위원회": ("steering", 2),
    "행정문화위원회": ("admin-culture", 3),
    "도시복지위원회": ("urban-welfare", 4),
    "예산결산특별위원회": ("budget", 5),
    "윤리특별위원회": ("ethics", 6),
}


def esc(text):
    # 중괄호는 Jekyll(Liquid)이 명령으로 읽지 않도록 문자 코드로 바꿉니다.
    return html.escape(text).replace("{", "&#123;").replace("}", "&#125;")


def inline(text):
    """굵게 표시만 살리고 나머지는 원문 글자 그대로 둡니다."""
    parts = re.split(r"\*\*([^*]+)\*\*", text)
    return "".join(f"<b>{esc(p)}</b>" if i % 2 else esc(p) for i, p in enumerate(parts))


def plain(line):
    """원문 한 줄에서 마크다운 기호만 뺀 글자."""
    m = LINK.match(line)
    if m:
        return m[1]
    line = re.sub(r"^#{1,2} ", "", line)
    return re.sub(r"\*\*([^*]+)\*\*", r"\1", line)


def squash(text):
    return re.sub(r"\s+", "", text)


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out = []

    def handle_data(self, data):
        self.out.append(data)


def committee_slug(name):
    if name in COMMITTEES:
        return COMMITTEES[name]
    # 새 특별위원회 등: 이름이 같으면 항상 같은 주소가 되도록 합니다.
    return "committee-" + hashlib.sha1(name.encode()).hexdigest()[:6], 9


def parse(path):
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    m = TITLE.match(lines[0].strip()) if lines else None
    if not m:
        raise ValueError("첫 줄이 '# 제000회 회의명 제0차(2026.01.01)' 형식이 아닙니다")
    session, committee, label, number, y, mo, d = m.groups()
    try:
        start = lines.index("---")
    except ValueError:
        raise ValueError("머리말과 본문을 나누는 '---' 줄이 없습니다")

    head, attachments = {}, []
    for line in lines[1:start]:
        link = LINK.match(line)
        if link:
            attachments.append({"title": link[1], "url": link[2]})
        elif re.match(r"- [^:\[]+: ", line):
            key, value = line[2:].split(": ", 1)
            head[key] = value.strip()
    source = head.get("출처", "")
    if not source.startswith("https://bookcouncil.jongno.go.kr/"):
        raise ValueError("머리말에 종로구의회 회의록 '출처' 주소가 없습니다")

    body = lines[start + 1:]
    slug, order = committee_slug(committee)
    tail = number or {"개원식": "opening", "개회식": "opening", "폐회식": "closing"}.get(label)
    if tail is None:
        raise ValueError(f"회차 '{label}'을(를) 알 수 없습니다")
    page = {
        "id": f"{y}-{mo}-{d}-{session}-{slug}-{tail}",
        "title": f"제{session}회 {committee} {label}",
        "session": int(session),
        "session_type": next((t for t in ("임시회", "정례회")
                              if any(re.fullmatch(rf"제{session}회 .*{t}", x) for x in body[:12])), ""),
        "committee": committee,
        "committee_order": order,
        "number": int(number or 0),
        "label": label,
        "held": f"{y}-{mo}-{d}",
        "when": head.get("일시", ""),
        # 머리말의 '장소'는 수집할 때 본문 문장이 잘못 들어간 경우가 있어 회의록 첫머리에서 읽습니다.
        "place": next((x[3:].strip() for x in body[:20] if x.startswith("장소 ")), ""),
        "provisional": head.get("회의명", "").startswith("[임시]"),
        "source_url": source,
        "attachments": attachments,
    }

    out, toc, segments, paragraph = [], [], [], []
    current = {"a": "", "s": "", "t": []}
    speeches = headings = 0
    in_votes = False

    def flush():
        if paragraph:
            out.append("<p>" + "<br>\n".join(paragraph) + "</p>")
            paragraph.clear()

    def begin(anchor, speaker):
        nonlocal current
        if current["t"]:
            segments.append(current)
        current = {"a": anchor, "s": speaker, "t": []}

    for line in body:
        line = line.rstrip()
        sp = SPEAKER.match(line)
        if not line:
            flush()
        elif line == "---":
            flush()
            out.append("<hr>")
        elif line.startswith("## "):
            flush()
            headings += 1
            anchor = f"a{headings}"
            if not in_votes:
                toc.append({"id": anchor, "title": line[3:]})
            begin(anchor, "")
            current["t"].append(line[3:])
            out.append(f'<h3 id="{anchor}">{esc(line[3:])}</h3>')
        elif line.startswith("# "):
            flush()
            current["t"].append(line[2:])
            out.append(f'<p class="m-title">{esc(line[2:])}</p>')
        elif sp and ROSTER.match(sp[1]):
            flush()
            begin(current["a"], "")
            current["t"].append(plain(line))
            out.append(f'<p class="m-roster">{inline(line)}</p>')
        elif sp:
            flush()
            speeches += 1
            anchor = f"s{speeches}"
            begin(anchor, sp[1])
            out.append(f'<p class="m-speaker" id="{anchor}"><a href="#{anchor}">'
                       f'{esc(line[2:line.index("**", 2)])}</a></p>')
            if sp[2]:
                paragraph.append(inline(sp[2]))
                current["t"].append(plain(sp[2]))
        elif line == VOTES:
            flush()
            in_votes = True
            begin("votes", "")
            current["t"].append(line)
            out.append(f'<p class="m-votes" id="votes">{esc(line)}</p>')
        else:
            current["t"].append(plain(line))
            paragraph.append(inline(line))
    flush()
    if current["t"]:
        segments.append(current)

    content = "\n".join(out)
    reader = Text()
    reader.feed(content)
    want = squash("".join(plain(x) for x in body if x.strip() != "---"))
    if squash("".join(reader.out)) != want:
        raise ValueError("만든 페이지의 글자가 원문과 다릅니다")
    page.update(speeches=speeches, has_votes=in_votes, toc=toc)
    index = {
        "id": page["id"], "title": page["title"], "held": page["held"],
        "committee": committee, "provisional": page["provisional"],
        "parts": [[s["a"], s["s"], "\n".join(s["t"])] for s in segments],
    }
    return page, content, index


def add(folder):
    """폴더(하위 폴더 포함)의 회의록을 원문 그대로 복사합니다. 지우지는 않습니다."""
    SRC.mkdir(exist_ok=True)
    new = changed = 0
    for path in sorted(Path(folder).rglob("*.md")):
        text = path.read_bytes()
        first = text.decode("utf-8-sig").split("\n", 1)[0].strip()
        m = TITLE.match(first)
        if not m:
            print(f"건너뜀(회의록 아님): {path.name}")
            continue
        session, committee, label, _, y, mo, d = m.groups()
        target = SRC / f"{y}-{mo}-{d}_제{session}회_{committee}_{label}.md"
        if target.exists() and target.read_bytes() == text:
            continue
        changed += target.exists()
        new += not target.exists()
        print(("바뀜: " if target.exists() else "새 회의록: ") + target.name)
        target.write_bytes(text)
    print(f"새 회의록 {new}건, 바뀐 회의록 {changed}건")


def sync(folder, files):
    """folder 안을 files 내용과 똑같이 맞춥니다."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():
        if old.is_file() and old.name not in files:
            old.unlink()
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="회의록 원문으로 의사록 페이지를 만듭니다.")
    ap.add_argument("--add", metavar="폴더", help="먼저 이 폴더의 회의록을 가져옵니다")
    args = ap.parse_args()
    if args.add:
        if not Path(args.add).is_dir():
            sys.exit(f"폴더가 없습니다: {args.add}")
        add(args.add)

    pages, search, errors = {}, {}, []
    for path in sorted(SRC.glob("*.md")):
        try:
            page, content, index = parse(path)
        except ValueError as e:
            errors.append(f"{path.name}: {e}")
            continue
        name = page.pop("id") + ".html"
        if name in pages:
            errors.append(f"{path.name}: 같은 회의가 두 번 들어 있습니다")
            continue
        front = "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in page.items())
        pages[name] = f"---\n{front}\n---\n{content}\n"
        search.setdefault(page["session"], []).append(index)
    if errors or not pages:
        sys.exit("아무것도 바꾸지 않았습니다.\n" + "\n".join(errors or ["회의록이 없습니다"]))

    sync(PAGES, pages)
    sync(SEARCH, {f"{s}.json": json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                  for s, v in search.items()})
    print(f"의사록 {len(pages)}건을 만들었습니다. 원문과 글자가 모두 일치합니다.")


if __name__ == "__main__":
    main()
