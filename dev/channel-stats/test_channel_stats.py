import csv, io, json, tempfile, unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path

import channel_stats as cs

CID = "UCaaaaaaaaaaaaaaaaaaaaaa"
NOW = datetime(2026, 12, 25, 18, 0, tzinfo=cs.KST)


def feed(views=1200, cid=CID, stats=True):
    st = f'<media:starRating count="7" average="5.00" min="1" max="5"/><media:statistics views="{views}"/>' if stats else ""
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
<yt:channelId>{cid[2:]}</yt:channelId><title>채널</title>
<author><name>채널</name><uri>https://www.youtube.com/channel/{cid}</uri></author>
<entry><yt:videoId>abc</yt:videoId><title>컵라면 | 뚜껑</title><published>2026-12-24T13:00:00+00:00</published>
<media:group><media:community>{st}</media:community></media:group></entry></feed>'''.encode()


class T(unittest.TestCase):
    def test_row_uses_korean_time(self):
        r = cs.parse_feed(feed(), "가", CID, NOW)[0]
        self.assertEqual((r["공개시각"], r["경과시간"], r["조회수"], r["좋아요"]), ("2026-12-24 22:00", 20.0, 1200, 7))

    def test_missing_count_is_not_zero(self):
        rows = cs.parse_feed(feed(stats=False), "가", CID, NOW)
        self.assertEqual(rows[0]["조회수"], "")
        self.assertIn("미확인", cs.report(cs.add_growth(rows, []), {}, NOW))

    def test_wrong_channel_is_refused(self):
        with self.assertRaises(ValueError):
            cs.parse_feed(feed(), "가", "UCbbbbbbbbbbbbbbbbbbbbbb", NOW)

    def test_two_runs_show_growth_and_failure(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "c.json").write_text(json.dumps({"가": CID, "나": "UCbbbbbbbbbbbbbbbbbbbbbb"}), encoding="utf-8")
            args = ["--channels", str(d / "c.json"), "--out", str(d / "o"), "--feeds", str(d)]
            for v in (1200, 1500):
                (d / f"{CID}.xml").write_bytes(feed(v))
                buf = io.StringIO()
                with redirect_stdout(buf):
                    code = cs.main(args)
            self.assertEqual(code, 1)
            self.assertIn("+300", buf.getvalue())
            self.assertIn("컵라면 / 뚜껑", buf.getvalue())
            self.assertIn("| 나 | 읽지 못함", buf.getvalue())
            with (d / "o" / "history.csv").open(encoding="utf-8-sig", newline="") as f:
                self.assertEqual([r["조회수"] for r in csv.DictReader(f)], ["1200", "1500"])


if __name__ == "__main__":
    unittest.main()
