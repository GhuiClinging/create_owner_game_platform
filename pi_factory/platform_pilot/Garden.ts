import { _decorator, AudioClip, AudioSource, Color, Component, EventTouch, Game, game,
    Graphics, Label, Node, resources, sys, UITransform, view } from 'cc'
import { cellAtPoint, cellCenter, Piece } from './rules'
import { actions, board, saveKey, Session } from './session'
import { fit } from './device'

const {ccclass}=_decorator
const ink='#124943', fern='#11826B'
@ccclass('Garden')
export class Garden extends Component {
    private labels:Label[]=[]
    private count=0
    private g!:Graphics
    private sound!:AudioSource
    private clip?:AudioClip
    private area=fit({x:0,y:0,width:390,height:780},390,780,true)
    private state=new Session({
        read:()=>sys.localStorage.getItem(saveKey),
        write:text=>sys.localStorage.setItem(saveKey,text),
        play:()=>{ if(this.clip) this.sound.playOneShot(this.clip,.35) },
        stop:()=>this.sound.stop()
    })
    private notice=''
    private remaining=0

    onLoad(){
        this.sound=this.node.addComponent(AudioSource)
        resources.load('tap',AudioClip,(error,clip)=>{ if(!error) this.clip=clip })
        this.state.restore()
        const surface=new Node('Garden')
        surface.layer=this.node.layer
        this.node.addChild(surface)
        surface.addComponent(UITransform).setContentSize(390,780)
        this.g=surface.addComponent(Graphics)
        this.resize()
    }
    onEnable(){
        const E=Node.EventType
        this.node.on(E.TOUCH_START,this.startTouch,this)
        this.node.on(E.TOUCH_MOVE,this.moveTouch,this)
        this.node.on(E.TOUCH_END,this.endTouch,this)
        this.node.on(E.TOUCH_CANCEL,this.cancelTouch,this)
        this.node.on(E.SIZE_CHANGED,this.resize,this)
        game.on(Game.EVENT_HIDE,this.hide,this)
        game.on(Game.EVENT_SHOW,this.show,this)
    }
    onDisable(){
        this.node.targetOff(this)
        game.off(Game.EVENT_HIDE,this.hide,this)
        game.off(Game.EVENT_SHOW,this.show,this)
    }
    private hide(){ this.state.hide(); this.remaining=0; this.draw() }
    private show(){ this.state.show(); this.resize() }
    private resize(){
        const safe=sys.getSafeAreaRect(false), size=view.getVisibleSize(), origin=view.getVisibleOrigin()
        if(safe.width<=0 || safe.height<=0) return
        this.area=fit(safe,390,780,true)
        const {scale,x,y}=this.area
        this.g.node.setScale(scale,scale,1)
        this.g.node.setPosition(x+195*scale-origin.x-size.width/2, y+390*scale-origin.y-size.height/2)
        this.state.drag=null
        this.draw()
    }
    private point(e:EventTouch){
        const p=e.getUILocation(), a=this.area
        return a.point(p.x,p.y)
    }
    private startTouch(e:EventTouch){ this.state.start(e.getID()!,this.point(e)); this.draw() }
    private moveTouch(e:EventTouch){ this.state.move(e.getID()!,this.point(e)); this.draw() }
    private cancelTouch(e:EventTouch){ this.state.cancel(e.getID()!); this.draw() }
    private endTouch(e:EventTouch){
        const prev=this.state.score, result=this.state.end(e.getID()!,this.point(e))
        this.notice=result==='bounce'?'拖到相同的植物上':prev<this.state.score?'合成成功  +10':
            result==='undo'?'已撤销合成':result==='reset'?'新一轮开始':''
        this.remaining=this.notice? .75 : 0
        this.draw()
    }
    update(dt:number){
        if(this.remaining>0 && (this.remaining-=dt)<=0) this.draw()
    }
    private text(s:string,x:number,y:number,size:number,color=ink){
        let label=this.labels[this.count++]
        if(!label){
            const node=new Node('Caption')
            node.layer=this.node.layer
            this.g.node.addChild(node)
            label=node.addComponent(Label)
            this.labels.push(label)
        }
        label.node.active=true
        label.node.setPosition(x-195,390-y)
        label.fontSize=size; label.lineHeight=size+4; label.color=new Color().fromHEX(color)
        label.string=s
    }
    private fill(hex:string){ this.g.fillColor=new Color().fromHEX(hex); this.g.fill() }
    private dot(x:number,y:number,r:number,c:string){
        this.g.circle(x-195,390-y,r); this.fill(c)
    }
    private rect(x:number,y:number,w:number,h:number,r:number,c:string){
        this.g.roundRect(x-195,390-y-h,w,h,r); this.fill(c)
    }
    private icon(piece:Piece,x:number,y:number,k=1){
        if(piece==='flower'){
            for(let i=0;i<5;i++){
                const a=i*2*Math.PI/5
                this.dot(x+Math.sin(a)*21*k,y-Math.cos(a)*21*k,16*k,'#EF7599')
            }
            this.dot(x,y,14*k,'#FFDC72')
        } else if(piece==='leaf'){
            const X=x-195,Y=390-y
            this.g.moveTo(X-24*k,Y-23*k)
            this.g.bezierCurveTo(X-39*k,Y+18*k,X+4*k,Y+22*k,X+25*k,Y+29*k)
            this.g.bezierCurveTo(X+29*k,Y-8*k,X+15*k,Y-30*k,X-24*k,Y-23*k)
            this.fill('#56A450')
            this.g.moveTo(X-25*k,Y-25*k);this.g.lineTo(X+9*k,Y+11*k)
            this.g.lineWidth=3*k; this.g.strokeColor=new Color().fromHEX('#D9F2B1'); this.g.stroke()
        } else {
            const X=x-195,Y=390-y
            this.g.moveTo(X,Y+33*k)
            this.g.bezierCurveTo(X-70*k,Y-46*k,X+70*k,Y-46*k,X,Y+33*k)
            this.fill('#24AFCA'); this.dot(x-9*k,y+4*k,5*k,'#E5FCFF')
        }
    }
    private draw(){
        const s=this.state,d=s.drag
        this.count=0
        this.g.clear()
        this.rect(-600,-600,1590,1980,0,'#E3F6ED')
        this.dot(336,24,149,'#D3F1E4');this.dot(8,780,120,'#CCEEDF')
        this.text('露珠花园',94,77,31)
        this.rect(256,54,116,48,24,'#FFFFFF')
        this.text(s.muted?'音效  关':this.clip?'音效  开':'加载中',314,78,16)
        this.rect(18,128,354,78,22,ink)
        this.text('得分  '+s.score,78,167,20,'#FFFFFF')
        this.text(s.won?'花开了，挑战成功！':this.remaining>0?this.notice:'拖动相同元素合成',250,167,15,'#C2F9C4')
        this.rect(18,228,354,354,25,'#ACDAC8')
        const over=d?cellAtPoint(board,d.point.x,d.point.y):-1
        s.cells.forEach((piece,i)=>{
            const {x,y}=cellCenter(board,i)
            const selected=d && (i===over || i===d.from)
            const valid=!piece || (d && piece===s.cells[d.from])
            this.rect(x-53,y-53,106,106,18,selected?(valid?'#CAFFBA':'#FFE0DD'):piece?'#FFFFFF':'#D3ECE0')
            if(piece && i!==d?.from) this.icon(piece,x,y)
        })
        for(const a of actions.slice(0,2)){
            const undo=a.key==='undo', disabled=undo && !s.history.length
            this.rect(a.x,a.y,a.w,a.h,19,disabled?'#D1E8DE':undo?'#FFFFFF':fern)
            this.text(undo?'撤销':s.won?'再玩一次':'重开',a.x+a.w/2,a.y+28,19,disabled?'#58776C':undo?ink:'#FFFFFF')
        }
        if(s.storageFailed) this.text('存档暂不可用',195,720,15)
        else {
            this.icon('dew',100,717,.45); this.icon('leaf',192,717,.45); this.icon('flower',287,717,.45)
            this.text('→',146,718,20);this.text('→',239,718,20)
        }
        if(d && !d.button) this.icon(s.cells[d.from]!,d.point.x,d.point.y-44,.83)
        for(let i=this.count;i<this.labels.length;i++)this.labels[i].node.active=false
    }
}
