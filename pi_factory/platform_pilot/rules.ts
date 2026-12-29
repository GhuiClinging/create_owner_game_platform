// 露珠花园 —— 纯规则层（可独立测试，无 DOM 依赖）
// 露珠(dew) + 露珠 = 叶(leaf)；叶 + 叶 = 花(flower)；花为最高阶，不可再合成。
//
// 合并结果在 pointerup 时同步写入棋盘状态，动画只是表现层，永不阻塞输入。
// 防重复合并用「元素身份校验」——每个元素带唯一 id，结算时校验源格 / 目标格
// 元素 id 是否仍与按下时一致，而不是看时间锁。

export type Piece = 'dew' | 'leaf' | 'flower';
export type Board = (Piece | null)[];
/** 与棋盘一一对应的元素身份表；空格为 null。 */
export type CellIds = (number | null)[];

export const SIZE = 3;
export const CELL_COUNT = SIZE * SIZE;
export const SCORE_PER_MERGE = 10;

/** 开局固定布局：首行 露珠、露珠、叶；第二行 叶、空、空；第三行 全空。 */
const INITIAL_LAYOUT: Board = ['dew', 'dew', 'leaf', 'leaf', null, null, null, null, null];

/** 返回一份全新的初始棋盘（不共享可变引用）。 */
export function createBoard(): Board {
  return INITIAL_LAYOUT.slice();
}

/** 两种元素能否合并，能则返回产出的高阶元素。 */
export function mergeResult(a: Piece, b: Piece): Piece | null {
  if (a === b && a === 'dew') return 'leaf';
  if (a === b && a === 'leaf') return 'flower';
  return null;
}

export type DropKind = 'merge' | 'move' | 'bounce';

export interface DropResult {
  kind: DropKind;
  board: Board;
  gained: number;
  win: boolean;
  reason?: string;
}

/** 是否已经出现花（胜利条件）。 */
export function isWin(board: Board): boolean {
  return board.indexOf('flower') !== -1;
}

export function countPieces(board: Board, kind: Piece): number {
  let n = 0;
  for (const v of board) if (v === kind) n += 1;
  return n;
}

/**
 * 结算一次拖放。
 * from / to 为 0..8 的格子下标；to 为 -1 或越界表示拖出了棋盘。
 * 返回新棋盘与新得分，绝不修改传入的 board。
 */
export function resolveDrop(board: Board, from: number, to: number): DropResult {
  const bounce = (reason: string): DropResult => ({
    kind: 'bounce',
    board,
    gained: 0,
    win: isWin(board),
    reason,
  });

  if (!Number.isInteger(from) || from < 0 || from >= board.length) return bounce('invalid-from');
  const piece = board[from];
  if (!piece) return bounce('empty-source');

  if (!Number.isInteger(to) || to < 0 || to >= board.length) return bounce('out-of-bounds');
  if (to === from) return bounce('same-cell');

  const target = board[to];

  // 落到空格：仅移动，不计分。
  if (target === null) {
    const next = board.slice();
    next[to] = piece;
    next[from] = null;
    return { kind: 'move', board: next, gained: 0, win: isWin(next) };
  }

  const merged = mergeResult(piece, target);
  // 异类、或已到顶阶无法合成：回弹，不计分、不扣分。
  if (!merged) return bounce('mismatch');

  const next = board.slice();
  next[to] = merged;
  next[from] = null;
  return { kind: 'merge', board: next, gained: SCORE_PER_MERGE, win: isWin(next) };
}

// ---------- 交互层的元素身份校验（替代时间锁） ----------

/**
 * 源格在结算时是否仍持有按下时的那个元素。
 * 若该元素已被先前的合并消耗（id 变化或变空），本次拖动视为失效，不改动状态。
 */
export function dragStillValid(ids: CellIds, from: number, fromId: number): boolean {
  if (!Number.isInteger(from) || from < 0 || from >= ids.length) return false;
  return ids[from] === fromId;
}

/**
 * 目标格元素 id 是否仍与记录一致。
 * 棋盘外（to < 0）无需校验，直接放行。
 */
export function targetStillValid(ids: CellIds, to: number, targetId: number | null): boolean {
  if (!Number.isInteger(to) || to < 0 || to >= ids.length) return true;
  return ids[to] === targetId;
}

export interface ValidatedDrop extends DropResult {
  /** 本次拖动是否真正生效（身份校验通过）。 */
  applied: boolean;
}

/**
 * 带身份校验的拖放结算：先确认源格 / 目标格元素仍是按下时的那一个，
 * 再调用 resolveDrop。校验失败时状态完全不变（等价回弹，不计分）。
 */
export function resolveDrag(
  board: Board,
  ids: CellIds,
  from: number,
  to: number,
  fromId: number,
  targetId: number | null,
): ValidatedDrop {
  if (!dragStillValid(ids, from, fromId)) {
    return { kind: 'bounce', board, gained: 0, win: isWin(board), reason: 'stale-source', applied: false };
  }
  if (to >= 0 && !targetStillValid(ids, to, targetId)) {
    return { kind: 'bounce', board, gained: 0, win: isWin(board), reason: 'stale-target', applied: false };
  }
  return { ...resolveDrop(board, from, to), applied: true };
}

// ---------- 棋盘几何（页面与测试共用同一套落点判定） ----------
// 落点只按指针坐标命中格子，与浮起元素的视觉上移无关。

export interface BoardRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface BoardLayout {
  left: number;
  top: number;
  /** 棋盘边长（正方形）。 */
  size: number;
  /** 单格边长。 */
  cell: number;
  padding: number;
  gap: number;
}

/** 由棋盘外框、内边距与格间距算出 3×3 的格位几何。 */
export function boardLayout(
  rect: BoardRect,
  padding: number,
  gap: number,
  size: number = SIZE,
): BoardLayout {
  const inner = rect.width - padding * 2 - gap * (size - 1);
  return {
    left: rect.left,
    top: rect.top,
    size: rect.width,
    cell: inner / size,
    padding,
    gap,
  };
}

/** 第 index 格中心的页面坐标。 */
export function cellCenter(layout: BoardLayout, index: number): { x: number; y: number } {
  const row = Math.floor(index / SIZE);
  const col = index % SIZE;
  const step = layout.cell + layout.gap;
  return {
    x: layout.left + layout.padding + col * step + layout.cell / 2,
    y: layout.top + layout.padding + row * step + layout.cell / 2,
  };
}

/**
 * 指针坐标落在哪一格（按最近格中心判定）。
 * 在棋盘之外返回 -1（拖出棋盘 = 回弹）。
 */
export function cellAtPoint(layout: BoardLayout, x: number, y: number): number {
  const relX = x - layout.left;
  const relY = y - layout.top;
  if (relX < 0 || relY < 0 || relX > layout.size || relY > layout.size) return -1;
  let best = -1;
  let bestDist = Infinity;
  for (let i = 0; i < CELL_COUNT; i += 1) {
    const c = cellCenter(layout, i);
    const d = (c.x - x) ** 2 + (c.y - y) ** 2;
    if (d < bestDist) {
      bestDist = d;
      best = i;
    }
  }
  return best;
}

// ---------- 拖动表现层常量（选中元素上移，不遮挡相邻格） ----------

/** 触摸时浮起元素相对指针上移的像素数。 */
export const DRAG_LIFT_TOUCH = 44;
/** 鼠标时浮起元素相对指针上移的像素数。 */
export const DRAG_LIFT_MOUSE = 16;
/** 拖动中元素的缩放。 */
export const DRAG_SCALE = 0.92;
/** 拖动中元素的不透明度。 */
export const DRAG_OPACITY = 0.9;

/** 按指针类型返回浮起上移量（触摸 44，鼠标 / 触控笔 16）。 */
export function dragLift(pointerType: string | undefined): number {
  return pointerType === 'touch' ? DRAG_LIFT_TOUCH : DRAG_LIFT_MOUSE;
}

/** 拖动中的位移变换：跟随指针，同时整体上移 lift，缩小到 DRAG_SCALE。 */
export function dragTransform(dx: number, dy: number, pointerType: string | undefined): string {
  const lift = dragLift(pointerType);
  return `translate(${dx}px, ${dy - lift}px) scale(${DRAG_SCALE})`;
}

// ---------- 撤销栈 ----------

/** 一次成功合成前的快照（棋盘、元素身份、分数、参与合成的两格）。 */
export interface Snapshot {
  board: Board;
  ids: CellIds;
  score: number;
  cells: number[];
}

/** 生成一份深拷贝快照，之后外部改动不会污染它。 */
export function makeSnapshot(
  board: Board,
  ids: CellIds,
  score: number,
  cells: readonly number[],
): Snapshot {
  return { board: board.slice(), ids: ids.slice(), score, cells: cells.slice() };
}

/** 撤销栈是否可用（空栈时撤销按钮禁用）。 */
export function canUndo(history: readonly Snapshot[]): boolean {
  return history.length > 0;
}

/** 弹出最近一次合成前的快照；栈空返回 null（点击不改变任何状态）。 */
export function popSnapshot(history: Snapshot[]): Snapshot | null {
  const snap = history.pop();
  return snap ?? null;
}
