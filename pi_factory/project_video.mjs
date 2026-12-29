import {setTimeout as wait} from 'node:timers/promises'
import {checkPrompt,writeAsset} from './project_image.mjs'

const endpoint='https://openrouter.ai/api/v1/videos'
const maxBytes=Number(process.env.CHUANGYOU_PROJECT_LIMIT)

async function get(link,headers,signal){
  const url=new URL(link)
  if(url.origin!=='https://openrouter.ai'||url.username||url.password||!url.pathname.startsWith('/api/v1/videos/'))
    throw Error('Invalid media location')
  const res=await fetch(url.href,{headers,signal,redirect:'error'})
  if(!res.ok)throw Error('Video unavailable')
  return res
}

async function download(job,headers,signal){
  const poll=job.polling_url
  while(job.status!=='completed'){
    if(['failed','cancelled','expired','canceled'].includes(job.status))throw Error('Video failed')
    job=await (await get(poll,headers,signal)).json()
    if(job.status!=='completed')await wait(10000,null,{signal})
  }
  const res=await get(job.unsigned_urls[0],headers,signal)
  if(Number(res.headers.get('content-length'))>maxBytes){
    await res.body.cancel()
    throw Error('Video too large')
  }
  const chunks=[]
  let length=0
  for await(const chunk of res.body){
    length+=chunk.length
    if(length>maxBytes)throw Error('Video too large')
    chunks.push(chunk)
  }
  return Buffer.concat(chunks)
}

function supports(route,{duration,ratio,resolution}){
  return route.audio&&route.durations.includes(duration)&&route.ratios.includes(ratio)&&route.levels.includes(resolution)
}

export function registerVideo(pi,id,routes=JSON.parse(process.env.CHUANGYOU_VIDEOS)){
  const primary=routes[0]
  const submitted=new Map()
  const result=(text,details={})=>({content:[{type:'text',text}],details})
  pi.registerTool({
    name:'project_video',label:'生成无声游戏短片',
    description:'按需生成原创无声 MP4，返回 assets/ 下的路径。按展示位置选择比例、清晰度和秒数，优先控制文件大小。禁止重发已受理的任务。',
    parameters:{type:'object',additionalProperties:false,required:['prompt','ratio','resolution','duration'],properties:{
      prompt:{type:'string',minLength:1,maxLength:1800},
      ratio:{type:'string',enum:primary.ratios},resolution:{type:'string',enum:primary.levels},
      duration:{type:'integer',enum:primary.durations}
    }},
    async execute(_,args,signal){
      const {prompt,ratio,resolution,duration}=args
      checkPrompt(prompt)
      if(!supports(primary,args))throw Error('不支持的视频规格')
      const key=JSON.stringify([prompt.trim(),ratio,resolution,duration])
      if(submitted.has(key))return result(submitted.get(key))
      const failed='短片未交付，远端可能仍在执行。请勿重复提交，请使用静态替代并说明。'
      submitted.set(key,failed)
      const headers={Authorization:'Bearer '+process.env.OPENROUTER_API_KEY}
      const timeout=AbortSignal.any([AbortSignal.timeout(1800000),...(signal?[signal]:[])])
      const attempts=[]
      for(const route of routes){
        if(timeout.aborted||!supports(route,args))continue
        const receipt={model:route.model,status:0,phase:'request'}
        attempts.push(receipt)
        try{
          const res=await fetch(endpoint,{method:'POST',headers:{...headers,'Content-Type':'application/json'},
            body:JSON.stringify({model:route.model.slice('openrouter/'.length),
              prompt:'原创、适合全年龄的无声游戏短片，无文字、水印、暴力、裸露及已有 IP。'+prompt,
              aspect_ratio:ratio,resolution,duration,generate_audio:false}),signal:timeout,redirect:'error'})
          receipt.status=res.status
          if([429,503].includes(res.status))continue
          if(!res.ok)break
          receipt.phase='download'
          // 受理后的失败、取消或超时都不触发二次提交。
          const bytes=await download(await res.json(),headers,timeout)
          const asset=await writeAsset(id,bytes,signal,{video:true})
          submitted.set(key,'请复用 '+asset.path)
          receipt.phase='done'
          return result('已生成 '+asset.path+'，请在游戏中引用并检查播放。',{model:route.model,asset,attempts})
        }catch{break}
      }
      return result(failed,{attempts})
    }
  })
}
