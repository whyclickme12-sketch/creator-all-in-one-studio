#!/usr/bin/env python3
"""블렌더 캐릭터 동작 검사: 발 미끄러짐, 관절 한계·튐, 반복 이음새.

1) 블렌더에서 뼈 위치를 꺼낸다(장면 파일은 바꾸지 않는다).
   blender -b 장면.blend -P motion_check.py -- --export motion.json --rig 뼈대이름
2) 꺼낸 파일을 검사한다(블렌더 없이 된다).
   python3 motion_check.py motion.json --feet foot.L,foot.R --limit shin.L=0:150 [--loop]
3) 블렌더 파일이 없으면 완성 영상의 네모 구역이 움직였는지 본다.
   python3 motion_check.py --video 영상.mp4 --box x,y,w,h
"""
import argparse, json, subprocess, sys

# 문턱값. 길이는 캐릭터 키에 대한 비율이다.
CONTACT = 0.02      # 발이 가장 낮은 높이에서 이만큼 안이면 '땅에 닿음'
SLIDE = 0.01        # 한 번 닿아 있는 동안 이보다 많이 옆으로 가면 미끄러짐
POP = 25.0          # 이웃 장의 각속도 변화(도). 넘으면 튐
SEAM = 3.0          # 끝→처음 간격이 보통 한 장 간격의 몇 배면 이음새가 튀는지
VIDEO_DRIFT = 2.0   # 영상 구역이 이만큼(픽셀) 넘게 움직이면 표시


def export(argv):
    import bpy
    p = argparse.ArgumentParser()
    p.add_argument("--export", required=True)
    p.add_argument("--rig", required=True)
    a = p.parse_args(argv)
    sc, rig = bpy.context.scene, bpy.data.objects[a.rig]
    frames = []
    for f in range(sc.frame_start, sc.frame_end + 1):
        sc.frame_set(f)
        ob = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
        row = {}
        for b in ob.pose.bones:
            head, tail = ob.matrix_world @ b.head, ob.matrix_world @ b.tail
            item = {"head": list(head), "tail": list(tail)}
            if b.parent:   # 부모 뼈에서 본 이 뼈의 방향(부모는 +Y로 뻗는다)
                item["dir"] = list((b.parent.matrix.to_3x3().inverted() @ (b.tail - b.head)).normalized())
            row[b.name] = item
        frames.append(row)
    json.dump({"fps": sc.render.fps / sc.render.fps_base, "start": sc.frame_start, "frames": frames},
              open(a.export, "w"))
    print("저장:", a.export, len(frames), "장")


def runs(flags):
    out, s = [], None
    for i, v in enumerate(list(flags) + [False]):
        if v and s is None: s = i
        if not v and s is not None: out.append((s, i - 1)); s = None
    return out


def check(data, feet=(), limits=None, loop=False):
    """문제 목록과 숫자를 돌려준다. 높이는 블렌더의 Z."""
    import numpy as np
    fr, start = data["frames"], data.get("start", 1)
    names = list(fr[0])
    missing = [n for n in list(feet) + list(limits or {}) if n not in names]
    if missing:
        raise SystemExit("없는 뼈 이름: %s\n있는 이름: %s" % (", ".join(missing), ", ".join(names)))
    P = {n: np.array([f[n]["head"] for f in fr], float) for n in names}
    allz = np.concatenate([[[f[n][k][2] for n in names] for k in ("head", "tail")] for f in fr[:1]])
    size = float(allz.max() - allz.min()) or 1.0
    bad, num = [], {"장": len(fr), "키": round(size, 4)}
    for n in feet:
        z = P[n][:, 2]
        worst = 0.0
        for s, e in runs(z <= z.min() + CONTACT * size):
            xy = P[n][s:e + 1, :2]
            d = float(np.linalg.norm(xy - xy[0], axis=1).max()) / size
            worst = max(worst, d)
            if d > SLIDE:
                bad.append("발 미끄러짐 %s: %d~%d장, 키의 %.1f%%" % (n, s + start, e + start, d * 100))
        num["발 " + n] = "최대 %.2f%%" % (worst * 100)
    for n in names:
        if "dir" not in fr[0][n]: continue
        v = np.array([f[n]["dir"] for f in fr], float)
        ang = np.degrees(np.arccos(np.clip(v[:, 1], -1, 1)))
        # 방향 자체의 변화로 튐을 잰다(각도 하나로는 옆으로 도는 것을 놓친다)
        step = v[1:] - v[:-1]
        acc = np.degrees(np.linalg.norm(step[1:] - step[:-1], axis=1)) if len(v) > 2 else np.zeros(0)
        for i in np.where(acc > POP)[0]:
            bad.append("관절 튐 %s: %d장, %.0f도" % (n, i + 1 + start, acc[i]))
        if limits and n in limits:
            lo, hi = limits[n]
            num["관절 " + n] = "%.0f~%.0f도" % (ang.min(), ang.max())
            for s, e in runs((ang < lo) | (ang > hi)):
                bad.append("관절 한계 %s: %d~%d장, %.0f~%.0f도(허용 %g~%g)" %
                           (n, s + start, e + start, ang[s:e + 1].min(), ang[s:e + 1].max(), lo, hi))
            ax = np.cross([0, 1, 0], v)
            on = ang > 10
            if on.any():     # 대부분과 반대쪽으로 꺾인 장(무릎이 앞으로 꺾임 등)
                for s, e in runs(on & (ax @ np.median(ax[on], axis=0) < 0)):
                    bad.append("관절이 반대로 꺾임 %s: %d~%d장" % (n, s + start, e + start))
    if loop and len(fr) > 2:
        A = np.stack([P[n] for n in names], 1)
        st = np.linalg.norm(A[1:] - A[:-1], axis=2).max(1)
        seam = float(np.linalg.norm(A[-1] - A[0], axis=1).max())
        usual = max(float(np.median(st)), 1e-4 * size)
        num["이음새"] = "보통 간격의 %.1f배" % (seam / usual)
        if seam > SEAM * usual:
            bad.append("반복 이음새가 튐: 끝→처음이 보통 간격의 %.1f배" % (seam / usual))
    return bad, num


def shift(a, b):
    """두 그림 사이의 이동(가로, 세로 픽셀). 위상 상관에 포물선 보정."""
    import numpy as np
    w = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    F = np.fft.fft2((b - b.mean()) * w) * np.conj(np.fft.fft2((a - a.mean()) * w))
    c = np.fft.ifft2(F / (np.abs(F) + 1e-3 * np.abs(F).max())).real
    out = []
    y, x = np.unravel_index(c.argmax(), c.shape)
    for k, n, line in ((x, c.shape[1], c[y]), (y, c.shape[0], c[:, x])):
        l, m, r = line[k - 1], line[k], line[(k + 1) % n]
        d = l - 2 * m + r
        out.append((k if k <= n // 2 else k - n) + (0.5 * (l - r) / d if d else 0.0))
    return out


def video(path, box):
    import numpy as np
    x, y, w, h = box
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "crop=%d:%d:%d:%d" % (w, h, x, y),
                        "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True)
    if r.returncode or not r.stdout:
        raise SystemExit("영상을 읽지 못했다: " + r.stderr.decode()[-300:])
    g = np.frombuffer(r.stdout, np.uint8).reshape(-1, h, w).astype(float)
    d = np.array([shift(g[0], f) for f in g])
    far = np.hypot(d[:, 0], d[:, 1])
    bad = ["구역이 움직임: %d~%d장, 최대 %.1f픽셀" % (s + 1, e + 1, far[s:e + 1].max())
           for s, e in runs(far > VIDEO_DRIFT)]
    return bad, {"장": len(g), "첫 장에서 최대": "%.2f픽셀(%d장)" % (far.max(), far.argmax() + 1)}


def main():
    if "--" in sys.argv and "--export" in sys.argv:
        return export(sys.argv[sys.argv.index("--") + 1:])
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("motion", nargs="?")
    p.add_argument("--feet", default="")
    p.add_argument("--limit", action="append", default=[], metavar="뼈=최소:최대")
    p.add_argument("--loop", action="store_true")
    p.add_argument("--video")
    p.add_argument("--box")
    a = p.parse_args()
    if a.video:
        if not a.box: p.error("--video에는 --box x,y,w,h가 필요하다")
        bad, num = video(a.video, [int(v) for v in a.box.split(",")])
    elif a.motion:
        lim = {}
        for s in a.limit:
            n, v = s.split("=")
            lim[n] = tuple(float(q) for q in v.split(":"))
        bad, num = check(json.load(open(a.motion)), [f for f in a.feet.split(",") if f], lim, a.loop)
    else:
        p.error("motion.json이나 --video가 필요하다")
    print("고칠 것" if bad else "통과", "|", ", ".join("%s %s" % kv for kv in num.items()))
    for b in bad: print(" -", b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
