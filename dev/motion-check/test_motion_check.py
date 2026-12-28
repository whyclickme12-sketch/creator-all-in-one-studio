import math, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motion_check as m


def scene(n=48, slide=0.0, pop=None, flip=None, amp=30.0, cut=False):
    """키 1.0, 제자리에서 무릎을 굽혔다 펴는 캐릭터."""
    fr = []
    for i in range(n):
        t = 2 * math.pi * i / n * (0.5 if cut else 1)
        a = math.radians(amp + amp * math.sin(t) + 5)
        if pop == i: a += math.radians(60)
        if flip is not None and i in flip: a = -a
        foot = [slide * i / n, 0, 0.0]
        fr.append({"head": {"head": [0, 0, 0.8 + 0.05 * math.sin(t)], "tail": [0, 0, 1.0]},
                   "foot": {"head": foot, "tail": [foot[0], 0.1, 0]},
                   "shin": {"head": [0, 0, 0.3], "tail": [0, 0, 0.05], "dir": [0, math.cos(a), math.sin(a)]}})
    return {"fps": 24, "start": 1, "frames": fr}


class T(unittest.TestCase):
    L = {"shin": (0, 150)}

    def run_(self, **k):
        loop = k.pop("loop", False); lim = k.pop("lim", self.L)
        return m.check(scene(**k), ["foot"], lim, loop)[0]

    def test_clean(self): self.assertEqual(self.run_(loop=True), [])
    def test_slide(self): self.assertTrue(any("미끄러짐" in b for b in self.run_(slide=0.05)))
    def test_small_slide_ok(self): self.assertEqual(self.run_(slide=0.005), [])
    def test_pop(self): self.assertTrue(any("튐" in b for b in self.run_(pop=20)))
    def test_limit(self): self.assertTrue(any("한계" in b for b in self.run_(lim={"shin": (0, 50)})))
    def test_flip(self): self.assertTrue(any("반대로" in b for b in self.run_(flip=range(10, 14))))
    def test_seam(self): self.assertTrue(any("이음새" in b for b in m.check(
        {"frames": [{"b": {"head": [i * .01, 0, 0], "tail": [0, 0, 1]}} for i in range(20)]}, loop=True)[0]))
    def test_missing_bone(self):
        with self.assertRaises(SystemExit): m.check(scene(), ["없는뼈"])

    def test_shift(self):
        g = np.random.default_rng(1).random((120, 160))
        for _ in range(3): g = (g + np.roll(g, 1, 0) + np.roll(g, 1, 1)) / 3
        dx, dy = m.shift(g, np.roll(np.roll(g, 5, 1), -3, 0))
        self.assertAlmostEqual(dx, 5, delta=.3); self.assertAlmostEqual(dy, -3, delta=.3)


if __name__ == "__main__":
    unittest.main()
