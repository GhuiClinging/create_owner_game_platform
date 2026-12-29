import {execFileSync} from 'node:child_process'
import {cpSync, existsSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs'

mkdirSync('dist', {recursive:true})
execFileSync('tsc', ['--project', 'tsconfig.json'], {stdio:'inherit'})
for (const file of ['index.html','style.css','assets']) {
  if (existsSync(file)) cpSync(file,'dist/'+file,{recursive:true})
}

// 源码包从 npm ci 的本地依赖读取。禁网容器使用镜像中同一锁文件安装的依赖。
if (existsSync('src/chuangyou-phaser.js')) {
  const root = existsSync('node_modules/phaser') ? 'node_modules/' : '/opt/engine/node_modules/'
  const read = path => readFileSync(root + path, 'utf8')
  if (JSON.parse(read('phaser/package.json')).version !== '3.90.0') throw Error('Expected Phaser 3.90.0')
  const licenses = read('phaser/LICENSE.md') + '\n' + read('eventemitter3/LICENSE')
  writeFileSync('dist/phaser.js', '/*!\n' + licenses + '\n*/\n' + read('phaser/dist/phaser.esm.min.js'))
}
if (existsSync('src/chuangyou-three.js')) {
  const root = existsSync('node_modules/three') ? 'node_modules/three/' : '/opt/engine/node_modules/three/'
  const read = path => readFileSync(root + path, 'utf8')
  if (JSON.parse(read('package.json')).version !== '0.180.0') throw Error('Expected Three.js 0.180.0')
  for (const file of ['three.core.min.js', 'three.module.min.js']) {
    writeFileSync('dist/'+file,'/*!\n'+read('LICENSE')+'\n*/\n'+read('build/'+file))
  }
}
