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
  return url==='/console'?res.text():res.json()
}
el('login').onsubmit=async e=>{
  e.preventDefault()
  const login=e.currentTarget
  login.querySelector('button').disabled=true
  try{
    const user=await request('/api/login',JSON.stringify(Object.fromEntries(new FormData(login))))
    token=user.token
    login.reset()
    // 仅插入经认证的本机静态模板，账号与模型数据均走 textContent。
    document.body.innerHTML=await request('/console')
    consolePage(user)
  }catch(err){
    token=''
    if(el('notice'))el('notice').textContent=err.message
    login.querySelector('button').disabled=false
  }
}

function consolePage(user){
el('identity').textContent=user.username
el('logout').onclick=async()=>{try{await request('/api/logout','{}')}finally{location.reload()}}
const form=el('config')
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
function button(label,handler){
  const b=node('button',label)
  b.type='button'
  b.onclick=handler
  return b
}

const nav=document.querySelectorAll('nav [data-view]')
const tabs=form.querySelectorAll('[data-pane]')
function show(view){
  if(view==='team'&&!user.owner)return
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
  for(const item of tabs){
    const current=item.dataset.pane===id
    item.setAttribute('aria-pressed',String(current))
    el(item.dataset.pane).hidden=!current
  }
  el('editor').scrollTop=0
}
for(const item of nav)item.onclick=()=>show(item.dataset.view)
for(const item of tabs)item.onclick=()=>pane(item.dataset.pane)
el('allRuns').onclick=()=>{
  resetFilters()
  monitorTab(false)
  show('monitor')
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
  const info=[revision?'第 '+revision[1]+' 稿':'',r.model,r.thinking].filter(Boolean)
  cell.append(node('b',r.title),node('small',info.join(' · ')))
  return cell
}
// 任务与 Agent 共用作者、作品、稿件和状态。模型与角色只过滤 Agent 的分项。
const authorKey=r=>r.author||'unknown'
const projectKey=r=>r.project||'unknown'
const authorName=r=>r.author?'作者 '+r.author.slice(0,10):'未知作者'
function taskName(r){
  const revision=/^[0-9a-f]{32}-(\d+)$/.exec(r.id)
  return r.title+' · '+(revision?'第 '+revision[1]+' 稿 · ':'')+r.id.slice(0,8)
}
function options(id,values){
  const select=el(id)
  const previous=select.value
  const entries=new Map(values)
  const key=JSON.stringify([...entries])
  if(select.optionsKey===key)return
  select.optionsKey=key
  select.replaceChildren(select.options[0],...Array.from(entries,([value,label])=>new Option(label,value)))
  select.value=entries.has(previous)?previous:''
}
function taskSelection(){
  options('authorFilter',recent.map(r=>[authorKey(r),authorName(r)]))
  const byAuthor=recent.filter(r=>!el('authorFilter').value||authorKey(r)===el('authorFilter').value)
  const projects=new Map()
  for(const r of byAuthor){
    if(!projects.has(projectKey(r))||r.id.startsWith(r.project+'-')){
      projects.set(projectKey(r),r.project?r.title+' · '+r.project.slice(0,8):'未知作品')
    }
  }
  options('projectFilter',projects)
  const byProject=byAuthor.filter(r=>!el('projectFilter').value||projectKey(r)===el('projectFilter').value)
  options('taskFilter',byProject.map(r=>[r.id,taskName(r)]))
  const query=el('query').value.trim().toLowerCase()
  const filter=el('filter').value
  return byProject.filter(r=>{
    if(el('taskFilter').value&&el('taskFilter').value!==r.id)return false
    if(query&&![r.title,r.model,r.id,...(r.agents||[]).map(a=>a.model)].some(s=>s?.toLowerCase().includes(query)))return false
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
function drawAgents(tasks){
  const rows=tasks.flatMap(r=>(r.agents||[]).map(a=>({...a,author:authorKey(r),project:projectKey(r),task:r.id})))
  options('modelFilter',rows.map(a=>[a.model,a.model]))
  options('roleFilter',rows.map(a=>[a.role,a.role]))
  const filtered=rows.filter(a=>(!el('modelFilter').value||a.model===el('modelFilter').value)&&
    (!el('roleFilter').value||a.role===el('roleFilter').value))
  const sum=totals(filtered)
  const legacy=tasks.filter(r=>r.calls>(r.agents||[]).reduce((n,a)=>n+a.calls,0)||r.tokens>(r.agents||[]).reduce((n,a)=>n+a.tokens,0))
  el('coverage').textContent='覆盖 '+new Set(filtered.map(a=>a.task)).size+' 个任务'+
    (legacy.length?' · '+legacy.length+' 个任务有历史用量无法拆分，已排除该部分':'')
  el('agentCalls').textContent=number(sum.calls)
  el('agentStatus').textContent=sum.running+' 进行中 · '+sum.failed+' 未完成'
  el('agentTime').textContent=agentTime(sum)
  el('agentTokens').textContent=(!sum.tokens&&(sum.missing||legacy.length))?'—':number(sum.tokens)
  el('agentTools').textContent=number(sum.messages)+' 次模型回复 · '+number(sum.tools)+' 次工具'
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
    const share=document.createElement('meter')
    share.max=Math.max(1,sum.tokens)
    share.value=g.tokens
    share.setAttribute('aria-label','Token 占比')
    cell.append(share)
    row.append(cell,node('span',g.calls+' / '+g.failed),node('span',agentTime(g)),
      node('span',g.missing&&!g.tokens?'—':number(g.tokens)),node('span',money(g)))
    return row
  }))
  if(!groups.length)el('groups').append(node('div',legacy.length?'所选任务没有可拆分的 Agent 用量。':'当前范围还没有 Agent 调用。','empty'))
}

function drawRuns(){
  const matches=taskSelection()
  if(!el('agentView').hidden)drawAgents(matches)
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
    detail.append(node('b','推理 '+r.calls+' 次 · 工具 '+r.tools+' 次 · 修复 '+r.repairs+' 次'),
      node('p',r.history.map(h=>stages[h]||h).join(' → ')))
    if(r.skills.length)detail.append(node('p','已读取 Skill · '+r.skills.map(key=>skillTitles.get(key)||key).join('、')))
    const usage=button('查看 Agent 用量 →',()=>{
      el('taskFilter').value=r.id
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

function overview({runs:records,settings,providers,skills,allRuns}){
  const runs=records.slice(0,60)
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
  el('empty').hidden=runs.length>0
  el('latest').replaceChildren(...runs.slice(0,5).map(r=>{
    const row=node('div','','brief')
    row.append(title(r),badge(r),node('time',when(r)))
    return row
  }))
  // 概览只返回最近 60 条，不能用它清空监控页已选的历史作者和任务。
  if(allRuns===false)return
  el('range').textContent=allRuns?'本库全部 '+records.length+' 条 · 每 3 秒刷新':allRuns===undefined?'旧服务仅返回最近 60 条，请重启创游':'正在加载全部记录'
  const snapshot=JSON.stringify(records)
  if(snapshot===lastRuns)return
  lastRuns=snapshot
  recent=records
  drawRuns()
}

async function accounts(change){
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
      reset.onsubmit=e=>{e.preventDefault();accounts({username,password:input.value,action:'reset'});input.value=''}
      row.append(node('b',username),node('span',enabled?'已启用':'已停用',enabled?'badge ready':'badge'),button(enabled?'停用':'启用',()=>accounts({username,action:enabled?'disable':'enable'})),reset)
      return row
    }))
    if(!users.length)el('users').append(node('p','还没有普通管理员。','empty'))
    el('userState').textContent=change?'管理员已更新':''
  }catch(err){el('userState').textContent=err.message}
}
if(user.owner){
  document.querySelector('[data-view="team"]').hidden=false
  el('createUser').onsubmit=e=>{
    e.preventDefault()
    accounts({action:'create',...Object.fromEntries(new FormData(e.currentTarget))})
    e.currentTarget.reset()
  }
  accounts()
}
let chain=[],catalog={}
let providers={}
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
  const file=el('skillFile').files[0]
  const status=el('uploadState')
  if(!file||!file.size||file.size>skillMaxMiB*1024*1024||!/[.](md|zip)$/i.test(file.name)){
    status.textContent='请选择非空的 .md 或 .zip 文件，大小不超过 '+skillMaxMiB+' MiB。'
    return
  }
  const title=el('skillTitle').value.trim()
  const controls=['skillFile','skillTitle','uploadSkill','save','reload']
  for(const id of controls)el(id).disabled=true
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
      el('skills').prepend(skillOption({...data,group:'开发',origin:'上传',custom:true},false))
    }
    status.textContent='已保存「'+data.title+'」及 '+data.references+' 份参考资料，跳过 '+data.ignored+' 个文件。请预览后勾选启用。'
    el('skillFile').value=el('skillTitle').value=''
  }catch(err){status.textContent=err.message}
  finally{
    for(const id of controls)el(id).disabled=false
    el('save').disabled=el('reload').disabled=busy
  }
}
function count(){
  el('count').textContent='已启用 '+document.querySelectorAll('#skills input:checked').length+' 项'
}
function render(data,reset){
  const {settings,skills}=data
  skillTitles=new Map(skills.map(s=>[s.id,s.title]))
  if(reset||!version){
    version=data.version
    form.elements.max_minutes.value=Number((settings.max_seconds/60).toFixed(6))
    for(const key of names)form.elements[key].value=settings[key]
    catalog=data.models
    providers=data.providers
    chain=[{model:settings.model,thinking:settings.thinking},...settings.fallbacks]
    drawModels()
    form.elements.supervisor.checked=settings.supervisor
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
    el('dirty').hidden=true
    form.querySelector('fieldset').disabled=false
  }else if(version!==data.version)el('saveState').textContent='配置已在别处更改，请重新加载'
  overview(data)
}

async function refresh(reset=false,body){
  if(busy)return
  busy=true
  el('save').disabled=el('reload').disabled=true
  const fields=form.querySelector('fieldset')
  if(reset)fields.disabled=true
  try{
    const full=!el('monitor').hidden&&!body
    render(await request('/api/admin'+(full?'?all_runs=true':''),body),reset)
    if(reset)el('saveState').textContent=body?'设置已保存':''
    el('signal').className='live'
    el('signal').textContent='已连接'
  }catch(err){
    if(reset)el('saveState').textContent=err.message
    el('signal').className=''
    el('signal').textContent=body?'保存失败':'连接失败'
  }finally{
    busy=false
    fields.disabled=!version
    el('save').disabled=!version||el('uploadSkill').disabled
    el('reload').disabled=el('uploadSkill').disabled
  }
}
form.oninput=event=>{
  if(event?.target.closest('#uploadBox'))return
  count()
  hints()
  el('dirty').hidden=false
  el('saveState').textContent='有未保存的更改'
}
form.onsubmit=e=>{
  e.preventDefault()
  if(busy||!version||el('uploadSkill').disabled)return
  // 在对应分组显示首个无效字段，避免隐藏控件拦截提交却无提示。
  const invalid=form.querySelector('input:invalid,select:invalid')
  if(invalid){
    pane(invalid.closest('.pane').id)
    invalid.reportValidity()
    return
  }
  if(!budgetSeconds()&&!form.elements.max_tokens.valueAsNumber){
    pane('limits')
    el('saveState').textContent='每稿时长和 Token 上限不能同时为 0'
    form.elements.max_minutes.focus()
    return
  }
  const choices=chain.map(({model,thinking})=>({model,thinking}))
  const settings={...choices[0],fallbacks:choices.slice(1),
    max_seconds:budgetSeconds(),
    supervisor:form.elements.supervisor.checked,
    disabled_skills:Array.from(document.querySelectorAll('#skills input:not([data-custom]):not(:checked)'),n=>n.value)}
  if(uploadsSupported)settings.enabled_uploads=Array.from(document.querySelectorAll('#skills input[data-custom]:checked'),n=>n.value)
  if(!form.elements.independent_qa.disabled)settings.independent_qa=form.elements.independent_qa.checked
  for(const k of names)settings[k]=form.elements[k].valueAsNumber
  refresh(true,JSON.stringify({settings,version}))
}
el('reload').onclick=()=>{
  if(el('uploadSkill').disabled)return
  if(el('dirty').hidden||confirm('重新加载会丢弃所有分组中未保存的更改，确定继续吗？'))refresh(true)
}
refresh(true)
setInterval(()=>refresh(),3000)
}
