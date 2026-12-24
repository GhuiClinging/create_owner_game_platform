// 低分辨率画布上的云团由一组带回弹的圆瓣组成。
const canvas = document.querySelector('canvas'), ctx = canvas.getContext('2d')
const dusk = location.pathname.includes('/cloud2/')
const still = matchMedia('(prefers-reduced-motion: reduce)').matches
const sky = document.createElement('canvas'), bg = sky.getContext('2d')
const palette = dusk ? ['#827ee8','#ffabd0','#ffdbad','#cca4e9','#a17dd2','#795fb4','#ffe4e1'] :
  ['#5cacf8','#95deff','#ffefce','#90c8ed','#78abd9','#658ace','#f7ffff']
let w, h, pointer = null, x = 0, y = 0, vx = 0, vy = 0, squash = 0, spread = 0
let targetX = 0, targetY = 0, sparks = []
const round = Math.round
function rect(c, color, x,y,w,h) {
  c.fillStyle = color
  c.fillRect(round(x),round(y),round(w),round(h))
}
function oval(c,color,x,y,a,b) {
  for(let i=-Math.floor(b);i<=b;i++) {
    const half = round(a*Math.sqrt(1-i*i/(b*b)))
    rect(c,color,x-half,y+i,2*half+1,1)
  }
}
function star(c,cx,cy,r,color) {
  rect(c,color,cx-r,cy,2*r+1,1)
  rect(c,color,cx,cy-r,1,2*r+1)
  if(r>2) rect(c,color,cx-1,cy-1,3,3)
}
function resize() {
  if(!innerWidth || !innerHeight) return
  const unit = Math.max(1, Math.min(innerWidth/215,innerHeight/162))
  w = sky.width = canvas.width = round(innerWidth/unit)
  h = sky.height = canvas.height = round(innerHeight/unit)
  const gradient = bg.createLinearGradient(0,0,0,h*.89)
  ;[0,.57,1].forEach((p,i)=>gradient.addColorStop(p,palette[i]))
  rect(bg,gradient,0,0,w,h)
  let seed=27
  const rand=()=> (seed=seed*16807%2147483647)/2147483647
  const sunX=w*.8, sunY=h*.21
  for(const r of [32,23,16,13]) oval(bg,r===13?'#fff5bd':'#fff7ce30',sunX,sunY,r,r)
  for(let i=0;i<22;i++) {
    const X=rand()*w, Y=rand()*h*.62
    if(Math.abs(X-w/2)>68 || Y<h*.21) star(bg,X,Y,rand()*2,'#fff9edc0')
  }
  for(let i=0;i<18;i++) {
    const X=rand()*w, Y=rand()*h*.56+h*.08
    if(Math.abs(X-w/2)<85) continue
    rect(bg,'#ffffff7f',X-11,Y,30,1)
    for(let j=0;j<6;j++) rect(bg,'#ffffff66',X+rand()*16-8,Y-j-1,12-j,1)
  }
  // 前后两层积云和山谷
  for(let layer=0;layer<2;layer++){
    for(let X=-20;X<w+24;X+=7+rand()*13) {
      const r=8+rand()*15
      const Y=h*(.7+layer*.1+.1*Math.sin(Math.PI*X/w))
      oval(bg,layer?'#fff5e9':palette[6],X,Y,r*1.35,r)
      rect(bg,layer?'#fff5e9':palette[6],X-r,Y,r*2,h)
    }
  }
  for(let layer=0;layer<3;layer++) {
    for(let X=0;X<w;X++){
      const edge=Math.abs(2*X/w-1)
      const Y=h*(.91+.061*layer-.16*edge)+Math.sin(X/14+layer)*5+Math.cos(X/7+layer)*2
      rect(bg,palette[3+layer],X,Y,1,h)
      if(layer===2 && rand()<.22) {
        rect(bg,'#544c9d',X,Y-3,1,6)
        oval(bg,rand()>.5?'#ffafca':'#fff5aa',X,Y-4,1,1)
      }
    }
  }
}
function point(e) {
  return [e.clientX*w/innerWidth-w/2,e.clientY*h/innerHeight-h/2]
}
function release(e) {
  if(e.pointerId!=null && e.pointerId!==pointer) return
  pointer=null
  targetX=targetY=0
  canvas.dataset.state='return'
}
canvas.onpointerdown=e=>{
  const [a,b]=point(e)
  if(pointer!==null || Math.hypot((a-x)/62,(b-y)/43)>1) return
  canvas.setPointerCapture(e.pointerId)
  pointer=e.pointerId
  targetX=a*.36
  targetY=b*.36+4
  canvas.dataset.state='press'
}
canvas.onpointermove=e=>{
  if(e.pointerId!==pointer) return
  if(e.clientX<=0 || e.clientX>=innerWidth || e.clientY<=0 || e.clientY>=innerHeight) return release(e)
  const [a,b]=point(e)
  targetX=a*.62
  targetY=b*.62
  canvas.dataset.state='drag'
  if(sparks.length<50) sparks.push([a,b,24])
}
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=window.onblur=release
canvas.onpointerleave=release
window.addEventListener('message',e=>{
  if(e.source===parent && e.data==='leave-stage') release(e)
})
document.addEventListener('visibilitychange', release)
const lobes=[[-36,5,18],[-21,-6,21],[0,-15,25],[23,-7,20],[37,6,18],[19,14,18],[-16,14,18],[0,12,22]]
function draw(t) {
  if(!w || !h) { requestAnimationFrame(draw); return }
  const pressed=pointer!==null
  vx=(vx+(targetX-x)*.15)*(pressed?.62:.79)
  vy=(vy+(targetY-y)*.15)*(pressed?.62:.79)
  x+=vx; y+=vy
  squash+=((pressed?1:0)-squash)*.2
  spread+=((pressed?Math.min(1,Math.hypot(targetX,targetY)/38):0)-spread)*.16
  if(!pressed && Math.abs(x)+Math.abs(y)+squash+spread<.03) canvas.dataset.state='idle'
  ctx.drawImage(sky,0,0)
  ctx.save()
  ctx.translate(round(w/2+x),round(h/2+y+(still?0:Math.sin(t/880)*1.8)))
  const k=1-.24*squash
  for(const [dx,dy,r] of sparks) star(ctx,dx-x,dy-y,r/8,'#fff6b4')
  sparks=sparks.filter(p=>--p[2]>0)
  for(const [i,j] of [[-65,-16],[62,17],[-49,35],[47,-33]])
    star(ctx,i,j,still?3:3+Math.sin(t/310+i),'#fff8b1')
  for(const [offset,extra,col] of [[2,2,'#6a69bd'],[2,1,'#afa6ef'],[0,0,'#d5d4ff'],[-4,-1,'#fffaff']]) {
    lobes.forEach(([a,b,r],i)=>{
      oval(ctx,col,a*(1+squash*.1+spread*.63),b*k+offset+Math.sin(i*3)*spread*13,
           (r+extra)*(1-spread*.31), (r+extra)*k*(1-spread*.18))
    })
  }
  for(const side of [-1,1]){
    oval(ctx,'#ffadbf',side*20,9*k,6,3)
    if(pressed || (!still && t%4200<125)){
      rect(ctx,'#463c79',side*13-3,4*k,7,2)
      rect(ctx,'#463c79',side*13-1,4*k-2,3,2)
    } else {
      oval(ctx,'#403569',side*13,3,3,5)
      rect(ctx,'white',side*13-1,0,2,2)
    }
  }
  rect(ctx,'#403569',-3,10*k,7,2)
  for(const side of [-1,1]) rect(ctx,'#403569',side*4-1,8*k,2,3)
  ctx.restore()
  requestAnimationFrame(draw)
}
window.onresize=resize
resize()
requestAnimationFrame(draw)
