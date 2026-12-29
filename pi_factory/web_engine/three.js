import * as THREE from './three.module.min.js'
export { THREE }

// 游戏拥有几何体和材质的生命周期，适配器管理视口和渲染器。
export function stage3D(parent) {
  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(45, 1, .1, 100)
  camera.position.z = 5
  const canvas = document.createElement('canvas')
  const context = canvas.getContext('webgl2', {antialias:true})
  if (!context) return null
  const renderer = new THREE.WebGLRenderer({canvas, context})
  renderer.setPixelRatio(Math.min(2, devicePixelRatio))
  parent.append(canvas)
  const resize = () => {
    const w = Math.max(1,parent.clientWidth), h = Math.max(1,parent.clientHeight)
    renderer.setSize(w,h)
    camera.aspect = w/h
    camera.updateProjectionMatrix()
    renderer.render(scene,camera)
  }
  const observer = new ResizeObserver(resize)
  observer.observe(parent)
  resize()
  return {scene,camera,renderer,dispose(){
    observer.disconnect()
    renderer.setAnimationLoop(null)
    renderer.dispose()
    canvas.remove()
  }}
}
