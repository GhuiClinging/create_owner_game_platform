// Only the provider adapter is reused. The model cannot choose a URL, read files or set an output path.
import {execFile} from 'node:child_process'
import {openrouterAdapter} from '../agent/extensions/image-gen/dist/providers/openrouter.js'
import {billingForError} from '../agent/extensions/image-gen/dist/errors.js'

export function dimensions({size,ratio,resolution},options){
  const max=Math.max(...options.levels.map(parseFloat))
  if(size!==undefined){
    if(!options.exact||ratio!==undefined||resolution!==undefined||typeof size!=='string'||!/^\d{3,4}x\d{3,4}$/.test(size))
      throw Error('指定像素时只填 size，如 1080x1920。不要同时传比例或档位。')
    const [w,h]=size.split('x').map(Number)
    if(Math.min(w,h)<256||w*h<786432||w*h>pixelLimit(max))
      throw Error('尺寸超出范围。请改用 ratio 和 resolution。')
    return {size}
  }
  if(!options.ratios.includes(ratio)||!options.levels.includes(resolution))throw Error('请按模型支持的比例和分辨率选择')
  return {aspect_ratio:ratio,resolution}
}

function pixelLimit(level){
  return 1600000*parseFloat(level)**2
}

export function checkPrompt(prompt){
  if(typeof prompt!=='string'||!prompt.trim()||prompt.length>1800||
    /https?:\/\/|data:|api[_ -]?key|BEGIN PRIVATE KEY|色情|裸露|血腥|肢解|pornographic|explicit sex|nudity/i.test(prompt))
    throw Error('仅接受简短、健康、原创的画面描述')
}

export function writeAsset(id,bytes,signal,spec){
  const env=Object.fromEntries(['PATH','HOME','TMPDIR','LANG'].filter(k=>process.env[k]).map(k=>[k,process.env[k]]))
  return new Promise((resolve,reject)=>{
    const max=spec.audio?spec.seconds:spec.video?0:spec.size?spec.size.split('x').reduce((a,b)=>a*b):pixelLimit(spec.resolution)
    const p=execFile(process.env.CHUANGYOU_PYTHON,['-I',process.env.CHUANGYOU_MEDIA_WRITER,id,
        String(max),spec.audio||(spec.video?'mp4':spec.size||spec.aspect_ratio),process.env.CHUANGYOU_PROJECT_LIMIT],
      {env,signal,timeout:50000,maxBuffer:8192},(err,out)=>{
        if(err)return reject(Error('Asset import failed'))
        try{resolve(JSON.parse(out))}catch{reject(Error('Invalid result'))}
      })
    p.stdin.on('error',()=>{})
    p.stdin.end(Buffer.from(bytes,'base64'))
  })
}

export function registerImage(pi,id,routes=JSON.parse(process.env.CHUANGYOU_IMAGES)){
  const options=routes[0]
  const provider={name:'OpenRouter',baseUrl:'https://openrouter.ai/api/v1',apiKey:process.env.OPENROUTER_API_KEY}
  const submitted=new Map()
  pi.registerTool({
    name:'project_image',label:'生成游戏素材',
    description:'生成一张原创静态游戏素材并写入 assets/，返回 WebP 路径。按用途选择比例和分辨率。'+
      (options.exact?'也可仅指定 size。':'')+'不要传代码、身份信息或用户文件。',
    parameters:{type:'object',additionalProperties:false,required:options.exact?['prompt']:['prompt','ratio','resolution'],properties:{
      prompt:{type:'string',minLength:1,maxLength:1800},
      ratio:{type:'string',enum:options.ratios},resolution:{type:'string',enum:options.levels},
      ...(options.exact?{size:{type:'string',description:'精确像素，如 1080x1920，不能同时传比例或档位。'}}:{})
    }},
    async execute(_, args,signal){
      const {prompt}=args
      checkPrompt(prompt)
      const spec=dimensions(args,options)
      const requested=spec.size||spec.resolution+' '+spec.aspect_ratio
      const key=JSON.stringify([requested,prompt.trim()])
      const result=(text,details)=>({content:[{type:'text',text}],details})
      if(submitted.has(key))return result(submitted.get(key),{attempts:[]})
      const failed='生图未成功，可能已计费。请勿重复请求，改用已有素材或代码绘制并说明。'
      submitted.set(key,failed)
      const attempts=[]
      for(const route of routes){
        const {model}=route
        try{dimensions(args,route)}catch{continue}
        if(signal?.aborted)break
        const started=performance.now()
        let status=0
        const receipt={model,requested,size:requested,success:false}
        attempts.push(receipt)
        try{
          const response=await openrouterAdapter.generate(provider,model.slice('openrouter/'.length),
            {prompt:'原创、适合全年龄的游戏美术，避免文字、水印、暴力、裸露及已有 IP。'+prompt,n:1},
            async(url,options)=>{
              // 内置适配器只传 size，按目录补齐可用的档位与宽高比。
              const body=JSON.stringify({...JSON.parse(options.body),...spec,response_format:'b64_json'})
              const res=await fetch(url,{...options,body,redirect:'error'})
              status=res.status
              return res
            },AbortSignal.any([AbortSignal.timeout(120000),...(signal?[signal]:[])]))
          receipt.billing=response.billing
          if(response.length!==1||response[0].data.kind!=='base64')throw Error('Invalid image')
          const asset=await writeAsset(id,response[0].data.bytes,signal,spec)
          receipt.success=true
          receipt.size=asset.width+'x'+asset.height
          submitted.set(key,'请复用 '+asset.path)
          return result('已生成 '+asset.path+' · '+receipt.size+'，请在游戏中引用并试玩检查。',{attempts,asset})
        }catch(error){
          receipt.billing??=billingForError(error)
          // 仅明确限流或服务不可用时换模型，超时、拒绝、认证和本地处理失败不重发。
          if(![429,503].includes(status)||signal?.aborted)break
        }finally{
          receipt.seconds=(performance.now()-started)/1000
          receipt.status=status
        }
      }
      return result(failed,{attempts})
    }
  })
}
