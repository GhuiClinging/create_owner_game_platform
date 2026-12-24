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
const names=['max_seconds','max_tokens','command_seconds','test_seconds','build_seconds','parallel_projects']
const stages={failed:'失败',ready:'可试玩',paused:'已暂停',stopped:'已停止',awaiting:'待确认',clarify:'待补充',superseded:'已改稿'}
const number=value=>value.toLocaleString('zh-CN')
const node=(tag,text,css='')=>{
  const n=document.createElement(tag)
  n.textContent=text
  n.className=css
  return n
}
let version, busy=false
function button(label,handler){
  const b=node('button',label)
  b.type='button'
  b.onclick=handler
  return b
}

async function accounts(change){
  try{
    const users=await request('/api/accounts',change&&JSON.stringify(change))
    el('users').replaceChildren(...users.map(({username,enabled})=>{
      const row=node('div','','line')
      const reset=node('form','')
      const input=document.createElement('input')
      input.type='password'
      input.placeholder='新密码'
      input.autocomplete='new-password'
      input.required=true
      reset.append(input,node('button','重置密码'))
      reset.onsubmit=e=>{e.preventDefault();accounts({username,password:input.value,action:'reset'});input.value=''}
      row.append(node('b',username),button(enabled?'停用':'启用',()=>accounts({username,action:enabled?'disable':'enable'})),reset)
      return row
    }))
    el('userState').textContent=change?'管理员已更新':''
  }catch(err){el('userState').textContent=err.message}
}
if(user.owner){
  el('team').hidden=false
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
    controls.append(level)
    if(index>0)controls.append(button('上移',()=>move(index-1)))
    if(index+1<chain.length)controls.append(button('下移',()=>move(index+1)))
    if(chain.length>1)controls.append(button('移除',()=>{chain.splice(index,1);form.oninput();drawModels()}))
    route.append(provider,model)
    row.append(node('small',label),route,controls)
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
}
function count(){
  el('count').textContent='· 已启用 '+document.querySelectorAll('#skills input:checked').length+' 项'
}
function render(data,reset){
  const {settings,skills,runs}=data
  if(reset||!version){
    version=data.version
    for(const key of names)form.elements[key].value=settings[key]
    catalog=data.models
    providers=data.providers
    chain=[{model:settings.model,thinking:settings.thinking},...settings.fallbacks]
    drawModels()
    form.elements.supervisor.checked=settings.supervisor
    el('skills').replaceChildren(...skills.map(s=>{
      const label=node('label','','toggle')
      const input=document.createElement('input')
      input.type='checkbox'
      input.checked=!settings.disabled_skills.includes(s.id)
      input.value=s.id
      label.append(input,s.title,node('small',s.group+' · '+s.origin))
      label.title=s.id
      return label
    }))
    count()
    form.querySelector('fieldset').disabled=false
  }else if(version!==data.version)el('saveState').textContent='配置已在别处更改，请重新加载'
  el('active').textContent=runs.filter(r=>r.active).length
  el('reviews').textContent=runs.filter(r=>r.reviewing).length
  el('tokens').textContent=number(runs.reduce((sum,r)=>sum+r.tokens,0))
  el('runs').replaceChildren(...runs.map(r=>{
    const card=node('article','')
    const head=node('div','','line')
    head.append(node('h3',r.title),node('span',r.active?(r.reviewing?'监督中':'执行中'):stages[r.stage]||r.stage,r.active?'live':''))
    const time=new Date(r.updated*1000).toLocaleString('zh-CN',{hour12:false})
    const revision=/^[0-9a-f]{32}-(\d+)$/.exec(r.id)
    const info=[time,revision?'第 '+revision[1]+' 稿':'',r.model,r.thinking].filter(Boolean).join(' · ')
    card.append(head,node('small',info),node('div',Math.floor(r.seconds/60)+' 分 '+Math.floor(r.seconds%60)+' 秒 · '+number(r.tokens)+' Token'+(r.missing?'（回执缺失）':'')+' · 推理 '+r.calls+' · 工具 '+r.tools+' · 修复 '+r.repairs),
       node('small',r.history.slice(-3).map(h=>stages[h]||h).join(' → ')))
    if(r.skills.length)card.append(node('small','已读取 '+r.skills.join('、')))
    return card
  }))
  if(!runs.length){
    const empty=node('div','暂无记录。开始创作后，这里会显示各稿的执行进度。')
    empty.id='empty'
    el('runs').append(empty)
  }
}
async function refresh(reset=false,body){
  if(busy)return
  busy=true
  el('save').disabled=el('reload').disabled=true
  try{
    render(await request('/api/admin',body),reset)
    if(reset)el('saveState').textContent=body?'设置已保存':''
    el('signal').className='live'
    el('signal').textContent='已连接'
  }catch(err){
    if(reset)el('saveState').textContent=err.message
    el('signal').className=''
    el('signal').textContent=body?'保存失败':'连接失败'
  }finally{
    busy=false
    el('save').disabled=el('reload').disabled=false
  }
}
form.oninput=()=>{count();el('saveState').textContent='有未保存的更改'}
form.onsubmit=e=>{
  e.preventDefault()
  const choices=chain.map(({model,thinking})=>({model,thinking}))
  const settings={...choices[0],fallbacks:choices.slice(1),
    supervisor:form.elements.supervisor.checked,
    disabled_skills:Array.from(document.querySelectorAll('#skills input:not(:checked)'),n=>n.value)}
  for(const k of names)settings[k]=form.elements[k].valueAsNumber
  refresh(true,JSON.stringify({settings,version}))
}
el('reload').onclick=()=>refresh(true)
refresh(true)
setInterval(()=>refresh(),3000)
}
