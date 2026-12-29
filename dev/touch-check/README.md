# 무브체크 3D 손가락 검사 (12-29, v6.2 기준)

실제 휴대폰이 아니라 크로미움의 휴대폰 흉내(390x780)로 쟀다.

| 손가락 움직임 | 지금 모형 회전 | 고친 뒤 |
|---|---|---|
| 세로로 밀기 | 0° | 0° |
| 사선 80/120 | 6.6° | 0° |
| 사선 100/110 | 8.3° | 0° |
| 빠르게 60/200 | 8.3° | 0° |
| 가로 100 | 55° | 49.5° |

고친 방법: `mc3d.js`의 `drag()`에서 한 손가락이 가로로 8px 넘게, 세로보다 더 많이 움직였을 때만 돌린다. 모든 손가락이 떨어지면 `p.go`를 0으로 되돌린다.

```js
// pointermove 안, dx를 계산하기 전
if (e.pointerType !== 'mouse' && p.size === 1 && !p.go) {
  const x = Math.abs(e.clientX - o[0]), y = Math.abs(e.clientY - o[1]);
  if (x < 8 || x <= y) return;
  p.go = 1; p.set(e.pointerId, [e.clientX, e.clientY]); return;
}
// up 안
if (!p.size) p.go = 0;
```

남은 문제: 모형이 화면 밖에 있어도 계속 그린다. IntersectionObserver로 보일 때만 그리게 한다.
