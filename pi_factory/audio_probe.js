// 仅在隔离试玩首个视口采样页面输出，不请求录音权限。
(()=>{
  const rate=16000, mix=new Float32Array(15*rate), events=[], taps=new WeakMap()
  const now=()=>Math.round(performance.now())
  const log=(kind,extra={})=>{if(events.length<120)events.push({ms:now(),kind,...extra})}
  const connect=AudioNode.prototype.connect, disconnect=AudioNode.prototype.disconnect
  let active=false,end=0
  function tap(source,output=0){
    const ctx=source.context
    if(taps.has(source)||!(ctx instanceof AudioContext))return
    const meter=ctx.createScriptProcessor(1024,1,1)
    let cursor
    meter.onaudioprocess=e=>{
      if(!active)return
      const samples=e.inputBuffer.getChannelData(0)
      if(cursor===undefined||Math.abs(cursor-now()*16)>3200)cursor=Math.max(0,now()*16-Math.round(samples.length*rate/ctx.sampleRate))
      const size=Math.round(samples.length*rate/ctx.sampleRate)
      for(let i=0;i<size&&cursor<mix.length;i++)mix[cursor++]+=samples[Math.floor(i*ctx.sampleRate/rate)]||0
      end=Math.max(end,cursor)
    }
    connect.call(source,meter,output)
    connect.call(meter,ctx.destination)
    taps.set(source,meter)
    active=true
  }
  AudioNode.prototype.connect=function(target,...args){
    const result=connect.call(this,target,...args)
    if(target===this.context.destination)try{tap(this,args[0])}catch{}
    return result
  }
  AudioNode.prototype.disconnect=function(...args){
    const result=disconnect.apply(this,args)
    if(!args.length||args[0]===this.context.destination||typeof args[0]==='number'){
      const meter=taps.get(this)
      if(meter){
        try{disconnect.call(this,meter)}catch{}
        meter.disconnect()
        meter.onaudioprocess=null
        taps.delete(this)
      }
    }
    return result
  }
  const start=AudioScheduledSourceNode.prototype.start
  AudioScheduledSourceNode.prototype.start=function(...args){
    const value=start.apply(this,args)
    log('start',{delay:Math.round(1000*Math.max(0,(args[0]||0)-this.context.currentTime)),loop:!!this.loop})
    return value
  }
  for(const cls of [AudioBufferSourceNode,OscillatorNode]){
    if(!Object.hasOwn(cls.prototype,'start'))continue
    const begin=cls.prototype.start
    cls.prototype.start=function(...args){
      const value=begin.apply(this,args)
      log('start',{delay:Math.round(1000*Math.max(0,(args[0]||0)-this.context.currentTime)),loop:!!this.loop})
      return value
    }
  }
  const play=HTMLMediaElement.prototype.play, observed=new WeakSet()
  let monitor
  HTMLMediaElement.prototype.play=function(...args){
    if(!observed.has(this)){
      observed.add(this)
      this.addEventListener('error',()=>log('decodeError',{code:this.error?.code}))
      for(const event of ['playing','pause','ended','volumechange'])this.addEventListener(event,()=>{
        log(event,{loop:this.loop,muted:this.muted,volume:this.volume})
      })
      this.addEventListener('playing',()=>{
        try{
          const stream=this.captureStream()
          if(!stream.getAudioTracks().length)return
          monitor??=new AudioContext()
          const input=monitor.createMediaStreamSource(stream),volume=monitor.createGain()
          const update=()=>{volume.gain.value=this.muted?0:this.volume}
          update()
          this.addEventListener('volumechange',update)
          connect.call(input,volume)
          tap(volume)
          this.addEventListener('pause',()=>{input.disconnect();volume.disconnect();this.removeEventListener('volumechange',update)},{once:true})
        }catch{}
      })
    }
    return play.apply(this,args)
  }
  Object.defineProperty(window,'__studioAudio',{value:()=>{
    const length=Math.min(mix.length,end)
    const bytes=new Uint8Array(length*2), view=new DataView(bytes.buffer)
    for(let i=0;i<length;i++)view.setInt16(i*2,Math.max(-32768,Math.min(32767,Math.round(mix[i]*32768))),true)
    let binary=''
    for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192))
    return {ms:now(),events,pcm:btoa(binary)}
  }})
})()
