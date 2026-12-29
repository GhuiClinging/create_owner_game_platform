// 仅对 tools.platform_pilot 本地构建的可信代码运行。平台接口使用离线替身。
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'

const dir=process.argv[2]
const host=({'wechatgame':'wx','bytedance-mini-game':'tt'})[path.basename(dir)]
assert(host)
const events={}, saved=new Map(), sounds=[]
const api={
  env:{USER_DATA_PATH:'offline'},
  getFileSystemManager:()=>({}),
  getOpenDataContext:()=>({}),
  getSystemInfoSync:()=>({platform:'ios',system:'iOS',language:'zh_CN',
    screenWidth:390,screenHeight:844,windowWidth:390,windowHeight:844,pixelRatio:2}),
  createImage:()=>({}), createCanvas:()=>({}),
  createInnerAudioContext:()=>({play(){sounds.push(this.src)}}),
  getStorageSync:key=>saved.get(key), setStorageSync:(key,value)=>saved.set(key,value),
}
for(const key of ['onTouchStart','onTouchMove','onTouchEnd','onTouchCancel','onHide','onShow',
    'onNetworkStatusChange','onDeviceOrientationChange']){
  api[key]=fn=>{ events[key]=fn }
}
const context=vm.createContext({[host]:api,console,setTimeout,clearTimeout,setInterval,clearInterval})
context.GameGlobal=context
context.window=context
const run=name=>vm.runInContext(fs.readFileSync(path.join(dir,name),'utf8'),context,{filename:name})
run('web-adapter.js')
const adapter=context.__globalAdapter
assert.equal(adapter.getSystemInfoSync().windowWidth,390)

// 使用导出工程内的 SystemJS 模块和真实辅助函数，仅载入纯规则与会话层。
const modules=new Map()
context.System={
  register(name,deps,factory){
    if(Array.isArray(name)){deps().execute(); return}
    modules.set(name.split('/').pop(),{deps,factory})
  }
}
run('src/chunks/bundle.js')
run('assets/main/index.js')
function load(key){
  if(key==='cc')return {cclegacy:{_RF:{push(){},pop(){}}}}
  const item=modules.get(key.split('/').pop())
  if(item.exports)return item.exports
  const values=item.exports={}
  const unit=item.factory((name,value)=>{
    if(typeof name==='string')return values[name]=value
    Object.assign(values,name)
  })
  item.deps.forEach((dep,i)=>unit.setters[i](load(dep)))
  unit.execute()
  return values
}
const {Session,saveKey}=load('session.ts')
function create(){
  const game=new Session({
    read:()=>context.localStorage.getItem(saveKey),
    write:text=>context.localStorage.setItem(saveKey,text),
    stop:()=>{},
    play:()=>{
      const sound=adapter.createInnerAudioContext()
      sound.src='tap.wav'
      sound.play()
    }
  })
  game.restore()
  return game
}
let game=create()
adapter.onHide(()=>game.hide())
adapter.onShow(()=>game.show())
for (const action of ['start','move','end','cancel']){
  context.canvas.addEventListener('touch'+action,e=>{
    const p=e.changedTouches[0]
    game[action](p.identifier,{x:p.clientX,y:p.clientY})
  })
}
function send(action,x,y,id=1){
  const points=[{clientX:x,clientY:y,identifier:id}]
  events['onTouch'+action]({touches:['End','Cancel'].includes(action)?[]:points,changedTouches:points,timeStamp:1})
}
function drag(x,y,tx=x,ty=y){
  send('Start',x,y);send('Move',tx,ty);send('End',tx,ty)
}
send('Start',80,280);send('Cancel',195,280);send('End',195,280)
drag(80,280,310,280)
assert.equal(game.score,0)
send('Start',80,280);send('Start',195,280,2);send('End',195,280,2)
events.onHide()
assert.equal(game.paused,true)
events.onShow()
send('End',195,280)
assert.equal(game.score,0)
drag(80,280,195,280)
assert.equal(game.score,10)
assert.equal(sounds.length,0)
assert.ok(saved.get(saveKey))
game=create()
assert.equal(game.score,10)
drag(310,75)
drag(195,280,310,280)
assert.equal(game.won,true)
assert.equal(game.score,20)
assert.equal(sounds.length,2)
drag(100,640)
assert.equal(game.won,false)
assert.equal(game.score,10)
drag(280,640)
assert.equal(create().score,0)
console.log(host,'适配脚本与已编译玩法模块离线检查通过')
