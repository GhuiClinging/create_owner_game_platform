// 只有捕获的指针可以继续路径。取消、失焦或重置后丢弃旧输入。
export function pointer(active: number | null, action: 'down'|'move'|'up'|'cancel'|'reset', id: number) {
  if (action === 'reset') return { active: null, emit: false }
  if (action === 'down' && active === null) return { active: id, emit: true }
  if (active !== id) return { active, emit: false }
  if (action === 'up' || action === 'cancel') return { active: null, emit: false }
  return { active, emit: action === 'move' }
}

export function bounded(value: number, min: number, max: number) {
  if (!Number.isFinite(min) || !Number.isFinite(max) || min > max) throw RangeError('bounds')
  return Number.isNaN(value) ? min : Math.max(min, Math.min(value, max))
}
