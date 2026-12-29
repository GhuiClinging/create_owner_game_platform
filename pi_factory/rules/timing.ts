export function hit(elapsed:number, target:number, tolerance:number, used:boolean){
  return !used && [elapsed,target,tolerance].every(Number.isFinite) && tolerance>=0 &&
    Math.abs(elapsed-target)<=tolerance
}
