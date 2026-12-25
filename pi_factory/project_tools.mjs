// Explicit tool allowlist. Only fixed host commands, no user-selected host paths.
import {execFile} from 'node:child_process'
import {readFileSync} from 'node:fs'

export default function(pi) {
  const id = process.env.CHUANGYOU_RUNNER
  if (!/^[a-f0-9]{64}$/.test(id)) throw Error('Invalid worker')
  const seconds = Number(process.env.CHUANGYOU_COMMAND_SECONDS)
  pi.registerTool({
    name:'project_skill', label:'Skill', description:'Read one entry by name from the supplied skill catalog.',
    parameters:{type:'object', properties:{name:{type:'string'}}, required:['name'], additionalProperties:false},
    async execute(_, {name}){
      const docs = JSON.parse(readFileSync('catalog.json','utf8'))
      if (typeof name!=='string' || !Object.hasOwn(docs,name)) throw Error('Unknown or disabled skill')
      return {content:[{type:'text', text:docs[name]}],details:{skill:name}}
    }
  })
  pi.registerTool({
    name:'project_playtest', label:'隔离试玩', description:'Build and test the current snapshot, replay play.json and inspect screenshots.',
    parameters:{type:'object',properties:{},additionalProperties:false},
    async execute(_, args, signal){
      const env=Object.fromEntries(['PATH','HOME','TMPDIR','LANG'].filter(k=>process.env[k]).map(k=>[k,process.env[k]]))
      return new Promise((resolve,reject)=>{
        execFile(process.env.CHUANGYOU_PYTHON,['-I',process.env.CHUANGYOU_PROBE,id,
          process.env.CHUANGYOU_BUILD_SECONDS,process.env.CHUANGYOU_TEST_SECONDS],
          {signal,env,maxBuffer:4000000}, (err,out)=>{
            if(err) return reject(Error('Playtest process failed'))
            try {
              const report=JSON.parse(out)
              if(report.error) return reject(Error(report.error))
              resolve(report)
            } catch { reject(Error('Invalid playtest result')) }
          })
      })
    }
  })
  const tool = (name, description, fields, run) => pi.registerTool({
    name, label:name, description, parameters:{type:'object', properties:Object.fromEntries(
      fields.map(key=>[key,{type:'string'}])), required:fields, additionalProperties:false},
    async execute(_key, args, signal) {
      const [command, input] = run(args)
      const text = await new Promise(resolve => {
        const child = execFile('docker',['exec','-i',id,'timeout','-k','2',String(seconds),'sh','-ec',command],
          {signal, timeout:(seconds+5)*1000, maxBuffer:128*1024}, (err, stdout, stderr) =>
            resolve(((err ? 'exit '+err.code+'\n' : '')+stdout+stderr).slice(-12000)||'OK'))
        child.stdin.on('error',()=>{})
        child.stdin.end(input)
      })
      return {content:[{type:'text', text}],details:{}}
    }
  })
  tool('project_shell','Run Linux sh inside /work. Inspect, edit, build and test project files. No network.',
       ['command'], p=>[p.command])
  tool('project_write','Write one complete UTF-8 file relative to /work, creating directories.',
       ['path','content'], p=>{
         if (!/^[a-zA-Z0-9_./-]+$/.test(p.path) || p.path.startsWith('/') || p.path.includes('..'))
           throw Error('Use a simple relative path')
         return ['mkdir -p "$(dirname ./'+p.path+')" && cat > ./'+p.path,p.content]
       })
}
