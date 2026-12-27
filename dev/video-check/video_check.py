#!/usr/bin/env python3
"""완성 영상 검사기. 필요한 것: python3, ffmpeg, ffprobe.

  python3 video_check.py 영상.mp4 [영상2.mp4 ...]
  python3 video_check.py 영상.mp4 --contest 대성 --post 게시글.txt --srt 자막.srt
  python3 video_check.py 영상.mp4 --library 폴더     폴더 안의 같은 영상도 찾는다
  python3 video_check.py 영상.mp4 --remember        검사한 영상을 seen.json에 기록한다
  python3 video_check.py 영상.mp4 --tools "Blender,Tone.js"   쓴 도구의 라이선스 한 줄을 붙인다

영상마다 한 줄: 통과 / 고칠 것 / 검사 못 함. 고칠 것이 있으면 종료값 1.
화면 속 글자와 로고는 읽지 못하므로 '눈으로 볼 것'에 따로 적는다.
"""
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LUFS = (-15.0, -14.0)
MAX_PEAK = -1.5
BLACK_MIN_S = 0.1
SAME_BITS = 5        # 256칸 가운데 평균 몇 칸까지 달라도 같은 화면으로 볼지
SAMPLES = 12
EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


def run(cmd, binary=False):
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        lines = p.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(lines[-1] if lines else "실행 실패")
    return p.stdout if binary else p.stderr.decode("utf-8", "replace")


def probe(path):
    out = run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], True)
    d = json.loads(out)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    if not v:
        raise RuntimeError("영상 화면이 없음")
    w, h = int(v["width"]), int(v["height"])
    rot = next((abs(int(x.get("rotation", 0))) for x in v.get("side_data_list", []) if "rotation" in x), 0)
    if rot in (90, 270):
        w, h = h, w
    return {"w": w, "h": h, "dur": float(d["format"]["duration"]),
            "audio": any(s["codec_type"] == "audio" for s in d["streams"]),
            "mb": int(d["format"]["size"]) / 1e6}


def loudness(path):
    err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0",
               "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"])
    tail = err[err.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", tail)
    p = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", tail)
    if not i or not p:
        raise RuntimeError("음량을 재지 못함")
    return float(i[1]), float(p[1])


def black(path):
    err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:v:0",
               "-vf", f"blackdetect=d={BLACK_MIN_S}:pix_th=0.10:pic_th=0.98", "-an", "-f", "null", "-"])
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fingerprint(path, dur):
    """고르게 뽑은 화면의 밝기 변화 지문. 다시 압축한 같은 영상도 잡는다."""
    raw = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
               "-vf", f"fps={SAMPLES / dur:.6f},scale=17:16:flags=area,format=gray",
               "-frames:v", str(SAMPLES), "-f", "rawvideo", "-"], True)
    prints = []
    for k in range(len(raw) // 272):
        f, bits = raw[k * 272:(k + 1) * 272], 0
        for y in range(16):
            for x in range(16):
                bits = bits << 1 | (f[y * 17 + x] > f[y * 17 + x + 1] + 1)
        prints.append(f"{bits:064x}")
    return prints


def identity(path, dur=None):
    dur = dur or probe(path)["dur"]
    return {"name": Path(path).name, "sha256": sha256(path), "dur": round(dur, 2), "print": fingerprint(path, dur)}


def compare(a, b):
    if a["sha256"] == b["sha256"]:
        return "완전히 같은 파일"
    n = min(len(a["print"]), len(b["print"]))
    if n < SAMPLES // 2 or abs(a["dur"] - b["dur"]) > 0.5:
        return None
    diffs = [(int(x, 16) ^ int(y, 16)).bit_count() for x, y in zip(a["print"], b["print"])]
    # 평균으로 보면 일부 장면만 고친 판도 묶이므로, 다른 장면 수를 함께 알린다.
    changed = sum(d > 3 * SAME_BITS for d in diffs)
    if sorted(diffs)[n // 2] > SAME_BITS:
        return None
    return f"거의 같은 영상(장면 {n}곳 중 {changed}곳 다름)" if changed else "같은 영상을 다시 저장한 파일"


def ratio_ok(w, h, aspect):
    a, b = map(int, aspect.split(":"))
    return abs(w / h - a / b) < 0.01


def squash(s):
    return re.sub(r"\s+", "", s)


def contest_check(rule, m, path, srt, post):
    bad, eye = [], list(rule["manual"])
    fmts = rule["formats"]
    fits = [f for f in fmts if not f.get("aspect") or f.get("aspect_soft") or ratio_ok(m["w"], m["h"], f["aspect"])]
    if not fits:
        bad.append("화면비 " + " 또는 ".join(f["aspect"] for f in fmts) + " 아님")
    else:
        f = fits[0]
        if f.get("aspect_soft") and not ratio_ok(m["w"], m["h"], f["aspect"]):
            eye.append(f"화면비 권장 {f['aspect']}")
        if f.get("min_s") and m["dur"] < f["min_s"]:
            bad.append(f"{f['name']}은 {f['min_s']}초 이상인데 {m['dur']:.1f}초")
        if f.get("max_s") and m["dur"] > f["max_s"]:
            bad.append(f"{f['name']}은 {f['max_s']}초 이하인데 {m['dur']:.1f}초")
        if f.get("target_s") and abs(m["dur"] - f["target_s"]) > f["target_s"] * 0.15:
            eye.append(f"길이 권장 {f['target_s']}초 안팎(지금 {m['dur']:.1f}초)")
    if rule["min_short_side"] and min(m["w"], m["h"]) < rule["min_short_side"]:
        bad.append(f"해상도가 {rule['min_short_side']}보다 작음")
    if rule["containers"] and Path(path).suffix[1:].lower() not in rule["containers"]:
        bad.append("파일 형식은 " + "/".join(rule["containers"]))
    if rule["max_mb"] and m["mb"] > rule["max_mb"]:
        bad.append(f"용량 {m['mb']:.0f}MB, 한도 {rule['max_mb']}MB")
    for t in rule["text_video"]:
        if srt is None or squash(t) not in squash(srt):
            eye.append(f"영상 속 필수 문구 '{t}'")
    if rule["text_post"]:
        if post is None:
            eye.append("게시글 필수 표기 " + " ".join(rule["text_post"]))
        else:
            words = set(re.findall(r"[#@][\w가-힣]+", post))
            missing = [t for t in rule["text_post"] if t not in words]
            if missing:
                bad.append("게시글에 빠짐 " + " ".join(missing))
    given = squash((srt or "") + (post or ""))
    hit = [b for b in rule["banned"] if squash(b) in given]
    if hit:
        bad.append("쓰면 안 되는 문구 " + ", ".join(hit))
    if rule["banned"]:
        eye.append("화면 속 금지 문구 " + "·".join(rule["banned"]))
    return bad, eye


def license_line(names, table):
    """쓴 도구 이름들 -> (보고에 붙일 한 줄, 고칠 것 목록). 표에 없으면 확인 못 함으로 막는다."""
    parts, bad = [], []
    for raw in names:
        t = table.get(raw.strip().lower())
        if t is None:
            parts.append(f"{raw.strip()} 확인 못 함")
            bad.append(f"{raw.strip()} 라이선스 확인 전에는 쓰지 않기")
            continue
        yn = lambda v: "가능" if v else "불가"
        parts.append(f"{raw.strip()} {t['license']}(상업 {yn(t['ok'])}, 한국 {yn(t['kr'])})")
        if not (t["ok"] and t["kr"]):
            bad.append(f"{raw.strip()} 쓴 부분 빼기")
    return "라이선스: " + "; ".join(parts), bad


def check(path, known, size=(1080, 1920), silent_ok=False, rule=None, srt=None, post=None):
    m = probe(path)
    bad, facts = [], [f"{m['dur']:.2f}초", f"{m['w']}x{m['h']}"]
    if rule is None and (m["w"], m["h"]) != size:
        bad.append(f"크기가 {size[0]}x{size[1]} 아님")
    if m["audio"]:
        lufs, peak = loudness(path)
        facts += [f"{lufs:.1f} LUFS", f"최대 {peak:.1f}dB"]
        if lufs == float("-inf") or lufs <= -70:
            bad.append("소리가 비어 있음")
        else:
            if not LUFS[0] <= lufs <= LUFS[1]:
                target = LUFS[0] if lufs < LUFS[0] else LUFS[1]
                bad.append(f"음량을 {abs(target - lufs):.1f}dB {'올리기' if lufs < target else '내리기'}")
            if peak > MAX_PEAK:
                bad.append(f"최대 음량을 {MAX_PEAK}dB 이하로")
    elif not silent_ok:
        bad.append("소리 없음")
    bl = black(path)
    if bl:
        bad.append("까만 화면 " + ", ".join(f"{a:.2f}~{b:.2f}초" for a, b in bl))
    me = identity(path, m["dur"])
    for k in known:
        why = compare(me, k)
        if why:
            bad.append(f"{why}: {k['name']}")
    eye = []
    if rule:
        b, eye = contest_check(rule, m, path, srt, post)
        bad += b
    return facts, bad, eye, me


def main(argv=None):
    ap = argparse.ArgumentParser(description="완성 영상 검사기")
    ap.add_argument("videos", nargs="+")
    ap.add_argument("--contest", help="contests.json의 이름")
    ap.add_argument("--srt", help="영상 속 글자를 옮긴 자막 파일(영상 하나일 때)")
    ap.add_argument("--post", help="게시글 본문 텍스트 파일")
    ap.add_argument("--size", default="1080x1920", help="가로 영상은 1920x1080")
    ap.add_argument("--silent-ok", action="store_true", help="삽입용이라 소리가 없어도 됨")
    ap.add_argument("--library", help="같은 영상을 찾을 폴더")
    ap.add_argument("--seen", default=str(HERE / "seen.json"))
    ap.add_argument("--remember", action="store_true")
    ap.add_argument("--tools", help="영상에 쓴 도구와 모델 이름, 쉼표로 구분")
    a = ap.parse_args(argv)
    try:
        w, h = a.size.lower().split("x")
        size = (int(w), int(h))
    except ValueError:
        ap.error("--size는 1920x1080처럼 쓴다")
    if a.srt and len(a.videos) > 1:
        ap.error("--srt는 영상 하나일 때만 쓴다")
    rules = json.loads((HERE / "contests.json").read_text("utf-8"))
    if a.contest and (a.contest.startswith("_") or a.contest not in rules):
        ap.error("공모전 이름: " + ", ".join(k for k in rules if not k.startswith("_")))
    rule = rules[a.contest] if a.contest else None
    srt = Path(a.srt).read_text("utf-8-sig") if a.srt else None
    post = Path(a.post).read_text("utf-8-sig") if a.post else None
    lic, lic_bad = None, []
    if a.tools:
        table = json.loads((HERE / "tools.json").read_text("utf-8"))
        lic, lic_bad = license_line([t for t in a.tools.split(",") if t.strip()], table)
    seen_file = Path(a.seen)
    seen = json.loads(seen_file.read_text("utf-8")) if seen_file.exists() else []
    known = list(seen)
    mine = {Path(v).resolve() for v in a.videos}
    if a.library:
        for p in sorted(Path(a.library).rglob("*")):
            if p.suffix.lower() in EXTS and p.resolve() not in mine:
                try:
                    known.append(identity(p))
                except (RuntimeError, ValueError, KeyError) as e:
                    print(f"검사 못 함 | {p.name} | {e}", file=sys.stderr)
    code = 0
    for v in a.videos:
        name = Path(v).name
        try:
            # 이미 기록한 바로 그 파일을 다시 검사할 때 자기 자신과 겹친다고 하지 않는다.
            own = sha256(v)
            others = [k for k in known if not (k["sha256"] == own and k["name"] == name)]
            facts, bad, eye, me = check(v, others, size=size, silent_ok=a.silent_ok, rule=rule, srt=srt, post=post)
        except (RuntimeError, OSError, ValueError, KeyError) as e:
            print(f"검사 못 함 | {name} | {e}")
            code = 2
            continue
        bad += lic_bad
        line = f"{'고칠 것' if bad else '통과'} | {name} | {', '.join(facts)}"
        if a.contest:
            line += f" | {a.contest} 마감 {rule['deadline']}"
        if bad:
            line += " | " + "; ".join(bad)
            code = max(code, 1)
        if eye:
            line += " | 눈으로 볼 것: " + "; ".join(eye)
        if lic:
            line += " | " + lic
        print(line)
        known.append(me)
        if a.remember and not any(k["sha256"] == me["sha256"] for k in seen):
            seen.append(me)
    if a.remember:
        seen_file.write_text(json.dumps(seen, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main())
