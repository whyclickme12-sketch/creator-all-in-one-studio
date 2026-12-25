#!/usr/bin/env python3
"""유튜브 공개 피드로 채널별 조회수 표를 만든다. 로그인, 키, 설치할 것이 없다."""
import argparse, csv, json, statistics, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))
FEED = "https://www.youtube.com/feeds/videos.xml?channel_id="
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "m": "http://search.yahoo.com/mrss/"}
FIELDS = ["측정시각", "채널", "영상ID", "제목", "공개시각", "경과시간", "조회수", "좋아요"]


def parse_feed(xml, channel, channel_id, now):
    """피드 하나를 행 목록으로 바꾼다. 피드에는 최근 공개 영상 15개까지만 들어 있다."""
    root = ET.fromstring(xml)
    # 피드 맨 위의 channelId는 앞의 UC가 빠져 있어 주소로 확인한다
    if channel_id not in root.findtext("a:author/a:uri", "", NS):
        raise ValueError("다른 채널의 피드입니다")
    rows = []
    for e in root.findall("a:entry", NS):
        published = datetime.fromisoformat(e.findtext("a:published", "", NS)).astimezone(KST)
        stats = e.find("m:group/m:community/m:statistics", NS)
        rating = e.find("m:group/m:community/m:starRating", NS)
        rows.append({
            "측정시각": now.strftime("%Y-%m-%d %H:%M"), "채널": channel,
            "영상ID": e.findtext("yt:videoId", "", NS), "제목": e.findtext("a:title", "", NS),
            "공개시각": published.strftime("%Y-%m-%d %H:%M"),
            "경과시간": round((now - published).total_seconds() / 3600, 1),
            # 값이 없으면 0으로 적지 않고 비워 둔다
            "조회수": int(stats.get("views")) if stats is not None else "",
            "좋아요": int(rating.get("count")) if rating is not None else "",
        })
    return rows


def fetch(channel_id, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(FEED + channel_id, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read()
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def load_history(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def add_growth(rows, history):
    """영상마다 직전 측정과의 차이를 붙인다. 이전 기록이 없으면 비워 둔다."""
    last = {}
    for h in sorted(history, key=lambda h: h["측정시각"]):
        if h["조회수"] != "":
            last[h["영상ID"]] = int(h["조회수"])
    for r in rows:
        known = r["영상ID"] in last and r["조회수"] != ""
        r["증가"] = r["조회수"] - last[r["영상ID"]] if known else None
    return rows


def cell(text):
    return str(text).replace("|", "/").replace("\n", " ").strip()


def report(rows, failed, now, top=5):
    out = [f"# 채널 조회수 {now:%Y-%m-%d %H:%M} (한국시간)", "",
           "공개 피드 기준. 채널마다 최근 영상 15개까지만 보이고, 오래된 인기 영상은 빠질 수 있다.", "",
           "| 채널 | 영상 수 | 조회 중앙값 | 가장 높은 편 | 조회수 | 마지막 공개 |", "|---|---|---|---|---|---|"]
    by = {}
    for r in rows:
        by.setdefault(r["채널"], []).append(r)
    for name, rs in by.items():
        seen = [r for r in rs if r["조회수"] != ""]
        best = max(seen, key=lambda r: r["조회수"]) if seen else None
        mid = f"{statistics.median(r['조회수'] for r in seen):,.0f}" if seen else "미확인"
        out.append(f"| {cell(name)} | {len(rs)} | {mid} | {cell(best['제목']) if best else '미확인'} | "
                   f"{format(best['조회수'], ',') if best else '미확인'} | {max(r['공개시각'] for r in rs)} |")
    for name, why in failed.items():
        out.append(f"| {cell(name)} | 읽지 못함 | | {cell(why)} | | |")
    for name, rs in by.items():
        out += ["", f"## {name}", "", "| 공개 | 경과(시간) | 조회수 | 직전보다 | 좋아요 | 제목 | 영상 |", "|---|---|---|---|---|---|---|"]
        for r in sorted(rs, key=lambda r: r["공개시각"], reverse=True)[:top]:
            views = format(r["조회수"], ",") if r["조회수"] != "" else "미확인"
            grow = f"{r['증가']:+,}" if r.get("증가") is not None else "처음"
            likes = r["좋아요"] if r["좋아요"] != "" else "미확인"
            out.append(f"| {r['공개시각']} | {r['경과시간']} | {views} | {grow} | {likes} | {cell(r['제목'])} | "
                       f"https://youtu.be/{r['영상ID']} |")
    return "\n".join(out) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--channels", type=Path, default=HERE / "channels.json")
    p.add_argument("--out", type=Path, default=HERE / "out", help="표와 누적 기록을 둘 폴더")
    p.add_argument("--top", type=int, default=5, help="채널마다 보여 줄 최근 영상 수")
    p.add_argument("--feeds", type=Path, help="인터넷 대신 <채널ID>.xml 파일이 든 폴더에서 읽는다")
    a = p.parse_args(argv)
    now = datetime.now(KST)
    rows, failed = [], {}
    for name, cid in json.loads(a.channels.read_text(encoding="utf-8")).items():
        try:
            xml = (a.feeds / f"{cid}.xml").read_bytes() if a.feeds else fetch(cid)
            rows += parse_feed(xml, name, cid, now)
        except (OSError, ValueError, ET.ParseError) as e:
            failed[name] = f"{type(e).__name__}: {e}"
    a.out.mkdir(parents=True, exist_ok=True)
    log = a.out / "history.csv"
    text = report(add_growth(rows, load_history(log)), failed, now, a.top)
    if rows:
        new = not log.exists()
        with log.open("a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
            w = csv.DictWriter(f, FIELDS, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerows(rows)
    (a.out / f"{now:%Y-%m-%d_%H%M}.md").write_text(text, encoding="utf-8")
    print(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
