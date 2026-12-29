let seed=9;function rand(){seed=seed*16807%2147483647;return seed/2147483647}
const alpha=(col,a)=>col+Math.round(255*Math.max(0,Math.min(1,a))).toString(16).padStart(2,'0')
function glow(c,x,y,r,col,op){const g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,alpha(col,op));g.addColorStop(.42,alpha(col,op*.45));g.addColorStop(1,col+'00');c.fillStyle=g;c.fillRect(x-r,y-r,r*2,r*2)}
function line(c,points,color,width=1){c.lineWidth=width;c.strokeStyle=color;c.beginPath();for(const [x,y] of points)c.lineTo(x,y);c.stroke()}
function star(c,x,y,s,col){glow(c,x,y,s*5,col,.48);c.fillStyle='#fffffa';c.beginPath();c.arc(x,y,s*.42,0,circle);c.fill();line(c,[[x-s,y],[x+s,y]],col,.6);line(c,[[x,y-s*1.4],[x,y+s*1.4]],col,.6)}
function bg(n,k){
 seed=43;const [a,b,d]=colors[k],c=$('#cosmos').getContext('2d');c.setTransform(1.5,0,0,1.5,0,0);c.fillStyle=d;c.fillRect(0,0,1600,1000)
 glow(c,805,412,550,b,.066);glow(c,800,406,310,a,.049)
 for(let i=0;i<350;i++){const x=350+rand()*900,y=530-(x-500)*.27+(rand()-.5)*200;glow(c,x,y,6+rand()*100,i%5?b:a,.010*rand())}
 for(let i=0;i<3100;i++){
  let x=rand()*1600,y=rand()*1000,z=rand(),inCore=x>380&&x<1220
  let f=(inCore?1:.28)
  if(z>.997&&f>.44)star(c,x,y,2*rand()+.5,i%2?a:b)
  else{c.fillStyle=alpha(i%4===0?a:'#ecf6ff',f*rand()*.47);c.fillRect(x,y,.28+z*z,.28+z*z)}
 }
  c.save(); c.translate(800,n===1?754:703); c.scale(1,.029);glow(c,0,0,220,a,.105);c.restore()
 const l=$('#rings').getContext('2d');l.setTransform(1.5,0,0,1.5,0,0);l.clearRect(0,0,1600,1000)
 if(n===3)return
 l.save();l.translate(800,n===1?428:408)
 if(n!==2){l.globalCompositeOperation="lighter";glow(l,0,0,147,a,.115);glow(l,0,0,47,a,.31);glow(l,0,0,13,a,.88);l.save();l.scale(1,.019);glow(l,0,0,183,a,.78);l.restore();star(l,0,0,7,a);l.restore();return}const size=299
 for(let i=0;i<360;i++){
   if(n!==2&&i%5!==0)continue;let r=i*pi/180,s=Math.sin(r),d=Math.cos(r),h=i%15===0?8:i%5===0?4:1.8
   line(l,[[d*size,s*size],[d*(size+h),s*(size+h)]],alpha(b,i%15===0?.3:.11),i%15===0?1.3:.7)
 }
 for(let j=0;j<4;j++){
   l.beginPath();l.arc(0,0,size-6-j*7,j*pi/2+.2,j*pi/2+1.38);l.strokeStyle=alpha(b,.11);l.lineWidth=.8;l.stroke()
 }
 for(const sx of [-1,1])for(const sy of [-1,1]){
   let x=sx*350,y=sy*240
   line(l,[[x-6,y],[x+6,y]],a+'4d');line(l,[[x,y-6],[x,y+6]],a+'9a')
 }
 if(n===2){l.beginPath();l.ellipse(0,0,370,132,-.42,0,circle);l.strokeStyle=a+'44';l.lineWidth=1;l.stroke()}
 l.restore()
}
