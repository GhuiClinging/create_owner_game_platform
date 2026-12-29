// 每次重开替换局标识，延时回调只能修改产生它的同一局。
export type Reveal = {round:number, open:readonly number[], matched:readonly number[], locked:boolean}

export function reveal(state: Reveal, index: number, count: number, limit = 2): Reveal {
  if (state.locked || !Number.isInteger(index) || index < 0 || index >= count ||
      state.open.includes(index) || state.matched.includes(index) || state.open.length >= limit) return state
  const open = [...state.open, index]
  return {...state, open, locked: open.length === limit}
}

export function settle(state: Reveal, snapshot: Reveal, match: boolean): Reveal {
  if (state !== snapshot || !state.locked) return state
  return {...state, open: [], locked: false, matched: match ? [...state.matched,...state.open] : state.matched}
}
