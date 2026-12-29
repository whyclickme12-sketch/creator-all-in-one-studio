#!/usr/bin/env python3
"""판매 파일 묶음을 한글 이름이 깨지지 않게 압축하고, 만든 압축을 다시 열어 검사한다.

만들기: python3 pack.py make 결과.zip 폴더
검사만: python3 pack.py check 받은.zip
문제가 있으면 1로 끝난다. 원본 파일은 읽기만 한다.
"""
import argparse, os, sys, unicodedata, zipfile

RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"{n}{i}" for n in ("COM", "LPT") for i in range(1, 10)}
UTF8 = 0x800          # 압축 규격의 '이름은 UTF-8' 표시
JUNK = {".DS_Store", "Thumbs.db", "desktop.ini"}


def nfc(s):
    return unicodedata.normalize("NFC", s)


def name_problems(name):
    out = []
    if name != nfc(name):
        out.append("한글 자모가 풀려 있음(맥에서 만든 이름)")
    if len(name) > 120:
        out.append(f"경로가 {len(name)}자로 김")
    if name.startswith("/") or ".." in name.split("/"):
        out.append("폴더 밖을 가리키는 경로")
    for part in name.rstrip("/").split("/"):
        if any(c in '<>:"\\|?*' or ord(c) < 32 for c in part):
            out.append(f"윈도우에서 못 쓰는 글자: {part}")
        if part.endswith((" ", ".")):
            out.append(f"끝이 빈칸이나 점: {part!r}")
        if part.split(".")[0].upper() in RESERVED:
            out.append(f"윈도우 예약 이름: {part}")
        if part in JUNK or part == "__MACOSX":
            out.append(f"필요 없는 파일: {part}")
    return out


def check(path):
    bad = []
    with zipfile.ZipFile(path) as z:
        broken = z.testzip()
        if broken:
            bad.append(f"내용이 깨진 파일: {broken}")
        seen = {}
        for i in z.infolist():
            raw = getattr(i, "orig_filename", i.filename)
            if not raw.isascii() and not i.flag_bits & UTF8:
                bad.append(f"UTF-8 표시가 없는 한글 이름: {raw}")
            if i.flag_bits & 1:
                bad.append(f"암호가 걸림: {raw}")
            bad += [f"{raw}: {p}" for p in name_problems(raw)]
            key = nfc(raw).casefold()
            if key in seen:
                bad.append(f"이름이 겹침: {raw} / {seen[key]}")
            seen[key] = raw
        n = len(z.infolist())
    return n, bad


def make(out, folder):
    if os.path.exists(out):
        sys.exit(f"이미 있는 파일이라 덮어쓰지 않음: {out}")
    files = []
    for d, sub, names in os.walk(folder):
        sub.sort()
        files += [os.path.join(d, n) for n in sorted(names) if n not in JUNK and not n.startswith("._")]
    if not files:
        sys.exit("넣을 파일이 없음")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, nfc(os.path.relpath(f, folder)).replace(os.sep, "/"))


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("mode", choices=["make", "check"]); a.add_argument("zip"); a.add_argument("folder", nargs="?")
    a = a.parse_args()
    if a.mode == "make":
        if not a.folder:
            sys.exit("폴더를 적어 주세요")
        make(a.zip, a.folder)
    n, bad = check(a.zip)
    print(f"{'문제 있음' if bad else '통과'} | {os.path.basename(a.zip)} | {n}개 | {os.path.getsize(a.zip):,}바이트")
    for b in bad:
        print(" -", b)
    sys.exit(bool(bad))
