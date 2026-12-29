// 仅注入请求模拟的 iframe，原始作品文件不变。鼠标模拟单指，不伪装系统或 UA。
;(() => {
  if (!window.PointerEvent) {
    parent.postMessage('touch-unavailable', '*')
    return
  }
  let target, last
  function dispatch(event, kind) {
    const {clientX, clientY, screenX, screenY, pageX, pageY, pointerId} = event
    const end = kind==='up' || kind==='cancel'
    const init = {identifier:pointerId, target, clientX,clientY,screenX,screenY,pageX,pageY}
    let point
    try { point = new Touch(init) } catch { point = init }
    const active = end ? [] : [point]
    const node = target
    if (end) target = null
    const options = {bubbles:true, cancelable:true, composed:true}
    const ok = node.dispatchEvent(new PointerEvent('pointer'+kind, {
      ...options, pointerType:'touch', pointerId, isPrimary:true, clientX,clientY,screenX,screenY,
      pressure:end?0:.5, buttons:end?0:1, button:kind==='move'?-1:0
    }))
    const name = {down:'start',move:'move',up:'end',cancel:'cancel'}[kind]
    const lists = {touches:active, targetTouches:active, changedTouches:[point]}
    let simulated
    try {
      simulated = new TouchEvent('touch'+name, {...options,...lists})
    } catch {
      // 部分 WebKit 暴露了 Touch 接口但不允许构造。仅在显式模拟时派发兼容事件。
      simulated = Object.assign(new Event('touch'+name, options),lists)
    }
    const touched = node.dispatchEvent(simulated)
    if (!ok || !touched) event.preventDefault()
  }
  for (const kind of ['down','move','up','cancel']) {
    window.addEventListener('pointer'+kind, e=>{
      if (!e.isTrusted || e.pointerType!=='mouse') return
      e.stopImmediatePropagation()
      if (kind==='down' && e.button===0) {
        target=e.target
        target.setPointerCapture(e.pointerId)
      }
      if (!target) return
      last=e
      const outside=e.clientX<=0 || e.clientY<=0 || e.clientX>=innerWidth || e.clientY>=innerHeight
      dispatch(e,outside?'cancel':kind)
    },true)
  }
  const cancel=()=>{ if(target) dispatch(last,'cancel') }
  window.addEventListener('blur',cancel)
  window.addEventListener('message',e=>{
    if(e.source===parent && e.data==='leave-stage') cancel()
  })
  window.addEventListener('lostpointercapture',cancel,true)
})()
