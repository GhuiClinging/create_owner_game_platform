const $ = id => document.getElementById(id)
const frame = document.querySelector('iframe'), stage = document.querySelector('.stage')
let info, project, genre = [], current, busy = false, sequence = 0, timer
let mode='draft', polling=false, pending, picture, following
const stages={planning:'正在分析创意',awaiting:'待确认',clarify:'等待补充',blocked:'需要调整创意',
  queued:'正在合并修改',pausing:'正在保存进度',paused:'已暂停',replaced:'已有新稿',
  building:'正在制作',repairing:'正在修复',ready:'可试玩',failed:'处理失败',stopping:'正在停止',stopped:'已停止'}
const active=job=>['planning','building','repairing','stopping','queued','pausing'].includes(job?.stage)
const live=()=>active(latestJob()) || latestJob()?.stage==='paused'
const latestJob=()=>project?.messages.at(-1)?.ai
const progressLabels={策划推理:'正在设计玩法与操作',原型推理:'正在编写原型',开发推理:'正在开发工程',
  独立测试推理:'正在设计或复核验收用例',project_shell:'工程命令',project_write:'写入工程',
  project_skill:'查阅 Skill',project_playtest:'开发试玩',project_image:'生成图片',project_video:'生成视频',
  project_music:'生成配乐',project_sound_effect:'生成音效',答疑推理:'正在回答问题'}
const hasBase=job=>job?.kind==='project'&&(job.baseline||project.versions.some(v=>v.kind==='project'&&v.hasSource))
const isPatch=job=>job?.kind==='project'&&!!job.baseline&&job.plan?.strategy==='patch'
function jobStage(job){
  if(job?.stage==='planning'&&hasBase(job))return '正在分析修改需求'
  if(isPatch(job)&&job.stage==='building')return '正在修改工程'
  return stages[job?.stage]
}
function progressName(s){
  const job=latestJob()
  if(s==='策划推理'&&hasBase(job))return '核对原方案与修改范围'
  if(isPatch(job)){
    const patch={开发推理:'正在局部修改工程',独立测试推理:'正在核对回归用例',开发自测:'正在验证本次修改'}
    if(patch[s])return patch[s]
  }
  return stages[s]||progressLabels[s]||s
}
let stream, activity, streamTexts=new Map()
const working='development'
const jobKind=job=>job?.kind==='project'?'正式工程':'原型'
function versionName(v){
  const index=project.versions.indexOf(v)+1
  return 'V'+index+' · '+(v.name||(v.kind==='project'?'正式工程':v.kind==='prototype'?'原型':'静态版'))
}
function needsStream(){
  return active(latestJob())||project.messages.some(m=>m.dialogue?.some(d=>d.pending))
}
function typeText(target,text){
  if(!target)return
  target.nextText=text
  if(target.typing)return
  function print(){
    if(!target.isConnected)return
    const goal=target.nextText
    if(!goal.startsWith(target.textContent))target.textContent=''
    const history=$('history'),follow=history.scrollHeight-history.scrollTop-history.clientHeight<60
    const remaining=Array.from(goal.slice(target.textContent.length))
    target.textContent+=remaining.slice(0,Math.ceil(remaining.length/14)).join('')
    updateFold(target)
    if(follow)history.scrollTop=history.scrollHeight
    target.typing=target.textContent!==goal
    if(target.typing)setTimeout(print,25)
  }
  print()
}
function drawTimeline(container,source){
  const trace=container.id==='trace'
  const rows=source.timeline||[]
  const scope=project.id+'-'+project.revision
  if(container.dataset.scope!==scope){
    container.replaceChildren()
    container.dataset.scope=scope
    delete container.dataset.log
  }
  const signature=JSON.stringify([rows,source.tools])
  if(container.dataset.log===signature)return
  container.dataset.log=signature
  const expanded=new Set([...container.querySelectorAll('details[open]')].map(el=>el.dataset.fold))
  const focus=container.contains(document.activeElement)?document.activeElement.parentElement.dataset.fold:null
  const parent=trace?$('workLog'):$('history')
  const follow=parent.scrollHeight-parent.scrollTop-parent.clientHeight<48
  const fragment=document.createDocumentFragment()
  if(!trace){
    const total=source.tools?' · 工具累计 '+source.tools+' 次':''
    add(fragment,'summary','最近执行记录'+total)
    const visible=rows.flatMap(row=>row.items).reduce((sum,item)=>
      sum+(item.tool?item.count-item.running-(item.interrupted||0):0),0)
    if(source.tools>visible)add(fragment,'small',visible?
      '仅保留最近 '+visible+' 次已结束的工具调用明细。':'较早的工具调用未保留明细。')
  }
  for(const row of trace?rows.slice(-10):rows){
    const entry=add(fragment,trace?'li':'div','','stepRow')
    const tools=!!row.items[0].tool
    const multiple=tools||row.items.length>1
    const group=multiple?add(entry,'details','','stepGroup'):entry
    if(multiple){
      group.dataset.fold=(trace?'trace':container.dataset.fold)+'-step-'+row.id
      group.open=expanded.has(group.dataset.fold)
    }
    const header=add(group,multiple?'summary':'div','','stepTitle')
    add(header,'span',multiple?row.title:progressName(row.items[0].text))
    const count=(key)=>row.items.reduce((n,item)=>n+(item[key]||0),0)
    if(tools&&count('running'))add(header,'span','执行中','inFlight')
    if(count('failed'))add(header,'span',count('failed')+' 次失败','warning')
    if(count('interrupted'))add(header,'span',count('interrupted')+' 次中断','warning')
    if(row.count>1||tools)add(header,'span',row.count+(tools||!multiple?' 次':' 项'),'stepCount')
    if(!multiple)continue
    const list=add(group,'div','','stepList')
    for(const item of row.items){
      const line=add(list,'div','','stepItem')
      const desc=add(line,'div',tools?item.text:progressName(item.text))
      if(item.tool)add(desc,'code',item.tool)
      if(item.running)add(line,'span',item.running+' 次执行中','inFlight')
      if(item.failed)add(line,'span',item.failed+' 次失败','warning')
      if(item.interrupted)add(line,'span',item.interrupted+' 次中断','warning')
      if(tools||item.count>1)add(line,'span','×'+item.count,'stepTimes')
    }
  }
  container.replaceChildren(fragment)
  if(focus){
    const target=[container,...container.querySelectorAll('details')].find(el=>el.dataset.fold===focus)
    target?.querySelector('summary')?.focus({preventScroll:true})
  }
  if(follow)parent.scrollTop=parent.scrollHeight
}
function renderProgress(){
  const job=latestJob(),running=active(job),show=running&&!current
  $('toggleBuild').hidden=!current||!running
  $('production').hidden=!show
  $('empty').hidden=!!current||show
  frame.hidden=!current||show
  for(const node of $('history').querySelectorAll('[data-stream]')){
    const value=streamTexts.get(node.dataset.stream)
    if(value!==undefined)typeText(node,value)
  }
  if(!running)return
  const data=activity||{}
  if(data.id)$('connection').textContent=jobStage(job)
  const source=data.timeline?data:project
  const log=data.history||project.history||[]
  const label=['pausing','stopping','queued','repairing'].includes(job.stage)?stages[job.stage]:
    progressName(log.at(-1))||jobStage(job)
  const waiting=data.quietMinutes?'已 '+data.quietMinutes+' 分钟没有新输出或步骤，任务仍在执行':''
  if($('now'))$('now').textContent=[label,data.section,waiting].filter(Boolean).join(' · ')
  const process=$('history').querySelector('.answer .process')
  if(process)drawTimeline(process,source)
  $('workStage').textContent=label
  $('elapsed').textContent=data.seconds!=null?'累计 '+Math.floor(data.seconds/60)+' 分 '+data.seconds%60+' 秒':''
  $('workStats').textContent=[
    waiting,data.frame?data.previewNote:'',data.section,data.chars?data.role+'输出 '+data.chars.toLocaleString()+' 字符':'',
    data.tools?'工具 '+data.tools+' 次':'',data.repairs?'修复 '+data.repairs+' 次':''].filter(Boolean).join(' · ')
  drawTimeline($('trace'),source)
  const version=project.versions.find(v=>v.id===project.messages.at(-1)?.task)
  $('workFiles').textContent=version?.files?.length?'最近检查点 · '+version.files.length+' 个文件\n'+version.files.slice(-5).join('\n'):
    job.saved?'最近保存 · '+job.saved:''
  $('capture').hidden=!data.frame
  $('waitingFrame').hidden=!!data.frame
  $('waitingFrame').querySelector('small').textContent=data.previewNote||(
    job.stage==='planning'?(jobStage(job)==='正在分析修改需求'?'正在核对已有工程与本次修改范围。':'正在整理玩法与操作，尚未生成游戏画面。'):
    job.kind==='project'?'首个可运行的工程检查点生成后，这里会自动更新。':'完整原型生成后，这里会显示真实试玩截图。')
  if(data.frame){
    const img=$('capture').querySelector('img')
    if(img.dataset.frame!==String(data.number)){
      img.src='data:image/jpeg;base64,'+data.frame
      img.dataset.frame=data.number
    }
    $('capture').querySelector('figcaption').textContent=data.caption+' · 画面 '+data.number+' · 暂不可操作'
  }
}
$('toggleBuild').onclick=()=>showVersion(working)
async function subscribe(turn){
  if(stream||turn!==sequence||!needsStream())return
  const controller=stream=new AbortController()
  try{
    const res=await fetch('/api/projects/'+project.id+'/events',{
      headers:{'X-Studio-Request':'studio'},signal:controller.signal})
    if(!res.ok)throw Error()
    const reader=res.body.pipeThrough(new TextDecoderStream()).getReader()
    let pending=''
    while(turn===sequence){
      const {value,done}=await reader.read()
      if(done||turn!==sequence)break
      const packets=(pending+value).split('\n\n')
      pending=packets.pop()
      for(const packet of packets){
        if(!packet.startsWith('data: '))continue
        const data=JSON.parse(packet.slice(6))
        if(data.id===project.id+'-'+project.revision){
          if(!data.frame&&data.number===activity?.number)data.frame=activity.frame
          activity=data
        }
        if(data.text||data.role==='策划'||data.role==='答疑')streamTexts.set(data.id,data.text)
        renderProgress()
      }
    }
  }catch{
    if(turn===sequence&&needsStream())$('connection').textContent='进度重连中'
  }finally{
    if(stream===controller)stream=null
    if(turn===sequence&&needsStream())setTimeout(()=>subscribe(turn),500)
  }
}
const statuses = {sample:'离线样例', prepared:'待执行', preview_ready:'可试玩', running:'执行中',
  unpublished:'保留检查点',
  failed:'失败', interrupted:'已中断', missing:'文件缺失'}
function add(parent, tag, text, cls) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  node.textContent = text
  parent.append(node)
  return node
}
function button(parent, label, fn, cls) {
  const el = add(parent,'button',label,cls)
  el.type='button'
  el.onclick=fn
  return el
}
function pressed(el, value) { el.setAttribute('aria-pressed',String(value)) }
function error(msg) {
  $('error').hidden=!msg
  $('error').textContent=msg
}
async function api(path, body) {
  const headers={'X-Studio-Request':'studio','Content-Type':'application/json'}
  if((path==='messages'&&body&&!body.project)||body?.action==='fork'){
    let author=localStorage.getItem('chuangyou.author')
    if(!/^[a-f0-9]{32}$/.test(author)){
      author=crypto.randomUUID().replaceAll('-','')
      localStorage.setItem('chuangyou.author',author)
    }
    headers['X-Studio-Author']=author
  }
  const response = await fetch('/api/'+path, {method:body?'POST':'GET',
    headers, body:JSON.stringify(body)})
  if (!response.ok) {
    const data = await response.json().catch(()=>({}))
    throw new Error(typeof data.detail==='string'?data.detail:'请检查输入内容，或刷新页面查看最新记录。')
  }
  return response.json()
}
function page(play) {
  document.body.classList.toggle('playing', play)
  pressed($('playTab'),play)
  pressed($('createTab'),!play)
}
function tab(plan, versions=false) {
  page(false)
  $('history').hidden=plan||versions
  $('composer').hidden=plan||versions
  $('details').hidden=!plan
  $('releases').hidden=!versions
  pressed($('chat'),!plan&&!versions)
  pressed($('plan'),plan)
  pressed($('manage'),versions)
  picker(false)
}
function projectLabel(item){
  if(!item?.copy)return item?.title
  return '副本 '+item.copyNumber+' · '+item.title.replace(/^副本 · /,'')
}
function projectHeader(){
  const item=info.items.find(x=>x.id===project.id)
  const title=item?.copy?projectLabel(item):project.title
  $('projectName').textContent=title||'新作品'
  $('projects').title=title||'切换作品'
  $('projects').value=project.id||'new'
  $('rename').hidden=!project.id||project.sample||project.cli
  const notice=$('copyNotice')
  notice.replaceChildren()
  notice.hidden=!item?.copy
  if(item?.copy){
    const parent=info.items.find(x=>x.id===item.source)
    const v=project.versions[0]
    const source=item.sourceVersion?' V'+item.sourceVersion+' '+(v?.kind==='project'?'正式工程':v?.kind==='prototype'?'原型':''):''
    add(notice,'span',parent?'副本 '+item.copyNumber+' · 来自「'+parent.title+'」'+source:'当前是独立副本')
    if(parent)button(notice,'返回原作品',()=>switchProject(parent.id))
  }
}
function switchProject(id){
  projectMenu(false)
  if(id===project.id||busy)return
  if(($('text').value.trim()||picture||mark)&&!confirm('切换作品会放弃未发送的内容，继续切换？'))return
  openProject(id)
}
function renderProjects(){
  const list=$('projectList'),query=$('findProject').value.trim().toLowerCase()
  list.replaceChildren()
  const items=info.items.filter(x=>projectLabel(x).toLowerCase().includes(query))
  const copies=items.filter(x=>x.copy)
  const roots=items.filter(x=>!x.copy&&!x.cli&&x.id!=='cloud')
  const others=items.filter(x=>x.cli||x.id==='cloud')
  function entry(parent,item,caption){
    const row=button(parent,'',()=>switchProject(item.id),'projectRow')
    row.dataset.project=item.id
    const selected=item.id===project.id
    if(selected)row.setAttribute('aria-current','true')
    const icon=add(row,'span',Array.from(item.title.replace(/^副本 · /,''))[0],'tile')
    icon.setAttribute('aria-hidden','true')
    icon.dataset.color=item.id.charCodeAt(0)%4
    const label=add(row,'span','','rowLabel')
    add(label,'b',projectLabel(item)).title=projectLabel(item)
    add(label,'small',caption)
    if(selected)add(row,'span','✓','chosen')
  }
  if(roots.length)add(list,'strong','我的作品 · '+roots.length)
  for(const item of roots)entry(list,item,item.versions?item.versions+' 个版本':'尚无版本')
  if(copies.length){
    const group=add(list,'details','')
    group.open=!!query||copies.some(x=>x.id===project.id)
    add(group,'summary','独立副本 · '+copies.length)
    for(const item of copies){
      const parent=info.items.find(x=>x.id===item.source)
      const from=parent?'来自 '+parent.title+(item.sourceVersion?' V'+item.sourceVersion:''):'独立副本'
      entry(group,item,from+' · '+item.versions+' 个版本')
    }
  }
  if(others.length)add(list,'strong','样例与本地任务')
  for(const item of others)entry(list,item,item.cli?'命令行导入':'内置样例')
  if(!items.length)add(list,'p','没有找到匹配的作品')
}
function projectMenu(open){
  $('projectPanel').hidden=!open
  $('projects').setAttribute('aria-expanded',String(open))
  if(open){
    $('findProject').value=''
    renderProjects()
    $('findProject').focus()
    $('projectList').scrollTop=0
  }
}
$('projects').onclick=()=>projectMenu($('projectPanel').hidden)
$('findProject').oninput=renderProjects
$('switcher').onkeydown=e=>{
  if(e.isComposing||$('projectPanel').hidden)return
  if(e.key==='Escape'){projectMenu(false);$('projects').focus();return}
  const rows=[...$('projectList').querySelectorAll('button,summary')].filter(x=>x.getClientRects().length)
  if(e.key==='Enter'&&e.target===$('findProject'))return rows[0]?.click()
  if(!['ArrowUp','ArrowDown'].includes(e.key))return
  e.preventDefault()
  const i=rows.indexOf(e.target)+(e.key==='ArrowDown'?1:-1)
  ;(rows[i]||$('findProject')).focus()
}
for(const name of ['pointerdown','focusin'])document.addEventListener(name,e=>{
  if(!$('projectPanel').hidden&&!$('switcher').contains(e.target))projectMenu(false)
})
$('rename').onclick=()=>projectAction()
function projectAction(version){
  projectMenu(false)
  const dialog=$('projectDialog'),input=$('renameValue'),submit=$('confirmAction')
  const key=project.id,revision=project.revision
  const suffix=version?'「'+project.title+'」的 '+versionName(version):''
  $('projectAction').textContent=version?'复制此版本为新作品':'修改作品名称'
  $('projectHint').textContent=version?'只复制'+suffix+'，不会带入其他版本。确认后将打开独立副本，原作品保持不变。':'只修改作品列表和工作台中的名称，保留原始需求与所有版本。'
  input.disabled=input.hidden=!!version
  input.value=project.title
  $('projectError').textContent=''
  submit.textContent=version?'复制并打开副本':'保存名称'
  $('cancelAction').onclick=()=>dialog.close()
  dialog.oncancel=e=>{if(submit.disabled)e.preventDefault()}
  $('projectForm').onsubmit=async e=>{
    e.preventDefault()
    if(submit.disabled||busy)return
    if(!version&&!input.value.trim()){$('projectError').textContent='请填写作品名称';return}
    submit.disabled=$('cancelAction').disabled=true
    try{
      const path='projects/'+key
      if(version){
        const copy=await api(path+'/versions/'+version.id,{action:'fork',revision,sha256:version.sha256})
        if(project.id===key)await openProject(copy.id)
      }else{
        const saved=await api(path+'/rename',{title:input.value.trim()})
        if(project.id===key){
          project.title=saved.title
          info.items.find(x=>x.id===key).title=saved.title
          $('title').textContent=saved.title
          projectHeader()
        }
      }
      dialog.close()
    }catch(err){$('projectError').textContent=err.message}
    finally{submit.disabled=$('cancelAction').disabled=false}
  }
  dialog.showModal()
  if(version)$('cancelAction').focus()
  else input.select()
}
function picker(show) {
  $('picker').hidden=!show
  $('genre').setAttribute('aria-expanded',String(show))
}
function selectGenre(next) {
  genre=next
  $('selected').textContent=next.join(' / ') || '游戏类型'
  $('genre').classList.toggle('active',!!next.length)
  const groups=$('groups'), children=$('children')
  groups.replaceChildren()
  children.replaceChildren()
  for(const key of Object.keys(info.genres)) {
    const active=next[0]===key
    pressed(button(groups,key,()=>selectGenre(active?[]:[key])),active)
  }
  if(next.length) {
    add(children,'strong','小类（可选）')
    const list=add(children,'div','')
    for(const key of info.genres[next[0]]) {
      const active=next[1]===key
      pressed(button(list,key,()=>selectGenre(active?[next[0]]:[next[0],key])),active)
    }
  }
}

function updateSend(){
  const send=$('send'), stage=latestJob()?.stage
  const stop=active(latestJob())&&!$('text').value.trim()
  const labels={draft:'保存创意',discuss:'发送给 AI 讨论',direct:'委托 AI 直接制作快速原型',full:'全自动开发正式工程'}
  send.type=stop?'button':'submit'
  send.classList.toggle('stop',stop)
  send.disabled=stage==='stopping'||stage==='pausing'
  send.title=stop?(stage==='stopping'?'正在停止':'停止任务'):live()?'发送跟进消息':labels[mode]
  send.setAttribute('aria-label',send.title)
}
function changeMode(value) {
  mode=value
  const running=live(), status=latestJob()?.stage, paused=status==='paused'
  $('live').hidden=!running
  $('attach').hidden=running
  $('modes').hidden=running
  $('pause').textContent=paused?(latestJob().authorization?'继续制作':'继续讨论'):'暂停任务'
  $('pause').disabled=['pausing','stopping'].includes(status)
  document.querySelectorAll('#modes button').forEach(el=>{
    pressed(el,el.dataset.mode===mode)
    el.disabled=running
  })
  $('liveHint').textContent=following?'正在理解你的消息…':paused?'等待继续':'可随时提问或修改'
  $('connection').textContent=running?jobStage(latestJob()):mode==='draft'?'本地草稿':'AI 创作'
  updateSend()
  $('text').placeholder=running?'提出修改意见，或询问当前进度…':'描述想做的小游戏，或喜欢的操作手感…'
  const tip=paused||status==='pausing'||!['full','direct'].includes(latestJob()?.mode)?
    '更改方案后等你确认。':'提问不打断制作。需要确认时可以说「先给我看方案」。'
  $('note').textContent=running?tip+'AI 对话可能计费。':
    mode==='discuss'?'发送需求给模型，可能计费。方案确认前不制作。':
    mode==='direct'?'制作可试玩的简版原型，可能计费。确认后再开发完整工程。':
    mode==='full'?'跳过原型确认，直接开发完整工程。多轮工具调用、修复和可选监督可能计费。':
    (project?.sample||project?.cli?'发送将新建作品':'仅保存到本机')+'，不会调用 AI'
}
document.querySelectorAll('#modes button').forEach(el=>el.onclick=()=>changeMode(el.dataset.mode))

$('pause').onclick=()=>decision(latestJob().stage==='paused'?'resume':'pause')
$('send').onclick=e=>{
  if(e.currentTarget.type!=='button')return
  e.preventDefault()
  if(active(latestJob())&&!$('text').value.trim()&&!busy)decision('stop')
}
function clearPicture() {
  $('image').value=''
  $('picture').hidden=true
  picture=null
}
$('picture').onclick=clearPicture
$('attach').onclick=()=>$('image').click()
$('image').onchange=()=>{
  const file=$('image').files[0]
  if(!file) return
  if(file.size>1500000) return error('请使用小于 1.5 MB 的图片。')
  if(!confirm('上传后将进入全平台共享素材库，所有创作者和 Agent 均可复用及剪辑。请确认有权共享这张图片。请勿上传隐私信息或违规内容。')) return clearPicture()
  const reader=new FileReader(), turn=sequence
  reader.onload=()=>{
    if(turn!==sequence) return
    const name=file.name.replace(/\.[^.]+$/,'').replace(/[^A-Za-z0-9_-]/g,'').slice(0,44)||'image-'+Date.now()
    picture={name,data:reader.result.split(',')[1],authorized:true}
    $('picture').textContent='正式工程素材 · user-'+name+'.webp（同名替换） ×'
    $('picture').hidden=false
  }
  reader.readAsDataURL(file)
}
$('promote').onclick=()=>{
  const v=project.versions.find(v=>v.id===current)
  if(!v || picture || current!==project.messages.at(-1)?.task || $('text').value.trim() ||
      JSON.stringify(project.genre)!==JSON.stringify(genre)) return error('请先发送或还原尚未提交的修改。')
  if(!confirm('确认当前原型和方案？将保留原型并启动独立工程。多轮 AI 工具调用、修复和可选监督可能计费。')) return
  save('projects/'+project.id+'/confirm-prototype',{revision:project.revision,token:latestJob().token,
    task:current,sha256:v.sha256})
}
async function downloadVersion(v,kind) {
  const url='/api/projects/'+project.id+'/versions/'+v.id+'/download/'+kind
  try {
    const response=await fetch(url,{headers:{'X-Studio-Request':'studio'}})
    if(!response.ok) throw Error()
    const a=document.createElement('a')
    a.href=URL.createObjectURL(await response.blob())
    a.download='game-'+v.id.slice(0,8)+'-'+kind+'.zip'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  } catch { error('下载失败，请检查文件完整性和版本。') }
}
function decision(action) {
  if(!['pause','stop','cancel'].includes(action) && (picture || $('text').value.trim() ||
      JSON.stringify(genre)!==JSON.stringify(project.genre))) {
    error('有未发送的文字或分类修改，请先发送或还原。')
    return
  }
  const draft=$('text').value
  const selectedGenre=genre
  save('projects/'+project.id+'/decision',{revision:project.revision,token:latestJob().token,action},
    !$('details').hidden).then(()=>{
      $('text').value=draft
      updateSend()
      selectGenre(selectedGenre)
    })
}
function receipt(panel,call) {
  for(const item of call.switches||[]) {
    add(panel,'small',item.reason+' · 已切换至 '+item.next)
    receipt(panel,item)
  }
  if(call.interrupted && !call.model) add(panel,'small','步骤中断 · 费用未确认')
  if(call.validationError)add(panel,'small',call.validationError,'warning')
  if(!call.model) return
  const usage=call.usage
  const amount=usage?.counts?.llm_priced && usage.quality==='actual'?'$'+usage.actual_usd.llm:'费用未确认'
  add(panel,'small',[call.model,call.thinking,amount].filter(Boolean).join(' · '))
}
function updateFold(node){
  if(!node.foldButton)return
  const long=node.textContent.length>110||node.textContent.split('\n').length>4
  node.foldButton.hidden=!long
  node.classList.toggle('shortened',long&&!node.foldOpen)
  node.foldButton.textContent=node.foldOpen?'收起':'展开全文'
  node.foldButton.setAttribute('aria-expanded',String(!!node.foldOpen))
}
function messageText(panel,text,cls,key){
  const node=add(panel,'p',text,cls)
  node.dataset.fold=key
  node.foldButton=button(panel,'展开全文',()=>{
    node.foldOpen=!node.foldOpen
    updateFold(node)
    if(!node.foldOpen)node.scrollIntoView({block:'nearest'})
  },'foldButton')
  updateFold(node)
  return node
}
const comparisons=new Map()
function compareFiles(card,v,key){
  const base=project.versions.findIndex(b=>b.id===v.baseline)
  if(base<0||!v.sourceHash)return
  const box=add(card,'details','','fileDiff')
  box.dataset.fold=key+'-files'
  const label='与 V'+(base+1)+' 对比'
  const summary=add(box,'summary',label+' · 查看文件改动')
  const list=add(box,'div','','stepList')
  const path='projects/'+project.id+'/versions/'+v.id+'/changes'
  box.ontoggle=async()=>{
    if(!box.open||!box.isConnected)return
    list.textContent='正在核对两个检查点…'
    try{
      const cacheKey=path+'/'+v.sourceHash
      if(!comparisons.has(cacheKey))comparisons.set(cacheKey,api(path).catch(e=>{comparisons.delete(cacheKey);throw e}))
      const data=await comparisons.get(cacheKey)
      if(data.source!==v.sourceHash||data.baseline!==v.baseline){
        comparisons.delete(cacheKey)
        list.textContent='检查点已更新，请重新展开。'
        return
      }
      summary.textContent=label+' · '+(data.changes.length?data.changes.length+' 个文件有改动':'文件无变化')
      list.replaceChildren()
      for(const item of data.changes){
        const line=add(list,'div','','stepItem')
        add(line,'span',item.kind)
        add(line,'code',item.name)
      }
      add(list,'div','当前检查点共 '+data.total+' 个文件')
    }catch(e){list.textContent=e.message}
  }
}
function answer(panel,job,last,full=false) {
  const card=add(panel,'div','','answer')
  const p=job.plan
  const key='turn-'+project.messages.findIndex(m=>m.ai===job)
  add(card,'strong','创游 · '+(job.kind==='project'?'正式工程 · ':'')+jobStage(job))
  if(isPatch(job)){
    const i=project.versions.findIndex(v=>v.id===job.baseline.id)
    add(card,'small',(i>=0?'沿用 V'+(i+1)+' 源码':'沿用已有源码')+' · '+(p.changes?.scope||'局部修改'),'update')
  }
  if(!full&&last&&active(job)&&!p){
    messageText(card,'','writing',key+'-reply').dataset.stream=project.id+'-'+project.revision
  }
  const handoff=job.authorization==='prototype'&&!full
  if(handoff)add(card,'p','沿用已确认的原型方案，单独开发正式工程。','reply')
  else if(p) messageText(card,p.reply,'reply',key+'-reply')
  if(p?.status==='ready'&&!handoff) {
    const summary=add(card,'details','','summary')
    summary.dataset.fold=key+'-plan'
    summary.open=full
    add(summary,'summary',isPatch(job)?'修改范围与回归检查':'创作方向 · '+p.checks.length+' 项试玩检查')
    for(const check of p.changes?.checks||[])add(summary,'p','本次验证 · '+check)
    add(summary,'p',p.intent)
    add(summary,'p',p.design)
    if(p.prototype && job.kind!=='project') {
      add(summary,'strong','这次原型验证什么')
      add(summary,'p',p.prototype)
    }
    if(p.artDirection) {
      add(summary,'strong','美术与交互')
      add(summary,'p',p.artDirection)
    }
    for(const item of p.mediaPlan||[])add(summary,'p',item.use+' · '+({image:'生图',video:'视频',library:'素材库',draw:'程序绘制'})[item.source]+' · '+item.reason)
    for(const [title,items] of [['内容与进阶',p.progression],['规则边界',p.ruleRisks],['明确需求',p.commitments],['明确排除',p.exclusions],['必须保留',p.invariants],['正式版要求',p.backlog],['建议 · 未纳入本稿',p.suggestions]]) {
      if(items?.length) {
        add(summary,'strong',title)
        items.forEach(c=>add(summary,'p','· '+c))
      }
    }
    if(p.assumptions.length) {
      add(summary,'strong','AI 补充')
      add(summary,'p',p.assumptions.join(' · '))
    }
    add(summary,'strong','试玩时检查')
    p.checks.forEach(c=>add(summary,'p','· '+c))
  }
  if(job.error) messageText(card,job.error,'warning',key+'-error')
  const task=project.messages.find(m=>m.ai===job)?.task
  const version=project.versions.find(item=>item.id===task)
  const v=last && version
  const evidence=v?.evidence?.at(-1)
  if(evidence?.reusedBuild) add(card,'small','已复用第 '+evidence.reusedBuild+' 次的构建和规则测试'+
    (evidence.reusedPlayback?'、试玩记录与截图':''),'update')
  if(evidence?.reusedSoundPlan) add(card,'small','沿用本稿声音方案和玩法检查点','update')
  if(evidence?.audioReview?.warning) add(card,'p',evidence.audioReview.warning,'warning')
  const pausedQA=job.stage==='failed' && v?.step==='acceptance'
  const saved=pausedQA?(v.hasSource?'工程源码':v.baseline?'本稿方案和上版源码':'本稿方案'):
    job.kind!=='project' && v?.hasSource && job.stage!=='ready'?'完整源码':job.saved
  if(last && saved) add(card,'small','最近保存 · '+saved,'update')
  if(full && last && v?.files?.length) {
    add(card,'small','已保存 '+v.files.length+' 个工程文件 · '+v.files.slice(-3).join('、'))
  }
  if(isPatch(job)){
    if(version?.baseline)compareFiles(card,version,key)
  }else if(p?.status==='ready' && last && project.revision>1 && !handoff) {
    const choice=p.strategy==='recheck'?'复用源码，重新试玩':p.strategy==='rebuild'?'重新设计与制作':
      job.baseline?'在已有源码上修改':'从方案继续'
    add(card,'small','本次处理 · '+choice)
  }
  if(full) {
    if(job.authorization) add(card,'small',job.authorization==='direct'?'直接委托':'用户已确认本稿')
    job.calls.forEach(call=>receipt(card,call))
  }
  if(!last) return
  if(!full&&(project.history?.length||active(job))){
    const steps=add(card,'details','','process')
    steps.dataset.fold=key+'-process'
    drawTimeline(steps,active(job)&&activity?.timeline?activity:project)
  }
  if(!full&&active(job))add(card,'p',jobStage(job),'now').id='now'
  if(job.stage==='awaiting') {
    add(card,'small','确认后将调用模型制作，可在预算内多轮修复，可能计费。')
    button(card,'确认制作',()=>decision('confirm'),'primary')
    button(card,'暂不制作',()=>decision('cancel'))
  }
  if(job.stage==='clarify') add(card,'small','在下方补充想法，再发送给 AI。')
  if(active(job)) {
    if(full)add(card,'small','可以离开此页。停止后不再派发下一步，已有请求仍可能计费。')
    if(full && !['stopping','pausing'].includes(job.stage)) button(card,'暂停任务',()=>decision('pause'))
  }
  if(job.stage==='paused') {
    add(card,'small','已暂停。可先提问或修改方案，继续时可能重新调用模型。')
    if(full) button(card,'继续任务',()=>decision('resume'))
  }
  if(job.stage==='failed') {
    if(evidence?.reviewRequired)add(card,'p','同一路径反复失败。可在下方说明期望的操作结果，或沿用原要求继续核查。','warning')
    const resume=v?.kind==='project' && v.hasSource
    add(card,'small',pausedQA?'独立测试设计未完成。继续时先补验收用例，沿用本稿方案。模型调用可能计费。':resume?'沿用本稿源码和用例，核对并复用已通过的步骤。继续调用模型可能计费。':'已保留当前进度。继续可能重新请求模型并计费。')
    button(card,pausedQA?'继续设计验收用例':resume?'从检查点继续本稿':'重试当前步骤',()=>decision('retry'),'primary')
    if(resume && v.acceptance && /qa-\d+-/.test(v.error||'')) {
      if(v.error?.startsWith('qa-') && v.error.includes('操作后未观察到预期变化')) {
        button(card,'请独立测试复核断言并重放',()=>decision('reassert'))
        add(card,'small','将调用模型核对相邻状态。保留所有操作和期望值，只允许调整哪一项必须发生变化。')
      }
      add(card,'small','仅在验收要求有误时另起新稿。发送后会重新策划，保留原稿。')
      button(card,'另起新稿讨论验收',()=>{
        if($('text').value.trim() || picture) return error('请先处理输入框中未发送的内容。')
        tab(false)
        changeMode('discuss')
        $('text').value='保留已确认的玩法和功能，沿用当前工程检查点。请重新设计独立验收，修复失败项并重测。'
        $('text').focus()
      })
    }
  }
  if(job.kind==='project' && v?.hasSource && ['failed','paused','stopped'].includes(job.stage)) {
    if(job.stage==='stopped') {
      add(card,'small','继续本稿会恢复已保存的工程，后续模型调用可能计费。')
      button(card,'从检查点继续本稿',()=>decision('resume'),'primary')
    }
    button(card,'仅构建并复验（不调用模型）',()=>decision('retest'))
  }
  if(job.stage==='ready') {
    if(job.kind==='project') {
      add(card,'small','独立构建、规则测试与试玩动作已通过。请复核其余规则和手感。')
      button(card,'下载源码',()=>downloadVersion(v,'source'))
      button(card,'下载 Web 成品',()=>downloadVersion(v,'web'))
    } else add(card,'small','请试玩原型，选择快速原型继续调整，或在试玩区确认后开发完整工程。')
  }
}
function historyPanel() {
  const history=$('history')
  const same=project.id&&history.dataset.project===project.id&&history.dataset.rev===String(project.revision)
  const scroll=same&&history.scrollHeight-history.scrollTop-history.clientHeight>65?history.scrollTop:null
  const expanded=new Set(same?[...history.querySelectorAll('[data-fold]')].filter(n=>n.open||n.foldOpen).map(n=>n.dataset.fold):[])
  history.dataset.project=project.id||''
  history.dataset.rev=project.revision
  history.replaceChildren()
  const standalone=project.cli || project.sample
  if(standalone) add(history,'p',project.brief,'bubble')
  for(const m of project.messages) {
    const bubble=add(history,'p',m.text,'bubble')
    if(m.genre.length) add(bubble,'small',m.genre.join(' / '))
    for(const asset of m.assets||[]) add(bubble,'small',asset.path+' · '+asset.width+' × '+asset.height+' · '+asset.origin)
    if(m.ai) answer(history,m.ai,m===project.messages.at(-1))
    else if(m.task) add(history,'small','已准备任务 · '+m.task.slice(0,8))
    for(const note of m.dialogue||[]) {
      add(history,'p',note.text,'bubble')
      const reply=messageText(history,note.reply,'reply',note.request||'note-'+project.messages.indexOf(m)+'-'+m.dialogue.indexOf(note))
      if(note.pending){
        reply.dataset.stream=note.request
        reply.classList.add('writing')
      }
      if(note.receipt){
        const info=add(history,'details','','receipt')
        info.dataset.fold=reply.dataset.fold+'-receipt'
        add(info,'summary','查看调用记录')
        receipt(info,note.receipt)
      }
    }
  }
  if(following && following.project===project.id && !project.messages.some(
    m=>m.dialogue?.some(n=>n.request===following.requestId))){
    add(history,'p',following.text,'bubble')
    add(history,'small','正在理解你的消息…')
  }
  changeMode(mode)
  if(latestJob()) {
    for(const node of history.querySelectorAll('[data-fold]')){
      if(!expanded.has(node.dataset.fold))continue
      if(node.foldButton){node.foldOpen=true;updateFold(node)}
      else node.open=true
    }
    if(scroll!==null){history.scrollTop=scroll;return}
    const last=history.querySelector('.answer:last-child')
    history.scrollTop=latestJob().stage==='awaiting' && last?
      last.offsetTop-12:history.scrollHeight
    return
  }
  const author=add(history,'div',project.sample?'离线样例':project.id?'本地记录':'你想做什么游戏？','author')
  author.prepend(document.querySelector('.brand svg').cloneNode(true))
  if(project.sample) {
    add(history,'p','按住这朵云，试试把它揉散。松开手，它会慢慢聚回原来的样子。','reply')
    add(history,'p','切换晴空和晚霞，看看同一个玩法在不同场景里的效果。','reply')
    button(history,'立即试玩',()=>page(true),'mobile')
  } else if(project.cli) {
    add(history,'p','这是命令行任务，可查看原始需求、操作记录和最新进度。','reply')
  } else if(project.id) {
    add(history,'p','创意已保存在本机。可以继续补充，或到游戏方案中填写试玩要求。','reply')
  } else {
    add(history,'p','从一个动作或一种感觉开始。你可以先选游戏类型，也可以直接描述想法。','reply')
    for(const hint of ['把彩砂分到不同的瓶子里','单手玩一局没有倒计时的拼图','跟着节拍点亮星星']) {
      button(history,hint,()=>{ $('text').value=hint; $('text').focus() })
    }
  }
  if(project.id) button(history,'查看方案 →',()=>tab(true))
  history.scrollTop=history.scrollHeight
}
function detailsPanel() {
  releasesPanel()
  const panel=$('details')
  panel.replaceChildren()
  if(!project.id) {
    add(panel,'h2','还没有创意')
    button(panel,'写下创意',()=>tab(false))
    return
  }
  add(panel,'h3',project.sample?'样例方案':project.cli?'任务需求':'需求原文 · 第 '+project.revision+' 稿')
  messageText(panel,project.brief,'','brief')
  add(panel,'small','当前类型参考 · '+(project.genre.join(' / ')||'不限'))
  if(project.author)add(panel,'small','本机匿名作者 · '+project.author.slice(0,10))
  const latest=project.messages.at(-1)
  if(latest?.target) {
    const view={auto:'自动',mobile:'手机优先',desktop:'PC 优先',both:'双端兼容',portrait:'竖屏',landscape:'横屏',adaptive:'自适应'}
    add(panel,'small','制作目标 · '+view[latest.target.device]+' / '+view[latest.target.orientation])
  }
  if(latest?.ai) {
    const v=project.versions.find(item=>item.id===latest.task)
    const job=latest.ai
    const milestones=['需求已保存']
    if(job.plan?.status==='ready') milestones.push('方案已保存')
    if(v?.hasSource) milestones.push('源码已保存')
    if(job.stage==='ready') milestones.push('基础试玩通过')
    else milestones.push(v?.step==='preview' && job.stage==='building'?'正在检查试玩':jobStage(job))
    add(panel,'p',milestones.join(' → '),'summary')
    answer(panel,latest.ai,true,true)
  } else if(latest && !latest.task) {
    add(panel,'h3','试玩时要检查什么？')
    const checks=add(panel,'textarea','')
    checks.rows=3
    checks.maxLength=2000
    checks.placeholder='每行一项，例如松手后小球回到原位'
    checks.setAttribute('aria-label','试玩要求')
    checks.value=project.checks.join('\n')
    add(panel,'p','将全部需求原文、当前分类和试玩要求保存为命令行任务。不会启动制作或扣费。')
    button(panel,'准备本地任务',()=>save('projects/'+project.id+'/prepare',
      {revision:project.revision,checks:checks.value},true),'primary')
  } else {
    add(panel,'h3','试玩要求')
    project.checks.forEach(c=>add(panel,'p','· '+c))
  }
}
function releasesPanel(){
  const list=$('releases')
  list.replaceChildren()
  if(!project.versions.length){
    add(list,'h3','还没有版本')
    add(list,'p','开始制作后，原型和正式工程会按版本显示在这里。')
    button(list,'回到创意对话',()=>tab(false),'primary')
    return
  }
  add(list,'p','共 '+project.versions.length+' 个版本 · 切换试玩不会改变开发进度。','versionHint')
  for(const v of [...project.versions].reverse()){
    const i=project.versions.indexOf(v)
    const panel=add(list,'article','','release')
    panel.dataset.version=v.id
    const head=add(panel,'div','','line')
    add(head,'strong',versionName(v))
    add(head,'span',statuses[v.status]||v.status,'state '+v.status)
    const ops=add(panel,'div','','version-actions')
    const engine=v.engine&&(({phaser:'Phaser 3.90.0',three:'Three.js 0.180.0'})[v.engine]||'Canvas / DOM')
    add(panel,'small',[engine,v.tries?'尝试 '+v.tries+' 次':''].filter(Boolean).join(' · '))
    const steps={acceptance:'独立测试设计',sound:'声音设计',supervision:'最终源码监督',selftest:'开发自测',audio:'声音验收',visual:'视觉审查',preview:'浏览器检查',source:'准备原型',code:'编写工程',build:'独立构建与规则测试',package:'生成交付包'}
    if(v.step) add(panel,'small','最近步骤 · '+(steps[v.step]||v.step))
    if(v.error) messageText(panel,v.error,'warning',v.id+'-error')
    const latest=v.evidence?.at(-1)
    if(latest?.comparison) {
      const report=latest.comparison
      const audit=add(panel,'details','')
      add(audit,'summary','改稿对照 · '+(report.passed?'通过':'未通过')+' · 已核对 '+report.verified.length+' / '+Object.keys(report.paths).length+' 项')
      add(audit,'p',report.feedback||'等待补齐改稿证据')
      add(audit,'small','与上版对照 '+report.pairs.length+' 组画面 · 修改 '+(report.files||[]).length+' 个文件')
      for(const [id,paths] of Object.entries(report.paths))add(audit,'p',id+' · '+v.acceptance?.requirements[id]+' · '+paths.join('、'))
      for(const row of latest.tests||[])if(row.scenePerformance){
        const previous=row.baselinePerformance
        const from=previous?previous.maxGapMs+' → ':''
        const note=previous?'（上版 → 本版）':'（仅本版）'
        add(audit,'small',row.case+' · '+row.view+' · 最大帧间隔 '+from+row.scenePerformance.maxGapMs+' ms '+note)
      }
    }
    if(latest?.media) {
      const media=add(panel,'details','')
      add(media,'summary',latest.media.pending?'游戏素材检查 · 待试玩核对':'游戏素材检查 · '+latest.media.files.length+' 项素材')
      if(latest.media.techniques?.length) add(media,'p','试玩观察 · '+latest.media.techniques.join('、'))
      for(const item of latest.media.plan||[])add(media,'p',item.use+' · '+item.status+' '+item.observed.join('、'))
      for(const [kind,summary] of Object.entries(latest.media.tools)) add(media,'p',kind+' · '+summary)
      for(const item of latest.media.files) {
        add(media,'p',item.kind+' · '+item.origin+' · '+item.status)
        add(media,'small',[item.file,...Object.values(item.evidence)].join(' · '))
      }
      if(latest.audioReview) {
        const audio=latest.audioReview
        if(audio.warning) add(media,'p',audio.warning,'warning')
        add(media,'p','声音事件 '+audio.events+' 次 · '+(audio.feedback||audio.listening||audio.skipped||'待试听'))
      }
      add(media,'small',latest.media.pending?'已记录本稿调用，尚未核对成品中的使用情况。':'仅覆盖本次试玩路径。未请求生成也可以使用代码绘图或合成声音。')
    }
    if(v.acceptance) {
      const suite=v.acceptance
      const checks=add(panel,'details','')
      const prior=suite.priorPaths||[]
      add(checks,'summary','游戏测试报告 · '+suite.cases.length+' 条用例 · '+suite.manual.length+' 项待人工复核'+(prior.length?' · '+prior.length+' 条待对照上版':''))
      for(const [id,requirement] of Object.entries(suite.requirements)) add(checks,'p',id+' · '+requirement)
      suite.cases.forEach((c,j)=>add(checks,'p','qa-'+(j+1)+' · '+c.name+'（'+c.covers.join('、')+'）'))
      for(const rule of suite.ruleChecks||[])add(checks,'p',({progression:'内容进阶',invariant:'无关输入不影响结果',continuity:'跨帧连续性'}[rule.kind]||'规则边界')+' · '+rule.name+' · '+rule.samples.length+' 组输入')
      const replays=latest?.tests||[]
      for(const test of replays.filter(t=>t.entry))add(checks,'small','第 '+test.entry.level+' 关 · '+(test.entry.boss?'首领战 · ':'')+(test.entry.outcome==='retry'?'失败重试':'推进或结算')+' · 存档回放 · '+test.view)
      for(const test of replays.filter(t=>t.continuousRounds)) {
        add(checks,'small',test.case+' · '+test.view+' · 已额外连续复玩 '+test.continuousRounds+' 轮')
      }
      const layout=replays.flatMap(t=>Object.entries(t.layout||{}))
      if(layout.length) {
        const detail=add(checks,'details','')
        add(detail,'summary','布局抽查 · '+layout.length+' 张截图待核对')
        add(detail,'small','以下是浏览器采样提示，弹窗和动画可能暂时遮住控件。可在源码包的 screenshots 目录查看对应画面。')
        for(const [image,notes] of layout) {
          add(detail,'p',image)
          for(const item of notes)add(detail,'small',item.control+' · '+item.issues.join('、'))
        }
      }
      suite.manual.forEach(m=>add(checks,'p','待复核 · '+m.covers.join('、')+' · '+m.reason,'warning'))
      prior.forEach(p=>add(checks,'p','上版 '+p.case+' · '+p.name+'（上版 '+p.changed.join('、')+' 已改写或移除，未自动沿用整条路径）','warning'))
      const review=v.evidence.at(-1)?.visual
      const grade=review?.blocker?'视觉阻断':({manual:'视觉待复核',polish:'视觉打磨建议'}[review?.severity]||'截图抽查')
      if(review?.feedback) add(checks,'p',grade+' · '+review.feedback)
      else add(checks,'small',review?.skipped||'视觉审查尚未完成')
    }
    if(v.baseline) add(panel,'small','基于 V'+(project.versions.findIndex(b=>b.id===v.baseline)+1)+' 修改')
    if(v.viewport) add(panel,'small','检查视口 · '+v.viewport.width+' × '+v.viewport.height+' · '+(v.viewport.input==='touch'?'触摸':'鼠标'))
    if(v.status==='sample' || v.status==='preview_ready') {
      button(ops,'试玩 V'+(i+1),()=>{ showVersion(v.id); page(true) },'primary')
      if(!project.cli && v.status==='preview_ready' && ['project','prototype'].includes(v.kind)) {
        const more=add(panel,'details','')
        add(more,'summary','分享与复制')
        const result=add(more,'div','','version-actions')
        const output=add(more,'small','')
        async function act(action) {
          try {
            const rsp=await api('projects/'+project.id+'/versions/'+v.id,{revision:project.revision,sha256:v.sha256,action})
            output.textContent=action==='share'?'仅本机可访问，服务重启后失效。已打开的页面不受撤销影响。':'本机链接已撤销。'
            if(rsp.url) {
              const field=add(output,'input','')
              field.value=rsp.url
              field.readOnly=true
              field.setAttribute('aria-label','本机试玩链接')
              field.onclick=()=>field.select()
              field.select()
            }
          } catch(e){error(e.message)}
        }
        button(result,'创建试玩链接（仅本机）',()=>act('share'))
        button(result,'取消分享',()=>act('revoke'))
        button(result,'复制此版本为新作品',()=>{
          if($('text').value.trim()||picture||mark)return error('请先处理输入框中未发送的内容。')
          projectAction(v)
        })
      }
      if(v.kind==='project') {
        button(ops,'下载源码',()=>downloadVersion(v,'source'))
        button(ops,'下载 Web 成品',()=>downloadVersion(v,'web'))
      } else if(v.status==='preview_ready') add(panel,'small','浏览器检查通过，玩法仍待人工验证')
    } else if(!v.design && ['prepared','failed','interrupted'].includes(v.status)){
      add(panel,'small','将末尾路径换成可信的静态游戏目录，在仓库根目录执行')
      add(panel,'code','uv run --locked python -m pi_factory.game '+(v.tries?'resume ':'run ')+v.id+info.libraryArg+' --source /path/to/site')
    }
    if(v.brief) {
      const fold=add(panel,'details','')
      add(fold,'summary','查看该版本的开发需求')
      add(fold,'p',v.brief)
      for(const [name,note] of Object.entries(v.designNotes||{})) add(fold,'p',name+' · '+note)
      add(fold,'small',(v.genreHint||[]).join(' / ')||'类型不限')
      v.checks.forEach(c=>add(fold,'p','· '+c))
      if(v.actions.length) add(fold,'small','检查动作 · '+v.actions.map(a=>a.kind).join(' → '))
      renderBuildLog(panel,v)
    }
    panel.querySelectorAll('details').forEach((el,j)=>el.dataset.fold=v.id+'-'+j)
  }
}
function renderBuildLog(panel,v){
  const fold=add(panel,'details','')
  add(fold,'summary','构建与运行记录')
  if(v.files?.length) add(fold,'code',v.files.join('\n'))
  v.evidence.forEach(a=>{
    add(fold,'small','第 '+a.number+' 次 · '+(statuses[a.status]||a.status))
    receipt(fold,a)
    for(const review of a.reviews||[]) {
      const label=review.stale?'较早的检查点，未采纳':review.error?'未完成':review.blocker?'需修复':'未发现阻断问题'
      add(fold,'small','监督 · '+label+' · 检查点 '+review.sha256.slice(0,8))
      if(review.feedback||review.error) add(fold,'p',review.feedback||review.error)
      receipt(fold,review)
    }
    for(const [key,m] of Object.entries(a.metrics||{})) {
      add(fold,'small',(key==='build'?'独立构建':'开发')+' · '+m.seconds+' 秒 · '+(m.peakBytes?Math.ceil(m.peakBytes/1048576)+' MiB 峰值':'内存未记录'))
    }
    if(a.qaPlan) receipt(fold,a.qaPlan)
    for(const check of a.transitionReviews||[]) for(const decision of check.decisions||[]) {
      add(fold,'small','独立复核 · qa-'+check.case+' 第 '+decision.position+' 步 · '+decision.reason)
    }
    if(a.assertionReview) {
      add(fold,'small','独立断言复核 · '+(a.assertionReview.reason||'未确认'))
      receipt(fold,a.assertionReview)
    }
    if(a.reusedBuild) add(fold,'small','复用第 '+a.reusedBuild+' 次独立构建'+(a.reusedPlayback?'和试玩证据':''))
    if(a.reusedSoundPlan) add(fold,'small','已从本稿声音检查点继续')
    if(a.audioReview?.warning) add(fold,'p',a.audioReview.warning,'warning')
    for(const failure of a.audioReview?.listenerFailures||[])add(fold,'small',failure.model+' · '+failure.reason+(failure.cached?'（跳过请求）':''))
    if(a.audioReview?.listening)add(fold,'small','已完成试听 · '+a.audioReview.listener)
    if(a.visual) receipt(fold,a.visual)
    for(const test of a.tests||[]) {
      add(fold,'small',(test.case||'开发自测')+' · '+test.view+' · 通过 '+test.steps.length+' 步')
      const sample=test.performance
      if(sample) add(fold,'small','回放 '+(sample.elapsedMs/1000).toFixed(1)+' 秒 · 帧间隔 ≥ 50 ms '+
        sample.slow+'/'+sample.intervals+' 次 · 页面元素 '+sample.initialElements+' → '+sample.finalElements+'（含截图开销）')
    }
    if(a.error) add(fold,'p',a.error)
    if(a.defect) add(fold,'small',[a.defect.owner,a.defect.view,a.defect.position?'第 '+a.defect.position+' 步':'',...a.defect.screenshots].filter(Boolean).join(' · '))
    if(a.repairAdvice) add(fold,'p','返修建议 · '+a.repairAdvice.feedback)
    for(const check of a.feedbackReviews||[])add(fold,'small','操作反馈复核 · 第 '+check.position+' 步 · '+check.reason)
    if(a.retested?.length) add(fold,'small','已复验第 '+a.retested.join('、')+' 次的问题路径')
    if(a.status==='preview_ready') {
      add(fold,'code',info.library+'/'+v.id+'/'+a.source+'/site/index.html')
      add(fold,'code',info.library+'/'+v.id+'/'+a.number+'/preview.json')
    }
  })
  add(fold,'code',info.library+'/'+v.id+'/task.json')
}
$('phone').onclick=async()=>{
  const dialog=$('phoneShare'), host=$('phoneHost'), status=$('phoneStatus')
  const index=project.versions.findIndex(v=>v.id===current), v=project.versions[index]
  const path='projects/'+project.id+'/versions/'+v.id
  const base={revision:project.revision,sha256:v.sha256}
  let timer, pending=false
  $('phoneTitle').textContent='手机试玩 · V'+(index+1)
  host.replaceChildren()
  $('closePhone').onclick=()=>dialog.close()
  $('phoneUrl').onclick=()=> $('phoneUrl').select()
  dialog.onclose=()=>clearInterval(timer)
  function show(link,message){
    clearInterval(timer)
    $('phoneLink').hidden=$('revokePhone').hidden=!link
    $('openPhone').disabled=!host.value
    $('openPhone').textContent=link?'换新二维码':'生成二维码'
    $('phoneUrl').value=link?.url||''
    status.textContent=message
    if(!link) return
    $('phoneCode').src=link.qr
    const deadline=Date.now()+link.seconds*1000
    function tick(){
      const left=Math.ceil((deadline-Date.now())/1000)
      if(left<=0) return show(null,'链接已到期，可重新生成。')
      status.textContent='用手机浏览器扫码打开 · 剩余 '+Math.floor(left/60)+' 分 '+left%60+' 秒'
    }
    timer=setInterval(tick,1000)
    tick()
  }
  async function update(action){
    if(pending) return
    pending=true
    $('openPhone').disabled=$('revokePhone').disabled=true
    try{
      const data=await api(path+(action?'':'/mobile'),action?{...base,action,address:host.value}:undefined)
      if(!dialog.open || dialog.onclose!==cleanup) return
      if(!action){
        for(const [ip,name] of Object.entries(data.addresses)) host.add(new Option(ip+' · '+name,ip))
        show(data.link,host.value?'仅开放此版本的游戏文件。':'未找到局域网地址，请先连接 Wi-Fi。')
      }else if(action==='mobile') show(data,'')
      else show(null,'手机链接已撤销。')
    }catch(e){
      if(dialog.open && dialog.onclose===cleanup){
        clearInterval(timer)
        status.textContent=e.message+' 请重新打开窗口核对链接状态。'
      }
    }
    finally{
      pending=false
      if(dialog.onclose===cleanup){
        $('openPhone').disabled=!host.value
        $('revokePhone').disabled=false
      }
    }
  }
  const cleanup=dialog.onclose
  $('openPhone').onclick=()=>update('mobile')
  $('revokePhone').onclick=()=>update('closeMobile')
  show(null,'正在检查网络…')
  dialog.showModal()
  await update()
}
function showVersion(key, force=false) {
  const list=$('versions')
  const job=latestJob(),running=active(job)
  const draft='第 '+project.revision+' 稿 · '+(job?.stage==='planning'||isPatch(job)?jobStage(job):jobKind(job)+'开发中')
  list.replaceChildren()
  if(running)list.add(new Option('开发动态',working))
  project.versions.forEach(v=>{
    if(['sample','preview_ready'].includes(v.status))
      list.add(new Option(versionName(v),v.id))
  })
  list.value=key
  if(!list.value && list.length) list.selectedIndex=running?0:list.length-1
  current=list.value===working?'':list.value
  const selected=project.versions.find(v=>v.id===current)
  $('viewSource').hidden=!selected&&!running
  $('viewSource').textContent=selected?'正在试玩 '+versionName(selected):draft
  $('phone').hidden=!current || !project.messages.some(m=>m.task===current && m.ai?.stage==='ready')
  $('editVersion').hidden=!project.messages.length || !project.versions.some(v=>v.id===current && v.kind==='project')
  if($('edits').open && (current!==editTask || force)) closeEdits(false)
  if(project.id){
    sessionStorage.setItem('version:'+project.id,list.value)
    sessionStorage.setItem('latest:'+project.id,list.options[list.length-1]?.value||'')
  }
  const latest=project.versions.at(-1)
  $('promote').hidden=!(job?.stage==='ready' && current===project.messages.at(-1)?.task && latest?.kind==='prototype')
  const label=job?(job.stage==='building' && latest?.status==='running' && latest.step==='preview'?
    '正在检查试玩':jobStage(job)):latest?statuses[latest.status]:project.id?'草稿':'待输入'
  $('title').textContent=project.title||'游戏试玩'
  for(const card of $('releases').querySelectorAll('.release')){
    const playing=card.dataset.version===current
    card.classList.toggle('playingNow',playing)
    const label=card.querySelector('.state.preview_ready')
    if(label)label.textContent=playing?'正在试玩':'可试玩'
  }
  $('status').textContent=label
  $('status').classList.toggle('failed',(job?.stage||latest?.status)==='failed')
  $('empty').hidden=!!current
  list.hidden=!list.length || (running && list.length===1)
  frame.hidden=$('reset').disabled=!current
  $('wide').disabled=!current&&!running
  $('touch').disabled=!current
  $('instruction').textContent=project.sample?'按住云朵拖动，松手后复原':running?
    (current?'当前为已交付版本，'+draft:'开发画面按检查点和试玩步骤更新'):
    current?(job?.kind==='project'&&selected.kind==='prototype'?'当前为原型，正式工程状态见上方':'在画面内操作，点击重置可重新开始'):'在游戏方案中查看需求和任务状态'
  if(current) {
    const src=info.play+current+'/index.html?'+($('touch').checked?'touch=1&':'')+'debug=1'
    if(frame.src!==src || force){frameErrors=[];frame.src=src}
  } else {
    frame.removeAttribute('src')
    const panel=$('empty')
    panel.replaceChildren()
    add(panel,'h2',job||latest?label:'等待可玩版本')
    const tips={planning:'正在整理需求。你可以随时补充想法或暂停任务。',
      queued:'新要求已保存，正在等待上一步结束。你可以继续补充。',
      pausing:'正在结束当前步骤，已完成的成果会保留。',
      paused:'可以继续讨论或从上次保存的位置继续。',stopped:'已有记录已保留。'}
    add(panel,'p',job?.error?.slice(0,120)||tips[job?.stage]||(job?.plan?'请在左侧查看方案和下一步操作。':latest?'这里会显示已通过浏览器检查的版本。':'选择先讨论或直接制作，游戏完成后就能在这里试玩。'))
    button(panel,project.id?'查看游戏方案':'去写创意',()=>tab(!!project.id),'primary')
  }
  renderProgress()
  resize()
}
async function openProject(id, plan=false) {
  following=null
  const turn=++sequence
  // 下拉框已切换、作品数据尚未返回时，不能把新输入交给旧作品或被晚到的响应清空。
  const main=document.querySelector('main')
  main.inert=true
  $('projects').disabled=$('materials').disabled=$('text').disabled=true
  stream?.abort()
  stream=null
  activity=null
  comparisons.clear()
  streamTexts.clear()
  $('capture').querySelector('img').removeAttribute('data-frame')
  clearInterval(timer)
  error('')
  try {
    // 新建时立即切换到空白稿，避免列表响应晚到清空刚输入的内容。
    const next=id==='new' && info?info:await api('projects')
    if(turn!==sequence) return
    if(!next.items.some(x=>x.id===id) && id!=='new') id='cloud'
    const data=id==='new'?{messages:[],versions:[],revision:0,genre:[]}:await api('projects/'+id)
    if(turn!==sequence) return
    project=data
    mark=null
    $('clearMark').hidden=true
    if($('edits').open)closeEdits(false)
    info=next
    const numbers=new Map()
    for(const item of [...info.items].reverse()){
      if(!item.copy)continue
      item.copyNumber=(numbers.get(item.source)||0)+1
      numbers.set(item.source,item.copyNumber)
    }
    projectHeader()
    $('releases').scrollTop=$('details').scrollTop=0
    localStorage.setItem('project',id)
    $('text').value=''
    clearPicture()
    pending=null
    mode=latestJob()?'discuss':'draft'

    selectGenre(project.cli||project.sample?[]:project.genre)
    tab(plan)
    historyPanel()
    detailsPanel()
    const newest=project.versions.filter(v=>['sample','preview_ready'].includes(v.status)).at(-1)
    const saved=sessionStorage.getItem('latest:'+id)===newest?.id?sessionStorage.getItem('version:'+id):null
    showVersion(active(latestJob())?working:saved)
    subscribe(turn)
    if(project.id && !project.sample) timer=setInterval(async()=>{
      if(busy || polling || turn!==sequence || document.hidden) return
      polling=true
      try {
        const fresh=await api('projects/'+id)
        if(turn!==sequence || busy) return
        if(fresh.revision!==project.revision) {
          if(!$('text').value && !picture && fresh.messages[project.revision-1]?.dialogue?.some(d=>d.reply.startsWith('已合并至第'))) {
            await openProject(id)
            return
          }
          error('另一页面已更新需求，请刷新后继续。')
          return
        }
        if(fresh.title!==project.title){
          project.title=$('title').textContent=fresh.title
          info.items.find(x=>x.id===id).title=fresh.title
          projectHeader()
        }
        if(JSON.stringify(fresh.versions)!==JSON.stringify(project.versions) ||
           (!active(latestJob())&&JSON.stringify(fresh.history)!==JSON.stringify(project.history)) ||
           JSON.stringify(fresh.messages)!==JSON.stringify(project.messages)) {
          const checks=document.querySelector('#details textarea')
          const prev=project.versions.at(-1)
          project=fresh
          info.items.find(x=>x.id===id).versions=fresh.versions.length
          const folds=()=>document.querySelectorAll('#details [data-fold],#releases [data-fold]')
          const open=new Map([...folds()].map(n=>[n.dataset.fold,n.open??n.foldOpen]))
          historyPanel()
          detailsPanel()
          for(const node of folds()){
            if(!open.has(node.dataset.fold))continue
            if(node.foldButton){node.foldOpen=open.get(node.dataset.fold);updateFold(node)}
            else node.open=open.get(node.dataset.fold)
          }
          const updated=document.querySelector('#details textarea')
          if(checks && updated) updated.value=checks.value
          const next=fresh.versions.at(-1)
          showVersion(next?.status==='preview_ready' &&
            (prev?.status!=='preview_ready'||prev.id!==next.id)?null:current)
          if(needsStream())subscribe(turn)
          else stream?.abort()
        }
      } catch { if(turn===sequence) error('本地服务已断开，请检查终端并刷新。') }
      finally {polling=false}
    },1300)
  } catch(e){
    if(turn===sequence){
      if(project) $('projects').value=project.id||'new'
      error(e.message)
    }
  } finally {
    if(turn===sequence){
      main.inert=false
      $('projects').disabled=busy
      $('materials').disabled=false
      $('text').disabled=busy
    }
  }
}
async function followMessage(body){
  // 等待 Pi 时保持实时画面、暂停和停止可用。迟到的答复不得切回旧作品。
  const turn=sequence
  following=body
  $('text').value=''
  $('text').disabled=true
  historyPanel()
  $('history').scrollTop=$('history').scrollHeight
  try{
    const result=await api('messages',body)
    if(turn===sequence&&!busy){
      following=null
      await openProject(result.id)
    }
  }catch(e){
    if(turn===sequence&&!busy){
      following=null
      $('text').value=body.text
      historyPanel()
      error(e.message)
    }
  }finally{
    if(following===body)following=null
    if(turn===sequence&&!busy)$('text').disabled=false
  }
}
async function save(path,body,plan=false) {
  if(busy) return
  if(body.mode==='follow')return followMessage(body)
  busy=true
  $('projects').disabled=$('new').disabled=$('text').disabled=true
  try {
    const result=await api(path,body)
    await openProject(result.id,plan)
  } catch(e){ changeMode(mode); error(e.message) }
  finally{ busy=false; $('projects').disabled=$('new').disabled=$('text').disabled=false }
}
$('composer').onsubmit=e=>{
  e.preventDefault()
  const editable=project && !project.sample && !project.cli
  if(!project || busy || !$('text').value.trim()) return
  const body={project:editable?project.id:null,revision:editable?project.revision:0,text:$('text').value,genre,
    mode:mark?'discuss':live()?'follow':mode}
  if(picture) body.picture=picture
  if(mark) body.mark=mark
  const fingerprint=JSON.stringify(body)
  if(pending?.fingerprint!==fingerprint)
    pending={fingerprint,id:crypto.randomUUID().replaceAll('-','')}
  save('messages',{...body,requestId:pending.id})
}
$('text').onkeydown=e=>{
  if(e.key==='Enter' && !e.isComposing && !e.shiftKey) {
    e.preventDefault()
    if($('text').value.trim())$('composer').requestSubmit()
  }
}
$('text').oninput=()=>{error('');updateSend()}
$('error').onclick=()=>error('')
$('genre').onclick=()=>picker($('picker').hidden)
$('clear').onclick=()=>selectGenre([])
$('done').onclick=()=>picker(false)
document.addEventListener('pointerdown',e=>{
  if(!e.target.closest('#picker,#genre')) picker(false)
})
window.addEventListener('message',e=>{
  if(e.source===frame.contentWindow && e.data?.type==='preview-error' && typeof e.data.message==='string'){
    frameErrors=[...frameErrors.slice(-3),e.data.message.slice(0,150)]
  }
  if(e.source===frame.contentWindow && e.data==='touch-unavailable' && $('touch').checked)
    error('当前浏览器无法模拟触摸，请使用 Chrome 或关闭模拟触摸。')
})
document.onkeydown=e=>{
  if(e.key==='Escape' && $('sizeButton').getAttribute('aria-expanded')!=='true') {picker(false);document.body.classList.remove('wide')}
}
$('new').onclick=()=>openProject('new')
$('versions').onchange=e=>showVersion(e.target.value)
$('reset').onclick=()=>showVersion(current,true)
$('touch').onchange=()=>showVersion(current,true)
$('wide').onclick=()=>document.body.classList.toggle('wide')
$('chat').onclick=()=>tab(false)
$('plan').onclick=()=>tab(true)
$('manage').onclick=()=>tab(false,true)
$('evidence').onclick=()=>{
  document.body.classList.remove('wide')
  tab(false,true)
  $('releases').querySelector('.playingNow')?.scrollIntoView({block:'nearest'})
}
$('createTab').onclick=()=>page(false)
$('playTab').onclick=()=>page(true)

function resize() {
  const w=stage.clientWidth,h=stage.clientHeight
  if(!w || !h) return
  const fixed=!!$('device').value
  const width=fixed?Number($('width').value):w
  const height=fixed?Number($('height').value):h
  if(fixed && (![width,height].every(v=>Number.isInteger(v)&&v>=240&&v<=4096))) {
    $('scale').textContent='请输入 240 至 4096 的整数'
    return
  }
  const scale=Math.min(1,w/width,h/height)
  stage.classList.toggle('fixed',fixed)
  frame.style.width=width+'px'
  frame.style.height=height+'px'
  frame.style.transform='translate(-50%,-50%) scale('+scale+')'
  $('scale').textContent=width+' × '+height+' · '+Math.round(scale*100)+'%'
}
function setupSizes(){
  const select=$('device'),trigger=$('sizeButton'),menu=$('sizeMenu')
  if(!menu.showPopover)return // 老浏览器仍可用原生选择器。
  const items=Array.from(select.options,option=>{
    const [kind,dimensions]=option.text.split(' · ')
    const item=button(menu,'',()=>{
      select.value=option.value
      select.dispatchEvent(new Event('change'))
      menu.hidePopover()
      ;(option.value==='custom'?$('width'):trigger).focus()
    })
    item.setAttribute('role','option')
    item.tabIndex=-1
    item.dataset.kind=kind
    add(item,'span','', 'screenIcon').setAttribute('aria-hidden','true')
    const label=add(item,'span',kind)
    if(dimensions)add(label,'small',dimensions)
    else if(!option.value)add(label,'small','跟随试玩区域')
    else add(label,'small','输入宽高')
    add(item,'span','✓','tick').setAttribute('aria-hidden','true')
    return item
  })
  function sync(){
    const option=select.selectedOptions[0]
    $('sizeName').textContent=option.text
    trigger.setAttribute('aria-label','试玩尺寸，'+option.text)
    trigger.dataset.kind=items[select.selectedIndex].dataset.kind
    items.forEach((item,i)=>item.setAttribute('aria-selected',String(i===select.selectedIndex)))
  }
  function position(){
    if(!menu.matches(':popover-open'))return
    const r=trigger.getBoundingClientRect()
    const above=r.top-18,below=innerHeight-r.bottom-18
    const up=below<menu.scrollHeight+2 && above>below
    menu.style.maxHeight=Math.max(80,up?above:below)+'px'
    menu.style.left=Math.max(10,Math.min(r.left,innerWidth-menu.offsetWidth-10))+'px'
    menu.style.top=(up?r.top-8-menu.offsetHeight:r.bottom+8)+'px'
  }
  menu.ontoggle=()=>{
    const open=menu.matches(':popover-open')
    trigger.setAttribute('aria-expanded',String(open))
    if(open){
      position()
      items[select.selectedIndex].focus()
    }
  }
  menu.onkeydown=e=>{
    const i=items.indexOf(document.activeElement)
    const next={ArrowUp:i-2,ArrowDown:i+2,ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:items.length-1}[e.key]
    if(e.key==='Tab'){menu.hidePopover();trigger.focus()}
    if(next===undefined)return
    e.preventDefault()
    items[Math.max(0,Math.min(next,items.length-1))].focus()
  }
  trigger.onkeydown=e=>{
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();menu.showPopover()}
  }
  window.addEventListener('resize',position)
  window.addEventListener('scroll',position,true)
  select.addEventListener('change',sync)
  select.hidden=true
  menu.hidden=trigger.hidden=false
  sync()
}
setupSizes()
$('device').onchange=e=>{
  const value=e.target.value
  $('custom').hidden=value!=='custom'
  if(value && value!=='custom') [$('width').value,$('height').value]=value.split('x')
  resize()
}
$('rotate').onclick=()=>{
  const w=$('device').value?$('width').value:stage.clientWidth
  $('width').value=$('device').value?$('height').value:stage.clientHeight
  $('height').value=w
  $('device').value='custom'
  $('device').dispatchEvent(new Event('change'))
}
$('width').oninput=$('height').oninput=resize
new ResizeObserver(resize).observe(stage)
// 跨来源 iframe 移出时 Chrome 可能只向父页面派发移动与抬起事件。
function leaveStage() {
  if(!frame.hidden) frame.contentWindow.postMessage('leave-stage','*')
}
document.addEventListener('pointermove',e=>{ if(e.buttons && e.target!==frame) leaveStage() })
document.addEventListener('pointerup',leaveStage)
window.addEventListener('blur',()=>{if(document.activeElement!==frame) leaveStage()})
let editTask,mark,frameErrors=[]
$('clearMark').onclick=()=>{mark=null;$('clearMark').hidden=true}
function closeEdits(restore=true){
  $('edits').close()
  editTask=null
  if(restore) showVersion(current,true)
}
$('discardEdit').onclick=()=>closeEdits()
$('editVersion').onclick=async()=>{
  const task=current, id=project.id, rev=project.revision
  const v=project.versions.find(v=>v.id===task)
  const path='projects/'+id+'/versions/'+task+'/edit'
  const dialog=$('edits'),fields=$('editFields'),status=$('editState')
  try{
    const data=await api(path)
    if(task!==current||project.id!==id||rev!==project.revision)return
    editTask=task
    dialog.classList.remove('compact')
    fields.replaceChildren()
    const inputs={}
    const editable=project.messages.at(-1).task===task && latestJob()?.stage==='ready'
    const tunable=editable && Object.keys(data.parameters).length>0
    status.textContent=!editable?'历史版本只读，请切回最新稿调整。':tunable?'预览只影响当前试玩。保存后单独构建和复验，无需模型。':'本版没有声明可调参数。'
    for(const [key,item] of Object.entries(data.parameters)){
      const row=add(fields,'label',''),info=add(row,'span',item.label+' · '+item.unit)
      add(info,'small',item.min+' – '+item.max+' · 步长 '+item.step+' · 默认 '+item.default)
      const input=inputs[key]=add(row,'input','')
      Object.assign(input,{type:'number',min:item.min,max:item.max,step:item.step,value:item.value,required:true,disabled:!editable})
    }
    for(const [action,enabled] of Object.entries({undo:data.undo,redo:data.redo,try:tunable,save:tunable})){
      const b=$(action+'Edit')
      b.disabled=!editable||!enabled
      b.onclick=async()=>{
        if(['save','try'].includes(action)&&Object.values(inputs).some(el=>!el.reportValidity()))return
        if(action!=='try'&&($('text').value||picture||mark)){status.textContent='请先处理对话框里未提交的更改。';return}
        const values=['save','try'].includes(action)?Object.fromEntries(Object.entries(inputs).filter(([k,i])=>data.parameters[k].value!==i.valueAsNumber).map(([k,i])=>[k,i.valueAsNumber])):{}
        b.disabled=true
        try{
          const result=await api(path,{revision:rev,sha256:v.sha256,action:action==='try'?'preview':action,values})
          if(task!==editTask||project.id!==id)return
          if(result.preview){
            frame.src=result.preview+($('touch').checked?'?touch=1':'')
            $('viewSource').textContent=versionName(v)+' · 调参草稿'
            status.textContent='正在试玩草稿，取消后恢复原版。'
            $('discardEdit').textContent='取消预览'
            dialog.classList.add('compact')
          }else{closeEdits();await openProject(id)}
        }catch(e){status.textContent=e.message}finally{b.disabled=false}
      }
    }
    for(const [el,items] of [[$('changes'),data.changes],[$('usedAssets'),data.assets]]){
      el.replaceChildren()
      if(!items.length)add(el,'small','暂无记录')
      for(const x of items)add(el,'small',(x.kind||Math.ceil(x.bytes/1024)+' KB')+' · '+x.name)
    }
    const select=$('shot'),canvas=$('annotate'),ctx=canvas.getContext('2d')
    $('feedbackBox').open=false
    $('feedbackBox').hidden=!data.frames.length
    select.replaceChildren()
    data.frames.forEach(s=>select.add(new Option(s.view+' · '+(s.step?'第 '+s.step+' 步':'首屏'),s.file)))
    let img,begin,box,request=0
    function draw(){
      ctx.drawImage(img,0,0)
      if(!box)return
      const [a,b,c,d]=box.map((x,i)=>x*(i%2?canvas.height:canvas.width))
      ctx.strokeStyle='#ff3b57';ctx.lineWidth=4
      if(Math.hypot(a-c,b-d)<7){ctx.beginPath();ctx.arc(a,b,14,0,Math.PI*2);ctx.stroke()}
      else ctx.strokeRect(a,b,c-a,d-b)
    }
    select.onchange=async()=>{
      const seq=++request
      $('useNote').disabled=true
      box=begin=img=null
      canvas.width=1
      try{
        const response=await fetch('/api/'+path+'?frame='+encodeURIComponent(select.value),{headers:{'X-Studio-Request':'studio'}})
        const bitmap=await createImageBitmap(await response.blob())
        if(task!==editTask||seq!==request)return
        img=bitmap;canvas.width=img.width;canvas.height=img.height;draw()
      }catch{status.textContent='截图暂时无法加载。'}
    }
    $('feedbackBox').ontoggle=()=>{if($('feedbackBox').open)select.onchange()}
    const point=e=>[e.offsetX/canvas.clientWidth,e.offsetY/canvas.clientHeight].map(x=>Math.min(1,Math.max(0,x)))
    canvas.onpointerdown=e=>{if(img){begin=point(e);canvas.setPointerCapture(e.pointerId)}}
    canvas.onpointermove=e=>{if(begin){box=[...begin,...point(e)];draw()}}
    canvas.onpointerup=e=>{if(begin){canvas.onpointermove(e);begin=null;$('useNote').disabled=false}}
    $('useNote').onclick=()=>{
      if(!box)return
      mark={task,sha256:v.sha256,file:select.value,box,errors:frameErrors}
      $('clearMark').hidden=false
      $('clearMark').textContent='附截图标注'+(frameErrors.length?'和 '+frameErrors.length+' 条报错':'')+' ×'
      $('text').value+='【标注 '+select.selectedOptions[0].text+'】'
      changeMode('discuss');closeEdits();tab(false);page(false);$('text').focus()
    }
    $('discardEdit').textContent='关闭'
    dialog.show()
  }catch(e){error(e.message)}
}
openProject(localStorage.getItem('project')||'cloud')
function sharedMaterials(){
  const canvas=$('layers'), ctx=canvas.getContext('2d'), layers=[],listbox=$('layerName'),scale=$('layerScale')
  let selected,drag,owner
  function paint(exporting=false){
    ctx.clearRect(0,0,canvas.width,canvas.height)
    for(const l of layers){
      l.w=l.scale*canvas.width/100
      l.h=l.w*l.image.height/l.image.width
      ctx.drawImage(l.image,l.x-l.w/2,l.y-l.h/2,l.w,l.h)
    }
    if(exporting)return
    if(selected){
      ctx.strokeStyle='#6452ed';ctx.lineWidth=3
      ctx.strokeRect(selected.x-selected.w/2,selected.y-selected.h/2,selected.w,selected.h)
      scale.value=selected.scale
    }
    listbox.replaceChildren(...layers.map((l,i)=>new Option((i+1)+' · '+l.name,String(i))))
    listbox.selectedIndex=layers.indexOf(selected)
    for(const b of [scale,listbox,$('raiseLayer'),$('dropLayer'),$('attachBoard')])b.disabled=!selected
  }
  const point=e=>[e.offsetX*canvas.width/canvas.clientWidth,e.offsetY*canvas.height/canvas.clientHeight]
  canvas.onpointerdown=e=>{
    const [x,y]=point(e)
    const l=layers.findLast(l=>Math.abs(x-l.x)<=l.w/2&&Math.abs(y-l.y)<=l.h/2)
    if(!l)return
    selected=l;drag=[x-l.x,y-l.y];canvas.setPointerCapture(e.pointerId);paint()
  }
  canvas.onpointermove=e=>{
    if(!drag)return
    const [x,y]=point(e)
    selected.x=Math.min(960,Math.max(0,x-drag[0]))
    selected.y=Math.min(640,Math.max(0,y-drag[1]))
    paint()
  }
  canvas.onlostpointercapture=()=>{drag=null}
  listbox.onchange=()=>{selected=layers[listbox.selectedIndex];paint()}
  scale.oninput=()=>{selected.scale=scale.valueAsNumber;paint()}
  $('raiseLayer').onclick=()=>{layers.splice(layers.indexOf(selected),1);layers.push(selected);paint()}
  $('dropLayer').onclick=()=>{layers.splice(layers.indexOf(selected),1);selected.image.close();selected=layers.at(-1);paint()}
  $('attachBoard').onclick=()=>{
    if(live()||picture){$('layerNote').textContent='请先等当前稿完成或移除已附的图片。';return}
    paint(true)
    const name='board-'+Date.now()
    picture={name,data:canvas.toDataURL('image/webp',.92).split(',')[1],authorized:true}
    paint()
    $('picture').textContent='正式工程素材 · user-'+name+'.webp ×'
    $('picture').hidden=false
    dialog.close();tab(false);page(false);$('text').focus()
  }
  paint()
  const dialog=$('materialPicker'),preview=$('materialPreview'),list=$('materialList')
  const count=$('materialCount'),prev=$('materialPrev'),next=$('materialNext')
  let url,offset=0,seq=0,player=0
  function clear(){
    player++
    preview.querySelector('audio,video')?.pause()
    preview.replaceChildren()
    if(url)URL.revokeObjectURL(url)
    url=null
  }
  async function inspect(item){
    clear()
    const id=player
    preview.textContent='正在读取素材…'
    try{
      const response=await fetch('/api/materials/'+item.id,{headers:{'X-Studio-Request':'studio'}})
      if(!response.ok)throw Error('素材暂时不可用')
      const blob=await response.blob()
      if(id!==player)return
      preview.replaceChildren()
      url=URL.createObjectURL(blob)
      if(item.kind!=='resource'){
        const media=add(preview,item.kind==='image'?'img':item.kind==='video'?'video':'audio','')
        media.controls=true
        media.src=url
      }
      const link=add(preview,'a','下载 · '+item.title)
      link.href=url
      link.download=item.title+'.'+item.ext
      if(item.kind==='image')button(preview,'添加到画布',async()=>{
        if(layers.length>=12){preview.append('最多叠放 12 张图');return}
        try{
          const image=await createImageBitmap(blob,{resizeWidth:960,resizeQuality:'high'})
          if(id!==player){image.close();return}
          selected={name:item.title,image,x:480,y:320,scale:Math.min(60,Math.max(5,Math.round(60*image.width/image.height)))}
          layers.push(selected)
          $('artboard').open=true
          paint()
        }catch{preview.append('此图片格式无法在画布中使用')}
      })
      dialog.scrollTop=0
    }catch(e){if(id===player)preview.textContent=e.message}
  }
  function select(item){
    const text=$('text')
    const ref='【素材库 '+item.id+'】'
    const hint='请在正式工程中使用 '+item.title+' '+ref
    if(!text.value.includes(ref)){
      if(text.value.length+hint.length+1>text.maxLength)return count.textContent='请先缩短创意内容'
      text.value+=(text.value?'\n':'')+hint
      text.dispatchEvent(new Event('input',{bubbles:true}))
    }
    dialog.close()
    tab(false)
    text.focus()
  }
  async function search(start=0){
    clear()
    const id=++seq
    list.replaceChildren()
    prev.disabled=next.disabled=true
    count.textContent='检索中…'
    try{
      const data=await api('materials?'+new URLSearchParams({query:$('materialQuery').value,kind:$('materialType').value,offset:start}))
      if(id!==seq)return
      offset=start
      count.textContent=data.total?'共 '+data.total+' 项 · 第 '+(1+offset/20)+' 页':'暂无匹配素材'
      prev.disabled=!offset
      next.disabled=offset+20>=data.total
      for(const item of data.items){
        const row=add(list,'div','')
        const title=add(row,'div',item.title)
        add(title,'small',[item.ext.toUpperCase(),item.duration?item.duration+' 秒':'',item.tags,item.description].filter(Boolean).join(' · '))
        button(row,item.kind==='resource'?'详情':'预览',()=>inspect(item))
        button(row,'加入创意',()=>select(item),'primary')
      }
    }catch(e){if(id===seq)count.textContent=e.message}
  }
  $('materials').onclick=()=>{
    if(owner!==project?.id){
      for(const layer of layers)layer.image.close()
      layers.length=0;selected=drag=null;owner=project?.id;paint()
    }
    dialog.showModal();search()
  }
  $('closeMaterials').onclick=()=>dialog.close()
  dialog.onclose=()=>{seq++;clear()}
  $('materialFilter').onsubmit=e=>{e.preventDefault();search()}
  $('materialType').onchange=()=>search()
  prev.onclick=()=>search(offset-20)
  next.onclick=()=>search(offset+20)
}
sharedMaterials()
