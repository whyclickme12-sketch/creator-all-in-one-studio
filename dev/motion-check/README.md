# 동작 검사

블렌더 캐릭터의 발 미끄러짐, 관절 한계와 튐, 반복 이음새를 잰다. 장면 파일은 바꾸지 않는다.

1. 뼈 위치 꺼내기(블렌더가 있는 컴퓨터):
   `blender -b 장면.blend -P motion_check.py -- --export motion.json --rig 뼈대이름`
2. 검사(파이썬과 numpy만 있으면 된다):
   `python3 motion_check.py motion.json --feet foot.L,foot.R --limit shin.L=0:150 --limit shin.R=0:150 --loop`
3. 블렌더 파일이 없을 때, 완성 영상의 네모 구역이 움직였는지 보기:
   `python3 motion_check.py --video 영상.mp4 --box x,y,w,h`

문턱값은 `motion_check.py` 맨 위에 있다. 뼈 이름이 틀리면 있는 이름을 모두 보여 준다.

아직 확인하지 못한 것: 1번은 블렌더에서 돌려 보지 않았다. 2번은 지어낸 동작으로만 시험했다.
3번은 카메라가 멈춘 장면에서만 쓴다. 카메라가 움직이면 발이 멈춰 있어도 움직였다고 나온다.

시험: `python3 test_motion_check.py`
