// 等级为正整数，0 为空位。不可变快照允许外层选择保留多少次撤销。
export function merge(board: readonly number[], from: number, to: number, cap: number) {
  const legal = (index: number) => Number.isInteger(index) && index >= 0 && index < board.length
  if (!legal(from) || !legal(to) || from === to || !Number.isInteger(cap)) return board
  const level = board[from]
  if (!Number.isInteger(level) || level <= 0 || level >= cap || level !== board[to]) return board
  const result = board.slice()
  result[from] = 0
  result[to] = level + 1
  return result
}
