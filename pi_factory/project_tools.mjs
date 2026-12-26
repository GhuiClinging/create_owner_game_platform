// Explicit tool allowlist. Only fixed host commands, no user-selected host paths.
import {execFile} from 'node:child_process'
import {readFileSync} from 'node:fs'
import {registerLibrary} from './project_library.mjs'
import {registerAudio} from './project_audio.mjs'
import {registerVideo} from './project_video.mjs'
import {registerImage} from './project_image.mjs'

export default function(pi) {
  const id = process.env.CHUANGYOU_RUNNER
  if (!/^[a-f0-9]{64}$/.test(id)) throw Error('Invalid worker')
  const phase=process.env.CHUANGYOU_PHASE
  let playable=phase==='integrate'
  if(process.env.CHUANGYOU_LIBRARY)registerLibrary(pi,id,()=>playable)
  const media={registerTool(tool){
    const sound=['project_music','project_sound_effect'].includes(tool.name)
    tool.parameters.properties.label={type:'string',description:'素材用途与风格标签，不写用户或作品信息',maxLength:96}
    pi.registerTool({...tool,async execute(call,{label,...args},signal,...rest){
      if(sound&&!playable)throw Error('请先完成核心玩法并成功调用 project_playtest')
      const result=await tool.execute(call,args,signal,...rest)
      if(result.details?.asset&&label)result.details.label=label
      return result
    }})
  }}
  registerAudio(media,id)
  if(process.env.CHUANGYOU_MEDIA_CONFIG){
    const config=JSON.parse(process.env.CHUANGYOU_MEDIA_CONFIG)
    const kinds=['image','video'].filter(k=>config[k+'_models'].length)
    const cache=new Map()
    function resolveTool(kind,signal){
      if(!kinds.includes(kind))throw Error('该生成工具未开启')
      if(!cache.has(kind))cache.set(kind,new Promise((resolve,reject)=>{
        const env=Object.fromEntries(['PATH','HOME','TMPDIR','LANG','HTTPS_PROXY','HTTP_PROXY','NO_PROXY'].filter(k=>process.env[k]).map(k=>[k,process.env[k]]))
        execFile(process.env.CHUANGYOU_PYTHON,['-I',process.env.CHUANGYOU_MEDIA_SPECS,kind+'s',JSON.stringify(config)],
          {env,signal,timeout:16000},(err,out)=>{
            try{
              const routes=JSON.parse(out)
              if(err||!routes.length)throw Error()
              const register=kind==='image'?registerImage:registerVideo
              register({registerTool:tool=>resolve({tool,routes})},id,routes)
            }catch{reject(Error('规格不可用，本轮请使用已有素材或程序绘制'))}
          })
      }))
      return cache.get(kind)
    }
    pi.registerTool({name:'media_specs',label:'查询规格',description:'按需查询已授权的图片或视频模型支持的参数，不生成素材。',
      parameters:{type:'object',properties:{kind:{type:'string',enum:kinds}},required:['kind'],additionalProperties:false},
      async execute(_,{kind},signal){
        const {routes}=await resolveTool(kind,signal)
        return {content:[{type:'text',text:JSON.stringify(routes)}],details:{kind}}
      }})
    for(const kind of kinds){
      const video=kind==='video',text={type:'string'}
      media.registerTool({name:'project_'+kind,label:video?'生成无声短片':'生成游戏图片',
        description:'先用 media_specs 查询支持的规格。只传原创画面描述。按需生成并写入 assets/，失败后不要重复提交。',
        parameters:{type:'object',additionalProperties:false,properties:{
          prompt:{type:'string',minLength:1,maxLength:1800},ratio:text,resolution:text,...(video?{duration:{type:'integer'}}:{size:text})
        },required:video?['prompt','duration','ratio','resolution']:['prompt']},
        async execute(call,args,signal){
          const {tool}=await resolveTool(kind,signal)
          return tool.execute(call,args,signal)
        }})
    }
  }
  const seconds = Number(process.env.CHUANGYOU_COMMAND_SECONDS)
  pi.registerTool({
    name:'project_skill', label:'Skill', description:'Read one entry by name from the supplied skill catalog.',
    parameters:{type:'object', properties:{name:{type:'string'}}, required:['name'], additionalProperties:false},
    async execute(_, {name}){
      const docs = JSON.parse(readFileSync('catalog.json','utf8'))
      if (typeof name!=='string' || !Object.hasOwn(docs,name)) throw Error('Unknown or disabled skill')
      return {content:[{type:'text', text:docs[name]}],details:{skill:name}}
    }
  })
  pi.registerTool({
    name:'project_playtest', label:'隔离试玩', description:'Build and test the current snapshot, replay play.json and inspect screenshots.',
    parameters:{type:'object',properties:{},additionalProperties:false},
    async execute(_, args, signal){
      const env=Object.fromEntries(['PATH','HOME','TMPDIR','LANG'].filter(k=>process.env[k]).map(k=>[k,process.env[k]]))
      return new Promise((resolve,reject)=>{
        execFile(process.env.CHUANGYOU_PYTHON,['-I',process.env.CHUANGYOU_PROBE,id,
          process.env.CHUANGYOU_BUILD_SECONDS,process.env.CHUANGYOU_TEST_SECONDS,process.env.CHUANGYOU_PROJECT_LIMIT],
          {signal,env,maxBuffer:4000000}, (err,out)=>{
            if(err) return reject(Error('Playtest process failed'))
            try {
              const report=JSON.parse(out)
              if(report.error) return reject(Error(report.error))
              playable=phase!=='core'
              resolve(report)
            } catch { reject(Error('Invalid playtest result')) }
          })
      })
    }
  })
  const tool = (name, description, fields, run) => pi.registerTool({
    name, label:name, description, parameters:{type:'object', properties:Object.fromEntries(
      fields.map(key=>[key,{type:'string'}])), required:fields, additionalProperties:false},
    async execute(_key, args, signal) {
      const [command, input] = run(args)
      const text = await new Promise(resolve => {
        const child = execFile('docker',['exec','-i',id,'timeout','-k','2',String(seconds),'sh','-ec',command],
          {signal, timeout:(seconds+5)*1000, maxBuffer:128*1024}, (err, stdout, stderr) =>
            resolve(((err ? 'exit '+err.code+'\n' : '')+stdout+stderr).slice(-12000)||'OK'))
        child.stdin.on('error',()=>{})
        child.stdin.end(input)
      })
      return {content:[{type:'text', text}],details:{}}
    }
  })
  tool('project_shell','Run Linux sh inside /work. Inspect, edit, build and test project files. No network.',
       ['command'], p=>[p.command])
  tool('project_write','Write one complete UTF-8 file relative to /work, creating directories.',
       ['path','content'], p=>{
         if (!/^[a-zA-Z0-9_./-]+$/.test(p.path) || p.path.startsWith('/') || p.path.includes('..'))
           throw Error('Use a simple relative path')
         return ['mkdir -p "$(dirname ./'+p.path+')" && cat > ./'+p.path,p.content]
       })
}
