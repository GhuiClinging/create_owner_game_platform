'use strict'
let token=''
const el=id=>document.getElementById(id)
async function request(url,body){
  const res=await fetch(url,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body})
  if(res.status===401 && token){token='';location.reload();throw Error('登录已失效')}
  if(!res.ok){
    const info=await res.json().catch(()=>null)
    throw Error(info?.detail||'操作失败，请检查服务')
  }
  if(body&&(url.startsWith('/api/assets/')||url==='/api/storage'||['/api/admin','/api/skills','/api/accounts'].includes(url))&&res.headers.get('X-Storage-Verified')!=='1'){
    throw Error('服务未返回数据库核对结果，请重启创游并刷新核对')
  }
  if(url.endsWith('/content'))return res.blob()
  return url==='/console'?res.text():res.json()
}
async function enter(user){
  token=user.token
  el('login').reset()
  // 仅插入经认证的本机静态模板，账号与模型数据均走 textContent。
  document.body.innerHTML=await request('/console')
  consolePage(user)
}
const loginForm=el('login')
loginForm.hidden=true
request('/api/session/'+location.port,'{}').then(enter).catch(()=>{
  token=''
  loginForm.hidden=false
})
loginForm.onsubmit=async e=>{
  e.preventDefault()
  const login=e.currentTarget
  login.querySelector('button').disabled=true
  try{
    const user=await request('/api/login',JSON.stringify(Object.fromEntries(new FormData(login))))
    await enter(user)
  }catch(err){
    token=''
    if(el('notice'))el('notice').textContent=err.message
    login.querySelector('button').disabled=false
  }
}

// 原生 selectedcontent 自动跟随选中项，给长名称留出独立的省略区域。
function styleSelect(select){
  if(!CSS.supports('appearance','base-select')||!window.HTMLSelectedContentElement)return
  const trigger=document.createElement('button')
  trigger.type='button'
  trigger.append(document.createElement('selectedcontent'))
  select.prepend(trigger)
}
function setOptions(select,...options){
  select.replaceChildren(...options)
  styleSelect(select)
}
function consolePage(user){
document.querySelectorAll('select').forEach(styleSelect)
el('identity').textContent=user.username
el('logout').onclick=async()=>{try{await request('/api/logout','{}')}finally{location.reload()}}
const form=el('devForm')
const names=['max_tokens','command_seconds','test_seconds','build_seconds','parallel_projects']
const budgetSeconds=()=>Math.round(form.elements.max_minutes.valueAsNumber*60)
const stages={failed:'失败',ready:'可试玩',paused:'已暂停',stopped:'已停止',awaiting:'待确认',clarify:'待补充',superseded:'已改稿'}
const number=value=>value.toLocaleString('zh-CN')
const node=(tag,text,css='')=>{
  const n=document.createElement(tag)
  n.textContent=text
  n.className=css
  return n
}
let version, busy=false, uploadsSupported=false
let skillMaxMiB=1
let skillTitles=new Map()
const feedback=el('feedback')
let feedbackTimer
function dismiss(){
  clearTimeout(feedbackTimer)
  feedback.hidden=true
}
function notify(message,panel){
  dismiss()
  feedback.classList.toggle('error',!panel)
  feedback.querySelector('path').setAttribute('d',panel?'M5 12l4 4L19 6':'M6 6l12 12M6 18L18 6')
  feedback.querySelector('span').textContent=message
  feedback.hidden=false
  feedbackTimer=setTimeout(dismiss,panel?2000:4500)
  if(panel&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
    panel.animate([{opacity:.72},{opacity:1}],{duration:380,easing:'ease-out'})
  }
}
function pending(control,label){
  dismiss()
  const previous=control.textContent
  control.setAttribute('aria-busy','true')
  control.textContent=label
  return ()=>{
    control.removeAttribute('aria-busy')
    control.textContent=previous
  }
}
function button(label,handler){
  const b=node('button',label)
  b.type='button'
  b.onclick=handler
  return b
}

const nav=document.querySelectorAll('nav [data-view]')
const tabs=el('config').querySelectorAll('[data-pane]')
const drafts=new Set()
function markDirty(group,changed){
  if(changed)drafts.add(group)
  else drafts.delete(group)
  el('dirty').hidden=!drafts.size
}
const kinds={music:'音乐库',effect:'音效库',image:'图片库',video:'视频库',resource:'其他资源'}
const library=assetPanel({button,node,notify,pending,kinds})
const storage=user.owner?storagePanel({notify,pending,kinds,markDirty,drafts}):null
function show(view){
  if(view==='team'&&!user.owner)return
  if(view==='library')library.refresh()
  for(const item of nav){
    const selected=item.dataset.view===view
    el(item.dataset.view).hidden=!selected
    if(selected){
      item.setAttribute('aria-current','page')
      el('heading').textContent=item.textContent
    }else item.removeAttribute('aria-current')
  }
  if(view==='monitor')refresh()
}
function pane(id){
  if(id==='storage'&&!storage)return
  el('devActions').hidden=id==='storage'
  el('storageActions').hidden=id!=='storage'
  form.hidden=id==='storage'
  if(id==='storage')storage.open()
  for(const item of tabs){
    const current=item.dataset.pane===id
    item.setAttribute('aria-pressed',String(current))
    el(item.dataset.pane).hidden=!current
  }
  el('editor').scrollTop=0
}
for(const item of nav)item.onclick=()=>show(item.dataset.view)
for(const item of tabs)item.onclick=()=>pane(item.dataset.pane)
let overviewRuns=[],overviewScope=false
function openMonitor(stat){
  const tokens=stat==='tokens'
  const usage=tokens||stat==='images'||stat==='cost'
  if(tokens&&(!overviewRuns.some(r=>r.tokens)||overviewRuns.some(r=>r.tokens!==r.rows.flatMap(x=>x.agents||[]).reduce((n,a)=>n+a.tokens,0)))){
    tokenDistribution(overviewRuns)
    return
  }
  overviewScope=Boolean(stat)
  el('range').hidden=overviewScope
  el('expandRange').hidden=!overviewScope
  if(overviewScope)recent=overviewRuns
  else el('range').textContent='正在加载全部记录'
  lastRuns=undefined
  resetFilters()
  if(!usage&&stat)el('filter').value=stat
  el('groupBy').value=tokens?'project':'model'
  monitorTab(usage)
  if(stat==='images'){
    el('roleFilter').value='图片生成'
    drawRuns()
  }
  show('monitor')
  el(usage?'agentsTab':'tasksTab').focus()
}
for(const card of document.querySelectorAll('[data-stat]'))card.onclick=()=>openMonitor(card.dataset.stat)
el('allRuns').onclick=()=>openMonitor()
el('expandRange').onclick=()=>{
  overviewScope=false
  el('expandRange').hidden=true
  el('range').hidden=false
  el('range').textContent='正在加载全部记录'
  refresh()
}
el('editSettings').onclick=()=>show('config')

function duration(seconds){
  seconds=Math.floor(seconds)
  const parts=[]
  if(seconds>=3600)parts.push(Math.floor(seconds/3600)+' 小时')
  if(seconds%3600>=60)parts.push(Math.floor(seconds%3600/60)+' 分')
  if(seconds%60||!parts.length)parts.push(seconds%60+' 秒')
  return parts.join(' ')
}
function hints(){
  const seconds=budgetSeconds()
  const minutes=form.elements.max_minutes
  minutes.setCustomValidity(!Number.isSafeInteger(seconds)||seconds<0||(seconds===0&&minutes.valueAsNumber>0)
    ?'请输入 0 或至少 1 秒对应的分钟数，例如 0.5 分钟。':'')
  el('hint_max_minutes').textContent=minutes.validity.valid?(seconds?duration(seconds):'不限时'):''
  for(const key of names){
    const input=form.elements[key]
    const value=input.valueAsNumber
    let text=''
    if(input.validity.valid){
      if(key==='parallel_projects')text='最多 '+value+' 个'
      else if(key==='max_tokens')text=value?number(value):'不限量'
      else text=value?duration(value):'不限时'
    }
    el('hint_'+key).textContent=text
  }
}

let recent=[],page=1,lastRuns
const pageSize=10
const state=r=>r.active?(r.reviewing?'监督中':'执行中'):stages[r.stage]||r.stage
const when=r=>new Date(r.updated*1000).toLocaleString('zh-CN',{hour12:false})
const failed=r=>!r.active&&['failed','执行中断'].includes(r.stage)
const badge=r=>node('span',state(r),'badge '+(r.active?'running':failed(r)?'failed':r.stage==='ready'?'ready':''))
function title(r){
  const cell=node('div','','title')
  const revision=/^[0-9a-f]{32}-(\d+)$/.exec(r.id)
  const info=[r.rows?r.rows.length+' 条执行记录':revision?'第 '+revision[1]+' 稿':'',r.model,r.thinking].filter(Boolean)
  cell.append(node('b',r.title),node('small',info.join(' · ')))
  return cell
}
// 任务与 Agent 共用作者、作品、稿件和状态。模型与角色只过滤 Agent 的分项。
const authorKey=r=>r.author||'unknown'
const projectKey=r=>r.project||r.id
const authorName=r=>r.author?'作者 '+r.author.slice(0,10):'未知作者'
function taskName(r){
  const revision=/^[0-9a-f]{32}-(\d+)$/.exec(r.id)
  return r.title+' · '+(revision?'第 '+revision[1]+' 稿 · ':'')+r.id.slice(0,8)
}
function shareBar(value,total){
  const bar=document.createElement('meter')
  bar.max=Math.max(1,total)
  bar.value=value
  bar.setAttribute('aria-label','Token 占比')
  return bar
}
// 旧记录只有任务累计量，不能据此推断每次模型调用发生的日期。
function tokenDistribution(runs){
  const total=runs.reduce((n,r)=>n+r.tokens,0)
  const group=el('tokenGroup')
  group.value='task'
  group.disabled=!total
  el('tokenTotal').textContent=number(total)+' Token'
  function draw(){
    const daily=group.value==='day'
    el('tokenHelp').textContent=!total?'暂无 Token 用量记录，收到模型用量回执后会在这里显示。':
      daily?'按执行记录最后更新日期归集累计用量，无法还原每天的实际消耗。':'最近 60 个任务中有用量缺少 Agent 明细，以下按任务累计值统计。'
    const groups=new Map()
    for(const r of daily?runs.flatMap(t=>t.rows):runs){
      if(!r.tokens)continue
      const key=daily?new Date(r.updated*1000).toLocaleDateString('zh-CN'):r.id
      if(!groups.has(key))groups.set(key,{label:daily?key:taskName(r),tokens:0})
      groups.get(key).tokens+=r.tokens
    }
    const rows=[...groups.values()]
    if(!daily)rows.sort((a,b)=>b.tokens-a.tokens)
    el('tokenRows').replaceChildren(...rows.map(({label,tokens})=>{
      const row=node('div','')
      const line=node('div','','line')
      line.append(node('span',label),node('b',number(tokens)))
      row.append(line,shareBar(tokens,total))
      return row
    }))
    el('tokenRows').scrollTop=0
  }
  group.onchange=draw
  draw()
  el('tokenDetail').showModal()
}
el('closeTokens').onclick=()=>el('tokenDetail').close()
function options(id,values){
  const select=el(id)
  const previous=select.value
  const entries=new Map(values)
  const key=JSON.stringify([...entries])
  if(select.optionsKey===key)return
  select.optionsKey=key
  setOptions(select,select.options[0],...Array.from(entries,([value,label])=>new Option(label,value)))
  select.value=entries.has(previous)?previous:''
}
function taskSelection(){
  options('authorFilter',recent.map(r=>[authorKey(r),authorName(r)]))
  const byAuthor=recent.filter(r=>!el('authorFilter').value||authorKey(r)===el('authorFilter').value)
  options('projectFilter',byAuthor.map(t=>[t.id,taskName(t)]))
  const byProject=byAuthor.filter(t=>!el('projectFilter').value||t.id===el('projectFilter').value)
  options('taskFilter',byProject.flatMap(t=>t.rows.map(r=>[r.id,taskName(r)])))
  const query=el('query').value.trim().toLowerCase()
  const filter=el('filter').value
  return byProject.filter(r=>{
    if(el('taskFilter').value&&!r.executions.includes(el('taskFilter').value))return false
    if(query&&![r.title,r.id,...r.rows.flatMap(x=>[x.id,x.title,x.model,...usageRows(x).map(a=>a.model)])].some(s=>s?.toLowerCase().includes(query)))return false
    if(filter==='failed')return failed(r)
    if(filter==='ready')return !r.active&&r.stage==='ready'
    return filter==='all'||r[filter]
  })
}

function monitorTab(agents){
  el('agentsTab').setAttribute('aria-pressed',String(agents))
  el('tasksTab').setAttribute('aria-pressed',String(!agents))
  el('taskView').hidden=agents
  el('agentView').hidden=!agents
  document.querySelector('.monitorBody').scrollTop=0
  drawRuns()
}
function resetFilters(){
  for(const id of ['query','authorFilter','projectFilter','taskFilter','modelFilter','roleFilter'])el(id).value=''
  el('filter').value='all'
  changePage(1)
}
el('tasksTab').onclick=()=>monitorTab(false)
el('agentsTab').onclick=()=>monitorTab(true)
el('clearFilters').onclick=resetFilters
for(const key of ['authorFilter','projectFilter','taskFilter','roleFilter','modelFilter','groupBy']){
  el(key).onchange=()=>changePage(1)
}

const parts=[['input','输入'],['output','输出'],['cacheRead','缓存读取'],['cacheWrite','缓存写入'],['other','未分类']]
function totals(rows){
  const sum={usd:0}
  const fields=['calls','failed','running','tools','messages','tokens','missing','seconds','knownCost','unknownCost','input','output','cacheRead','cacheWrite']
  fields.push('images','imageCalls','imageSeconds','imageTokens')
  for(const field of fields)sum[field]=0
  for(const row of rows){
    for(const field of fields)sum[field]+=row[field]||0
    sum.usd+=Number(row.usd)
  }
  sum.other=Math.max(0,sum.tokens-sum.input-sum.output-sum.cacheRead-sum.cacheWrite)
  return sum
}
function money(sum){
  if(!sum.knownCost)return '—'
  const amount=sum.usd>0&&sum.usd<0.000001?'< $0.000001':'$'+sum.usd.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:6})
  return amount+(sum.unknownCost?' *':'')
}
function agentTime(sum){
  if(!sum.calls)return '—'
  return sum.seconds<1?Math.round(sum.seconds*1000)+' 毫秒':duration(sum.seconds)
}
function composition(sum){
  const bar=el('tokenBar')
  bar.replaceChildren()
  el('legend').replaceChildren()
  el('tokenNote').textContent=sum.missing?'部分用量缺失':sum.tokens?'按模型回执统计':'暂无用量回执'
  let start=0
  const total=parts.reduce((n,[key])=>n+sum[key],0)
  for(const [key,label] of parts){
    if(key==='other'&&!sum.other)continue
    const width=total?sum[key]/total*100:0
    const box=document.createElementNS('http://www.w3.org/2000/svg','rect')
    box.setAttribute('class',key)
    box.setAttribute('x',start)
    box.setAttribute('width',width)
    box.setAttribute('height',1)
    bar.append(box)
    start+=width
    el('legend').append(node('span',label+' '+number(sum[key])+(total?' · '+width.toFixed(1)+'%':''),key))
  }
}
function drillDown(group,key){
  el(group+'Filter').value=key
  if(group==='author'){
    el('projectFilter').value=''
    el('taskFilter').value=''
  }
  if(group==='project')el('taskFilter').value=''
  const next={author:'project',project:'task',task:'model',model:'role',role:'task'}
  el('groupBy').value=next[group]
  changePage(1)
  document.querySelector('.monitorBody').scrollTop=0
}
function usageRows(r){
  return [...(r.agents||[]),...(r.imageUsage||[])]
}
function showImages(rows,onlyImages){
  const items=rows.filter(row=>row.imageCalls)
  el('imagePanel').hidden=!items.length&&!onlyImages
  el('tokenComposition').hidden=onlyImages
  if(el('imagePanel').hidden)return
  const sum=totals(items)
  el('imageSummary').textContent=items.length?
    '成功 '+sum.images+' 张 / '+sum.imageCalls+' 次请求 · '+money(sum):'当前范围暂无生图记录'
  const groups=new Map()
  for(const item of items){
    const label=item.model+' · '+(item.requested===item.size?item.size:item.requested+' → '+item.size)
    if(!groups.has(label))groups.set(label,[])
    groups.get(label).push(item)
  }
  el('imageRows').replaceChildren(...Array.from(groups,([label,list])=>{
    const s=totals(list)
    const entry=node('div','')
    entry.append(node('b',label),node('p',s.images+' 张 · 成功率 '+Math.round(100*s.images/s.imageCalls)+
      '% · '+s.imageSeconds.toFixed(1)+' 秒 · 生图 Token '+(s.imageTokens?number(s.imageTokens):'—')+' · '+money(s)))
    return entry
  }))
}
function failures(rows){
  const counts=new Map()
  for(const row of rows){
    if(!row.failed)continue
    let unknown=row.failed
    const record=(reason,n)=>{
      const key=row.role+' · '+reason
      counts.set(key,(counts.get(key)||0)+n)
    }
    for(const [reason,n] of Object.entries(row.failureReasons||{})){
      record(reason,n)
      unknown-=n
    }
    if(unknown>0)record('未记录详细原因',unknown)
  }
  return [...counts].map(([label,n])=>label+' × '+n).join(' / ')
}
function mediaSummary(entry){
  return Object.entries(entry.media).map(([name,text])=>name+' · '+text).join(' / ')
}
function drawAgents(tasks){
  const rows=tasks.flatMap(r=>usageRows(r).map(a=>({...a,author:authorKey(r),project:projectKey(r),task:r.id})))
  options('modelFilter',rows.map(a=>[a.model,a.model]))
  options('roleFilter',[...rows.map(a=>[a.role,a.role]),['图片生成','图片生成']])
  const filtered=rows.filter(a=>(!el('modelFilter').value||a.model===el('modelFilter').value)&&
    (!el('roleFilter').value||a.role===el('roleFilter').value))
  const sum=totals(filtered)
  const media=tasks.filter(r=>r.media)
  el('mediaPanel').hidden=!media.length||!el('projectFilter').value||!!el('roleFilter').value||!!el('modelFilter').value
  el('mediaRows').replaceChildren()
  if(!el('mediaPanel').hidden){
    for(const entry of media)el('mediaRows').append(node('p',taskName(entry)+' · '+mediaSummary(entry)))
  }
  const onlyImages=el('roleFilter').value==='图片生成'||(sum.imageCalls>0&&!sum.calls)
  showImages(filtered,onlyImages)
  const legacy=tasks.filter(r=>r.calls>(r.agents||[]).reduce((n,a)=>n+a.calls,0)||r.tokens>(r.agents||[]).reduce((n,a)=>n+a.tokens,0))
  el('coverage').textContent='覆盖 '+new Set(filtered.map(a=>a.project)).size+' 个任务'+
    (legacy.length?' · '+legacy.length+' 条执行记录有历史用量无法拆分，已排除该部分':'')
  el('agentCalls').textContent=number(sum.calls)
  el('agentStatus').textContent=sum.running+' 进行中 · '+sum.failed+' 未完成'
  el('agentTime').textContent=agentTime(sum)
  el('agentTokens').textContent=(!sum.tokens&&(sum.missing||legacy.length))?'—':number(sum.tokens)
  el('agentTools').textContent=number(sum.messages)+' 次模型回复 · '+number(sum.tools)+' 次工具'
  if(onlyImages){
    el('agentTokens').textContent='—'
    el('agentTools').textContent='生图单独统计'
  }
  el('agentCost').textContent=money(sum)
  el('costStatus').textContent=sum.unknownCost?'* 部分费用缺失':sum.knownCost?'基于已收回执':'暂无费用回执'
  composition(sum)
  const group=el('groupBy').value
  el('groupLabel').textContent=el('groupBy').selectedOptions[0].text.slice(1)+' · 点击下钻'
  const byKey=new Map()
  for(const row of filtered){
    if(!byKey.has(row[group]))byKey.set(row[group],[])
    byKey.get(row[group]).push(row)
  }
  const groups=Array.from(byKey,([key,items])=>({key,...totals(items)})).sort((a,b)=>b.tokens-a.tokens)
  el('groups').replaceChildren(...groups.map(g=>{
    const row=node('div','','usageRow')
    const label=['author','task','project'].includes(group)?
      Array.from(el(group+'Filter').options).find(o=>o.value===g.key)?.text:g.key
    const link=button(label,()=>drillDown(group,g.key))
    link.title=label
    const cell=node('div','')
    cell.append(link)
    if(g.failed)cell.append(node('small',failures(byKey.get(g.key))))
    if(g.calls)cell.append(shareBar(g.tokens,sum.tokens))
    if(g.imageCalls)cell.append(node('small','生图 '+g.images+' 张 / '+g.imageCalls+' 次'))
    row.append(cell,node('span',g.calls?g.calls+' / '+g.failed:'—'),node('span',agentTime(g)),
      node('span',!g.calls||g.missing&&!g.tokens?'—':number(g.tokens)),node('span',money(g)))
    return row
  }))
  if(!groups.length)el('groups').append(node('div',legacy.length?'所选任务没有可拆分的 Agent 用量。':'当前范围还没有 Agent 调用。','empty'))
}

function drawRuns(){
  const matches=taskSelection()
  const selected=el('taskFilter').value
  if(!el('agentView').hidden)drawAgents(matches.flatMap(t=>t.rows).filter(r=>!selected||selected===r.id))
  const pages=Math.max(1,Math.ceil(matches.length/pageSize))
  page=Math.min(pages,Math.max(1,page))
  el('matches').textContent='共 '+matches.length+' 条'
  el('pageNumber').textContent=page+' / '+pages
  el('prev').disabled=page===1
  el('next').disabled=page===pages
  const opened=new Set(Array.from(el('runs').querySelectorAll('details[open]'),d=>d.dataset.id))
  const records=matches.slice((page-1)*pageSize,page*pageSize)
  el('runs').replaceChildren(...records.map(r=>{
    const row=node('details','')
    row.dataset.id=r.id
    row.open=opened.has(r.id)
    const summary=node('summary','','columns')
    summary.append(title(r),badge(r),node('span',duration(r.seconds)),node('span',number(r.tokens)+(r.missing?'（回执缺失）':'')),node('time',when(r)))
    const detail=node('div','','detail')
    detail.append(node('b','累计推理 '+r.calls+' 次 · 工具 '+r.tools+' 次 · 修复 '+r.repairs+' 次'))
    for(const entry of r.rows){
      if(selected&&selected!==entry.id)continue
      if(entry.quiet)detail.append(node('p','超过 2 分钟没有新输出或步骤，任务仍在执行。'))
      detail.append(node('p',taskName(entry)+' · '+duration(entry.seconds)+' · '+number(entry.tokens)+' Token'),
        node('small',entry.history.map(h=>stages[h]||h).join(' → ')))
      const guides=counts=>Object.entries(counts).map(([k,n])=>(skillTitles.get(k)||k)+' × '+n).join('、')
      for(const [role,counts] of Object.entries(entry.skillLoads||{})){
        detail.append(node('p',role+' · 自动附加 Skill · '+guides(counts)))
      }
      if(entry.skills?.length){
        const reads=entry.skills.map(k=>(skillTitles.get(k)||k)+(entry.skillReads?.[k]?' × '+entry.skillReads[k]:'（次数未记录）'))
        detail.append(node('p','开发 · 主动读取 Skill · '+reads.join('、')))
      }
      if(!entry.skillLoads&&!entry.skillReads)detail.append(node('small','未记录自动附加的 Skill，无法据此判断是否使用。'))
      if(entry.visualTools)detail.append(node('small','最近一次画面开发可用渠道 · '+
        Object.entries(entry.visualTools).map(([name,models])=>name+' '+(models.join(' → ')||'未启用')).join(' / ')))
      if(entry.media)detail.append(node('p',mediaSummary(entry)))
      if(entry.techniques?.length)detail.append(node('small','成品试玩观察 · '+entry.techniques.join('、')))
      const failed=failures(entry.agents||[])
      if(failed)detail.append(node('p','未完成 · '+failed))
    }
    const usage=button('查看 Agent 用量 →',()=>{
      el('projectFilter').value=r.id
      el('modelFilter').value=el('roleFilter').value=''
      el('groupBy').value='model'
      monitorTab(true)
    })
    usage.className='link'
    detail.append(node('p',authorName(r)),usage)
    row.append(summary,detail)
    return row
  }))
  if(!records.length)el('runs').append(node('div',recent.length?'没有匹配的任务，请调整搜索或筛选条件。':'还没有任务记录。开始创作后，这里会显示各稿的执行进度。','empty'))
}
function changePage(index){
  page=index
  drawRuns()
  el('runList').scrollTop=0
}
el('prev').onclick=()=>changePage(page-1)
el('next').onclick=()=>changePage(page+1)
el('query').oninput=el('filter').onchange=()=>changePage(1)

function overview({runs:entries,tasks,settings,providers,skills,allRuns}){
  const byId=new Map(entries.map(r=>[r.id,r]))
  let records=tasks.map(t=>({...t,rows:t.executions.map(id=>byId.get(id))}))
  const runs=records.slice(0,60)
  overviewRuns=runs
  const provider=settings.model.split('/')[0]
  const pairs=[
    ['供应商',providers[provider]?.name||provider],
    ['主模型',settings.model.slice(provider.length+1)],
    ['备用模型',settings.fallbacks.length+' 个'],
    ['并行工程',settings.parallel_projects+' 个'],
    ['每稿时长',settings.max_seconds?duration(settings.max_seconds):'不限时'],
    ['Token 上限',settings.max_tokens?number(settings.max_tokens):'不限量'],
    ['独立验收',settings.independent_qa===undefined?'需重启':settings.independent_qa?'已开启':'已关闭'],
    ['只读监督',settings.supervisor?'已开启':'已关闭'],
    ['已启用 Skill',skills.filter(s=>s.custom?settings.enabled_uploads.includes(s.id):!settings.disabled_skills.includes(s.id)).length+' 项'],
  ]
  el('snapshot').replaceChildren(...pairs.flatMap(([key,value])=>[node('dt',key),node('dd',value)]))
  el('total').textContent=runs.length
  el('active').textContent=runs.filter(r=>r.active).length
  el('reviews').textContent=runs.filter(r=>r.reviewing).length
  el('tokens').textContent=number(runs.reduce((sum,r)=>sum+r.tokens,0))
  const usage=totals(runs.flatMap(t=>t.rows.flatMap(usageRows)))
  el('imageCount').textContent=number(usage.images)
  el('totalCost').textContent=money(usage)
  el('empty').hidden=runs.length>0
  el('latest').replaceChildren(...runs.slice(0,5).map(r=>{
    const row=node('div','','brief')
    row.append(title(r),badge(r),node('time',when(r)))
    return row
  }))
  // 概览只返回最近 60 条，不能用它清空监控页已选的历史作者和任务。
  if(overviewScope)records=runs
  else if(allRuns===false)return
  el('range').textContent=allRuns?'本库全部 '+records.length+' 条 · 每 3 秒刷新':allRuns===undefined?'旧服务仅返回最近 60 条，请重启创游':'正在加载全部记录'
  const snapshot=JSON.stringify(records)
  if(snapshot===lastRuns)return
  lastRuns=snapshot
  recent=records
  drawRuns()
}

async function accounts(change,control){
  const team=el('team')
  if(team.inert)return
  team.inert=true
  const done=change&&pending(control,'处理中')
  try{
    const users=await request('/api/accounts',change&&JSON.stringify(change))
    el('users').replaceChildren(...users.map(({username,enabled})=>{
      const row=node('div','','account')
      const reset=node('form','')
      const input=document.createElement('input')
      input.type='password'
      input.placeholder='新密码'
      input.setAttribute('aria-label',username+' 的新密码')
      input.autocomplete='new-password'
      input.required=true
      reset.append(input,node('button','重置密码'))
      reset.onsubmit=e=>{e.preventDefault();accounts({username,password:input.value,action:'reset'},reset.querySelector('button'));input.value=''}
      const toggle=button(enabled?'停用':'启用',e=>accounts({username,action:enabled?'disable':'enable'},e.currentTarget))
      row.append(node('b',username),node('span',enabled?'已启用':'已停用',enabled?'badge ready':'badge'),toggle,reset)
      return row
    }))
    if(!users.length)el('users').append(node('p','还没有普通管理员。','empty'))
    el('userState').textContent=''
    if(change){
      const labels={create:'管理员创建成功',reset:'密码重置成功',enable:'账号已启用',disable:'账号已停用'}
      notify(labels[change.action],el('users'))
    }
  }catch(err){
    el('userState').textContent=err.message
    if(change)notify(err.message)
  }finally{
    done?.()
    team.inert=false
  }
}
if(user.owner){
  document.querySelector('[data-view="team"]').hidden=false
  el('createUser').onsubmit=e=>{
    e.preventDefault()
    accounts({action:'create',...Object.fromEntries(new FormData(e.currentTarget))},e.currentTarget.querySelector('button'))
    e.currentTarget.reset()
  }
  accounts()
}
let chain=[],catalog={}
let providers={}
function modelMode(id){
  for(const b of form.querySelectorAll('[data-mode]')){
    const on=b.dataset.mode===id
    b.setAttribute('aria-pressed',String(on))
    el(b.dataset.mode).hidden=!on
  }
  el('mediaNote').hidden=!['pictures','videos'].includes(id)
  el('editor').scrollTop=0
}
for(const b of form.querySelectorAll('[data-mode]'))b.onclick=()=>modelMode(b.dataset.mode)
function mediaOptions(kind){
  const primary=el(kind+'Primary').value
  const fallback=el(kind+'Fallback')
  if(!primary||fallback.value===primary)fallback.value=''
  for(const opt of fallback.options)opt.disabled=!!primary&&opt.value===primary
  fallback.disabled=!primary
  el(kind==='image'?'imageMax':kind+'MaxSeconds').disabled=!primary
  if(kind==='music'){
    const clip=primary.endsWith('clip-preview')
    for(const opt of fallback.options){
      if(opt.value&&opt.value.endsWith('clip-preview')!==clip)opt.disabled=true
    }
    if(fallback.selectedOptions[0]?.disabled)fallback.value=''
    fallback.disabled=!primary||clip
    el('musicMaxSeconds').min=clip||!primary?'30':'45'
    el('musicHint').textContent=clip?'Clip 生成约 30 秒的短配乐，暂无同长度备用。':
      '长配乐按描述请求目标时长，导入上限可设 45–300 秒。限流或服务不可用时仅切换同类备用，收到音频后不重发。'
  }
}
el('localSfx').onchange=()=>{el('sfxMaxSeconds').disabled=el('localSfx').value!=='on'}
for(const kind of ['image','video','music'])el(kind+'Primary').onchange=()=>mediaOptions(kind)
function renderRoutes(data){
  const s=data.settings
  chain=[{model:s.model,thinking:s.thinking},...s.fallbacks]
  drawModels()
  modelMode(form.querySelector('[data-mode][aria-pressed=true]').dataset.mode)
  const primary=el('audioReview'),backup=el('audioFallback')
  backup.parentElement.hidden=!data.listeners
  if(data.listeners){
    for(const select of [primary,backup]){
      setOptions(select,select.options[0],...Object.entries(data.listeners).map(([id,title])=>new Option('OpenRouter · '+title,id)))
    }
    el('listenerState').textContent=(data.unavailableListeners||[]).map(id=>data.listeners[id]+' 当前地区不可用').join('，')
    backup.value=s.audio_review_fallback||''
  }
  primary.value=s.audio_review_model||''
  primary.onchange=()=>{
    if(!primary.value||backup.value===primary.value)backup.value=''
    backup.disabled=!primary.value
    for(const opt of backup.options)opt.disabled=!!opt.value&&opt.value===primary.value
  }
  primary.onchange()
  el('imageKey').textContent=providers.openrouter?.configured?'已配置 OPENROUTER_API_KEY，图片和视频共用此密钥。':'启用前请配置 OPENROUTER_API_KEY 并重启。'
  setOptions(el('imageMax'),...(data.imageResolutions||[]).map(v=>new Option(v,v)))
  el('imageMax').value=s.image_max_resolution||''
  el('videoMaxSeconds').value=s.video_max_seconds??''
  el('capacity').hidden=el('projectMiB').disabled=s.project_mib===undefined
  el('projectMiB').value=s.project_mib??''
  el('audioTab').hidden=!data.musicModels
  el('musicKey').textContent=providers.openrouter?.configured?'已配置 OPENROUTER_API_KEY。':'启用配乐前请配置 OPENROUTER_API_KEY 并重启。'
  el('musicMaxSeconds').value=s.music_max_seconds??''
  el('soundDesign').checked=!!s.sound_design
  el('localSfx').value=s.local_sfx?'on':'off'
  el('sfxMaxSeconds').value=s.sfx_max_seconds??''
  el('localSfx').onchange()
  for(const kind of ['image','video','music']){
    const catalog=data[kind+'Models']
    el(kind+'Config').hidden=!catalog
    if(!catalog)continue
    for(const [index,suffix] of ['Primary','Fallback'].entries()){
      const input=el(kind+suffix)
      setOptions(input,input.options[0],...Object.entries(catalog).map(([key,name])=>new Option(name,key)))
      input.value=s[kind+'_models'][index]||''
    }
    mediaOptions(kind)
  }
}
function drawModels(){
  el('models').replaceChildren(...chain.map((entry,index)=>{
    const row=node('div','','choice')
    const route=node('div','','route')
    const provider=node('select','')
    const selected=entry.provider||entry.model.split('/')[0]||'openrouter'
    const model=node('select','')
    const level=node('select','')
    const controls=node('div','','line')
    const label=index?'备用 '+index:'主模型'
    provider.setAttribute('aria-label',label+'供应商')
    for(const [id,p] of Object.entries(providers))provider.add(new Option(p.name,id))
    provider.value=selected
    provider.onchange=()=>{
      entry.provider=provider.value
      entry.model=''
      form.oninput()
      drawModels()
    }
    model.setAttribute('aria-label',label)
    level.setAttribute('aria-label',label+'推理强度')
    model.add(new Option(entry.model&&!catalog[entry.model]?'原模型已下架，请重新选择':'请选择模型',''))
    for(const id of Object.keys(catalog)){
      if(!id.startsWith(selected+'/'))continue
      const name=id.slice(selected.length+1)
      const opt=new Option(name==='deepseek-flash'?'DeepSeek V4.1 Flash · deepseek-flash':name,id)
      opt.disabled=chain.some(other=>other!==entry&&other.model===id)
      model.add(opt)
    }
    model.value=catalog[entry.model]?entry.model:''
    model.required=true
    level.required=true
    for(const value of catalog[entry.model]||[])level.add(new Option(value,value))
    level.value=entry.thinking
    model.onchange=()=>{
      entry.model=model.value
      const levels=catalog[entry.model]||[]
      entry.thinking=levels.includes(entry.thinking)?entry.thinking:levels[0]||'high'
      drawModels()
    }
    level.onchange=()=>entry.thinking=level.value
    const move=to=>{chain.splice(to,0,...chain.splice(index,1));form.oninput();drawModels()}
    const field=(title,select)=>{
      const name=node('label',title)
      styleSelect(select)
      name.append(select)
      return name
    }
    if(index>0)controls.append(button('上移',()=>move(index-1)))
    if(index+1<chain.length)controls.append(button('下移',()=>move(index+1)))
    if(chain.length>1)controls.append(button('移除',()=>{chain.splice(index,1);form.oninput();drawModels()}))
    route.append(field('供应商',provider),field('模型',model),field('推理强度',level))
    row.append(node('b',label),route,controls)
    const status=providers[selected]
    if(status&&!status.configured)row.append(node('small','未配置 '+status.variable+'，请填写 .env 后重启。','warning'))
    return row
  }))
  el('append').disabled=chain.length>=Object.keys(catalog).length||chain.some(entry=>!entry.model)
}
el('append').onclick=()=>{
  chain.push({model:'',thinking:'high'})
  form.oninput()
  drawModels()
  el('models').lastElementChild.querySelector('select').focus()
}
function skillOption(s,enabled){
  const card=node('div','','skill')
  const label=node('label','','toggle')
  const input=document.createElement('input')
  input.type='checkbox'
  input.checked=enabled
  input.value=s.id
  if(s.custom)input.dataset.custom='true'
  const text=node('span',s.title)
  text.append(node('small',s.group+' · '+s.origin))
  label.append(input,text)
  label.title=s.id
  if(s.source){
    text.append(node('small',[s.source,s.revision?.slice(0,8),s.license].filter(Boolean).join(' · ')))
    text.append(node('small',s.tools))
    label.title=[s.id,s.source,s.revision,s.license,s.tools].filter(Boolean).join('\n')
  }
  card.append(label)
  if(s.custom){
    const preview=button('预览',async()=>{
      try{
        const doc=await request('/api/skills/'+encodeURIComponent(s.id))
        el('previewTitle').textContent=doc.title
        el('previewBody').textContent=doc.body
        el('skillPreview').showModal()
      }catch(err){el('uploadState').textContent=err.message}
    })
    preview.className='link'
    card.append(preview)
  }
  return card
}
el('closePreview').onclick=()=>el('skillPreview').close()
el('skillPreview').onclose=()=>{el('previewBody').textContent=''}
el('uploadSkill').onclick=async()=>{
  dismiss()
  const file=el('skillFile').files[0]
  const status=el('uploadState')
  if(!file||!file.size||file.size>skillMaxMiB*1024*1024||!/[.](md|zip)$/i.test(file.name)){
    status.textContent='请选择非空的 .md 或 .zip 文件，大小不超过 '+skillMaxMiB+' MiB。'
    return
  }
  const title=el('skillTitle').value.trim()
  const controls=['skillFile','skillTitle','uploadSkill','save','reload']
  for(const id of controls)el(id).disabled=true
  const done=pending(el('uploadSkill'),'上传中')
  status.textContent='正在检查文件…'
  try{
    const content=await new Promise((resolve,reject)=>{
      const reader=new FileReader()
      reader.onerror=()=>reject(Error('文件读取失败'))
      reader.onload=()=>resolve(reader.result.split(',')[1])
      reader.readAsDataURL(file)
    })
    const data=await request('/api/skills',JSON.stringify({filename:file.name,title,content}))
    if(!Array.from(el('skills').querySelectorAll('input')).some(i=>i.value===data.id)){
      el('trialSkill').add(new Option(data.title+' · '+data.id.slice(-8),data.id))
      el('skills').prepend(skillOption({...data,group:'开发',origin:'上传',custom:true},false))
    }
    status.textContent='已保存「'+data.title+'」及 '+data.references+' 份参考资料，跳过 '+data.ignored+' 个文件。请预览后勾选启用。'
    el('skillFile').value=el('skillTitle').value=''
    notify('Skill 上传成功',el('skills'))
  }catch(err){status.textContent=err.message;notify(err.message)}
  finally{
    done()
    for(const id of controls)el(id).disabled=false
    el('save').disabled=el('reload').disabled=busy
  }
}
function count(){
  el('count').textContent='已启用 '+document.querySelectorAll('#skills input:checked').length+' 项'
}
function comparisons(data){
  const list=el('comparisons')
  list.replaceChildren()
  for(const r of data.comparisons||[]){
    const row=node('div','','option')
    row.append(node('strong',(skillTitles.get(r.skill)||r.skill)+' · '+r.version.slice(0,8)+' · 需求 '+r.group.slice(0,8)+' · '+(r.arm==='trial'?'试用':'对照')))
    row.append(node('p','通过 '+r.passed+'/'+r.attempts+' · 读取 '+r.reads+' · 验收失败 '+r.defects+' · 返工 '+r.repairs+' · 共 '+r.seconds+' 秒 · 每个合格版本 '+(r.perPass===null?'暂无完整计费':'$'+Number(r.perPass).toFixed(6))))
    list.append(row)
  }
  if(!list.children.length)list.textContent='当前范围暂无已结束的对照任务'
}
let showAllTrials=false
el('allTrials').onclick=async()=>{
  try{
    showAllTrials=!showAllTrials
    comparisons(await request('/api/admin'+(showAllTrials?'?all_runs=true':'')))
    el('allTrials').textContent=showAllTrials?'只看近期对照':'查看全部对照'
  }catch(e){el('uploadState').textContent=e.message}
}
function render(data,reset){
  const {settings,skills}=data
  skillTitles=new Map(skills.map(s=>[s.id,s.title]))
  if(!showAllTrials||data.allRuns)comparisons(data)
  if(reset||!version){
    version=data.version
    form.elements.max_minutes.value=Number((settings.max_seconds/60).toFixed(6))
    for(const key of names)form.elements[key].value=settings[key]
    catalog=data.models
    providers=data.providers
    renderRoutes(data)
    form.elements.supervisor.checked=settings.supervisor
    form.elements.specialists.checked=!!settings.specialists
    setOptions(el('trialSkill'),new Option('关闭试用',''),...skills.map(s=>new Option(s.title+' · '+(s.custom?s.id.slice(-8):s.id),s.id)))
    el('trialSkill').value=settings.trial_skill||''
    el('trialArm').value=settings.trial_arm||'control'
    // 静态页面可能先于 Python 服务更新，只提交当前服务支持的开关。
    const qa=form.elements.independent_qa
    qa.disabled=typeof settings.independent_qa!=='boolean'
    qa.checked=settings.independent_qa===true
    el('qaHelp').hidden=qa.disabled
    el('qaRestart').hidden=!qa.disabled
    uploadsSupported=Array.isArray(settings.enabled_uploads)
    skillMaxMiB=data.skillMaxMiB??1
    el('uploadLimit').textContent=data.skillMaxMiB
      ?'单文件和导入文本总量均不超过 '+skillMaxMiB+' MiB。'
      :'当前服务限制为 1 MiB，重启创游并刷新后可使用新上限。'
    el('uploadBox').hidden=el('uploadHelp').hidden=!uploadsSupported
    if(!uploadsSupported)el('uploadState').textContent='请重启创游并刷新后台后上传 Skill。'
    el('skills').replaceChildren(...skills.map(s=>skillOption(s,
      s.custom?settings.enabled_uploads.includes(s.id):!settings.disabled_skills.includes(s.id))))
    count()
    hints()
    markDirty('dev',false)
    form.querySelector('fieldset').disabled=false
  }else if(version!==data.version)el('saveState').textContent='配置已在别处更改，请重新加载'
  overview(data)
}

function connected(){
  el('signal').className='live'
  el('signal').textContent='已连接'
}
// 手动操作优先，丢弃在保存或重载之前发出的轮询响应。
let generation=0,polling=false
async function refresh(){
  if(busy||polling)return
  const started=generation
  polling=true
  try{
    const data=await request('/api/admin'+(el('monitor').hidden||overviewScope?'':'?all_runs=true'))
    if(started!==generation)return
    render(data,false)
    connected()
  }catch(err){
    if(started!==generation)return
    el('signal').className=''
    el('signal').textContent='连接失败'
  }finally{polling=false}
}

async function syncSettings(action,body){
  if(busy||el('uploadSkill').disabled)return
  busy=true
  generation++
  const save=action==='save'
  const manual=action!=='initial'
  const state=el('saveState')
  const fields=form.querySelector('fieldset')
  const scroll=el('editor').scrollTop
  const done=manual&&pending(el(action),save?'保存中':'刷新中')
  el('save').disabled=el('reload').disabled=fields.disabled=true
  state.textContent=''
  try{
    const data=await request('/api/admin',body)
    render(data,true)
    el('editor').scrollTop=scroll
    if(manual)notify(save?'保存成功':'刷新成功',fields)
    connected()
  }catch(err){
    state.textContent=err.message
    if(manual)notify(err.message)
    else{
      el('signal').className=''
      el('signal').textContent='连接失败'
    }
  }finally{
    if(done)done()
    busy=false
    fields.disabled=el('save').disabled=!version
    el('reload').disabled=false
  }
}
form.oninput=event=>{
  if(event?.target.closest('#uploadBox'))return
  dismiss()
  count()
  hints()
  markDirty('dev',true)
  el('saveState').textContent='有未保存的更改'
}
form.onsubmit=e=>{
  e.preventDefault()
  if(busy||!version||el('uploadSkill').disabled)return
  dismiss()
  // 在对应分组显示首个无效字段，避免隐藏控件拦截提交却无提示。
  const invalid=form.querySelector('input:invalid,select:invalid')
  if(invalid){
    pane(invalid.closest('.pane').id)
    if(invalid.closest('.modelMode'))modelMode(invalid.closest('.modelMode').id)
    invalid.reportValidity()
    return
  }
  if(!budgetSeconds()&&!form.elements.max_tokens.valueAsNumber){
    pane('limits')
    el('saveState').textContent='每稿时长和 Token 上限不能同时为 0'
    form.elements.max_minutes.focus()
    return
  }
  const choices=chain
  if(choices.some(m=>!catalog[m.model]?.includes(m.thinking))){
    pane('routes')
    modelMode('textModels')
    el('saveState').textContent='请补全模型和推理强度'
    return
  }
  const settings={model:choices[0].model,thinking:choices[0].thinking,
    fallbacks:choices.slice(1).map(({model,thinking})=>({model,thinking})),
    max_seconds:budgetSeconds(),
    supervisor:form.elements.supervisor.checked,
    specialists:form.elements.specialists.checked,
    trial_skill:el('trialSkill').value,trial_arm:el('trialArm').value,
    disabled_skills:Array.from(document.querySelectorAll('#skills input:not([data-custom]):not(:checked)'),n=>n.value)}
  if(uploadsSupported)settings.enabled_uploads=Array.from(document.querySelectorAll('#skills input[data-custom]:checked'),n=>n.value)
  if(!el('imageConfig').hidden){
    settings.image_models=[el('imagePrimary').value,el('imageFallback').value].filter(Boolean)
    settings.image_max_resolution=el('imageMax').value
  }
  if(!el('videoConfig').hidden){
    settings.video_models=[el('videoPrimary').value,el('videoFallback').value].filter(Boolean)
    if(settings.video_models.length)settings.video_max_seconds=el('videoMaxSeconds').valueAsNumber
  }
  if(!el('capacity').hidden)settings.project_mib=el('projectMiB').valueAsNumber
  if(!el('audioTab').hidden){
    settings.music_models=[el('musicPrimary').value,el('musicFallback').value].filter(Boolean)
    if(settings.music_models.length)settings.music_max_seconds=el('musicMaxSeconds').valueAsNumber
    settings.local_sfx=el('localSfx').value==='on'
    if(settings.local_sfx)settings.sfx_max_seconds=el('sfxMaxSeconds').valueAsNumber
    settings.audio_review_model=el('audioReview').value
    if(!el('audioFallback').parentElement.hidden)settings.audio_review_fallback=el('audioFallback').value
    settings.sound_design=el('soundDesign').checked
  }
  if(!form.elements.independent_qa.disabled)settings.independent_qa=form.elements.independent_qa.checked
  for(const k of names)settings[k]=form.elements[k].valueAsNumber
  syncSettings('save',JSON.stringify({settings,version}))
}
el('reload').onclick=()=>{
  if(el('uploadSkill').disabled)return
  if(!drafts.has('dev')||confirm('将丢弃模型、预算、测试和 Skill 的未保存更改，确定重新加载吗？'))syncSettings('reload')
}
syncSettings('initial')
setInterval(()=>refresh(),3000)
}

function storagePanel({notify,pending,kinds,markDirty,drafts}){
  const form=el('storageForm'),fields=form.elements,box=form.querySelector('fieldset')
  const feedback=el('storageFeedback'),save=el('storageSave'),reload=el('storageReload'),check=el('ossCheck')
  let saved,loading=false
  document.querySelector('[data-pane=storage]').hidden=false
  function update(){
    const oss=fields.backend.value==='oss'
    el('diskFields').hidden=oss
    if(oss)el('ossFields').open=true
    el('diskAddress').textContent='文件位置　'+saved.local_root+(fields.local_dir.value?'/'+fields.local_dir.value:'')
    const root=fields.prefix.value.trim().replace(/^\/+|\/+$/g,'')
    const paths=[...Object.entries(saved.project_directories),...Object.entries(saved.directories).map(([kind,dir])=>[dir,kinds[kind]])]
    el('ossDirectories').replaceChildren(...paths.map(([dir,label])=>{
      const row=document.createElement('small')
      row.textContent=label+'　'+(root?root+'/':'')+dir+'/'
      return row
    }))
    const same=fields.bucket.value===saved.bucket&&fields.region.value===saved.region
    el('ossStatus').textContent=!same?'存储目标已更改，请核对凭据。':saved.configured?'当前 Bucket 已配置密钥':'当前 Bucket 未配置密钥'
    el('ossCheck').disabled=!saved.configured||!same||fields.endpoint.value!==saved.endpoint||!!fields.access_key.value||!!fields.secret_key.value
  }
  function render(data){
    saved=data
    el('storageCurrent').textContent='当前使用 · '+(data.backend==='oss'?'阿里云 OSS':'本地磁盘')
    markDirty('storage',false)
    for(const name of ['backend','local_dir','region','bucket','prefix','endpoint'])fields[name].value=data[name]
    fields.access_key.value=fields.secret_key.value=''
    el('ossFields').open=data.backend==='oss'
    update()
  }
  function message(text,error=false){
    feedback.classList.toggle('error',error)
    feedback.textContent=text
  }
  async function sync(action){
    if(loading)return
    const writing=action==='save',testing=action==='check'
    if((writing||testing)&&!saved)return
    const body=writing?JSON.stringify({...Object.fromEntries(new FormData(form)),revision:saved.revision}):undefined
    loading=true
    const done=pending(testing?check:writing?save:reload,testing?'测试连接中':writing?'保存中':'加载中')
    box.disabled=save.disabled=reload.disabled=check.disabled=true
    message(testing?'正在测试已保存的 OSS 连接…':writing?'正在保存…':'正在读取存储设置…')
    try{
      if(testing){
        await request('/api/storage/check','{}')
        message('已读取 Bucket 信息，实际写入权限在上传时验证。')
        notify('OSS 连接成功',form)
      }else{
        render(await request('/api/storage',body))
        message('')
        if(action!=='initial')notify(writing?'存储设置已保存':'存储设置已刷新',form)
      }
    }catch(err){
      message(err.message,true)
      notify(err.message)
    }finally{
      done()
      loading=reload.disabled=false
      box.disabled=save.disabled=!saved
      if(saved)update()
    }
  }
  form.oninput=()=>{
    if(!saved||loading)return
    markDirty('storage',true)
    message('对象存储有未保存的更改')
    update()
  }
  form.onsubmit=e=>{e.preventDefault();sync('save')}
  reload.onclick=()=>{
    if(!drafts.has('storage')||confirm('将丢弃对象存储的未保存更改，确定重新加载吗？'))sync('reload')
  }
  check.onclick=()=>sync('check')
  return {open(){if(!saved)sync('initial')}}
}
