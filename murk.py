# SPDX-License-Identifier: GPL-3.0-only
"""排路線：補位置和核對全部用小壺的普通情景原石（一顆 600 暗痕），不花王證。

已在 PS5 驗證：打開看板、翻一頁、看板關掉結果 +flip(141)；打開小壺列表、小壺關掉結果 +jar(69)；
小壺買一顆普通原石用掉 2～4 個亂數（依結果而定，由 used 字串提供）。重新打開看板一定在第 1 頁。
小壺列表也是 4 頁，翻一頁 +jar，所以小壺跑一輪 +4*jar(276)。
2026-12-31 在 PS5 用已知種子實測：小壺跑 5 輪後買的 3 顆都和預測一致。"""

PRICE = 600
LOOP = 4          # 一輪 4 頁，看板和小壺都是
SHORT = 20        # 這麼近就一次跑完，不分兩段
TAILS = range(5, 11)      # 核對完之後手按的最後一段：5～10 輪，挑最省的

# 每一步的成本（整數，網頁版才會挑出同一條）：多一步 10、多買一顆 10，其他是次數多的一點點麻煩
STEP = STONE = 10


def cost_jar(n):          # 開小壺 n 次
    return STEP + 2 * (n - 1)


def cost_spin(n):         # 小壺跑 n 輪
    return STEP + 2 * n


def finals(used, base, target, extra, most):
    """小壺的目標可以是同一次購買的最後一顆：{從哪個位置開始買: (多花的成本, 共幾顆)}。used 從 base 開始。"""
    out, level = {target: (0, 1)}, [target]
    for n in range(2, most + 1):
        level = [p for p in range(max(base, level[0] - 9), level[-1]) if p + int(used[p - base]) in level]
        if not level:
            break
        for p in level:
            out.setdefault(p, (extra * (n - 1), n))
    return out


def rest(used, base, goals, jar, most):
    """停在小壺列表時，從 base 之後的每個位置走到 goals 其中一個（位置: (額外成本, 顆數)）最省要怎麼走。
    可以開小壺（+jar）、在小壺跑 1～most 輪（+4*jar）、買 1～10 顆（用掉的亂數 + jar）。
    回傳 {位置: (成本, 下一步, 走到哪裡)}，下一步是 None 表示直接買目標。used 從 base 開始。"""
    goal, out = max(goals), {}
    for p in range(goal, base - 1, -1):
        best = (goals[p][0], None, p) if p in goals else None
        moves = [(p + n * jar, cost_jar(n), ("jar", n)) for n in range(1, 8)]
        moves += [(p + n * LOOP * jar, cost_spin(n), ("spin", n)) for n in range(1, most + 1)]
        q = p
        for n in range(1, 11):
            if q - base >= len(used):
                break
            q += int(used[q - base])
            moves.append((q + jar, STEP + STONE * n, ("buy", n, p)))
        for to, cost, step in moves:
            if to in out and (best is None or cost + out[to][0] < best[0]):
                best = (cost + out[to][0], step, to)
        if best:
            out[p] = best
    return out


def plan(get_used, cur, target, end, flip=141, jar=69, tail=None, in_jar=False, ends=None):
    """end：'jar'＝最後在小壺買，'board'＝最後在看板第 1 頁買。
    步驟：('board',) 打開看板第 1 頁、('loop', 輪數) 看板跑輪、('jar', 次數) 開小壺、('spin', 輪數) 小壺跑輪、
    ('buy', 顆數, 位置)、('final', 顆數)。
    ends 是 finals() 的結果；沒給就只買目標 1 顆。tail 沒給就從 TAILS 挑。
    cur 是關掉結果後的位置；in_jar 表示現在就停在小壺列表。到不了回傳 None。"""
    goal = target - (flip if end == "board" else 0)      # 小壺階段結束時要在的位置
    goals = ends if ends and end == "jar" else {goal: (0, 1)}
    if in_jar and cur in goals:                          # 不用動，現在買就是
        return [("final", goals[cur][1])]
    if goal < cur + jar:
        return None
    full, lap = LOOP * flip, LOOP * jar
    tails = [tail] if tail else TAILS
    tables, best = {}, None

    def table(most, reach):
        if most not in tables:
            base = max(cur, goal - reach)
            tables[most] = rest(get_used(base, goal - base + 100), base, goals, jar, most)
        return tables[most]

    def consider(t, p, inside, steps, cost):
        """走到 p 之後照表 t 走完。inside：人已經在小壺列表；不然要先開小壺。"""
        nonlocal best
        if inside:
            if p in t and (best is None or cost + t[p][0] < best[0]):
                best = (cost + t[p][0], steps, t, p)
            return
        for n in range(1, 8):
            consider(t, p + n * jar, True, steps + [("jar", n)], cost + cost_jar(n))

    # 近：全程留在小壺，不用去看板
    if goal - cur <= SHORT * lap + 600:
        consider(table(SHORT, SHORT * lap + 600), cur, in_jar, [], 0)
    loops = (goal - cur - flip) // full
    near = 5 * full + 600
    for first in range(loops, max(loops - 4, 0), -1):
        if first <= SHORT:                            # 短路線：翻完進小壺，第一批就是核對
            consider(table(max(TAILS), near), cur + flip + first * full, False, [("board",), ("loop", first)], 2 * STEP)
    # 長路線：先在看板跑大部分，在小壺核對，再手按最後 5～10 輪（留在小壺跑，或回看板跑）
    for first in range(loops, max(loops - max(tails) - 5, 0), -1) if loops > SHORT else ():
        s = cur + flip + first * full + jar
        if s + 2 + jar > goal:
            continue
        t, u, q = table(max(TAILS), near), get_used(s, 40), s
        for n in (1, 2, 3):
            q += int(u[q - s])
            head = [("board",), ("loop", first), ("jar", 1), ("buy", n, s)]
            cost = 2 * STEP + cost_jar(1) + STEP + STONE * n
            for k in tails:
                consider(t, q + jar + k * lap, True, head + [("spin", k)], cost + cost_spin(k))
                consider(t, q + jar + flip + k * full, False, head + [("board",), ("loop", k)], cost + 2 * STEP + 3 * (k - min(tails)))
    if not best:
        return None
    _, steps, t, p = best
    while t[p][1]:
        steps, p = steps + [t[p][1]], t[p][2]
    out = []
    for s in steps:                                      # 連續開小壺、連續跑輪合成一步
        if out and out[-1][0] == s[0] and s[0] in ("jar", "spin"):
            out[-1] = (s[0], out[-1][1] + s[1])
        else:
            out.append(s)
    return out + ([("board",)] if end == "board" else []) + [("final", goals[p][1])]


def walk(get_used, cur, steps, flip=141, jar=69):
    """照步驟重算位置，回傳買最後一顆時的位置（用來驗算）。"""
    p = cur
    for s in steps:
        if s[0] == "board":
            p += flip
        elif s[0] == "loop":
            p += s[1] * LOOP * flip
        elif s[0] == "jar":
            p += s[1] * jar
        elif s[0] == "spin":
            p += s[1] * LOOP * jar
        elif s[0] == "buy":
            assert s[2] == p, (s, p)
            for _ in range(s[1]):
                p += int(get_used(p, 1)[0])
            p += jar
    return p
