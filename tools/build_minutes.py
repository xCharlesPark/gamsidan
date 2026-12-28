#!/usr/bin/env python3
"""원자료 저장소(jongno-council-minutes)를 읽어 의사록 목록 자료를 만듭니다.

사용법:
  python3 tools/build_minutes.py --check     새 자료가 있는지만 확인 (있으면 종료 코드 10)
  python3 tools/build_minutes.py             원자료를 내려받아 다시 만들기
  python3 tools/build_minutes.py --source 폴더  이미 내려받은 저장소로 다시 만들기

회의록 본문은 이 저장소에 넣지 않습니다. 회의 정보와 안건 제목만 _minutes/ 에 쓰고,
본문은 방문자의 브라우저가 원자료 저장소에서 바로 읽습니다.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "_minutes"
STATE = ROOT / "_data" / "minutes_source.json"
REPO = "xCharlesPark/jongno-council-minutes"
URL = f"https://github.com/{REPO}"

TITLE = re.compile(r"# 제(\d+)회 (\S+) (제(\d+)차|\S+)\((\d{4})\.(\d\d)\.(\d\d)\)$")
FILE_NAME = re.compile(r"\d{4}-\d\d-\d\d_제\d+회_.+\.md$")
LINK = re.compile(r"- \[(.+)\]\((https://bookcouncil\.jongno\.go\.kr/[^\s)]+)\)$")
VOTES = "(표결 찬반 의원 성명)"

COMMITTEES = {
    "본회의": ("plenary", 1),
    "운영위원회": ("steering", 2),
    "행정문화위원회": ("admin-culture", 3),
    "도시복지위원회": ("urban-welfare", 4),
    "예산결산특별위원회": ("budget", 5),
    "윤리특별위원회": ("ethics", 6),
}


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


def committee_slug(name):
    if name in COMMITTEES:
        return COMMITTEES[name]
    # 새 특별위원회 등: 이름이 같으면 항상 같은 주소가 되도록 합니다.
    return "committee-" + hashlib.sha1(name.encode()).hexdigest()[:6], 9


def parse(path, relative):
    lines = [x.rstrip() for x in path.read_text(encoding="utf-8-sig").splitlines()]
    m = TITLE.match(lines[0]) if lines else None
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
    if not any(x.startswith("**○") for x in body):
        raise ValueError("본문에 발언자 표시('**○ 이름**')가 하나도 없습니다")
    slug, order = committee_slug(committee)
    tail = number or {"개원식": "opening", "개회식": "opening", "폐회식": "closing"}.get(label)
    if tail is None:
        raise ValueError(f"회차 '{label}'을(를) 알 수 없습니다")

    # 안건 번호(a1, a2 …)는 assets/minutes.js가 본문에 붙이는 번호와 같아야 합니다.
    has_votes = VOTES in body
    before_votes = body[:body.index(VOTES)] if has_votes else body
    headings = [x[3:] for x in before_votes if x.startswith("## ")]
    return f"{y}-{mo}-{d}-{session}-{slug}-{tail}.html", {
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
        "source_file": relative,
        "attachments": attachments,
        "has_votes": has_votes,
        "toc": [{"id": f"a{i}", "title": t} for i, t in enumerate(headings, 1)],
    }


def build(source):
    commit = git("-C", str(source), "rev-parse", "HEAD")
    if git("-C", str(source), "status", "--porcelain"):
        sys.exit("원자료 폴더에 저장(커밋)되지 않은 변경이 있어 멈췄습니다.")
    pages, errors = {}, []
    for path in sorted(source.rglob("*.md")):
        if not FILE_NAME.match(path.name):
            continue
        relative = path.relative_to(source).as_posix()
        try:
            name, page = parse(path, relative)
        except ValueError as e:
            errors.append(f"{relative}: {e}")
            continue
        if name in pages:
            errors.append(f"{relative}: 같은 회의가 두 번 들어 있습니다")
            continue
        front = "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in page.items())
        pages[name] = f"---\n{front}\n---\n"
    if errors or not pages:
        sys.exit("아무것도 바꾸지 않았습니다.\n" + "\n".join(errors or ["회의록이 없습니다"]))

    PAGES.mkdir(exist_ok=True)
    old = {p.name for p in PAGES.glob("*.html")}
    for name in old - pages.keys():
        (PAGES / name).unlink()
    for name, text in pages.items():
        (PAGES / name).write_text(text, encoding="utf-8")
    STATE.write_text(json.dumps({"repo": REPO, "commit": commit}, indent=2) + "\n", encoding="utf-8")
    print(f"의사록 {len(pages)}건 (새로 {len(pages.keys() - old)}건, 빠짐 {len(old - pages.keys())}건), 원자료 {commit[:7]}")


def main():
    ap = argparse.ArgumentParser(description="원자료 저장소로 의사록 목록을 만듭니다.")
    ap.add_argument("--check", action="store_true", help="새 자료가 있는지만 확인합니다")
    ap.add_argument("--source", metavar="폴더", help="이미 내려받은 원자료 저장소")
    args = ap.parse_args()
    if args.check:
        latest = git("ls-remote", URL, "HEAD").split()[0]
        current = json.loads(STATE.read_text(encoding="utf-8"))["commit"] if STATE.exists() else ""
        if latest == current:
            print("새 자료가 없습니다.")
            return
        print(f"원자료가 바뀌었습니다: {current[:7] or '없음'} → {latest[:7]}")
        sys.exit(10)
    if args.source:
        build(Path(args.source).resolve())
        return
    with tempfile.TemporaryDirectory() as tmp:
        git("clone", "-q", "--depth", "1", URL, tmp)
        build(Path(tmp))


if __name__ == "__main__":
    main()
