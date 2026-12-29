function assetPanel({button,node,notify,pending,kinds}){
  document.querySelector('[data-view=library]').hidden=false
  const dialog=el('assetDialog'),info=el('assetInfo'),clip=el('clipForm'),wave=el('assetWave')
  const msg=el('assetMessage'), f=clip.elements, meta=info.elements
  let kind='music',offset=0,sequence=0,version=0,url,row,player,anchor,watch
  const selected=new Map(),boxes=new Map(),previews=new Set()
  const all=el('selectAssets'),confirm=el('deleteDialog'),submit=el('confirmDelete'),cancel=el('cancelDelete')
  const locationOf=a=>a.backend==='oss'?'阿里云 OSS':'本地磁盘'
  const code=a=>'#'+(a.fingerprint||(a.sha||a.id).slice(0,10))
  const bytes=n=>n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KiB':(n/1048576).toFixed(1)+' MiB'
  function syncSelection(){
    let count=0
    for(const [key,input] of boxes){
      input.checked=selected.has(key)
      if(input.checked)count++
    }
    all.disabled=!boxes.size
    all.checked=!!count&&count===boxes.size
    all.indeterminate=!!count&&!all.checked
    el('batchAssets').hidden=!selected.size
    el('assetSelected').textContent='已选 '+selected.size+' 项'
  }
  all.onchange=()=>{
    for(const input of boxes.values()){
      if(all.checked)selected.set(input.asset.id,input.asset)
      else selected.delete(input.asset.id)
    }
    syncSelection()
  }
  el('clearAssets').onclick=()=>{selected.clear();syncSelection()}
  const observer=new IntersectionObserver(async entries=>{
    for(const {target,isIntersecting} of entries){
      if(!isIntersecting||!target.isConnected)continue
      observer.unobserve(target)
      try{
        const blob=await request('/api/assets/'+target.dataset.asset+'/content')
        if(!target.isConnected)continue
        const image=node('img','')
        image.alt='素材预览'
        image.onerror=()=>{target.textContent='暂时无法预览'}
        image.src=URL.createObjectURL(blob)
        previews.add(image.src)
        target.replaceChildren(image)
      }catch{target.textContent='预览不可用'}
    }
  })
  for(const [value,title] of Object.entries(kinds)){
    const tab=button(title,()=>{kind=value;search()})
    tab.dataset.kind=value
    el('assetKinds').append(tab)
  }
  const search=()=>{offset=0;selected.clear();refresh()}
  el('assetFilter').onsubmit=e=>{e.preventDefault();search()}
  el('prevAssets').onclick=()=>{offset-=20;refresh()}
  el('nextAssets').onclick=()=>{offset+=20;refresh()}
  async function refresh(){
    const key=++sequence
    for(const tab of el('assetKinds').children)tab.setAttribute('aria-pressed',String(tab.dataset.kind===kind))
    const count=el('assetCount')
    count.textContent='正在检索…'
    boxes.clear()
    syncSelection()
    observer.disconnect()
    for(const src of previews)URL.revokeObjectURL(src)
    previews.clear()
    el('assetList').replaceChildren()
    el('prevAssets').disabled=el('nextAssets').disabled=true
    try{
      const data=await request('/api/assets?'+new URLSearchParams({query:el('assetQuery').value,kind,offset}))
      if(key!==sequence)return
      if(!data.items.length&&offset>0){offset=Math.max(0,Math.ceil(data.total/20)-1)*20;return refresh()}
      count.textContent=data.total?'共 '+data.total+' 项 · 第 '+(1+offset/20)+' 页':'没有匹配的素材。可以调整筛选，或索引历史作品。'
      all.parentElement.hidden=el('deleteAsset').hidden=!data.canDelete
      if(!data.canDelete)count.textContent+=' · 等待本机服务重载后可删除'
      el('prevAssets').disabled=!offset
      el('nextAssets').disabled=offset+20>=data.total
      for(const a of data.items){
        const tile=node('div','','panel')
        const label=node('label',''),input=node('input','')
        input.type='checkbox'
        input.asset=a
        input.setAttribute('aria-label','选择 '+a.title+' '+code(a))
        if(data.canDelete)boxes.set(a.id,input)
        input.onchange=()=>{
          if(input.checked)selected.set(a.id,a)
          else selected.delete(a.id)
          syncSelection()
        }
        label.append(input)
        const card=button('',()=>open(a.id))
        const header=node('div','','line')
        header.append(node('b',a.ext.toUpperCase()+(a.duration?' · '+a.duration+' 秒':'')),node('small',locationOf(a)))
        card.append(header)
        if(a.kind==='image'&&a.size<=8*1024*1024){
          const preview=node('small','加载预览…','assetPreview')
          preview.dataset.asset=a.id
          card.append(preview)
          observer.observe(preview)
        }
        card.append(node('h3',a.title),node('small',code(a)+' · '+bytes(a.size),'assetCode'),
          node('small',a.tags||a.model),node('small','导入 '+a.uses+' 次 · '+new Date(a.created*1000).toLocaleDateString()+'　查看详情 →'))
        if(data.canDelete)tile.append(label)
        tile.append(card)
        el('assetList').append(tile)
      }
      syncSelection()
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
  let targets=[]
  function removePrompt(items){
    if(!items.length)return
    targets=items
    const cloud=items.filter(a=>a.backend==='oss').length
    el('deleteTitle').textContent='永久删除 '+items.length+' 项素材？'
    el('deleteStatus').textContent='本地磁盘 '+(items.length-cloud)+' 项 · 阿里云 OSS '+cloud+' 项'
    el('deleteList').replaceChildren(...items.map(a=>{
      const entry=node('div',a.title)
      entry.append(node('small',[code(a),bytes(a.size),locationOf(a)].join(' · ')))
      return entry
    }))
    submit.hidden=false
    cancel.textContent='取消'
    confirm.showModal()
  }
  el('deleteAssets').onclick=()=>removePrompt([...selected.values()])
  el('deleteAsset').onclick=()=>removePrompt([row])
  cancel.onclick=()=>confirm.close()
  confirm.oncancel=e=>{if(submit.disabled)e.preventDefault()}
  submit.onclick=async()=>{
    if(submit.disabled||!targets.length)return
    cancel.disabled=submit.disabled=true
    const done=pending(submit,'删除中')
    const removed=new Set(),failures=new Map()
    try{
      for(let i=0;i<targets.length;i+=100){
        const items=targets.slice(i,i+100).map(({id,revision})=>({id,revision}))
        const result=await request('/api/assets/delete',JSON.stringify({items,confirmed:true}))
        for(const id of result.deleted)removed.add(id)
        for(const item of result.failed)failures.set(item.id,item.reason)
        for(const {id} of items)if(!removed.has(id)&&!failures.has(id))failures.set(id,'未收到删除回执，请刷新核对')
      }
    }catch(e){
      for(const a of targets)if(!removed.has(a.id)&&!failures.has(a.id))failures.set(a.id,e.message)
    }finally{
      for(const a of targets)selected.delete(a.id)
      await refresh()
      cancel.disabled=submit.disabled=false
      done()
    }
    if(failures.size){
      el('deleteTitle').textContent='已删除 '+removed.size+' 项，另有 '+failures.size+' 项未确认'
      el('deleteList').replaceChildren(...targets.filter(a=>failures.has(a.id)).map(a=>{
        const entry=node('div',a.title+' · '+code(a))
        entry.append(node('small',failures.get(a.id),'problem'))
        return entry
      }))
      el('deleteStatus').textContent='请核对失败项后重新选择。'
      cancel.textContent='关闭'
      submit.hidden=true
      return
    }
    confirm.close()
    if(dialog.open)dialog.close()
    notify('已删除 '+removed.size+' 项素材',el('library'))
  }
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
      setOptions(f.mix,new Option(choices.length?'不混音':'无匹配音轨',''),...choices)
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
      el('assetSource').textContent=[code(item),locationOf(item),item.model,item.ext.toUpperCase(),bytes(item.size),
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
        setOptions(f.mix,new Option('不混音',''))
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
      if(selected.has(row.id))selected.set(row.id,updated)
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
