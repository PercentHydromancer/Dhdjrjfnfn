// Local canvas renderer with bundled artwork. The bot uses the same
// renderer as the browser, with pre-encoded silent clips for each outcome.
const Art=(()=>{
const names=['Сердце','Молния','Алмаз','Корона','Луна','Сатурн','Ракета','Сверхновая','Клевер','Пламя','Кубок','Сфера']
const colors=['#ff69b2','#ffb627','#40caff','#ffd053','#fbb96a','#a587ff','#ff6972','#fff57b','#52e5b3','#ff7048','#ffc654','#d58dff']
const dark=['#b2136c','#f44a1b','#374ddd','#ee7026','#ed6c30','#4845c5','#c33181','#f39a12','#008076','#ce1650','#bf5517','#8237db']
const pi=Math.PI,tau=2*pi
function grad(c,x,y,u,v,...cols){let g=c.createLinearGradient(x,y,u,v);cols.forEach((s,i)=>g.addColorStop(i/(cols.length-1),s));return g}
function shape(c,d,f,s,w=2){let p=typeof d==='string'?new Path2D(d):d;if(f){c.fillStyle=f;c.fill(p)}if(s){c.strokeStyle=s;c.lineWidth=w;c.stroke(p)}}
function box(c,x,y,w,h,r,f,s,l){let p=new Path2D();p.roundRect(x,y,w,h,r);shape(c,p,f,s,l)}
function circ(c,x,y,r,f,s,w){let p=new Path2D();p.arc(x,y,r,0,tau);shape(c,p,f,s,w)}
function star(c,x,y,r,color='#fff',n=4,b=.38){let p=new Path2D();for(let i=0;i<2*n;i++){let a=i*pi/n-pi/2,v=r*(i%2?b:1);p.lineTo(x+Math.cos(a)*v,y+Math.sin(a)*v)}p.closePath();shape(c,p,color)}
function label(c,txt,x,y,size,color='#fff',weight=750){c.fillStyle=color;c.textAlign='center';c.textBaseline='middle';c.font=weight+' '+size+'px Arial, sans-serif';c.fillText(txt,x,y)}
function glow(c,x,y,r,color){let g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,color);g.addColorStop(1,color.slice(0,7)+'00');c.fillStyle=g;c.fillRect(x-r,y-r,r*2,r*2)}
function icon(c,i,x,y,size,rot=0){
 c.save();c.translate(x,y);c.rotate(rot);c.scale(size/100,size/100);c.lineJoin='round';c.lineCap='round'
 let a=colors[i],b=dark[i],ink='#271c54',fill=grad(c,-20,-40,15,37,'#fff8df',a,b),gold=grad(c,0,-36,12,30,'#ffffb2','#ffca32','#f07418')
 const p=(d,f=fill,s=ink,w=3)=>shape(c,d,f,s,w),light=d=>p(d,null,'#ffffffcd',4)
 switch(i){
 case 0:
 p('M0 39C-9 34 -50 7 -41 -20Q-31 -48 0 -26Q31 -48 41 -20C50 7 9 34 0 39Z')
 p('M-34 -2Q-22 8 0 24Q31 3 39 -16Q41 6 0 36Q-25 16 -34 -2','#ac166151',null)
 light('M-30 -12Q-28 -27 -16 -25');star(c,24,-13,9);break
 case 1:
 p('M-3 -41L29 -41L10 -10L37 -10L-17 45L-9 9L-36 9Z')
 p('M-17 40L23 -4L-1 2L-30 6L-11 9Z','#ff9915',null);light('M-21 -1L0 -32L11 -32');break
 case 2:
 p('M-44 -11L-26 -34H26L44 -11L0 40Z')
 p('M-44 -11L-16 -11L0 40L16 -11L44 -11M-16 -11L-26 -34M-16 -11L0 -34L16 -11L26 -34M-16 -11H16',null,'#3b55bd',2)
 p('M-14 -9L0 32L14 -9Z','#80fff2',null);light('M-34 -14L-23 -27L-13 -27');star(c,20,-13,11);break
 case 3:
 p('M-33 21L-42 -24L-19 -9L0 -36L19 -9L42 -24L33 21Z',gold)
 box(c,-34,19,68,13,6,gold,ink,3);[-41,0,41].forEach(t=>circ(c,t,t?-24:-36,6,gold,ink,2.4))
 p('M0 -15L10 -1L0 13L-10 -1Z','#ec438e');light('M-26 24L-7 24');break
 case 4:
 p('M12 -40C-44 -48 -59 31 -4 39Q32 44 43 9C10 35 -27 -10 12 -40Z')
 light('M-30 -5Q-28 -19 -15 -26');star(c,20,-13,17,'#ffe886',5,.5);star(c,39,-32,7);break
 case 5:
 circ(c,0,0,32,fill,ink,3);c.rotate(-.43)
 p('M-30 -10C-92 3 -8 28 44 8Q62 -4 30 -10C64 5 -66 6 -30 -10Z',gold,ink,2.5)
 light('M-18 -16Q-8 -27 4 -24');star(c,22,-13,8);break
 case 6:
 c.rotate(.68);p('M-13 9L-34 34L-30 6L0 -19L30 6L34 34L13 9',fill)
 p('M-9 19L0 48L9 19',gold);p('M-14 23Q-32 -19 0 -47Q32 -19 14 23Z',grad(c,-16,-10,20,10,'#fff','#e8f4ff','#7875d5'))
 p('M-15 -25Q-12 -37 0 -47Q12 -37 15 -25Z')
 circ(c,0,-4,11,'#57dfff',ink,3);star(c,-3,-7,5);break
 case 7:
 star(c,0,0,47,ink,5,.54);star(c,0,0,42,fill,5,.54);star(c,0,0,20,'#fffaca',5,.5);star(c,34,-32,7);break
 case 8:
 p('M0 0Q15 21 32 34L24 40Z')
 for(let j=0;j<4;j++){c.rotate(pi/2);p('M0 1C-35 -19 -20 -53 0 -36C20 -53 35 -19 0 1Z');light('M-13 -24Q-14 -29 -9 -31')}
 circ(c,0,0,7,gold,ink);break
 case 9:
 p('M-11 -45Q10 -38 15 -9L25 -23C65 40 -17 59 -32 21Q-42 2 -25 -19L-19 -5Q-6 -19 -11 -45Z')
 p('M-1 -9C-42 36 21 49 16 15Q10 19 8 17Q6 1 -1 -9Z','#ffe960',null);break
 case 10:
 p('M-20 1Q-44 1 -42 -26H42Q44 1 20 1M-23 -7Q-34 -7 -34 -19H34Q34 -7 23 -7Z',gold)
 p('M-27 -34H27Q27 7 6 11V25H19L25 37H-25L-19 25H-6V11Q-27 7 -27 -34Z',gold)
 box(c,-31,-40,62,10,5,gold,ink,2);star(c,0,-12,13,'#fff6b8',5,.5);break
 case 11:
 circ(c,0,-5,35,fill,ink,3);circ(c,0,-5,27,'#813cef99','#ffc6fa',2)
 p('M-21 22H21L31 36H-31Z',gold);star(c,0,-4,21,'#fff0ae');star(c,15,-18,6);light('M-22 -19Q-20 -26 -12 -28');break
 }
 star(c,-38,-33,6,'#ffffffbf');star(c,37,28,5,a);c.restore()
}
function gift(c,x,y,size,i){
 c.save();c.translate(x,y);c.scale(size/100,size/100);c.rotate(.12)
 let a=['#a283ff','#5de4f5','#ffbd5b'][i],d=['#6431f6','#156cbd','#f15543'][i],f=grad(c,-20,-30,20,39,'#fff',a,d)
 let ribbon=grad(c,-12,-35,7,40,'#fff9b8','#ffca53','#ff7928'),s='#261c49'
 shape(c,'M0 -18C-58 -12 -26 -66 0 -18C26 -66 58 -12 0 -18',ribbon,s,3)
 shape(c,'M-9 -23Q-30 -42 -19 -26ZM9 -23Q30 -42 19 -26Z',d)
 box(c,-34,-10,68,50,9,f,s,3);box(c,-39,-20,78,19,6,f,s,3)
 box(c,-8,-20,16,60,2,ribbon,s,2);circ(c,0,13,13,d,s,2);star(c,0,13,10,'#fff6af',5,.52)
 star(c,-37,-29,7);star(c,38,32,8);c.restore()
}
const palettes=[
 ['#eacbff','#bb7dff','#8047fb','#4522a0','#291459','#e0aaff'],
 ['#d3ffff','#5bedff','#1189ed','#1251ad','#0b2159','#80ffff'],
 ['#fff8c4','#ffcb58','#ff821b','#cc411e','#631340','#fff08a'],
 ['#d4ffb5','#53f3c5','#10bd94','#08716c','#042f45','#baff81'],
 ['#ffe388','#ff9260','#fa3946','#9c124b','#440f31','#ffc559'],
 ['#fff8ff','#ffb9f4','#de57cb','#8934c9','#421960','#88fff3']
]
function gem(c,x,y,r,turn=0){
 c.save();c.translate(x,y);c.rotate(turn);c.scale(r/50,r/50)
 c.lineJoin='round'
 const path='M0 -46Q4 -47 7 -39L17 -19L40 -16Q50 -15 44 -6L26 12L30 35Q31 45 21 41L0 30L-21 41Q-31 45 -30 35L-26 12L-44 -6Q-50 -15 -40 -16L-17 -19L-7 -39Q-4 -47 0 -46Z'
 c.save();c.translate(0,6);shape(c,path,'#ad4419','#69283a',5);c.restore()
 shape(c,path,grad(c,-12,-40,10,42,'#fff797','#ffd83c','#ff921a'),'#ffef9f',3)
 shape(c,'M0 -43L0 0L-16 -17Z M-44 -12L0 0L-26 11Z M-28 37L0 0L0 28Z M25 11L0 0L41 -10Z','#ffba16')
 shape(c,'M0 0L25 11L28 38Z M0 0L-44 -12L-16 -17Z','#ff9227')
 shape(c,'M1 -40L16 -17L0 0Z M-42 -12L-22 -15L-3 -3Z','#fffcd0')
 star(c,-10,-14,8,'#ffffee')
 c.restore()
}
function chest(c,key,x,y,size,open=0){
 let [ice,top,mid,lo,ink,glint]=palettes[key-1]
 c.save();c.translate(x,y);c.scale(size/320,size/320)
 c.lineJoin='round';c.lineCap='round'
 const g=(a,b,u,v,...cols)=>grad(c,a,b,u,v,...cols)
 const draw=(d,f,s=ink,w=3)=>shape(c,d,f,s,w)
 const shine=(d,w=2,color=ice)=>shape(c,d,null,color,w)
 const gold=g(-7,-65,0,85,'#fff69c','#ffda4e','#f06915')
 const edge=g(0,0,0,90,top,mid,lo)
 const steel=g(0,-95,0,93,ice,top,mid,lo)
 c.save();c.scale(1,.17);glow(c,1,584,162,'#060413c9');c.restore()
 c.rotate(-.08)
 // bevelled base and two recessed side panels
 draw('M-122 -9L64 -14L122 -30L120 65Q119 75 110 79L68 95Q60 99 50 97L-112 74Q-122 71 -122 62Z',g(-8,-10,-20,90,mid,lo,ink))
 draw('M64 -14L122 -30L120 65Q119 75 110 79L68 95Q61 97 55 96Z',g(62,0,119,10,lo,ink,lo))
 draw('M-105 2L47 10L45 80L-105 59Z',g(-24,-5,-34,86,ink,mid,lo),lo)
 shine('M-103 15V55L40 74',3,top)
 draw('M-96 23L-52 27L-34 50L-83 45Z M32 26L0 25L-12 54L19 55Z',mid+'9a',null)
 draw('M80 8L107 -3L106 62L78 73Z',ink,lo)
 shine('M83 69L104 60L105 18',3,mid)
 draw('M-122 48L61 71L119 51L119 66Q117 75 110 78L68 94Q63 97 52 96L-113 74Q-123 70 -122 62Z',edge)
 shine('M-120 51L61 74L118 54',3,top)
 for(const [x0,y0,dx] of [[-114,-4,0],[53,3,-3],[112,-14,-2]]){
  c.save();c.translate(x0,y0);c.transform(1,.1,dx/80,1,0,0)
  box(c,-10,-3,20,78,5,steel,ink,2)
  box(c,-6,9,10,45,3,lo);box(c,-4,11,4,36,2,top)
  circ(c,0,63,4,ink);circ(c,0,62,2.4,ice);c.restore()
 }
 // the inner lip lights up as the lid lifts
 draw('M-124 -15L-67 -43L125 -33L64 6Z',ink,mid,4)
 if(open>0) {
  c.save();c.globalAlpha*=open
  draw('M-116 -14L-61 -38L118 -31L63 1Z','#fff5a9','#fff',3)
  glow(c,-8,-16,115,'#ffe473e0')
  for(let i=0;i<9;i++){
   let x1=-94+i*23
   draw('M'+x1+' -9l'+(x1*.75-24)+' -186h53Z',g(0,-12,0,-179,'#fffbd885','#ffec9700'),null)
  }
  c.restore()
 }
 c.save();c.translate(0,-open*84);c.rotate(.14*open);c.scale(1,1-open*.33)
 // arched lid
 draw('M-130 -9V-46Q-128 -71 -108 -80L-67 -99Q-57 -104 -44 -103L89 -96Q129 -94 129 -52V-23L67 5Z',g(0,-96,0,7,ice,mid,lo))
 draw('M-130 -9V-46Q-127 -80 -92 -80L34 -73Q69 -72 67 -34L67 5Z',g(0,-80,-4,-1,top,mid,lo,mid))
 draw('M67 5L67 -34Q67 -68 43 -72L91 -93Q129 -90 129 -51V-22Z',g(66,-54,122,-81,ink,lo,mid))
 shine('M-121 -62Q-115 -76 -93 -76L35 -69Q56 -68 61 -51',3)
 shine('M-95 -80L-58 -98L88 -91',3)
 for(let k of [-108,29]){
  c.save();c.translate(k,(k+108)*.05)
  draw('M-16 -11V-46Q-15 -75 6 -80L48 -99L70 -98L26 -77Q4 -68 5 -46V-9Z',g(0,-95,0,-9,ice,top,mid,lo,top))
  shine('M-10 -25V-47Q-9 -69 12 -77L49 -94',3,ice)
  circ(c,-5,-34,4,lo);circ(c,-5,-35,2.3,ice)
  c.restore()
 }
 draw('M-131 -28L68 -15L130 -44V-21L67 9L-131 -7Z',g(-10,-31,-12,5,ice,top,mid,lo))
 shine('M-127 -25L66 -12L127 -40',3,ice)
 draw('M68 -12L129 -40V-22L68 7Z',g(68,-12,129,-17,mid,lo),ink,2)
 if(key===2){shine('M-77 -45L-57 -43M-12 -40L6 -39',4,glint)}
 if(key===3){
  draw('M-77 -77L-79 -113L-54 -96L-34 -126L-12 -94L13 -109L7 -73Z',gold,ink)
  for(const [x1,y1] of [[-79,-113],[-34,-126],[13,-109]])circ(c,x1,y1,6,'#ffe479','#8e3915',2)
  draw('M-33 -109L-24 -96L-33 -84L-42 -96Z','#ff4457','#b14425',2)
 }
 c.translate(-36,-6)
 draw('M-43 -17L-19 -41L19 -38L42 -11L35 25L0 45L-34 21Z',g(0,-35,0,41,ice,mid,lo),ink,4)
 circ(c,0,0,32,ink,top,3)
 gem(c,0,-2,25,.07)
 c.restore();star(c,-99,-67-open*62,10,'#fff');star(c,63,62,7,ice)
 c.restore()
}
function cover(c,key){
 c.save();c.scale(c.canvas.width/400,c.canvas.height/252)
 const [ice,top,mid,lo]=palettes[key-1]
 glow(c,200,119,167,mid+'9c')
 for(let j=0;j<20;j++){
  const a=j*2.4,r=113+(j*31)%65
  star(c,200+Math.cos(a)*r,120+Math.sin(a)*r*.64,j%4?2:6,j%4?top:ice)
 }
 if(key===2){
  c.save();c.translate(200,127);c.rotate(-.37)
  let p=new Path2D();p.ellipse(0,0,174,48,0,0,Math.PI*2);shape(c,p,null,ice+'78',2)
  circ(c,-168,13,9,grad(c,-174,7,-163,20,ice,mid,lo));c.restore()
 }
 if(key>=4){
  for(const sign of [-1,1]){
   c.save();c.translate(200,121);c.scale(sign,1)
   if(key===6){
    for(let i=0;i<4;i++){c.save();c.rotate(.17*i)
     shape(c,'M55 3L167 -93Q167 -35 90 14Z',grad(c,125,-85,86,0,ice,'#84eaff','#b478ff'),lo,2);c.restore()}
   }else if(key===4){
    icon(c,8,115,-64,85,.22);icon(c,8,145,35,50,-.45)
   }else{
    icon(c,9,119,-48,105,.27)
    for(let j=0;j<8;j++)star(c,110+62*hash(j+1),95-183*hash(42+j),5,'#ffb457')
   }
   c.restore()
  }
 }
 chest(c,key,200,key===3?137:126,280)
 if(key>=4)icon(c,[8,9,11][key-4],168,123,52,-.08)
 for(const [x,y,r,a] of [[72,74,14,-.37],[324,69,18,.3],[292,211,12,.54]])gem(c,x,y,r,a)
 star(c,48,163,9,ice);star(c,356,135,6,ice)
 c.restore()
}
// Velocity ramps up, cruises, then coasts down to zero. The server owns the
// outcome. Seed and travel only influence the path and decorative neighbours.
const clamp01=x=>Math.max(0,Math.min(1,x))
const stopTime=.87
function progress(t){
 const x=clamp01(t/stopTime),a=.12,b=.29,f=1-b,p=2.55
 const total=b-a/2+f/p
 if(x<a)return x*x/(2*a*total)
 if(x<b)return (x-a/2)/total
 return 1-f*Math.pow((1-x)/f,p)/(p*total)
}
function hash(n){
 let h=Math.imul(n^(n>>>16),0x45d9f3b)
 h=Math.imul(h^(h>>>16),0x45d9f3b)
 return ((h^(h>>>16))>>>0)/4294967296
}
const prizes=[[10, 12, 15, 16, 18, 20, 25, 31, 40, 50, 75, 100], [20, 30, 35, 40, 45, 50, 65, 85, 100, 150, 185, 250], [50, 60, 75, 80, 90, 100, 125, 155, 200, 250, 375, 500], [5, 6, 7, 8, 9, 10, 13, 17, 20, 25, 35, 50], [100, 120, 150, 160, 180, 200, 250, 310, 400, 500, 750, 1000], [250, 300, 375, 400, 450, 500, 625, 775, 1000, 1250, 1875, 2500]]
const weights=[12, 12, 11, 7, 10, 33, 4, 4, 3, 2, 1, 1]
const palette=['#8eb0eb','#49dba2','#ff829b','#c783ff','#ffd98c','#95aeff','#a37df6','#ff9260','#43e1fb','#d876ff','#ffbf48','#ffda67']
const titles=["Santa Hat", "Jelly Bunny", "Berry Box", "Eternal Rose", "Magic Potion", "Kissed Frog", "Perfume Bottle", "Signet Ring", "Astral Shard", "Durov's Cap", "Precious Peach", "Diamond Ring"]
const sprites=titles.map((_,i)=>{const img=new Image();img.src='media/gift'+i+'.png';return img})
const ready=Promise.all(sprites.map(img=>img.decode().catch(()=>{})))
function picture(c,i,x,y,w){
 if(!sprites[i]?.naturalWidth)return gem(c,x,y,w*.34)
 c.drawImage(sprites[i],x-w/2,y-w/2,w,w)
}
function sample(h){
 let target=h*100
 for(let i=0;i<weights.length;i++){target-=weights[i];if(target<0)return i}
 return 11
}
function trajectory(clip,t,seed=12,calm=false,chance){
 const [kind,key,val]=clip.split('-'),n=+key,k=progress(t),landed=t>=stopTime
 const pulse=clamp01((t-stopTime)/(1-stopTime))
 if(kind==='stars'){
  const steps=calm?6:23+seed%5
  const rest=steps*(1-k)
  return {kind,n,value:+val,rest,landed,pulse,tick:steps-Math.round(rest)}
 }
 const span=tau*(chance??1/n)
 const target=+val===1?span*.5:span+(tau-span)*.5
 const jitter=+val===1?span:(tau-span)
 const end=target+(hash(seed+47)-.5)*jitter*.57
 const turns=calm?1:4
 const angle=(turns*tau+end)*k
 return {kind,n,win:!!+val,span,angle,landed,pulse,tick:Math.floor(angle*8/tau)}
}
function backdrop(c,t,hue){
 c.fillStyle=grad(c,0,0,0,480,'#19172e','#10111f','#18152a');c.fillRect(0,0,900,480)
 glow(c,450,222,427,hue+'55')
 for(let j=1;j<=49;j++){
  const alpha=.24+.2*Math.cos(j+t*10)
  c.globalAlpha=alpha
  star(c,hash(j*7)*900,hash(j*13)*480,1.7+(j%6===0?3.7:0),'#ffffff')
 }
 c.globalAlpha=1
}
function sparkles(c,p,x,y,hue){
 if(p<=0)return
 c.save()
 for(let j=1;j<31;j++){
  const a=j*2.4,r=86+Math.sqrt(p)*(58+hash(j*17)*188)
  const dx=x+Math.cos(a)*r,dy=y+Math.sin(a)*r*.69+46*p*p
  c.globalAlpha=Math.min(1,7*p)*(1-.9*p*p)
  star(c,dx,dy,(4+7*hash(j*31))*(1-p*.45),j%2?'#fff5b4':hue)
 }
 c.restore()
}
function card(c,level,value,x,scale,focus){
 c.save();c.translate(x,228);c.scale(scale,scale)
 const tint=palette[level],gold='#ffda65'
 const edge=focus?gold:tint
 box(c,-84,-110,168,228,23,'#0c0b19')
 box(c,-84,-115,168,228,23,grad(c,-50,-115,50,112,'#343152','#19192c'),edge+'b3',2)
 box(c,-82,-113,164,224,21,grad(c,0,-115,0,112,edge+'39',edge+'0c'))
 box(c,-35,-114,70,5,2.5,edge)
 if(focus)box(c,-84,-115,168,228,23,null,gold,4)
 glow(c,0,-29,82,tint+'70')
 picture(c,level,0,-29,137)
 label(c,titles[level],0,65,Math.min(24,271/titles[level].length),focus?gold:'#ffffff',800)
 c.restore()
}
function column(c,s,seed){
 const values=prizes[s.n-1],center=240
 c.fillStyle=grad(c,0,0,0,480,'#12111f','#302749','#12111f')
 c.fillRect(0,0,360,480)
 for(let i=Math.floor(s.rest)-2;i<=Math.floor(s.rest)+2;i++){
  const y=center+(i-s.rest)*258
  const level=i===0?values.indexOf(s.value):sample(hash(i+seed*479+122))
  const near=clamp01(1-Math.abs(center-y)/250)
  c.save();c.translate(0,y-228);c.globalAlpha=.35+.65*near
  card(c,level,values[level],180,.88+.17*near,s.landed&&i===0)
  c.restore()
 }
 for(const sign of [-1,1]){
  const y=center+240*sign
  c.fillStyle=grad(c,0,y,0,y-125*sign,'#12111fee','#12111f00')
  c.fillRect(0,Math.min(y,y-125*sign),360,125)
  c.save();c.translate(180-sign*121,center);c.scale(sign,1)
  shape(c,'M-13 -17L11 0L-13 17Z',s.landed?'#ffda67':'#c3a0ff')
  c.restore()
 }
}
function reel(c,s,t,seed){
 const values=prizes[s.n-1],hue=palettes[0][2],p=s.pulse
 backdrop(c,t,hue)
 // Positive x is right. When rest reaches zero, tile zero is exactly centered.
 const left=Math.floor(s.rest)-3
 for(let i=left;i<=left+6;i++){
  const x=450+191*(i-s.rest)
  const distance=Math.abs(x-450),near=clamp01(1-distance/191)
  const h=hash(i+seed*479+122)
  const level=i===0?values.indexOf(s.value):sample(h)
  const focus=i===0&&s.landed
  const size=.93+near*.07+(focus?.07*Math.sin(p*pi)+.04*p:0)
  c.globalAlpha=1-(focus?0:.46*p)
  card(c,level,values[level],x,size,focus)
 }
 c.globalAlpha=1
 for(const sign of [-1,1]){
  const edge=450+450*sign
  c.fillStyle=grad(c,edge,0,edge-156*sign,0,'#121121ee','#12112100')
  c.fillRect(Math.min(edge,edge-156*sign),57,156,322)
 }
 const shade=s.landed?'#ffda67':'#e0cfff'
 for(const sign of [-1,1]){
  c.save();c.translate(450,228+sign*168);c.scale(1,-sign)
  glow(c,0,0,44,shade+'69')
  shape(c,'M-19 -9Q-25 -9 -20 -2L-4 18Q0 24 4 18L20 -2Q25 -9 19 -9Z',grad(c,0,-9,0,19,'#fff',shade),shade,2)
  c.restore()
 }
 sparkles(c,p,450,208,'#ffe074')
 if(s.landed) label(c,titles[values.indexOf(s.value)],450,439,36,'#ffe28a')
 else label(c,'Прокрутка  →',450,439,25,'#d3c9f3',600)
}
function arc(c,x,y,r,from,to,color,width){
 c.beginPath();c.arc(x,y,r,from-pi/2,to-pi/2)
 c.strokeStyle=color;c.lineWidth=width;c.stroke()
}
function wheel(c,s,t,still){
 const {n,win,span,pulse,landed}=s
 const angle=still?0:s.angle,accent=!landed?'#b8a4ff':win?'#59f2c0':'#ff829c'
 backdrop(c,t,'#6754cc')
 const green='#55f1ba'
 for(const j of [-1,1]){
  c.save();c.translate(450+j*311,213);c.scale(-j,1)
  for(let i=0;i<3;i++){
   c.globalAlpha=.5+.3*Math.sin(t*23-i*1.7)
   c.translate(25,0)
   shape(c,'M-46 -34L-24 0L-46 34H-60L-39 0L-60 -34Z',accent)
  }
  c.restore()
 }
 c.save();c.translate(450,213)
 circ(c,0,6,191,'#372165')
 circ(c,0,0,190,grad(c,-190,-190,190,190,'#563c96','#fff','#815bf2','#392066','#ccaaff','#8052d4'))
 circ(c,0,0,183,'#101025','#554782',2)
 for(let i=0;i<80;i++){
  c.save();c.rotate(i*tau/80)
  box(c,-1.7,-177,3.4,i%5?7:13,2,i%5?'#5e537e':'#c6bbfb')
  c.restore()
 }
 circ(c,0,0,139,null,'#403969',32)
 arc(c,0,0,139,0,span,green,32)
 arc(c,0,0,151,0,span,'#b3ffde',3)
 for(let j of [0,span]){
  c.save();c.rotate(j);box(c,-2,-158,4,38,1,'#1c1738');c.restore()
 }
 if(!still&&!landed){
  for(let i=1;i<=27;i++){
   const prev=trajectory('upgrade-'+n+'-'+Number(win),Math.max(0,t-i*.0014),s.seed,s.calm,span/tau).angle
   if(angle-prev>.001)arc(c,0,0,139,prev,angle,'#ffffff0d',15)
  }
 }
 glow(c,0,0,122,accent+'52')
 circ(c,0,0,109,grad(c,-70,-90,78,130,'#7662a9','#261c44','#121023'),accent+'61',2)
 label(c,'×'+n,0,-17,Math.min(77,290/(1+String(n).length)),'#ffffff',820)
 label(c,(100*span/tau<.01?'<0,01':+(100*span/tau).toFixed(2))+'%',0,45,28,'#c7bfdf',550)
 c.save();c.rotate(angle)
 glow(c,0,-151,48,'#ffec8891')
 shape(c,'M-20 -186Q-22 -193 -15 -193H15Q22 -193 20 -186L5 -132Q0 -119 -5 -132Z',
  grad(c,0,-190,0,-125,'#fffce7','#ffcf4d','#ffac30'),'#362044',4)
 circ(c,0,-179,5,'#934b18')
 c.restore();c.restore()
 if(landed&&win)sparkles(c,pulse,450,203,green)
 label(c,landed?(win?'Успех!':'Неудача'):'Зелёный сектор — выигрыш',450,442,landed?37:27,landed?accent:green,650)
}
const bins=[4,1,0,1,4],sectors=[0,2,0,1,0,4,0,2,0,1]
const hues=['#393459','#33659c','#078477','#8946da','#c77718']
function orb(c,x,y,r,gold=false){
 const m=c.createRadialGradient(x-.32*r,y-.5*r,r*.055,x,y,r)
 const colors=gold?['#ffffff','#fff69c','#ffbe00','#b54304','#ffce50']:['#ffffff','#caf3ff','#4aa0ed','#292084','#baf7ff']
 colors.forEach((v,i)=>m.addColorStop([0,.2,.55,.83,1][i],v))
 circ(c,x,y,r,m)
 circ(c,x-r*.28,y-r*.46,r*.14,'#fff')
}
function metal(c,r){
 return grad(c,-r,-r,r,r,'#69411e','#ffe185','#fff9c8','#cf731d','#874013','#ffdb70','#fff6ad','#b7550c')
}
function plinko(c,n,k,still){
 const landed=k>=1
 backdrop(c,k,'#086b9e')
 for(let dir of [-1,1]){
  c.save();c.translate(450,0);c.scale(dir,1)
  shape(c,'M95 38L368 312L368 405',null,'#0a0c1f',27)
  shape(c,'M95 38L368 312L368 405',null,grad(c,0,0,0,405,'#255795','#8bebff','#293783'),17)
  shape(c,'M95 38L368 312L368 405',null,'#c7fcff',3)
  for(let j=0;j<6;j++)orb(c,97+j*53,40+j*53,6)
  c.restore()
 }
 for(let j=0;j<4;j++)for(let i=0;i<=j;i++){
  const x=450+130*(i-j/2),y=98+69*j
  glow(c,x,y,23,'#62deff70')
  circ(c,x,y+7,13,'#0c102a')
  orb(c,x,y,11)
 }
 let x=450,y=30,tick=0
 if(k<.13)y+=41*(k/.13)**2
 else{
  y=71
  for(let j=0;j<4;j++){
   let f=clamp01((k-.13-.19*j)/.19)
   x+=((n>>j)&1?65:-65)*f
   y+=69*f-170*f*(1-f)
   if(f>0)tick++
  }
  y+=clamp01((k-.89)/.11)**2*27
 }
 let slot=0
 for(let j=0;j<4;j++)slot+=(n>>j)&1
 bins.forEach((v,i)=>{
  const chosen=landed&&i===slot,xx=450+(i-2)*130
  if(chosen)glow(c,xx,392,112,'#ffe5749a')
  box(c,xx-60,362,120,67,13,'#090d21');box(c,xx-60,356,120,67,13,grad(c,xx,356,xx,423,hues[v],'#182142',hues[v]),chosen?'#ffeb89':'#8ba4d486',chosen?4:2)
  label(c,'×'+v,xx,396,32)
 })
 if(!landed){
  glow(c,x,y,40,'#ffb44d99')
  orb(c,x,y,16,true)
 }else{
  star(c,x,355,20,'#fff28d',5,.53)
 }
 label(c,landed?'Лунка '+(slot+1)+'  ·  ×'+bins[slot]:'ПЛИНКО',450,452,25,landed?'#ffe9a1':'#c3dfff')
 return {tick,win:bins[slot]>0}
}
function fortune(c,n,k,still,calm){
 backdrop(c,k,'#8738ba')
 const landed=k>=1,step=tau/10,rotation=(still?-.18:k*((calm?2:6)*tau-step*n))
 c.save();c.translate(450,226)
 glow(c,0,0,243,'#9361ffaa')
 circ(c,0,10,205,'#713919','#401830',7)
 circ(c,0,0,205,metal(c,205),'#ffdf84',2)
 circ(c,0,0,197,'#2c1633','#ab5218',4)
 circ(c,0,0,182,'#793e19','#ffe8a5',4)
 c.save();c.rotate(rotation)
 for(let i=0;i<10;i++){
  const v=sectors[i],z=new Path2D()
  z.moveTo(0,0);z.arc(0,0,180,-pi/2-step/2,-pi/2+step/2);z.closePath()
  shape(c,z,grad(c,0,-184,0,0,hues[v],v?'#512c87':'#201c3a'),'#221c44',3)
  label(c,'×'+v,0,-124,37)
  for(let a=-1;a<=1;a++)orb(c,190*Math.sin(a*.202),-190*Math.cos(a*.202),5,true)
  c.rotate(step)
 }
 c.restore()
 circ(c,0,4,62,'#1c1029');circ(c,0,0,60,metal(c,60),'#ffec99',2)
 circ(c,0,0,50,'#23103d','#a15a28',4);picture(c,11,0,0,86)
 shape(c,'M-23 -217H23L0 -164Z',metal(c,120),'#fff4ba',4);orb(c,0,-207,9,true)
 c.restore()
 for(let dir of [-1,1]){picture(c,dir<0?8:10,450+304*dir,213+13*Math.cos(k*10),129);star(c,450+342*dir,142,12)}
 label(c,landed?'Сектор ×'+sectors[n]:'КОЛЕСО',450,456,26,landed?'#ffeaaa':'#efe0ff')
 return {tick:Math.floor(rotation/step),win:sectors[n]>0}
}
// Orthographic ray tracer. Rotate the viewing rays into the rounded cube's
// local coordinate system, intersect its distance field and shade world normals.
let dieBuffer
function solidDie(c,X,Y,rot,k){
 const res=340,half=res/2,r=96
 if(!dieBuffer){
  const surface=document.createElement('canvas')
  surface.width=surface.height=res
  const ctx=surface.getContext('2d')
  dieBuffer={surface,ctx,img:ctx.createImageData(res,res)}
 }
 const {surface,ctx,img}=dieBuffer,rgba=img.data
 rgba.fill(0)
 const [ax,ay,az]=rot([1,0,0]),[bx,by,bz]=rot([0,1,0]),[cx,cy,cz]=rot([0,0,1])
 for(let row=0;row<res;row++){
  const y=(row-half)/r
  for(let col=0;col<res;col++){
   const x=(col-half)/r,d=2.57-y*y-x*x
   if(d<0)continue
   const x0=x*ax+y*ay,y0=x*bx+y*by,z0=x*cx+y*cy
   let z=Math.sqrt(d),u,v,w,a,b,h,length
   for(let it=0;it<18&&z>=-1.6;it++){
    u=x0+z*az;v=y0+z*bz;w=z0+z*cz
    a=Math.max(0,Math.abs(u)-.79);b=Math.max(0,Math.abs(v)-.79);h=Math.max(0,Math.abs(w)-.79)
    length=Math.sqrt(a*a+b*b+h*h)
    if(length<.211)break
    z-=length-.21
   }
   if(z< -1.6||length>.216)continue
   a*=Math.sign(u)/length;b*=Math.sign(v)/length;h*=Math.sign(w)/length
   const nx=a*ax+b*bx+h*cx,ny=a*ay+b*by+h*cy,nz=a*az+b*bz+h*cz
   const light=Math.max(0,.78*nz-.5*ny-.35*nx)
   const rim=(1-nz)**2
   const shine=140*Math.pow(Math.max(0,.84*nz-.47*ny-.28*nx),48)+90*Math.pow(Math.max(0,.6*nz+.8*nx),22)
   const i=(row*res+col)*4
   let red=90+155*light+shine+94*rim,green=72+171*light+shine+90*rim,blue=162+92*light+shine+100*rim
   let face=0,p,q
   if(Math.abs(h)>.999){face=h>0?1:6;p=u;q=v}
   else if(Math.abs(a)>.999){face=a>0?2:5;p=w;q=v}
   else if(Math.abs(b)>.999){face=b>0?3:4;p=u;q=w}
   if(face){
    let du=p,dv=q
    if(face>1){
     let side=Math.sign(p)
     du=p-.515*side;dv=q-.515*(face>3?Math.sign(q):side)
     if(!side)du=1
     if(face>3&&!q)dv=1
     if(face===6&&Math.abs(q)<.258)dv=q
     if(face%2&&p*p+q*q<du*du+dv*dv){du=p;dv=q}
    }
    const dist=Math.sqrt(du*du+dv*dv)/(face===1?.218:.167)
    if(dist<1.09){
     const shade=dist<.95?Math.max(0,.4+dv*3+du*1.6):Math.max(0,.4-dv*3-du*1.6)
     if(dist<.95){red=(face===1?202:17)+shade*38;green=14+shade*29;blue=(face===1?67:58)+shade*72}
     else{red*=shade+.45;green*=shade+.45;blue*=shade+.45}
    }
   }
   rgba[i]=red;rgba[i+1]=green;rgba[i+2]=blue;rgba[i+3]=255
  }
 }
 ctx.putImageData(img,0,0)
 c.drawImage(surface,X-half,Y-half)
}
function dice(c,n,k,still,calm){
 backdrop(c,k,'#6b4bd9')
 const end=[[0,0],[0,0],[0,-pi/2],[pi/2,0],[-pi/2,0],[0,pi/2],[0,pi]][n]
 const q=1-(1-k)**1.55
 const ax=-.48*(1-q)+q*(end[0]+tau*(calm?1:3))
 const ay=.62*(1-q)+q*(end[1]+tau*(calm?1:4))
 const az=.21*(1-q)+.13*Math.sin(q*tau)
 function rot([x,y,z]){
  const b=y*Math.cos(ax)-z*Math.sin(ax),a=z*Math.cos(ax)+y*Math.sin(ax)
  const d=x*Math.cos(ay)+a*Math.sin(ay),e=a*Math.cos(ay)-x*Math.sin(ay)
  const f=d*Math.cos(az)-b*Math.sin(az),g=d*Math.sin(az)+b*Math.cos(az)
  const v=g*Math.cos(-.17)-e*Math.sin(-.17),w=e*Math.cos(-.17)+g*Math.sin(-.17)
  return [f*Math.cos(.22)+w*Math.sin(.22),v,w*Math.cos(.22)-f*Math.sin(.22)]
 }
 const hop=(calm?16:65)*Math.abs(Math.sin(k*pi*3))*(1-k)
 const y=243-hop-20*Math.sin(k*pi)
 c.save();c.translate(450,355);c.scale(1,.17)
 circ(c,0,61,237,grad(c,-235,0,235,0,'#1b1038','#a08ae9','#4f2c99','#231541'))
 circ(c,0,0,238,'#3b2e68','#ccadff',5)
 circ(c,0,0,227,grad(c,0,-227,0,227,'#201535','#654399'),'#643aab',6)
 c.globalAlpha=1-hop/110;glow(c,0,0,201,'#070314ff');c.restore()
 solidDie(c,450,y,rot,k)
 for(let sign of [-1,1]){star(c,450+sign*247,132,15,'#ac92ff');star(c,450+sign*306,277,8,'#ebcbff')}
 label(c,k>=1?'Выпало  '+n:'КУБИК',450,442,29,'#eee8ff')
 return {tick:Math.floor(k*8)}
}
function arcade(c,kind,n,t,still,options){
 c.save();c.scale(c.canvas.width/900,c.canvas.height/480)
 const k=still?0:clamp01(t/stopTime)
 const result=kind==='plinko'?plinko(c,n,k,still):kind==='dice'?dice(c,n,k,still,options.calm):fortune(c,n,progress(k*stopTime),still,options.calm)
 if(k>=1&&result.win!==false)sparkles(c,(t-stopTime)/(1-stopTime),450,212,'#ffe79d')
 c.restore()
 return {kind,...result,landed:k>=1}
}

function frame(c,clip,t,still=false,options={}){
 const [game,result]=clip.split('-')
 if(['plinko','dice','wheel'].includes(game))return arcade(c,game,+result,t,still,options)

 if(clip.startsWith('duel-'))return duel(c,clip,t,still)
 const {seed=12,calm=false}=options
 const s=trajectory(clip,t,seed,calm,options.chance)
 c.save();c.scale(c.canvas.width/900,c.canvas.height/480)
 if(s.kind==='stars'&&options.vertical){c.scale(900/360,1);column(c,s,seed)}
 else if(s.kind==='stars')reel(c,s,t,seed)
 else wheel(c,{...s,seed,calm},t,still)
 c.restore()
 return s
}
function duel(c,clip,t,still){
 const win=clip==='duel-1'
 let k=Math.min(1,t/.8),e=1-Math.pow(1-k,3.8),end=Math.max(0,(t-.8)/.2),accent=still||k<1?'#af9bf9':win?'#62f2ce':'#ff829c'
 c.save();c.scale(c.canvas.width/800,c.canvas.height/320);c.fillStyle=grad(c,0,0,800,320,'#1d1842','#30225d','#19193c');c.fillRect(0,0,800,320)
 glow(c,400,150,300,'#8750ff61')
 for(let j=0;j<76;j++){
  let x=(j*137.55)%802,y=((j*171.4)+t*60)%320
  star(c,x,y,1.3+(j%8===0?4:0),'#ffffff44')
 }
 {
  let a=(win?10:11)*pi*e,scale=still?1:Math.cos(a),front=scale>0
  for(let j of [-1,1]){
   let x=400+j*(242-36*Math.sin(k*pi));glow(c,x,144,99,j<0?'#815cff88':'#0addc388')
   label(c,j<0?'ТЫ':'СОПЕРНИК',x,149,27,j<0?'#ccbaff':'#82f8dc')
  }
  c.save();c.translate(400,155-37*Math.sin(k*pi));c.scale(Math.max(.09,Math.abs(scale)),1)
  let f=grad(c,0,-82,0,82,'#fff9aa','#ffdb5b','#e48823')
  circ(c,0,6,82,'#bf6622');circ(c,0,0,82,f,'#fff7b4',4)
  circ(c,0,0,68,front?'#8052eb':'#009b88','#bc6c29',4)
  if(still)label(c,'VS',0,2,47);else picture(c,front?3:1,0,0,114)
  c.restore()
 }
 if(end>0&&!still){
  for(let j=0;j<32;j++){
   let a=j*2.4,r=80+end*(90+j%5*37)
   star(c,400+r*Math.cos(a),147+r*Math.sin(a)*.56+end*end*34,(1-end*.55)*(4+j%6),j%2?accent:'#fff9aa')
  }
 }
 const str=(!still&&k===1)?(win?'ТЫ ПОБЕДИЛ':'ПОБЕДИЛ СОПЕРНИК'):'ДУЭЛЬ  1 × 1'
 label(c,str,400,299,18,k===1&&!still?accent:'#e2daff')
 c.restore()
}
return {ready,prizes,weights,picture,icon,frame,gift,colors,names,cover,gem,trajectory,stopTime}
})()
