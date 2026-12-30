# SPDX-License-Identifier: GPL-3.0-only
"""把遺物結果照片的 OCR 文字行，對應成顏色和三個詞條。只在本機執行。"""
import difflib, re, unicodedata

COLOR_WORDS = {"火燃": "紅", "水滴": "藍", "光耀": "黃", "幽靜": "綠"}
CUT = re.compile(r"※.*")
# 有些 OCR 會混用簡體，或把「擊」認成「擎」；兩邊都先統一再比
FOLD = str.maketrans(
    "並亞備傷僅價凍別劍動卻圍圓圖執堅塊塗壺學寶將對屬師強彈後從復愛態應戰損擊擲擴敗敵數斬於時會槍標樣樹機氣決減漿潛為無狀獲獵獸異當癲發監盧礫禦禱積紅結絕給緩縮繞續纏罰義聖聲腳與荊藝藥術衝裝裡觸記誘調識護變責賣賴購蹤軟較輔輕輝連進過遼鈴鉤鐮鐵鑰長閉開間闊關陣隨隱雙難電霧靈靜韌頭額類顯風飛饗騰驟鬥黃點龍撃擎擎载戴创創裝細膩觀遺跡營暫該藍斕湧綠鉛祕帶奮熱噴蝕閃沒滿瀕敘環著",
    "并亚备伤仅价冻别剑动却围圆图执坚块涂壶学宝将对属师强弹后从复爱态应战损击掷扩败敌数斩于时会枪标样树机气决减浆潜为无状获猎兽异当癫发监卢砾御祷积红结绝给缓缩绕续缠罚义圣声脚与荆艺药术冲装里触记诱调识护变责卖赖购踪软较辅轻辉连进过辽铃钩镰铁钥长闭开间阔关阵随隐双难电雾灵静韧头额类显风飞飨腾骤斗黄点龙击击击战战剑剑装细腻观遗迹营暂该蓝斓涌绿铅秘带奋热喷蚀闪没满濒叙环着")


# 簡體版遊戲用詞不同的地方（已轉成簡體後比對；「出血量表」不是血量）
ALIAS = [("(?<!出)血量", "HP"), ("[专專]注值?", "FP"), ("绝招", "绝活"), ("透过", "通过"),
         ("但攻击时会减少HP", "但攻击时会降低减伤率"),                     # 遊戲 1.03.2 改名，舊寫法也認得
         ("短剑连击的最后攻击命中时", "以短剑使出连续攻击时"), ("弱点暴露时间", "弱点显露的时间")]
RENAMED = {"【執行者】提升技藝發動期間的攻擊力 但攻擊時會減少ＨＰ": "【執行者】提升技藝發動期間的攻擊力 但攻擊時會降低減傷率"}      # 舊存檔裡的名稱 → 現在的名稱


def norm(s):
    s = unicodedata.normalize("NFKC", CUT.sub("", s))
    s = re.sub(r"[\s,，。.、:：;；「」『』\"'“”‘’〈〉()\[\]【】《》|·・_\-—~]", "", s).upper().translate(FOLD)
    for a, b in ALIAS:
        s = re.sub(a, b, s)
    return re.sub(r"[十†]([1-4])$", r"+\1", s)


def tail(s):
    m = re.search(r"\+?([1-4])$", s)
    return m.group(1) if m else ""


class Matcher:
    def __init__(self, names):
        self.items = [(n, norm(n), norm(re.sub(r".*改為「(.+?)」.*", r"\1", n)) if "改為「" in n else "") for n in names]

    def best(self, text):
        """回傳 (名稱, 分數, 與第二名差距)。"""
        t = norm(text)
        if len(t) < 2:
            return None, 0.0, 0.0
        found = []
        for name, n, key in self.items:
            if min(len(t), len(n)) / max(len(t), len(n)) < 0.55:
                continue
            sm = difflib.SequenceMatcher(None, t, n, autojunk=False)
            if sm.quick_ratio() < 0.35:
                continue
            r = sm.ratio()
            if key:                                    # 改為「X」：前半都一樣，X 才是重點
                end = t[-len(key) - 1:]
                r = 0.6 * r + 0.4 * difflib.SequenceMatcher(None, end, key, autojunk=False).ratio()
            if tail(t) != tail(n):
                r -= 0.08
            found.append((r, name))
        found.sort(reverse=True)
        if not found:
            return None, 0.0, 0.0
        second = found[1][0] if len(found) > 1 else 0.0
        return found[0][1], found[0][0], found[0][0] - second


def parse(lines, matcher):
    """lines: [(文字, x, y, w, h)]，y 由上往下。"""
    lines = sorted(lines, key=lambda l: l[2] + l[4] / 2)
    color, top, x0 = "", None, 0
    for text, x, y, w, h in lines:                     # 名稱行：遼闊的火燃情景
        t = norm(text)
        if "情景" in t or "辽阔" in t:
            for word, c in COLOR_WORDS.items():
                if any(ch in t for ch in norm(word)):
                    color, top, x0 = c, y + h / 2, x
    if top is None:
        return {"color": "", "affixes": ["", "", ""], "doubt": [True] * 3, "error": "找不到遺物名稱，請重拍"}
    body = []
    for text, x, y, w, h in lines:
        if y + h / 2 <= top + 1e-6 or x + w < x0:
            continue
        if re.search(r"關閉|登記|移除喜|賣出|关闭|卖出", text):
            break
        if len(norm(text)) >= 2:
            body.append(text)
    body = body[:7]
    n, cache = len(body), {}

    def score(i, j):
        if (i, j) not in cache:
            cache[i, j] = matcher.best("".join(CUT.sub("", b) for b in body[i:j]))
        return cache[i, j]

    best = (-1, None)
    for a in range(1, min(3, n) + 1):                  # 每個詞條佔 1～2 行，中間可略過雜訊
        for b in range(a + 1, min(a + 2, n) + 1):
            for c in range(b + 1, min(b + 2, n) + 1):
                parts = [score(0, a), score(a, b), score(b, c)]
                s = sum(p[1] for p in parts) - 0.15 * (n - c)
                if s > best[0]:
                    best = (s, parts)
    parts = best[1] or [score(i, i + 1) if i < n else (None, 0, 0) for i in range(3)]
    ok = [bool(p[0]) and p[1] >= 0.45 for p in parts]
    bottom = max([y + h for t, x, y, w, h in lines if t in body] or [top])
    return {"color": color, "crop": [x0, top, bottom], "affixes": [p[0] if k else "" for p, k in zip(parts, ok)],
            "doubt": [not k or p[1] < 0.88 or p[2] < 0.05 for p, k in zip(parts, ok)]}


SIZES = {"遼闊": 3, "端正": 2, "細膩": 1}


def parse_deep(lines, matcher, curses):
    """深夜（暗淡情景）遺物：顏色、1～3 條正面詞條。負面效果只用來排除，不回傳。"""
    lines = sorted(lines, key=lambda l: l[2] + l[4] / 2)
    color, size, top, x0 = "", 0, None, 0
    for text, x, y, w, h in lines:
        t = norm(text)
        if "情景" in t or "暗淡" in t:
            for word, c in COLOR_WORDS.items():
                if any(ch in t for ch in norm(word)):
                    color, top, x0 = c, y + h / 2, x
            for word, n in SIZES.items():
                if any(ch in t for ch in norm(word)):
                    size = n
    if top is None:
        return {"color": "", "affixes": ["", "", ""], "doubt": [True] * 3, "error": "找不到遺物名稱，請重拍"}
    body, used = [], []
    for text, x, y, w, h in lines:
        if y + h / 2 <= top + 1e-6 or x + w < x0:
            continue
        if re.search(r"關閉|登記|移除喜|賣出|关闭|卖出", text):
            break
        for part in re.split(r"[|｜│丨]", text):
            if len(norm(part)) < 3:
                continue
            e, c = matcher.best(part), curses.best(part)
            if c[1] >= 0.6 and c[1] > e[1]:                # 負面效果
                continue
            body.append(part)
            used.append(y + h)
    want, n = size or 3, min(len(body), 7)
    body, cache = body[:n], {}

    def score(i, j):
        if (i, j) not in cache:
            cache[i, j] = matcher.best("".join(body[i:j]))
        return cache[i, j]

    def split(i, left):                                      # 每條 1～2 行
        if not left:
            return -0.15 * (n - i), []
        out = (-9.0, [])
        for j in (i + 1, i + 2):
            if j <= n:
                r = split(j, left - 1)
                s = score(i, j)
                if s[1] + r[0] > out[0]:
                    out = (s[1] + r[0], [s] + r[1])
        return out

    counts = [size] if size else [1, 2, 3]
    parts = max((split(0, k) for k in counts if k <= n), key=lambda r: r[0] / max(len(r[1]), 1), default=(0, []))[1]
    ok = [bool(p[0]) and p[1] >= 0.45 for p in parts]
    aff = [p[0] if k else "" for p, k in zip(parts, ok)]
    doubt = [not k or p[1] < 0.88 or p[2] < 0.05 for p, k in zip(parts, ok)]
    if len(aff) < want:                                      # 少讀到：留空並標黃
        doubt += [True] * (want - len(aff))
        aff += [""] * (want - len(aff))
    return {"color": color, "affixes": aff + [""] * (3 - len(aff)), "doubt": doubt + [False] * (3 - len(doubt)),
            "crop": [x0, top, max(used or [top])]}
