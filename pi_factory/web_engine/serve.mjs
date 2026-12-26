import {createServer} from 'node:http'
import {readFile} from 'node:fs/promises'
import {extname, resolve, sep} from 'node:path'

const root = resolve('dist')
const mime = {html:'text/html', css:'text/css', js:'text/javascript', mjs:'text/javascript',
  svg:'image/svg+xml', png:'image/png', jpg:'image/jpeg', webp:'image/webp', mp4:'video/mp4', json:'application/json',
  gif:'image/gif', avif:'image/avif', jpeg:'image/jpeg', mp3:'audio/mpeg', wav:'audio/wav', ogg:'audio/ogg',
  m4a:'audio/mp4', woff2:'font/woff2', woff:'font/woff', ttf:'font/ttf', otf:'font/otf'}
createServer(async (req, res) => {
  try {
    const path = decodeURIComponent(new URL(req.url, 'http://localhost').pathname)
    const file = resolve(root, path === '/' ? 'index.html' : '.' + path)
    if (!file.startsWith(root + sep)) throw Error()
    const content = await readFile(file)
    res.writeHead(200, {'Content-Type':mime[extname(file).slice(1)] || 'application/octet-stream'})
    res.end(content)
  } catch { res.writeHead(404).end() }
}).listen(4173,'127.0.0.1',()=>console.log('http://127.0.0.1:4173/'))
