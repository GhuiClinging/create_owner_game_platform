import {execFileSync} from 'node:child_process'
import {cpSync, existsSync, mkdirSync} from 'node:fs'

mkdirSync('dist', {recursive:true})
execFileSync('tsc', ['--project', 'tsconfig.json'], {stdio:'inherit'})
for (const file of ['index.html','style.css','assets']) {
  if (existsSync(file)) cpSync(file,'dist/'+file,{recursive:true})
}
