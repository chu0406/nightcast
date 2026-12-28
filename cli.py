#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""黑夜君臨遺物種子工具：命令列版（給 AI 助理或習慣終端機的人）。Linux、Mac 可用，需要 C 編譯器。

  python3 cli.py names 關鍵字
  python3 cli.py scan 遺物.txt
  python3 cli.py find 種子 目前位置 目標.txt [--max 2000000]
  python3 cli.py route 種子 目前位置 目標位置[舊] [目標位置 …] [--no-jar]
  python3 cli.py locate 種子 遺物.txt
"""
import argparse, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CORE, BIN = ROOT / "core", ROOT / "bin"
SPACE = 1 << 32
HOT = (74, 85)             # 過去 PS5 種子集中的區段（%）
WINDOW = (4000, 6000)      # 開遊戲後第一次購買，看過的起點約 4640～4960


def build(name):
    """需要時編譯，回傳執行檔路徑。"""
    BIN.mkdir(exist_ok=True)
    exe, src = BIN / ("cli_" + name), CORE / (name + ".c")
    if exe.exists() and exe.stat().st_mtime >= max(p.stat().st_mtime for p in CORE.iterdir()):
        return str(exe)
    for native in ("-march=native", "-mcpu=native", None):
        cmd = ["cc", "-O3", "-pthread"] + ([native] if native else []) + [str(src), "-o", str(exe), "-lm"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if not r.returncode:
            return str(exe)
    sys.exit("編譯失敗：\n" + r.stderr[-1500:])


def avx512():
    try:
        flags = Path("/proc/cpuinfo").read_text()
    except OSError:
        return False
    return "avx512f" in flags and "avx512bw" in flags


def run(args, **kw):
    r = subprocess.run([str(a) for a in args], capture_output=True, **kw)
    out = r.stdout.decode("utf-8", "replace")
    return r.returncode, out


def seed_of(s):
    v = int(s, 16)
    if not 0 <= v < SPACE:
        sys.exit("種子格式不對")
    return "0x%08X" % v


def relic_lines(path):
    text = Path(path).read_text("utf-8-sig")
    rows = [l for l in text.splitlines() if l.strip() and l.strip()[0] in "紅藍黃綠"]
    return text, rows


# ---------------------------------------------------------------- 掃種子
def scan(a):
    text, rows = relic_lines(a.file)
    if len(rows) < 3:
        sys.exit("至少要 3 顆，建議 5 顆")
    old = any(l.strip().startswith("池") and "舊" in l for l in text.splitlines())
    lo, hi = (SPACE * p // 100 for p in HOT)
    parts = [(lo, hi)] if a.hot_only else [(lo, hi), (hi, SPACE), (0, lo)]
    file = Path(a.file).resolve()
    for s, e in parts:
        print("掃描 %.0f%%～%.0f%% …" % (s * 100 / SPACE, e * 100 / SPACE), flush=True)
        if avx512():
            _, out = run([build("scan_avx512"), file, s, e, *a.window, int(old)])
            hits = [l.split()[1:] for l in out.splitlines() if l.startswith("FOUND")]
            if not hits and "NONE" not in out:
                sys.exit(out.strip())
        else:
            mid, span = sum(a.window) // 2, (a.window[1] - a.window[0]) // 2
            work = ROOT / "work" / "cli"
            work.mkdir(parents=True, exist_ok=True)
            code, out = run([build("solve"), file, "--from", s, "--to", e, "--at", mid, "--span", span], cwd=work)
            if code not in (0, 2):
                sys.exit(out.strip())
            hits = re.findall(r"種子 (0x[0-9A-F]{8})，這批第一顆在位置 (\d+)", out)
        if hits:
            for seed, pos in hits:
                now = int(pos) + 4 * len(rows) + a.flip
                print("種子 %s　第一顆在位置 %s　關掉抽獎結果後的位置 %d" % (seed, pos, now))
            if len(hits) > 1:
                print("超過一個候選：請再多抽幾顆確認")
            return
    print("沒有找到。請核對詞條、順序、新舊池；如果開遊戲後做過別的事，用 --window 0 15000 再試")
    sys.exit(2)


# ---------------------------------------------------------------- 找目標、定位
def find(a):
    code, out = run([build("find"), seed_of(a.seed), a.pos, a.max, Path(a.file).resolve()])
    if code:
        sys.exit(out.strip())
    rows = [l.split("|") for l in out.splitlines() if l.startswith("HIT")]
    for r in rows:
        print("目標%s  %s池  位置 %s（約 %d 輪）  %s｜%s" % (
            r[1], r[2], r[3], round((int(r[3]) - a.pos) / (4 * a.flip)), r[4], "｜".join(r[5:])))
    print("共 %d 個（往後 %d 個位置內）" % (len(rows), a.max))


def locate(a):
    _, rows = relic_lines(a.file)
    code, out = run([build("solve"), Path(a.file).resolve(), "--locate", seed_of(a.seed), 0, a.max])
    hits = [l.split("|") for l in out.splitlines() if l.startswith("AT")]
    if not hits:
        sys.exit("找不到這個位置，請核對詞條與種子\n" + out.strip())
    for h in hits:
        print("第一顆在位置 %s（%s池）　關掉抽獎結果後的位置 %d" % (
            h[2], "舊" if h[1] == "1" else "新", int(h[2]) + 4 * len(rows) + a.flip))


def names(a):
    for l in (ROOT / "data" / "詞條清單.txt").read_text("utf-8-sig").splitlines():
        if a.key in l:
            print(l)


# ---------------------------------------------------------------- 路線
def split(total, parts):
    return [total // parts + (i < total % parts) for i in range(parts)]


def candidates(cur, target, flip, jar_cost, max_jar):
    """位置只會往前：開小壺列表 +jar_cost、開看板或翻頁或關結果 +flip、每顆 +4。
    整輪 = 4 頁，跑完回到第 1 頁。列出剛好落在 target 的 (小壺次數, 顆數, 批數, 輪數)。"""
    for jar in range(max_jar + 1):
        d = target - cur - (jar * jar_cost + flip if jar else 0)
        for m in range(0, 141):
            if d < 4 * m or (d - 4 * m) % flip:
                continue
            pages = (d - 4 * m) // flip
            for k in range((m + 9) // 10, min(m, (m + 9) // 10 + 6) + 1):
                loops, rest = divmod(pages - k, 4)
                if rest or loops < 0 or (k == 0 and loops > 15):
                    continue
                yield jar, m, k, loops


def layout(jar, m, k, loops, tail):
    """回傳 [(先跑幾輪, 買幾顆)]，最後一項的 0 代表直接買目標。前面一次跑完，留 tail 輪手按。"""
    tail = min(tail, loops)
    if not k:
        return [(loops, 0)]
    b = split(m, k)
    if k == 1:
        return [(loops - tail, b[0]), (tail, 0)]
    if k == 2 or not jar:
        seg = [(loops - tail, b[0]), (tail, b[1])] + [(0, x) for x in b[2:]]
    else:
        seg = [(0, b[0]), (loops - tail, b[1]), (tail, b[2])] + [(0, x) for x in b[3:]]
    return seg + [(0, 0)]


def dump(seed, old, positions):
    _, out = run([build("solve"), ROOT / "data" / "空白.txt", "--dump", seed, int(old), *positions])
    rows = [l.split("|") for l in out.splitlines() if "|" in l]
    return {int(r[2]): r[3] + "｜" + "｜".join(r[4:7]) for r in rows}


def route(a):
    seed, cur, total = seed_of(a.seed), a.pos, 0
    for raw in a.target:
        old, t = raw.endswith("舊"), int(raw.rstrip("舊新"))
        opts = list(candidates(cur, t, a.flip, a.jar, 0 if a.no_jar else 30))
        if not opts:
            sys.exit("從 %d 到不了 %d（太近、已經過了，或要改用小壺）" % (cur, t))
        jar, m, k, loops = min(opts, key=lambda o: (o[1] * 5 + o[0] * 2, abs(o[2] - (3 if o[0] else 2))))
        seg = layout(jar, m, k, loops, a.tail)
        pos, steps = cur + (jar * a.jar + a.flip if jar else 0), []
        for n, buy in seg:
            pos += n * 4 * a.flip
            steps.append((n, buy, pos))
            pos += 4 * buy + a.flip if buy else 0
        assert pos == t, (pos, t)
        show = dump(seed, False, [p + 4 * i for _, b, p in steps for i in range(min(b, 2))] or [t])
        goal = dump(seed, old, [t])[t]
        print("\n== 目標 %s（%s池，位置 %d）：%d 輪、%d 顆、%d 王證、開小壺 %d 次" % (
            goal, "舊" if old else "新", t, loops, m + 1, (m + 1) * 5, jar))
        n = 1
        if jar:
            print("%d. 離開看板，開關小壺商品列表 %d 次，再回看板第 1 頁（不要翻頁）" % (n, jar)); n += 1
        for r, buy, p in steps:
            if r:
                print("%d. 跑 %d 輪" % (n, r)); n += 1
            if buy:
                print("%d. 一次買 %d 顆新池大型原石核對，然後關掉結果" % (n, buy)); n += 1
                for i in range(min(buy, 2)):
                    print("     第 %d 顆應該是：%s" % (i + 1, show[p + 4 * i]))
        print("%d. 買 1 顆%s池大型原石＝目標，然後關掉結果" % (n, "舊" if old else "新"))
        cur, total = t + 4 + a.flip, total + (m + 1) * 5
        print("   關掉結果後的位置 %d" % cur)
    if len(a.target) > 1:
        print("\n合計 %d 王證" % total)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--flip", type=int, default=141, help="收藏家看板翻一頁前進多少（全部解鎖 141）")
    p.add_argument("--jar", type=int, default=69, help="打開一次小壺列表前進多少（全部解鎖 69）")
    s = p.add_subparsers(dest="cmd", required=True)
    q = s.add_parser("names"); q.add_argument("key"); q.set_defaults(f=names)
    q = s.add_parser("scan"); q.add_argument("file"); q.add_argument("--hot-only", action="store_true")
    q.add_argument("--window", type=int, nargs=2, default=WINDOW); q.set_defaults(f=scan)
    q = s.add_parser("find"); q.add_argument("seed"); q.add_argument("pos", type=int); q.add_argument("file")
    q.add_argument("--max", type=int, default=2000000); q.set_defaults(f=find)
    q = s.add_parser("locate"); q.add_argument("seed"); q.add_argument("file")
    q.add_argument("--max", type=int, default=5000000); q.set_defaults(f=locate)
    q = s.add_parser("route"); q.add_argument("seed"); q.add_argument("pos", type=int); q.add_argument("target", nargs="+")
    q.add_argument("--no-jar", action="store_true"); q.add_argument("--tail", type=int, default=15); q.set_defaults(f=route)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
