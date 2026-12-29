// 固定设计坐标，左上为原点。规则、存档和单指操作无需 cc、DOM 或平台全局变量。
import type {Input, LocalDevice, Point} from './device'
import {boardLayout, cellAtPoint, createBoard, isWin, makeSnapshot,
        resolveDrag, Snapshot} from './rules'

export const board = boardLayout({left:18, top:228, width:354, height:354}, 9, 9)
export const saveKey = 'chuangyou.garden.v1'
export const actions = [
    {key:'undo', x:18, y:615, w:170, h:56},
    {key:'reset', x:202, y:615, w:170, h:56},
    {key:'sound', x:256, y:54, w:116, h:48},
]
function hit({x,y}:Point) {
    return actions.find(b => x>=b.x && x<b.x+b.w && y>=b.y && y<b.y+b.h)?.key
}

export class Session implements Input {
    cells = createBoard()
    ids = [1,2,3,4,null,null,null,null,null]
    score = 0
    history: Snapshot[] = []
    muted = true
    paused = false
    storageFailed = false
    drag: {id:number, from:number, point:Point, button?:string, ids:(number|null)[]} | null = null
    private sequence = 4
    get won() { return isWin(this.cells) }

    constructor(private device:LocalDevice) {}

    restore() {
        try {
            const text=this.device.read()
            if (!text) return
            const data = JSON.parse(text)
            // 从初始盘重放少量落点，不信任外部提供的分数或元素。
            if (data.version !== 1 || !Array.isArray(data.moves) || data.moves.length>2048) return
            const trial = new Session(this.device)
            for(const move of data.moves) {
                if(!Array.isArray(move) || move.length!==2 || !trial.apply(move[0],move[1])) return
            }
            this.cells = trial.cells
            this.ids = trial.ids
            this.score = trial.score
            this.history = trial.history
            this.sequence = trial.sequence
            this.moves = trial.moves
            this.muted = data.muted !== false
        } catch { this.storageFailed = true }
    }

    private moves:number[][] = []
    private persist(){
        try {
            if (this.moves.length>2048) throw Error('save limit')
            this.device.write(JSON.stringify({version:1,moves:this.moves,muted:this.muted}))
            this.storageFailed=false
        } catch { this.storageFailed=true }
    }
    private apply(from:number,to:number,ids=this.ids){
        if(this.won || !ids[from]) return false
        const r=resolveDrag(this.cells,this.ids,from,to,ids[from]!,ids[to])
        if(!r.applied || r.kind==='bounce') return false
        if(r.kind==='merge'){
            this.history.push(makeSnapshot(this.cells,this.ids,this.score,[this.moves.length]))
        }
        this.moves.push([from,to])
        this.ids[to]=r.gained ? ++this.sequence : this.ids[from]
        this.ids[from]=null
        this.cells=r.board
        this.score+=r.gained
        return true
    }
    hide(){ this.drag=null; this.paused=true; this.persist(); this.device.stop() }
    show(){ this.paused=false }
    cancel(id:number){ if(this.drag?.id===id) this.drag=null }
    start(id:number,point:Point){
        if(this.drag || this.paused) return
        const button=hit(point), from=cellAtPoint(board,point.x,point.y)
        if(!button && (this.won || !this.cells[from])) return
        this.drag={id,point,from,button,ids:this.ids.slice()}
    }
    move(id:number,p:Point){ if(this.drag?.id===id) this.drag.point=p }
    end(id:number,p:Point){
        const drag=this.drag
        if(!drag || drag.id!==id || this.paused) return
        this.drag=null
        if(drag.button){
            if(hit(p)!==drag.button) return
            if(drag.button==='sound') this.muted=!this.muted
            if(drag.button==='reset'){
                this.moves=[]; this.history=[]; this.cells=createBoard(); this.score=0
                this.ids=this.cells.map(v=>v ? ++this.sequence : null)
            }
            if(drag.button==='undo'){
                const last=this.history.pop()
                if(!last) return
                this.moves.length=last.cells[0]
                this.cells=last.board; this.ids=last.ids; this.score=last.score
            }
        } else if(!this.apply(drag.from,cellAtPoint(board,p.x,p.y),drag.ids)) return 'bounce'
        this.persist()
        if(!this.muted) this.device.play()
        else if(drag.button==='sound') this.device.stop()
        return drag.button || 'drop'
    }
}
