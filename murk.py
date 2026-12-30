# SPDX-License-Identifier: GPL-3.0-only
"""排路線：補位置和核對全部用小壺的普通情景原石（一顆 600 暗痕），不花王證。

已在 PS5 驗證：打開看板、翻一頁、看板關掉結果 +flip(141)；打開小壺列表、小壺關掉結果 +jar(69)；
小壺買一顆普通原石用掉 2～4 個亂數（依結果而定，由 used 字串提供）。重新打開看板一定在第 1 頁。"""

PRICE = 600
LOOP = 4          # 一輪 4 頁
SHORT = 20        # 這麼近就一次跑完，不分兩段
TAILS = range(5, 11)      # 核對完之後手按的最後一段：5～10 輪，挑最省的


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


def fill(used, base, start, goals, jar):
    """在小壺從 start 走到 goals 其中一個（位置: (額外成本, 顆數)）：開關列表（+jar）或買 1～10 顆（用掉的亂數 + jar）。
    回傳 (成本, 最便宜的步驟 [('jar', 次數) | ('buy', 顆數, 位置)], 走到哪個位置)。"""
    goal = max(goals)
    best = {start: (0, None, None)}
    for p in range(start, goal + 1):
        if p not in best:
            continue
        c = best[p][0]
        moves = [(p + jar, c + 1, ("jar", 1))]
        q = p
        for n in range(1, 11):
            if q - base >= len(used):
                break
            q += int(used[q - base])
            if q + jar > goal:
                break
            moves.append((q + jar, c + 2 + n, ("buy", n, p)))          # 買 1 顆約等於多開 3 次小壺
        for to, cost, step in moves:
            if to <= goal and (to not in best or cost < best[to][0]):
                best[to] = (cost, p, step)
    ends = [g for g in goals if g in best]
    if not ends:
        return None
    end = min(ends, key=lambda g: (best[g][0] + goals[g][0], -g))
    steps, p = [], end
    while best[p][1] is not None:
        steps.append(best[p][2])
        p = best[p][1]
    steps.reverse()
    out = []
    for s in steps:
        if s[0] == "jar" and out and out[-1][0] == "jar":
            out[-1] = ("jar", out[-1][1] + 1)
        else:
            out.append(s)
    return best[end][0] + goals[end][0], out, end


def plan(get_used, cur, target, end, flip=141, jar=69, tail=None, in_jar=False, ends=None):
    """end：'jar'＝最後在小壺買，'board'＝最後在看板第 1 頁買。
    步驟：('board',) 打開看板第 1 頁、('loop', 輪數)、('jar', 次數)、('buy', 顆數, 位置)、('final', 顆數)。
    ends 是 finals() 的結果；沒給就只買目標 1 顆。tail 沒給就從 TAILS 挑。    cur 是關掉結果後的位置；in_jar 表示現在就停在小壺列表。到不了回傳 None。"""
    goal = target - (flip if end == "board" else 0)      # 小壺階段結束時要在的位置
    goals = ends if ends and end == "jar" else {goal: (0, 1)}
    if in_jar and cur in goals:                          # 不用動，現在買就是
        return [("final", goals[cur][1])]
    if goal < cur + jar:
        return None
    best = None
    full = LOOP * flip
    tails = [tail] if tail else TAILS

    def consider(steps, cost, at):
        nonlocal best
        if best is None or cost < best[0]:
            best = (cost, steps, goals[at][1])

    # 很近：不用翻頁
    if goal - cur < 1500:
        r = fill(get_used(cur, goal - cur + 100), cur, cur, goals, jar)
        if r and r[1] and (in_jar or r[1][0][0] == "jar"):
            consider(r[1], r[0], r[2])
    room = goal - cur - flip
    for spare in range(1, 5):
        loops = room // full - spare + 1
        if loops < 1:
            break
        if loops <= SHORT:                            # 短路線：翻完進小壺，第一批就是核對
            s = cur + flip + loops * full
            if goal - s >= jar:
                r = fill(get_used(s, goal - s + 100), s, s, goals, jar)
                if r and r[1] and r[1][0][0] == "jar":
                    consider([("board",), ("loop", loops)] + r[1], r[0] + 3, r[2])
            continue
        # 長路線：先跑大部分，在小壺核對，再手按最後 5～10 輪
        for t in tails:
            first = loops - t
            s = cur + flip + first * full + jar
            if s + 2 + jar + flip + t * full + jar > goal:
                continue
            u = get_used(s, 40)
            for n in (1, 2, 3):
                q = s
                for _ in range(n):
                    q += int(u[q - s])
                m = q + jar + flip + t * full
                if goal - m < jar:
                    continue
                r = fill(get_used(m, goal - m + 100), m, m, goals, jar)
                if r and r[1] and r[1][0][0] == "jar":
                    consider([("board",), ("loop", first), ("jar", 1), ("buy", n, s), ("board",), ("loop", t)] + r[1],
                             r[0] + 5 + n + (t - tails[0]) * 0.3, r[2])      # 差不多便宜時，手按的輪數少一點
    if not best:
        return None
    steps = best[1] + ([("board",)] if end == "board" else []) + [("final", best[2])]
    return steps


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
        elif s[0] == "buy":
            assert s[2] == p, (s, p)
            for _ in range(s[1]):
                p += int(get_used(p, 1)[0])
            p += jar
    return p
