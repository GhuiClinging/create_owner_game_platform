// 仅在隔离验收页采样。资源下载、绘制、启动播放各自留证。
(() => {
  const samples = new Map(), buffers = new WeakMap(), graphics = new Set()
  const record = (url, event) => {
    try {
      const source = new URL(url, location.href)
      if (source.origin !== location.origin || samples.size >= 600) return
      const path = decodeURIComponent(source.pathname.slice(1))
      if (path.length > 220) return
      const key = event + ':' + path
      if (!samples.has(key)) samples.set(key, {path, event})
    } catch {}
  }
  function visible(el) {
    if (!el?.isConnected) return false
    const r = el.getBoundingClientRect()
    if (!r.width || !r.height || r.right <= 0 || r.bottom <= 0 || r.left >= innerWidth || r.top >= innerHeight) return false
    for (let node=el; node; node=node.parentElement) {
      const s = getComputedStyle(node)
      if (s.visibility !== 'visible' || Number(s.opacity) === 0) return false
    }
    return true
  }
  const draw = CanvasRenderingContext2D.prototype.drawImage
  const drawn = new WeakSet()
  CanvasRenderingContext2D.prototype.drawImage = function(image,...args) {
    const result = draw.call(this,image,...args)
    if (image?.currentSrc && this.globalAlpha > 0 && !drawn.has(image) && visible(this.canvas)) {
      record(image.currentSrc,'draw')
      drawn.add(image)
    }
    return result
  }
  const play = HTMLMediaElement.prototype.play, seen = new WeakSet()
  function watch(el) {
    if (seen.has(el)) return
    seen.add(el)
    el.addEventListener('playing',()=>record(el.currentSrc,'play'))
  }
  HTMLMediaElement.prototype.play = function(...args) {
    watch(this)
    return play.apply(this,args)
  }
  document.addEventListener('playing',e=>record(e.target.currentSrc,'play'),true)
  const array = Response.prototype.arrayBuffer
  Response.prototype.arrayBuffer = async function(...args) {
    const data = await array.apply(this,args)
    buffers.set(data,this.url)
    return data
  }
  const decode = BaseAudioContext.prototype.decodeAudioData
  BaseAudioContext.prototype.decodeAudioData = function(data,...args) {
    const url = buffers.get(data)
    const result = decode.call(this,data,...args)
    if (url) result.then(buf=>buffers.set(buf,url),()=>{})
    return result
  }
  const begin = AudioBufferSourceNode.prototype.start
  AudioBufferSourceNode.prototype.start = function(...args) {
    const result = begin.apply(this,args)
    if (buffers.has(this.buffer)) record(buffers.get(this.buffer),'start')
    return result
  }
  // 仅给审查员标出需要看图的位置。动画、装饰叠层和滚动容器可能产生短暂遮挡。
  Object.defineProperty(window,'__studioLayout',{value:()=>{
    const notes=[]
    for(const el of document.querySelectorAll('button,[role="button"],input,select,a[href]')){
      if(notes.length>=8)break
      if(el.matches(':disabled,[aria-disabled=true]') || !visible(el))continue
      const r=el.getBoundingClientRect(), issues=[]
      const xs=[.15,.5,.85], hit=xs.some(x=>xs.some(y=>
        el.contains(document.elementFromPoint(r.left+r.width*x,r.top+r.height*y))))
      if(!hit)issues.push('取样点均不可命中')
      if(r.left < -1 || r.right > innerWidth+1 || r.top < -1 || r.bottom > innerHeight+1)issues.push('部分越界')
      const style=getComputedStyle(el)
      if((el.scrollWidth>el.clientWidth+2 && ['hidden','clip'].includes(style.overflowX)) ||
         (el.scrollHeight>el.clientHeight+2 && ['hidden','clip'].includes(style.overflowY)))issues.push('内容可能被裁切')
      if(matchMedia('(pointer:coarse)').matches && Math.min(r.width,r.height)<32)issues.push('触控区域偏小')
      if(issues.length)notes.push({control:(el.id||el.getAttribute('aria-label')||el.innerText||el.tagName).slice(0,40),
        rect:[r.x,r.y,r.width,r.height].map(Math.round),issues})
    }
    return notes
  }})
  Object.defineProperty(window,'__studioMedia',{value:()=>{
    for (const video of document.querySelectorAll('video')) {
      if (video.videoWidth && !video.paused && video.currentTime > 0 && visible(video))
        record(video.currentSrc,'video')
    }
    if ([...document.querySelectorAll('svg')].some(visible)) graphics.add('内嵌 SVG')
    if ([...document.querySelectorAll('canvas')].some(visible)) graphics.add('Canvas 画布')
    for (const img of document.images) {
      if (img.naturalWidth && visible(img)) record(img.currentSrc,'display')
    }
    for (const el of document.querySelectorAll('body,body *:not(svg *)')) {
      const bg = getComputedStyle(el).backgroundImage
      if (bg.includes('url(') && visible(el))
        for (const m of bg.matchAll(/url\("([^"]+)"\)/g)) record(m[1],'background')
    }
    return [...samples.values()]
  }})
  Object.defineProperty(window,'__studioGraphics',{value:()=>[...graphics]})
})()
