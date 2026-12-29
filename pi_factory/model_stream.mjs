// 仅用于创游的独立 pi 进程。超时只结束一次 HTTP 请求，续发由 pi 在当前会话中处理。
import {clearTimeout, setTimeout} from 'node:timers'

const expired = '504 CHUANGYOU_STREAM_IDLE'

function modelRequest(input, init) {
  const url = typeof input === 'string' ? input : input.url ?? input.href
  if (!/\/(chat\/completions|responses)\/?(?:\?|$)/.test(url) || typeof init?.body !== 'string') return false
  try {
    const {stream, modalities} = JSON.parse(init.body)
    return stream === true && !modalities?.some(kind => kind !== 'text')
  } catch {
    return false
  }
}

// 支持 Chat Completions 和 Responses。忽略 SSE 注释、保活事件和空增量。
function progress(line) {
  if (!line.startsWith('data:')) return false
  const data = line.slice(5).trim()
  if (data === '[DONE]') return true
  try {
    const event = JSON.parse(data)
    if (event?.type?.startsWith('response.')) {
      if (event.type.endsWith('.delta')) return !!event.delta
      return ['response.completed','response.failed','response.incomplete'].includes(event.type)
        || !!(event.type === 'response.output_item.added' && event.item?.name)
    }
    return event?.choices?.some(({delta, finish_reason}) =>
      finish_reason || delta?.content || delta?.reasoning_content || delta?.reasoning ||
      delta?.reasoning_details?.length || delta?.tool_calls?.some(call =>
        call.id || call.function?.name || call.function?.arguments) ||
      delta?.function_call?.name || delta?.function_call?.arguments || delta?.refusal)
  } catch {
    return false
  }
}

export function guardStream(request, idleMs) {
  return async (input, init) => {
    if (!modelRequest(input, init)) return request(input, init)
    const abort = new AbortController()
    const signal = init.signal ? AbortSignal.any([init.signal, abort.signal]) : abort.signal
    let timer, output
    function reset() {
      clearTimeout(timer)
      timer = setTimeout(() => {
        const error = new Error(expired)
        output?.error(error)
        abort.abort(error)
      }, idleMs)
    }
    reset()
    let res
    try {
      res = await request(input, {...init, signal})
    } catch (error) {
      clearTimeout(timer)
      if (init.signal?.aborted) throw error
      // 请求头之前的中断在 SDK 中会被包装成 Connection error，触发另一套五次重试。
      if (abort.signal.aborted) return Response.json({error:{message:expired}}, {status:504})
      if (error instanceof TypeError) return Response.json({error:{message:'Network error'}}, {status:503})
      throw error
    }
    if (!res.ok || !res.body) {
      clearTimeout(timer)
      return res
    }
    const decoder = new TextDecoder()
    let pending = ''
    const pipe = new TransformStream({
      start(controller) { output = controller },
      transform(bytes, controller) {
        const lines = (pending + decoder.decode(bytes, {stream:true})).split(/\r?\n/)
        pending = lines.pop()
        if (lines.some(progress)) reset()
        controller.enqueue(bytes)
      },
    })
    // 取消、读完、断流都回收定时器。流错误由读端交给 pi，不能把半份输出当成完成。
    res.body.pipeTo(pipe.writable, {signal}).catch(() => {}).finally(() => clearTimeout(timer))
    return new Response(pipe.readable, {status:res.status, headers:res.headers})
  }
}

export default function(pi) {
  pi.on('session_start', () => {
    globalThis.fetch = guardStream(globalThis.fetch, Number(process.env.CHUANGYOU_STREAM_IDLE_MS))
  })
  // RPC 消费工具结果时，pi 可能已发出下一次请求。在会话内先处理连续失败。
  let last, repeats = 0
  pi.on('tool_result', (event, ctx) => {
    if (event.toolName !== 'project_playtest') return
    if (!event.isError) {
      repeats = 0
      return
    }
    const message = event.content.find(c => c.type === 'text')?.text
    if (!message?.startsWith('自测未通过：')) return
    const error = message.slice('自测未通过：'.length, 1500)
    // 采样时刻可能不同，仍按同一步骤、实际状态与期望值识别。
    const signature = error.split('。目标元素采样：')[0].replace(/\d+(?:\.\d+)?\s*ms\b/g, '<ms>')
    repeats = signature === last ? repeats + 1 : 1
    last = signature
    if (repeats < 2) return
    const details = {repeats, signature, error}
    if (repeats >= 3) {
      ctx.abort()
      return {details}
    }
    return {details, content:[...event.content, {type:'text',text:
      '同一自测已连续失败两次。先定位原因，对照真实控件、状态变化和时间线，不要重复相同命令、改弱断言或只改等待时长。'}]}
  })
}
