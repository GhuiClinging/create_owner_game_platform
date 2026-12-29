// 为 Web 和 Creator 提供相同的安全区坐标、单指生命周期和持久化边界。
export type Point = {x:number, y:number}
export type SafeArea = Point & {width:number, height:number}
export function fit(area:SafeArea, width:number, height:number, bottomUp=false) {
    if(![area.width,area.height,width,height].every(n=>Number.isFinite(n) && n>0))
        throw new RangeError('无效的游戏视口')
    const scale=Math.min(area.width/width,area.height/height)
    const x=area.x+(area.width-width*scale)/2
    const y=area.y+(area.height-height*scale)/2
    function point(px:number,py:number) {
        const localY=(py-y)/scale
        return {x:(px-x)/scale,y:bottomUp ? height-localY : localY}
    }
    return {x,y,scale,point}
}

export interface LocalDevice {
    read():string | null
    write(text:string):void
    play():void
    stop():void
}

export interface Input {
    start(id:number,point:Point):void
    move(id:number,point:Point):void
    end(id:number,point:Point):void
    cancel(id:number):void
    hide():void
    show():void
}

// 浏览器入口按需使用。存档和声音由调用方按当前宿主能力注入。
export function bindWeb(surface:HTMLElement, game:Input, map:(x:number,y:number)=>Point) {
    const listeners=new AbortController()
    const options={signal:listeners.signal}
    let active:number | undefined
    function cancel(){
        if(active!==undefined) game.cancel(active)
        active=undefined
    }
    surface.addEventListener('pointerdown',e=>{
        if(active!==undefined || e.button!==0) return
        surface.setPointerCapture(e.pointerId)
        active=e.pointerId
        game.start(active,map(e.clientX,e.clientY))
    },options)
    surface.addEventListener('pointermove',e=>{
        if(active===e.pointerId) game.move(active,map(e.clientX,e.clientY))
    },options)
    surface.addEventListener('pointerup',e=>{
        if(active!==e.pointerId) return
        active=undefined
        game.end(e.pointerId,map(e.clientX,e.clientY))
    },options)
    for(const kind of ['pointercancel','lostpointercapture'] as const)
        surface.addEventListener(kind,e=>{if(active===e.pointerId)cancel()},options)
    document.addEventListener('visibilitychange',()=>{
        if(document.hidden){ cancel();game.hide() } else game.show()
    },options)
    window.addEventListener('blur',cancel,options)
    window.addEventListener('resize',cancel,options)
    return ()=>{cancel(); listeners.abort()}
}
