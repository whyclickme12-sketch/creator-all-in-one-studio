// 휴대폰 손가락 움직임을 흉내 내 '화면이 밀릴 때 3D 모형이 같이 도는지'를 잰다.
// 쓰는 법: node touch_check.js 앱.html의_절대경로 이름   (window.MC3D와 #stage3d가 있는 무브체크 화면용)
const {chromium,devices}=require('playwright');
(async()=>{const b=await chromium.launch({args:['--use-gl=swiftshader','--enable-unsafe-swiftshader']});
const c=await b.newContext({...devices['Galaxy S9+'],viewport:{width:390,height:780}});const p=await c.newPage();
await p.addInitScript(()=>{window.D=0;for(const P of[WebGL2RenderingContext.prototype]){const o=P.drawElements;P.drawElements=function(){D++;return o.apply(this,arguments)}}});
await p.goto('file://'+process.argv[2]);await p.waitForTimeout(2500);
const cdp=await c.newCDPSession(p);const yaw=()=>p.evaluate(()=>window.MC3D.view.yaw);const out=[];
const drag=async(n,dx,dy,steps=20)=>{const r=await p.evaluate(()=>{const e=document.getElementById('stage3d');e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return{x:r.x+r.width/2,y:r.y+r.height/2,s:scrollY}});await p.waitForTimeout(250);const y0=await yaw();
 await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:r.x,y:r.y}]});
 for(let i=1;i<=steps;i++){await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:r.x+dx*i/steps,y:r.y+dy*i/steps}]});await p.waitForTimeout(12)}
 await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});await p.waitForTimeout(300);
 out.push(n+': 화면이동 '+Math.round(await p.evaluate(()=>scrollY)-r.s)+' 모형 '+((await yaw())-y0).toFixed(1)+'°')};
await drag('가로100',100,0);await drag('세로200',0,-200);await drag('사선40/200',40,-200);await drag('사선80/120',80,-120);await drag('사선100/110',100,-110);await drag('사선120/50',120,-50);await drag('빠른30/240',30,-240,5);await drag('빠른60/200',60,-200,4);
const cnt=async()=>p.evaluate(()=>new Promise(r=>{D=0;setTimeout(()=>r(D),1500)}));
out.push('그리기 보일때 '+await cnt());await p.evaluate(()=>scrollTo(0,99999));await p.waitForTimeout(300);out.push('화면 밖 '+await cnt());
out.push('삼각형 '+await p.evaluate(()=>{const cv=document.getElementById('stage3d');return [cv.width,cv.height].join('x')}));
console.log(process.argv[3],out.join('\n  '));await b.close()})()
