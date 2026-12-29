
;(()=>{
  let checking=false
  setInterval(async()=>{
    if(checking||document.hidden)return
    checking=true
    try{
      const res=await fetch('/_dev/version',{cache:'no-store'})
      if(!res.ok||await res.text()==='__DEV_VERSION__')return
      if(document.querySelector('#dirty:not([hidden]),#picture:not([hidden]),dialog[open],[aria-busy=true]')||
        document.querySelector('#text')?.value||document.activeElement?.matches('input,textarea,select'))return
      location.reload()
    }catch{}finally{checking=false}
  },1100)
})()
