import {execFile} from 'node:child_process'
export function registerLibrary(pi,id,ready){
  const env=process.env
  const key={type:'string',pattern:'^[a-f0-9]{32}$'}
  const text={type:'string'}
  function register(name,description,properties,required=['id']){
    pi.registerTool({name,label:name,description,
      parameters:{type:'object',properties,required,additionalProperties:false},
      async execute(_,{label,...args},signal){
        return new Promise((resolve,reject)=>{
          const child=execFile(env.CHUANGYOU_PYTHON,['-I',env.CHUANGYOU_ASSET_TOOL,id,env.CHUANGYOU_PROJECT_LIMIT,
            env.CHUANGYOU_LIBRARY,name,ready()?'1':'0'],{signal,timeout:90000,
            env:Object.fromEntries(['PATH','HOME','TMPDIR','LANG'].filter(k=>env[k]).map(k=>[k,env[k]]))},
            (error,out)=>{
              if(error)return reject(Error('素材操作失败'))
              try{
                const details=JSON.parse(out)
                if(details.error)return reject(Error(details.error))
                if(label&&details.asset)details.label=label
                resolve({content:[{type:'text',text:JSON.stringify(details)}],details})
              }catch{reject(Error('素材回执异常'))}
            })
          child.stdin.on('error',()=>{})
          child.stdin.end(JSON.stringify(args))
        })
      }
    })
  }
  register('asset_search','查询所有作品的共享素材。按场景或动作搜，返回候选编号。',{query:text,kind:{type:'string',enum:['effect','music','image','video','resource']}},[])
  register('asset_inspect','按编号检查尺寸、音频指标或说明。',{id:key})
  register('asset_import','将已选素材复制到工程并返回相对路径。',{id:key,label:{type:'string',maxLength:96}})
  register('audio_validate','重新解码，测量时长、波形、静音、削波与首尾差。',{id:key})
  for(const [name,fields,tip] of [
    ['trim',['start','end'],'裁剪区间（秒）'],['adjust',['gain','speed','pitch'],'增益 dB、速度倍数、变调半音'],
    ['fade',['fade_in','fade_out'],'淡入淡出秒数'],['mix',['mix','offset','mix_gain'],'叠加第二素材编号、延时秒数和增益 dB'],
    ['loop',['loop'],'首尾交叉淡化秒数，短于片段一半']
  ])register('audio_'+name,tip+'。返回新版本，另用 asset_import 接入。',{id:key,title:text,
    edit:{type:'object',properties:Object.fromEntries(fields.map(f=>[f,f==='mix'?key:{type:'number'}])),additionalProperties:false}},['id','edit'])
}
