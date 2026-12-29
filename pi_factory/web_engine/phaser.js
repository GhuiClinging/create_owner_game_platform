// 在 src/main.ts 通过 ./chuangyou-phaser.js 引入。构建时提供锁版本的本地 ESM。
import * as Phaser from './phaser.js'
export { Phaser }

export function startScene(parent, scene, options = {}) {
  return new Phaser.Game({
    type: Phaser.CANVAS,
    banner: false,
    audio: { noAudio: true },
    scale: { mode: Phaser.Scale.RESIZE },
    ...options,
    parent,
    scene,
  })
}
