const $ = id => document.getElementById(id)
const frame = document.querySelector('iframe'), stage = document.querySelector('.stage')
let info, project, genre = [], current, busy = false, sequence = 0, timer
let mode='draft', polling=false, pending, picture
const stages={planning:'正在分析创意',awaiting:'待确认',clarify:'等待补充',blocked:'需要调整创意',
  queued:'正在合并修改',pausing:'正在保存进度',paused:'已暂停',replaced:'已有新稿',
  building:'正在制作',repairing:'正在修复',ready:'可试玩',failed:'处理失败',stopping:'正在停止',stopped:'已停止'}
const active=job=>['planning','building','repairing','stopping','queued','pausing'].includes(job?.stage)
const live=()=>active(latestJob()) || latestJob()?.stage==='paused'
const latestJob=()=>project?.messages.at(-1)?.ai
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
function tab(plan) {
  page(false)
  $('history').hidden=plan
  $('composer').hidden=plan
  $('details').hidden=!plan
  pressed($('chat'),!plan)
  pressed($('plan'),plan)
  picker(false)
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
function preferences(show) {
  $('preferences').hidden=!show
  $('target').setAttribute('aria-expanded',String(show))
  const labels={mobile:'手机',desktop:'PC',both:'双端',portrait:'竖屏',landscape:'横屏',adaptive:'自适应'}
  const title=[labels[$('platform').value],labels[$('orientation').value]].filter(Boolean).join(' · ')
  $('target').textContent=title||'设备与方向'
  $('target').classList.toggle('active',!!title)
}
function changeMode(value) {
  mode=value
  const running=live(), status=latestJob()?.stage, paused=status==='paused'
  $('live').hidden=!running
  $('attach').hidden=running
  $('modes').hidden=running
  $('pause').textContent=paused?(latestJob().authorization?'继续制作':'继续讨论'):'暂停任务'
  $('pause').disabled=['pausing','stopping'].includes(status)
  $('stop').disabled=status==='stopping'
  document.querySelectorAll('#modes button').forEach(el=>{
    pressed(el,el.dataset.mode===mode)
    el.disabled=running
  })
  $('genre').disabled=$('target').disabled=running && $('intent').value==='ask'
  $('connection').textContent=running?stages[status]:mode==='draft'?'本地草稿':'AI 创作'
  const labels={draft:'保存创意',discuss:'发送给 AI 讨论',direct:'委托 AI 直接制作快速原型',full:'全自动开发正式工程'}
  $('send').title=running?'发送跟进消息':labels[mode]
  $('send').setAttribute('aria-label',$('send').title)
  $('text').placeholder=running?'提出修改意见，或询问当前进度…':'描述想做的小游戏，或喜欢的操作手感…'
  const tip=$('intent').value==='ask'?'只答疑，不改变任务。':
    paused||status==='pausing'||!['full','direct'].includes(latestJob()?.mode)||$('intent').value==='discuss'?
    '改稿后等待确认。':'修改后自动继续，可切换为「改后先看」。'
  $('note').textContent=running?tip+'AI 回复可能计费。':
    mode==='discuss'?'发送需求给模型，可能计费。方案确认前不制作。':
    mode==='direct'?'制作可试玩的简版原型，可能计费。确认后再开发完整工程。':
    mode==='full'?'跳过原型确认，直接开发完整工程。多轮工具调用、修复和可选监督可能计费。':
    (project?.sample||project?.cli?'发送将新建作品':'仅保存到本机')+'，不会调用 AI'
}
document.querySelectorAll('#modes button').forEach(el=>el.onclick=()=>changeMode(el.dataset.mode))
function targetChanged() {
  const saved=project.messages.at(-1)?.target
  return $('platform').value!==(saved?.device||'auto') || $('orientation').value!==(saved?.orientation||'auto')
}
$('pause').onclick=()=>decision(latestJob().stage==='paused'?'resume':'pause')
$('stop').onclick=()=>decision('stop')
$('intent').onchange=()=>changeMode(mode)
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
  if(!v || picture || current!==project.messages.at(-1)?.task || $('text').value.trim() || targetChanged() ||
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
  if(!['pause','stop','cancel'].includes(action) && (picture || $('text').value.trim() || targetChanged() ||
      JSON.stringify(genre)!==JSON.stringify(project.genre))) {
    error('有未发送的文字、分类或设备修改，请先发送或还原。')
    return
  }
  const draft=$('text').value
  const options=[genre,$('platform').value,$('orientation').value]
  save('projects/'+project.id+'/decision',{revision:project.revision,token:latestJob().token,action},
    !$('details').hidden).then(()=>{
      $('text').value=draft
      selectGenre(options[0])
      $('platform').value=options[1]
      $('orientation').value=options[2]
      preferences(false)
    })
}
function receipt(panel,call) {
  for(const item of call.switches||[]) {
    add(panel,'small',item.reason+' · 已切换至 '+item.next)
    receipt(panel,item)
  }
  if(call.interrupted && !call.model) add(panel,'small','步骤中断 · 费用未确认')
  if(!call.model) return
  const usage=call.usage
  const amount=usage?.counts?.llm_priced && usage.quality==='actual'?'$'+usage.actual_usd.llm:'费用未确认'
  add(panel,'small',[call.model,call.thinking,amount].filter(Boolean).join(' · '))
}
function answer(panel,job,last,full=false) {
  const card=add(panel,'div','','answer')
  const p=job.plan
  add(card,'strong','创游 · '+(job.kind==='project'?'正式工程 · ':'')+stages[job.stage])
  if(p) add(card,'p',p.reply)
  if(p?.status==='ready' && (last || full)) {
    const summary=add(card,'div','','summary')
    add(summary,'strong','创作方向')
    add(summary,'p',p.intent)
    add(summary,'p',p.design)
    if(p.prototype && job.kind!=='project') {
      add(summary,'strong','这次原型验证什么')
      add(summary,'p',p.prototype)
    }
    for(const [title,items] of [['必须保留',p.invariants],['正式版要求',p.backlog]]) {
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
  if(job.error) add(card,'p',job.error,'warning')
  const v=last && project.versions.find(item=>item.id===project.messages.at(-1)?.task)
  const saved=job.kind!=='project' && v?.hasSource && job.stage!=='ready'?'完整源码':job.saved
  if(last && saved) add(card,'small','最近保存 · '+saved,'update')
  if(last && v?.files?.length) {
    add(card,'small','已保存 '+v.files.length+' 个工程文件 · '+v.files.slice(-3).join('、'))
  }
  if(p?.status==='ready' && last && project.revision>1) {
    const choice=p.strategy==='recheck'?'复用源码，重新试玩':p.strategy==='rebuild'?'重新设计与制作':
      job.baseline?'在已有源码上修改':'从方案继续'
    add(card,'small','本次处理 · '+choice)
  }
  if(full || !last) {
    if(job.authorization) add(card,'small',job.authorization==='direct'?'直接委托':'用户已确认本稿')
    job.calls.forEach(call=>receipt(card,call))
  }
  if(!last) return
  if(job.stage==='awaiting') {
    add(card,'small','确认后将调用模型制作，可在预算内多轮修复，可能计费。')
    button(card,'确认制作',()=>decision('confirm'),'primary')
    button(card,'暂不制作',()=>decision('cancel'))
  }
  if(job.stage==='clarify') add(card,'small','在下方补充想法，再发送给 AI。')
  if(active(job)) {
    add(card,'small','可以离开此页。停止后不再派发下一步，已有请求仍可能计费。')
    if(full && !['stopping','pausing'].includes(job.stage)) button(card,'暂停任务',()=>decision('pause'))
    if(full && job.stage!=='stopping') button(card,'停止后续步骤',()=>decision('stop'))
  }
  if(job.stage==='paused') {
    add(card,'small','已暂停。可先提问或修改方案，继续时可能重新调用模型。')
    if(full) button(card,'继续任务',()=>decision('resume'))
  }
  if(job.stage==='failed') {
    add(card,'small','请核实用量后再试。继续可能重新请求模型并计费。')
    button(card,'重试当前步骤',()=>decision('retry'))
  }
  if(job.kind==='project' && v?.hasSource && ['failed','paused','stopped'].includes(job.stage)) {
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
      add(history,'p',note.reply,'reply')
      if(note.receipt) receipt(history,note.receipt)
    }
  }
  changeMode(mode)
  if(latestJob()) {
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
    add(history,'p','创意已保存在本机。可以继续补充，或到当前方案中填写试玩要求。','reply')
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
  const panel=$('details')
  panel.replaceChildren()
  if(!project.id) {
    add(panel,'h2','还没有创意')
    button(panel,'写下创意',()=>tab(false))
    return
  }
  add(panel,'h3',project.sample?'样例方案':project.cli?'任务需求':'需求原文 · 第 '+project.revision+' 稿')
  add(panel,'p',project.brief)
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
    else milestones.push(v?.step==='preview' && job.stage==='building'?'正在检查试玩':stages[job.stage])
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
  if(project.versions.length) add(panel,'h3','版本记录')
  project.versions.forEach((v,i)=>{
    add(panel,'p','V'+(i+1)+' · '+(v.kind==='project'?'正式工程 · ':v.kind==='prototype'?'原型 · ':'')+(v.name||statuses[v.status])+(v.tries?' · 尝试 '+v.tries+' 次':''))
    const steps={acceptance:'独立测试设计',visual:'视觉审查',preview:'浏览器检查',source:'准备原型',code:'编写工程',build:'独立构建与规则测试',package:'生成交付包'}
    if(v.step) add(panel,'small','最近步骤 · '+(steps[v.step]||v.step))
    if(v.error) add(panel,'p',v.error)
    if(v.acceptance) {
      const suite=v.acceptance
      const checks=add(panel,'details','')
      add(checks,'summary','独立验收 · '+suite.cases.length+' 条用例 · '+suite.manual.length+' 项待人工复核')
      for(const [id,requirement] of Object.entries(suite.requirements)) add(checks,'p',id+' · '+requirement)
      suite.cases.forEach((c,j)=>add(checks,'p','qa-'+(j+1)+' · '+c.name+'（'+c.covers.join('、')+'）'))
      suite.manual.forEach(m=>add(checks,'p','待复核 · '+m.covers.join('、')+' · '+m.reason,'warning'))
      const review=v.evidence.at(-1)?.visual
      if(review?.feedback) add(checks,'p',(review.blocker?'视觉阻断':'截图抽查')+' · '+review.feedback)
      else add(checks,'small',review?.skipped||'视觉审查尚未完成')
    }
    if(v.baseline) add(panel,'small','基于 V'+(project.versions.findIndex(b=>b.id===v.baseline)+1)+' 修改')
    if(v.viewport) add(panel,'small','检查视口 · '+v.viewport.width+' × '+v.viewport.height+' · '+(v.viewport.input==='touch'?'触摸':'鼠标'))
    if(v.status==='sample' || v.status==='preview_ready') {
      button(panel,'试玩 V'+(i+1),()=>{ showVersion(v.id); page(true) })
      if(!project.cli && v.status==='preview_ready' && ['project','prototype'].includes(v.kind)) {
        const result=add(panel,'div','','version-actions')
        const output=add(panel,'small','')
        async function act(action) {
          if(action==='fork' && $('text').value.trim()) return error('请先保存输入框中的需求。')
          try {
            const rsp=await api('projects/'+project.id+'/versions/'+v.id,{revision:project.revision,sha256:v.sha256,action})
            if(action==='fork') return openProject(rsp.id)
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
        button(result,'恢复为新作品',()=>act('fork'))
        button(result,'本机分享',()=>act('share'))
        button(result,'撤销链接',()=>act('revoke'))
      }
      if(v.kind==='project') {
        button(panel,'下载源码',()=>downloadVersion(v,'source'))
        button(panel,'下载 Web 成品',()=>downloadVersion(v,'web'))
      } else if(v.status==='preview_ready') add(panel,'small','浏览器检查通过，玩法仍待人工验证')
    } else if(!v.design && ['prepared','failed','interrupted'].includes(v.status)){
      add(panel,'small','将末尾路径换成可信的静态游戏目录，在仓库根目录执行')
      add(panel,'code','uv run --locked python -m pi_factory.game '+(v.tries?'resume ':'run ')+v.id+info.libraryArg+' --source /path/to/site')
    }
    if(v.brief) {
      const fold=add(panel,'details','')
      add(fold,'summary','查看本版需求')
      add(fold,'p',v.brief)
      if(v.files?.length) add(fold,'code',v.files.join('\n'))
      add(fold,'small',(v.genreHint||[]).join(' / ')||'类型不限')
      v.checks.forEach(c=>add(fold,'p','· '+c))
      if(v.actions.length) add(fold,'small','检查动作 · '+v.actions.map(a=>a.kind).join(' → '))
      v.evidence.forEach(a=>{
        add(fold,'small','第 '+a.number+' 次 · '+(statuses[a.status]||a.status))
        receipt(fold,a)
        for(const review of a.reviews||[]) {
          const label=review.error?'未完成':review.blocker?'需修复':'未发现阻断问题'
          add(fold,'small','监督 · '+label+' · 检查点 '+review.sha256.slice(0,8))
          if(review.feedback||review.error) add(fold,'p',review.feedback||review.error)
          receipt(fold,review)
        }
        for(const [key,m] of Object.entries(a.metrics||{})) {
          add(fold,'small',(key==='build'?'独立构建':'开发')+' · '+m.seconds+' 秒 · '+(m.peakBytes?Math.ceil(m.peakBytes/1048576)+' MiB 峰值':'内存未记录'))
        }
        if(a.qaPlan) receipt(fold,a.qaPlan)
        if(a.visual) receipt(fold,a.visual)
        for(const test of a.tests||[]) add(fold,'small',(test.case||'开发自测')+' · '+test.view+' · 通过 '+test.steps.length+' 步')
        if(a.error) add(fold,'p',a.error)
        if(a.status==='preview_ready') {
          add(fold,'code',info.library+'/'+v.id+'/'+a.source+'/site/index.html')
          add(fold,'code',info.library+'/'+v.id+'/'+a.number+'/preview.json')
        }
      })
      add(fold,'code',info.library+'/'+v.id+'/task.json')
    }
  })
}
function showVersion(key, force=false) {
  const list=$('versions')
  list.replaceChildren()
  project.versions.forEach((v,i)=>{
    if(['sample','preview_ready'].includes(v.status))
      list.add(new Option('V'+(i+1)+' · '+(v.name||(v.kind==='project'?'正式工程':v.kind==='prototype'?'原型':'静态版')),v.id))
  })
  list.value=key
  if(!list.value && list.length) list.selectedIndex=list.length-1
  current=list.value
  if(project.id) sessionStorage.setItem('version:'+project.id,current)
  const latest=project.versions.at(-1)
  const job=latestJob()
  $('promote').hidden=!(job?.stage==='ready' && current===project.messages.at(-1)?.task && latest?.kind==='prototype')
  const label=job?(job.stage==='building' && latest?.status==='running' && latest.step==='preview'?
    '正在检查试玩':stages[job.stage]):latest?statuses[latest.status]:project.id?'草稿':'待输入'
  $('title').textContent=project.title?project.title+(project.brief.length>project.title.length&&!project.sample?'…':''):'游戏试玩'
  $('status').textContent=label
  $('empty').hidden=!!current
  $('versions').hidden=frame.hidden=$('reset').disabled=$('wide').disabled=!current
  $('touch').disabled=!current
  $('instruction').textContent=project.sample?'按住云朵拖动，松手后复原':current?'在画面内操作，点击重置可重新开始':'在当前方案中查看需求和任务状态'
  if(current) {
    const src=info.play+current+'/index.html'+($('touch').checked?'?touch=1':'')
    if(frame.src!==src || force) frame.src=src
  } else {
    frame.removeAttribute('src')
    const panel=$('empty')
    panel.replaceChildren()
    add(panel,'h2',job||latest?label:'等待可玩版本')
    const tips={planning:'正在整理需求。你可以随时补充想法或暂停任务。',
      queued:'新要求已保存，正在等待上一步结束。你可以继续补充。',
      pausing:'正在结束当前步骤，已完成的成果会保留。',
      paused:'可以继续讨论或从上次保存的位置继续。',stopped:'已有记录已保留。'}
    add(panel,'p',job?.error||tips[job?.stage]||job?.plan?.design||job?.plan?.reply||(latest?'这里会显示已通过浏览器检查的版本。':'选择先讨论或直接制作，游戏完成后就能在这里试玩。'))
    button(panel,project.id?'查看当前方案':'去写创意',()=>tab(!!project.id),'primary')
  }
  resize()
}
async function openProject(id, plan=false) {
  const turn=++sequence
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
    info=next
    const list=$('projects')
    list.replaceChildren()
    if(id==='new') list.add(new Option('新作品','new'))
    for(const item of info.items) list.add(new Option(item.title,item.id))
    list.value=id
    localStorage.setItem('project',id)
    $('text').value=''
    clearPicture()
    pending=null
    mode=latestJob()?'discuss':'draft'
    $('intent').value='follow'
    const target=data.messages.at(-1)?.target
    $('platform').value=target?.device||'auto'
    $('orientation').value=target?.orientation||'auto'
    preferences(false)
    selectGenre(project.cli||project.sample?[]:project.genre)
    tab(plan)
    historyPanel()
    detailsPanel()
    showVersion(sessionStorage.getItem('version:'+id))
    if(project.id && !project.sample) timer=setInterval(async()=>{
      if(busy || polling || turn!==sequence || document.hidden) return
      polling=true
      try {
        const fresh=await api('projects/'+id)
        if(turn!==sequence || busy) return
        if(fresh.revision!==project.revision) {
          error('另一页面已更新需求，请刷新后继续。')
          return
        }
        if(JSON.stringify(fresh.versions)!==JSON.stringify(project.versions) ||
           JSON.stringify(fresh.messages)!==JSON.stringify(project.messages)) {
          const checks=document.querySelector('#details textarea')
          const prev=project.versions.at(-1)
          project=fresh
          historyPanel()
          detailsPanel()
          const updated=document.querySelector('#details textarea')
          if(checks && updated) updated.value=checks.value
          const next=fresh.versions.at(-1)
          showVersion(next?.status==='preview_ready' &&
            (prev?.status!=='preview_ready'||prev.id!==next.id)?null:current)
        }
      } catch { if(turn===sequence) error('本地服务已断开，请检查终端并刷新。') }
      finally {polling=false}
    },1300)
  } catch(e){ error(e.message) }
}
async function save(path,body,plan=false) {
  if(busy) return
  busy=true
  $('projects').disabled=$('new').disabled=$('text').disabled=true
  try {
    const result=await api(path,body)
    await openProject(result.id,plan)
  } catch(e){ error(e.message) }
  finally{ busy=false; $('projects').disabled=$('new').disabled=$('text').disabled=false }
}
$('composer').onsubmit=e=>{
  e.preventDefault()
  const editable=project && !project.sample && !project.cli
  if(!project || busy || !$('text').value.trim()) return
  const body={project:editable?project.id:null,revision:editable?project.revision:0,text:$('text').value,genre,
    mode:live()?$('intent').value:mode,device:$('platform').value,orientation:$('orientation').value}
  if(picture) body.picture=picture
  const fingerprint=JSON.stringify(body)
  if(pending?.fingerprint!==fingerprint)
    pending={fingerprint,id:crypto.randomUUID().replaceAll('-','')}
  save('messages',{...body,requestId:pending.id})
}
$('text').onkeydown=e=>{
  if(e.key==='Enter' && !e.isComposing && !e.shiftKey) {
    e.preventDefault()
    $('composer').requestSubmit()
  }
}
$('text').oninput=()=>error('')
$('error').onclick=()=>error('')
$('genre').onclick=()=>picker($('picker').hidden)
$('target').onclick=()=>preferences($('preferences').hidden)
$('applyTarget').onclick=()=>preferences(false)
$('clear').onclick=()=>selectGenre([])
$('done').onclick=()=>picker(false)
document.addEventListener('pointerdown',e=>{
  if(!e.target.closest('#picker,#genre')) picker(false)
  if(!e.target.closest('#preferences,#target')) preferences(false)
})
window.addEventListener('message',e=>{
  if(e.source===frame.contentWindow && e.data==='touch-unavailable' && $('touch').checked)
    error('当前浏览器无法模拟触摸，请使用 Chrome 或关闭模拟触摸。')
})
document.onkeydown=e=>{
  if(e.key==='Escape') {picker(false);preferences(false);document.body.classList.remove('wide')}
}
$('new').onclick=()=>openProject('new')
$('projects').onchange=e=>openProject(e.target.value)
$('versions').onchange=e=>showVersion(e.target.value)
$('reset').onclick=()=>showVersion(current,true)
$('touch').onchange=()=>showVersion(current,true)
$('wide').onclick=()=>document.body.classList.toggle('wide')
$('chat').onclick=()=>tab(false)
$('plan').onclick=()=>tab(true)
$('evidence').onclick=()=>{document.body.classList.remove('wide');tab(true);$('details').scrollTop=$('details').scrollHeight}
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
  $('custom').hidden=false
  resize()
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
openProject(localStorage.getItem('project')||'cloud')
function sharedMaterials(){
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
  $('materials').onclick=()=>{dialog.showModal();search()}
  $('closeMaterials').onclick=()=>dialog.close()
  dialog.onclose=()=>{seq++;clear()}
  $('materialFilter').onsubmit=e=>{e.preventDefault();search()}
  $('materialType').onchange=()=>search()
  prev.onclick=()=>search(offset-20)
  next.onclick=()=>search(offset+20)
}
sharedMaterials()
