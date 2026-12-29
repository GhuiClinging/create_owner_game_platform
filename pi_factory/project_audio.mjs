// 原创配乐走宿主 OpenRouter。交互短音仅用固定的本地信号处理，不执行模型提供的脚本。
import {checkPrompt,writeAsset} from './project_image.mjs'

const result=(text,details={})=>({content:[{type:'text',text}],details})
const rate=44100
const waves=['sine','triangle','noise']

// 固定采样数，每层可以单独延迟、扫频和衰减。按总峰值限制输出，避免削波。
export function renderEffect({duration,layers},limit){
  const between=(n,min,max)=>Number.isFinite(n)&&n>=min&&n<=max
  if(!between(duration,0.03,limit)||!Array.isArray(layers)||!layers.length||layers.length>6)
    throw Error('请提供允许时长和 1 至 6 层音色')
  const count=Math.round(rate*duration), pcm=new Float32Array(count)
  for(const {wave,startHz=440,endHz=startHz,gain=0.6,attack=0.004,decay=3,delay=0} of layers){
    if(!waves.includes(wave)||!between(startHz,20,10000)||!between(endHz,20,10000)||
       !between(gain,0.01,1)||!between(attack,0.001,duration)||!between(decay,0,18)||
       !between(delay,0,duration-0.01))throw Error('请调整音色、包络或延迟参数')
    let phase=0, seed=35829, noise=0
    const offset=Math.round(delay*rate)
    for(let i=offset;i<count;i++){
      const t=(i-offset)/(count-offset)
      const frequency=startHz*(endHz/startHz)**t
      phase=(phase+frequency/rate)%1
      let value
      if(wave==='noise'){
        seed=(Math.imul(seed,1664525)+1013904223)>>>0
        noise+=(seed/2147483648-1-noise)*(1-Math.exp(-2*Math.PI*frequency/rate))
        value=noise
      }else value=wave==='sine'?Math.sin(phase*2*Math.PI):1-4*Math.abs(phase-0.5)
      const envelope=Math.min(1,(i-offset)/(rate*attack),(count-1-i)/(rate*0.008))
      pcm[i]+=value*gain*envelope*Math.exp(-decay*t)
    }
  }
  let peak=0
  for(const sample of pcm)peak=Math.max(peak,Math.abs(sample))
  const wav=Buffer.alloc(44+2*count)
  wav.write('RIFF',0)
  wav.writeUInt32LE(wav.length-8,4)
  wav.write('WAVEfmt ',8)
  wav.writeUInt32LE(16,16)
  wav.writeUInt16LE(1,20)
  wav.writeUInt16LE(1,22)
  wav.writeUInt32LE(rate,24)
  wav.writeUInt32LE(rate*2,28)
  wav.writeUInt16LE(2,32)
  wav.writeUInt16LE(16,34)
  wav.write('data',36)
  wav.writeUInt32LE(count*2,40)
  for(let i=0;i<count;i++)wav.writeInt16LE(Math.round(28000*pcm[i]/Math.max(1,peak)),44+2*i)
  return wav
}

function registerEffect(pi,id,limit){
  const range=(minimum,maximum)=>({type:'number',minimum,maximum})
  pi.registerTool({
    name:'project_sound_effect',label:'本地合成音效',
    description:'生成单个原创 WAV 交互音效，返回 assets/ 路径。duration、attack、delay 单位为秒，startHz 到 endHz 扫频，noise 时为滤波截止频率。decay 越大衰减越快。不要用于配乐。',
    parameters:{type:'object',additionalProperties:false,required:['duration','layers'],properties:{
      duration:range(0.03,limit),layers:{type:'array',minItems:1,maxItems:6,items:{
        type:'object',additionalProperties:false,required:['wave'],properties:{
          wave:{type:'string',enum:waves},startHz:range(20,10000),endHz:range(20,10000),
          gain:range(0.01,1),attack:range(0.001,limit),decay:range(0,18),delay:range(0,limit)
        }
      }}
    }},
    async execute(_,args,signal){
      const wav=renderEffect(args,limit)
      const asset=await writeAsset(id,wav,signal,{audio:'wav',seconds:limit})
      return result('已合成 '+asset.path+' · '+asset.seconds+' 秒',{model:'local/sfx',asset})
    }
  })
}

// 每个 SSE 事件分别解码，避免把多个带有 base64 补位的分片直接拼成字符串。
export async function readMusic(response,limit){
  const chunks=[]
  let bytes=0, pending='', done=false
  const decoder=new TextDecoder()
  for await(const packet of response.body){
    pending+=decoder.decode(packet,{stream:true})
    const lines=pending.split('\n')
    pending=lines.pop()
    if(pending.length>limit*2)throw Error('Invalid packet')
    for(const line of lines){
      if(!line.startsWith('data:'))continue
      const data=line.slice(5).trim()
      if(data==='[DONE]'){done=true;break}
      const event=JSON.parse(data), choice=event.choices?.[0]
      if(event.error||choice?.error||['error','content_filter','length'].includes(choice?.finish_reason))
        throw Error('Incomplete generation')
      const audio=choice?.delta?.audio?.data
      if(!audio)continue
      const part=Buffer.from(audio,'base64')
      bytes+=part.length
      if(bytes>limit)throw Error('Music too large')
      chunks.push(part)
    }
    if(done)break
  }
  if(!done||!bytes)throw Error('Incomplete audio')
  return Buffer.concat(chunks)
}

function registerMusic(pi,id,routes,max){
  const clip=model=>model.endsWith('/lyria-3-clip-preview')
  const submitted=new Map()
  const unavailable=new Set()
  const short=clip(routes[0])
  pi.registerTool({
    name:'project_music',label:'生成原创游戏配乐',
    description:'付费生成一段原创纯器乐 MP3。描述场景、节奏、音色和过渡。仅提交原创描述，不要引用现有歌曲、歌词或艺人。duration 为目标秒数，长配乐无法保证精确时长，按实际素材剪接或循环。',
    parameters:{type:'object',additionalProperties:false,required:['prompt','duration'],properties:{
      prompt:{type:'string',minLength:1,maxLength:1200},
      duration:short?{type:'integer',enum:[30]}:{type:'integer',minimum:45,maximum:max}
    }},
    async execute(_,{prompt,duration},signal){
      checkPrompt(prompt)
      const fits=model=>clip(model)?duration===30:duration>=45&&duration<=max
      if(prompt.length>1200||!Number.isInteger(duration)||!fits(routes[0]))throw Error('请选择受支持的配乐时长和简短描述')
      const key=JSON.stringify([prompt.trim(),duration])
      if(submitted.has(key))return submitted.get(key)
      const failed='配乐未交付，禁止重复提交。请用 asset_search 查找相符的共享配乐，用 asset_import 导入，缺失时说明原因。'
      const attempts=[]
      const failure=result(failed,{attempts})
      submitted.set(key,failure)
      // 仅对明确尚未受理的限流与服务不可用做一次备用或原路重试。
      const choices=routes.filter(model=>fits(model)&&!unavailable.has(model))
      if(choices.length===1)choices.push(choices[0])
      for(const model of choices){
        if(signal?.aborted||unavailable.has(model))break
        const receipt={model,status:0,phase:'request'}
        attempts.push(receipt)
        try{
          const res=await fetch('https://openrouter.ai/api/v1/chat/completions',{
            method:'POST',redirect:'error',signal:AbortSignal.any([AbortSignal.timeout(600000),...(signal?[signal]:[])]),
            headers:{Authorization:'Bearer '+process.env.OPENROUTER_API_KEY,'Content-Type':'application/json'},
            body:JSON.stringify({model:model.slice('openrouter/'.length),stream:true,modalities:['audio','text'],
              messages:[{role:'user',content:'Original instrumental game score, no vocals, no existing melodies, about '+duration+' seconds. '+prompt}]})
          })
          receipt.status=res.status
          if([429,503].includes(res.status)){
            if(choices[0]===choices[1]&&attempts.length===1)await new Promise(resolve=>setTimeout(resolve,2000))
            continue
          }
          if(res.status===403){
            const data=await res.json().catch(()=>null)
            if(/region|country|territory/i.test(data?.error?.message||'')){
              unavailable.add(model)
              receipt.phase='region'
              continue
            }
          }
          if(!res.ok)break
          receipt.phase='stream'
          const bytes=await readMusic(res,Number(process.env.CHUANGYOU_PROJECT_LIMIT))
          receipt.phase='import'
          const asset=await writeAsset(id,bytes,signal,{audio:'mp3',seconds:max})
          receipt.phase='done'
          submitted.set(key,result('复用已有配乐 '+asset.path,{model,asset,reused:true}))
          return result('已导入 '+asset.path+' · '+asset.seconds+' 秒，检查循环衔接和音量。',{model,asset,attempts})
        }catch{break}
      }
      if(!attempts.length)attempts.push({model:routes[0],phase:'region',status:403})
      return failure
    }
  })
}

export function registerAudio(pi,id){
  if(process.env.CHUANGYOU_MUSIC)registerMusic(pi,id,JSON.parse(process.env.CHUANGYOU_MUSIC),Number(process.env.CHUANGYOU_MUSIC_SECONDS))
  if(process.env.CHUANGYOU_SFX_SECONDS)registerEffect(pi,id,Number(process.env.CHUANGYOU_SFX_SECONDS))
}
