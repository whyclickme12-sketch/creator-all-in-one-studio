"""python3 -m unittest -v test_video_check  (ffmpeg로 짧은 시험 영상을 만들어 검사한다)"""
import contextlib, io, json, subprocess, tempfile, unittest
from pathlib import Path
import video_check as vc


def make(path, dur=2, size="1080x1920", vf="null", vol="-11dB", audio=True, src="testsrc2", crf="30"):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{src}=s={size}:r=12:d={dur}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=f=1000:d={dur}:r=48000"]
    cmd += ["-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-crf", crf, "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-af", f"loudnorm=I=-14.5:TP=-2:LRA=7,volume={vol}", "-ar", "48000", "-c:a", "aac", "-b:a", "192k"]
    subprocess.run(cmd + ["-t", str(dur), str(path)], check=True)
    return str(path)


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.ok = make(cls.d / "ok.mp4", vol="0dB")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = vc.main([*args, "--seen", str(self.d / "none.json")] if "--seen" not in args else list(args))
        return code, out.getvalue()

    def test_pass(self):
        code, out = self.cli(self.ok)
        self.assertEqual((code, out[:2]), (0, "통과"), out)

    def test_quiet_and_size_and_black(self):
        p = make(self.d / "bad.mp4", size="720x1280", vf="drawbox=c=black:t=fill:enable='lt(t,0.5)'")
        code, out = self.cli(p)
        self.assertEqual(code, 1)
        for w in ("크기가", "올리기", "까만 화면 0.00~0.50초"):
            self.assertIn(w, out)

    def test_loud(self):
        code, out = self.cli(make(self.d / "loud.mp4", vol="12dB"))
        self.assertIn("내리기", out)
        self.assertIn("최대 음량", out)

    def test_no_audio(self):
        self.assertIn("소리 없음", self.cli(make(self.d / "mute.mp4", audio=False))[1])

    def test_size_and_silent_options(self):
        p = make(self.d / "wide.mp4", size="1920x1080", audio=False)
        self.assertEqual(self.cli(p, "--size", "1920x1080", "--silent-ok")[0], 0)
        out = self.cli(p)[1]
        self.assertIn("크기가", out)
        self.assertIn("소리 없음", out)

    def test_duplicates(self):
        same = self.d / "copy.mp4"
        same.write_bytes(Path(self.ok).read_bytes())
        again = self.d / "again.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", self.ok, "-crf", "36", "-c:a", "copy", str(again)], check=True)
        self.assertIn("완전히 같은 파일: ok.mp4", self.cli(self.ok, str(same))[1])
        self.assertIn("다시 저장한 파일: ok.mp4", self.cli(self.ok, str(again))[1])
        flipped = make(self.d / "flip.mp4", vol="0dB", vf="hflip,vflip")
        self.assertEqual(self.cli(self.ok, flipped)[0], 0)

    def test_remember_does_not_flag_itself(self):
        seen = str(self.d / "seen.json")
        self.cli(self.ok, "--remember", "--seen", seen)
        self.assertEqual(self.cli(self.ok, "--remember", "--seen", seen)[0], 0)
        self.assertEqual(len(json.loads(Path(seen).read_text("utf-8"))), 1)

    def test_broken_file(self):
        p = self.d / "broken.mp4"
        p.write_bytes(b"nope")
        code, out = self.cli(str(p), str(self.d / "missing.mp4"))
        self.assertEqual((code, out.count("검사 못 함")), (2, 2))

    def test_contest_rules(self):
        rules = json.loads((vc.HERE / "contests.json").read_text("utf-8"))
        m = {"w": 1080, "h": 1920, "dur": 12.0, "mb": 10}
        def c(name, srt=None, post=None, **k):
            return vc.contest_check(rules[name], {**m, **k}, "a.mp4", srt, post)
        self.assertIn("60초 이상", c("뉴테이크")[0][0])
        self.assertEqual(c("뉴테이크", dur=124.3)[0], [])
        self.assertIn("화면비", c("뉴테이크", w=1920, h=1080, dur=90)[0][0])
        self.assertEqual(c("대성")[0], [])
        self.assertIn("30초 이상", c("대성", w=1920, h=1080)[0][0])
        self.assertIn("500MB", c("대성", mb=600)[0][0])
        phrase = "이 영상은 생성형 AI 기반으로\n제작되었습니다"
        self.assertFalse([e for e in c("대성", srt=phrase)[1] if "필수 문구" in e])
        self.assertTrue([e for e in c("뉴테이크", srt=phrase, dur=90)[1] if "필수 문구" in e])
        # 긴 해시태그가 짧은 해시태그를 대신하지 않는다.
        self.assertIn("#워홀", c("워홀메이트", post="#워홀메이트 #워홀메이트공모전 #워킹홀리데이 #호주워홀")[0][0])
        self.assertIn("1등", c("왕건카레", post="카레 1등 #왕건카레AI공모전 #왕건카레 @wanggeon_curry")[0][0])
        for name, r in rules.items():
            if not name.startswith("_"):
                vc.contest_check(r, m, "a.mp4", None, None)

    def test_license_line(self):
        table = json.loads((Path(vc.__file__).parent / "tools.json").read_text("utf-8"))
        line, bad = vc.license_line(["Blender", " Tone.js "], table)
        self.assertEqual(bad, [])
        self.assertIn("Tone.js MIT(상업 가능, 한국 가능)", line)
        line, bad = vc.license_line(["Hunyuan3D-2", "MMAudio", "처음 보는 도구"], table)
        self.assertIn("한국 불가", line)
        self.assertIn("상업 불가", line)
        self.assertEqual(len(bad), 3)
        self.assertIn("확인 전에는 쓰지 않기", bad[2])


if __name__ == "__main__":
    unittest.main()
