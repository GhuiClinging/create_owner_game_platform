export type Turn = {seat:number, step:number, ended:boolean}

// 同一动作重入不能推进两次。单人也使用递增的 step 去重。
export function advance(turn: Turn, actor: number, step: number, seats: number, legal: boolean, final: boolean): Turn {
  if (!Number.isInteger(seats) || seats < 1 || turn.ended || !legal ||
      turn.seat !== actor || turn.step !== step) return turn
  return {seat: final ? actor : (actor + 1) % seats, step: step + 1, ended: final}
}
