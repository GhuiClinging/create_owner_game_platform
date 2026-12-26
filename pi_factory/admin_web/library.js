function assetPanel({button,node,notify,pending,kinds}){
  document.querySelector('[data-view=library]').hidden=false
  const dialog=el('assetDialog'),info=el('assetInfo'),clip=el('clipForm'),wave=el('assetWave')
  const msg=el('assetMessage'), f=clip.elements, meta=info.elements
  let kind='music',offset=0,sequence=0,version=0,url,row,player,anchor,watch
  for(const [value,title] of Object.entries(kinds)){
    const tab=button(title,()=>{kind=value;offset=0;refresh()})
    tab.dataset.kind=value
    el('assetKinds').append(tab)
  }
  const search=()=>{offset=0;refresh()}
  el('assetFilter').onsubmit=e=>{e.preventDefault();search()}
  el('prevAssets').onclick=()=>{offset-=20;refresh()}
  el('nextAssets').onclick=()=>{offset+=20;refresh()}
  async function refresh(){
    const key=++sequence
    for(const tab of el('assetKinds').children)tab.setAttribute('aria-pressed',String(tab.dataset.kind===kind))
    const count=el('assetCount')
    count.textContent='正在检索…'
    el('assetList').replaceChildren()
    el('prevAssets').disabled=el('nextAssets').disabled=true
    try{
      const data=await request('/api/assets?'+new URLSearchParams({query:el('assetQuery').value,kind,offset}))
      if(key!==sequence)return
      if(!data.items.length&&offset>0)return search()
      count.textContent=data.total?'共 '+data.total+' 项 · 第 '+(1+offset/20)+' 页':'没有匹配的素材。可以调整筛选，或索引历史作品。'
      el('prevAssets').disabled=!offset
      el('nextAssets').disabled=offset+20>=data.total
      for(const a of data.items){
        const card=button('',()=>open(a.id))
        card.className='panel'
        const header=node('div','','line')
        header.append(node('b',a.ext.toUpperCase()+(a.duration?' · '+a.duration+' 秒':'')),node('small',a.backend==='oss'?'阿里云 OSS':'本地磁盘'))
        card.append(header,node('h3',a.title),node('small',a.tags||a.model),node('small','导入 '+a.uses+' 次 · '+new Date(a.created*1000).toLocaleDateString()+'　查看详情 →'))
        el('assetList').append(card)
      }
    }catch(err){if(key===sequence)count.textContent=err.message}
  }
  async function action(control,label,fn){
    if(control.disabled)return
    control.disabled=true
    const done=pending(control,label)
    try{await fn()}catch(e){if(dialog.open)msg.textContent=e.message;else notify(e.message)}
    finally{control.disabled=false;done()}
  }
  el('scanHistory').onclick=e=>action(e.currentTarget,'索引中',async()=>{
    const data=await request('/api/assets/history','{}')
    notify('已核对 '+data.indexed+' 项，跳过 '+data.skipped+' 个异常项',el('library'))
    search()
  })
  const fields=[
    ['start','起点（秒）',0,300,0],['end','终点（秒）',.001,301,1],['gain','增益（dB）',-48,12,0],
    ['speed','播放速度（倍）',.5,2,1],['pitch','变调（半音）',-12,12,0],['loop','首尾交叉淡化（秒）',0,5,0],
    ['fade_in','淡入（秒）',0,30,0],['fade_out','淡出（秒）',0,30,0],
    ['offset','叠加延迟（秒）',0,300,0],['mix_gain','叠加增益（dB）',-48,6,-6]
  ]
  for(const [name,title,min,max,value] of fields){
    const label=node('label',title), input=document.createElement('input')
    Object.assign(input,{name,type:'number',min,max,step:'any',defaultValue:value,required:true})
    label.append(input)
    el('clipFields').append(label)
  }
  function draw(){
    const ctx=wave.getContext('2d'),{duration,wave:peaks}=row.metadata
    ctx.clearRect(0,0,960,112)
    ctx.fillStyle='#dedbff'
    ctx.fillRect(f.start.value*960/duration,0,(f.end.value-f.start.value)*960/duration,112)
    ctx.fillStyle='#6253df'
    peaks.forEach((v,i)=>ctx.fillRect(i*4,56-v*52,3,Math.max(1,v*104)))
  }
  function point(e){
    const r=wave.getBoundingClientRect()
    return +(Math.min(1,Math.max(0,(e.clientX-r.left)/r.width))*row.metadata.duration).toFixed(4)
  }
  wave.onpointerdown=e=>{anchor=point(e);wave.setPointerCapture(e.pointerId)}
  wave.onpointermove=e=>{
    if(!wave.hasPointerCapture(e.pointerId))return
    f.start.value=Math.min(anchor,point(e))
    f.end.value=Math.max(anchor,point(e))
    draw()
  }
  f.start.oninput=f.end.oninput=draw
  function stop(){
    cancelAnimationFrame(watch)
    if(player)player.pause()
    el('playRange').textContent='试听选区'
  }
  el('playRange').onclick=async()=>{
    if(!player.paused)return stop()
    const a=+f.start.value,b=+f.end.value
    if(a>=b)return msg.textContent='结束时间应晚于开始时间'
    const current=player
    current.currentTime=a
    try{await current.play()}catch{return msg.textContent='无法播放选区'}
    if(current!==player)return
    el('playRange').textContent='停止试听'
    function check(){
      if(current.currentTime>=b||current.ended){
        if(!el('loopRange').checked)return stop()
        current.currentTime=a
        if(current.paused)current.play().catch(stop)
      }
      if(current.paused)return stop()
      watch=requestAnimationFrame(check)
    }
    check()
  }
  function clear(){
    stop()
    if(url)URL.revokeObjectURL(url)
    url=player=null
    el('assetPlayer').replaceChildren()
    version++
  }
  dialog.onclose=clear
  el('closeAsset').onclick=()=>dialog.close()
  let lookup=0
  async function tracks(){
    const n=++lookup,key=version
    const choices=[]
    const query=encodeURIComponent(el('trackSearch').value)
    try{
      for(const type of ['music','effect']){
        const page=await request('/api/assets?kind='+type+'&query='+query)
        if(key!==version||n!==lookup)return
        for(const other of page.items)
          choices.push(new Option(other.title+' · '+other.duration+' 秒',other.id))
      }
      f.mix.replaceChildren(new Option(choices.length?'不混音':'无匹配音轨',''),...choices)
    }catch(e){if(key===version)msg.textContent=e.message}
  }
  el('trackSearch').oninput=tracks
  el('trackSearch').onkeydown=e=>{if(e.key==='Enter')e.preventDefault()}
  async function open(id,message=''){
    clear()
    const key=version
    msg.textContent='正在加载…'
    el('assetName').textContent='素材详情'
    el('assetSource').textContent=''
    info.hidden=el('assetEdit').hidden=true
    el('assetTimeline').replaceChildren()
    dialog.querySelectorAll('details').forEach(d=>d.open=false)
    if(!dialog.open)dialog.showModal()
    dialog.scrollTop=0
    try{
      const item=await request('/api/assets/'+id)
      if(key!==version)return
      row=item
      el('assetName').textContent=item.title
      const stats=item.metadata
      el('assetSource').textContent=[item.model,item.ext.toUpperCase(),(item.size/1024).toFixed(1)+' KiB',
        stats.width?stats.width+' × '+stats.height:'',stats.duration?stats.duration+' 秒 · 峰值 '+stats.peak+' dBFS · RMS '+stats.rms+' dBFS · 削波 '+(stats.clipping*100).toFixed(2)+'%':''].filter(Boolean).join('　')
      for(const name of ['title','tags','description'])meta[name].value=item[name]
      info.hidden=false
      const timeline=el('assetTimeline')
      if(item.object_key)timeline.append(node('small','OSS 对象路径　'+item.object_key))
      timeline.append(node('small','编号 '+id+' · 来源任务 '+item.task))
      for(const parent of item.parents)timeline.append(button('查看来源 '+parent.slice(0,10),()=>open(parent)))
      if(item.parents.length)timeline.append(node('small',JSON.stringify(item.params)))
      for(const a of [...item.history,...item.decisions].sort((a,b)=>b.created-a.created))
        timeline.append(node('small',new Date(a.created*1000).toLocaleString()+'　'+(a.action?a.action+' · 作品 '+a.project.slice(-8)+' · 任务 '+a.task:a.manager+' · '+(a.scope==='edit'?'修改信息':'历史范围变更'))))
      const blob=await request('/api/assets/'+id+'/content')
      if(key!==version)return
      url=URL.createObjectURL(blob)
      const media=node(item.kind==='image'?'img':item.kind==='video'?'video':'audio','')
      if(item.kind!=='resource')media.src=url
      else media.hidden=true
      media.controls=true
      const link=node('a','下载原文件')
      link.href=url
      link.download=item.title+'.'+item.ext
      el('assetPlayer').append(media,link)
      msg.textContent=message
      if(media.tagName!=='IMG')player=media
      if(stats.duration&&['music','effect'].includes(item.kind)){
        clip.reset()
        f.end.value=stats.duration
        f.title.value=item.title.slice(0,88)+' · 剪辑'
        el('assetEdit').hidden=false
        draw()
        f.mix.replaceChildren(new Option('不混音',''))
        await tracks()
      }
    }catch(err){if(key===version)msg.textContent=err.message}
  }
  info.onsubmit=e=>{
    e.preventDefault()
    action(e.submitter,'保存中',async()=>{
      const data=Object.fromEntries(new FormData(info))
      data.revision=row.revision
      const key=version
      const updated=await request('/api/assets/'+row.id+'/update',JSON.stringify(data))
      refresh()
      if(key===version)await open(updated.id,'保存成功')
    })
  }
  clip.onsubmit=e=>{
    e.preventDefault()
    action(e.submitter,'处理中',async()=>{
      const edit=Object.fromEntries(fields.map(([name])=>[name,f[name].valueAsNumber]))
      if(f.mix.value)edit.mix=f.mix.value
      const key=version
      const updated=await request('/api/assets/'+row.id+'/edit',JSON.stringify({title:f.title.value,edit}))
      refresh()
      if(key===version)await open(updated.id,'已另存，可试听新版本')
    })
  }
  return {refresh}
}
