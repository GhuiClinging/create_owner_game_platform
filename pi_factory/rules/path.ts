export function extend(route:number[], next:number, width:number, height:number){
  const last=route[route.length-1]
  if (![next,width,height,last].every(Number.isInteger) || width<1 || height<1 ||
      next<0 || next>=width*height || last<0 || last>=width*height) return route
  const distance=Math.abs(next%width-last%width)+Math.abs(Math.floor(next/width)-Math.floor(last/width))
  if (distance!==1) return route
  if (route[route.length-2]===next) return route.slice(0,-1)
  return route.includes(next)?route:[...route,next]
}
