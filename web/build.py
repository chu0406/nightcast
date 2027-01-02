#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""產生網頁版，寫到 docs/（GitHub Pages 直接用這個資料夾）。需要：pip install ziglang opencc-python-reimplemented
畫面直接取自 ui.html，只把 api() 換成 web/api.js（在瀏覽器裡計算），所以改了 ui.html 或 core/ 之後重跑一次就好。"""
import base64, datetime, hashlib, html, json, re, subprocess, sys
from pathlib import Path
WEB = Path(__file__).resolve().parent
ROOT = WEB.parent
sys.path.insert(0, str(ROOT))
import cli, ocr
UI = re.sub(r"/\*mac\{\*/.*?/\*\}mac\*/", "", (ROOT / "ui.html").read_text("utf-8"), flags=re.S)      # 去掉 Mac 版才有的功能
OUT = ROOT / "work" / "web"
DOCS = ROOT / "docs"
OUT.mkdir(parents=True, exist_ok=True)
ZIG = [sys.executable, "-m", "ziglang", "cc", "-target", "wasm32-wasi", "-mcpu=generic+simd128", "-w", "-D_WASI_EMULATED_SIGNAL"]


def cc(*a):
    subprocess.run(ZIG + [str(x) for x in a], check=True)


# 引擎：找種子用的（web.c），以及合成一個檔的命令列工具（tools.c）
cc("-O3", "-mexec-model=reactor", "-lwasi-emulated-signal", "-Wl,--strip-all", WEB / "web.c", "-o", OUT / "scan.wasm")
objs = []
for name in ("solve", "find", "jar", "deep", "scan_deep"):
    tool = {"scan_deep": "locate"}.get(name, name) + "_tool"
    cc("-O2", "-Dfopen=web_open", "-Dsolve_main=solve_main_" + name, "-include", WEB / "open.h", ("-Dmain=" if name == "solve" else "-DTOOL=") + tool,
       "-c", ROOT / "core" / (name + ".c"), "-o", OUT / (name + ".o"))
    objs.append(OUT / (name + ".o"))
cc("-O2", WEB / "tools.c", *objs, "-lwasi-emulated-signal", "-Wl,--strip-all", "-o", OUT / "tools.wasm")
w = cli.word_lists()
# 簡體介面：字形對照表只收畫面和詞條會用到的字，用詞不同的另外列
from opencc import OpenCC
WORDS = [("ＨＰ", "血量"), ("ＦＰ", "专注值"), ("絕活", "绝招"), ("透過", "通过"), ("對著", "对着"), ("設定", "设置"), ("範例", "示例"), ("程式", "程序"), ("貼上", "粘贴"),
         ("儲存", "保存"), ("顯示卡", "显卡"), ("重新整理", "刷新"), ("資料", "数据"), ("連線", "连接"), ("紀錄", "记录"), ("螢幕", "屏幕"), ("原始碼", "源代码"), ("「", "“"), ("」", "”")]
t2s = OpenCC("t2s").convert
used = set(UI) | {c for f in (WEB / "api.js", WEB / "photo.js", WEB / "extra.js", WEB / "extra.html", WEB / "letter.html", WEB / "cam.js", WEB / "log.txt", WEB / "build.py") for c in f.read_text("utf-8")} | {c for v in w.values() for n in v for c in n}
CN = {c: t2s(c) for c in sorted(used) if t2s(c) != c}
b64 = lambda n: base64.b64encode((OUT / n).read_bytes()).decode()
data = {"normal": w["普通"], "deep": list(dict.fromkeys(w["深夜強詞條"] + w["深夜弱詞條"])), "strong": w["深夜強詞條"], "curses": w["深夜負面效果"], "rules": cli.rules(),
        "fold": {chr(a): chr(b) for a, b in ocr.FOLD.items()}, "alias": ocr.ALIAS, "renamed": ocr.RENAMED, "cn": CN, "words": WORDS, "wasm": b64("scan.wasm"), "tools": b64("tools.wasm")}
(DOCS / "engine.js").write_text("/* 由 web/build.py 產生，原始碼在 core/ 與 web/，GPL-3.0-only */\nconst ENGINE = " + json.dumps(data, ensure_ascii=False, indent=0) + ";\n", "utf-8")

# 畫面
page = UI


def swap(a, b):
    global page
    assert page.count(a) == 1, ("ui.html 改過了，請更新 build.py", a, page.count(a))
    page = page.replace(a, b)


dark = re.search(r"@media \(prefers-color-scheme:dark\)\{:root\{(.*?)\}\}\n", page, re.S)[1]
swap('<html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<title>Nightcast｜黑夜君臨遺物預測</title>',
     '<html lang="zh-Hant"><head><meta charset="utf-8"><title>Nightcast</title>\n'
     '<meta name="claude:search" content="Nightcast，《艾爾登法環 黑夜君臨》遺物預測工具。輸入在小壺或收藏家連續買到的原石，在瀏覽器裡找出隨機種子與位置，挑選想要的普通或深夜遺物，再照步驟跑路線買到它。卡片式介面，分成找種子、選遺物、跑路線三步。Elden Ring Nightreign relic seed finder and route planner.">\n'
     '<meta name="viewport" content="width=device-width,initial-scale=1">\n<!-- 由 web/build.py 從 ui.html 產生，請不要直接改這個檔。SPDX-License-Identifier: GPL-3.0-only -->')
swap('<link rel="apple-touch-icon" href="icon.png"><link rel="icon" href="data:,">', "")
swap("@media (prefers-color-scheme:dark){:root{--bg", "@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg")
swap("@media (prefers-color-scheme:dark){.tag.deep{border-color:#b79bf5;color:#b79bf5}}", ".tag.deep{border-color:light-dark(#8a63d2,#b79bf5);color:light-dark(#8a63d2,#b79bf5)}")
swap('data-tab="set">設定</button></div>', 'data-tab="set">設定</button><button class="nav" id="lang"></button></div>')
swap("</style>\n<header>", "@media (max-width:480px){.bar{gap:3px}.steps{gap:0}.steps button{padding:7px;gap:6px}.nav{padding:7px 9px}}@media (max-width:360px){.steps button{padding:7px 4px}.nav{padding:7px 6px}}:lang(zh-Hans) body{font-family:system-ui,\"PingFang SC\",\"Microsoft YaHei\",sans-serif}:root{color-scheme:light dark}:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark;" + dark.strip() + "}\n"
     "a{color:var(--acc)}textarea{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:9px 12px;width:100%;height:150px;display:block;margin:6px 0 8px}\n"
     "footer{text-align:center}#log[open]{display:flex;flex-direction:column;max-height:80vh}#log>div:first-of-type{overflow:auto}#log h2{outline:0}#log h3{font-size:15px;margin:12px 0 4px}#log ul{margin:0;padding-left:20px}#log li{margin:5px 0}\n"
     "#letter[open]{display:flex;flex-direction:column;max-height:92dvh}#letter>div:first-of-type{overflow:auto}#letter h2{outline:0;margin-bottom:14px}#letter p{margin:0 0 11px;line-height:1.65}#letter p:last-child{margin:0}@media (max-width:480px){#letter{max-width:94vw;padding:16px 18px}#letter h2{margin-bottom:10px}#letter p{font-size:14.5px;line-height:1.5}#letter p:not(:last-child){margin-bottom:8px}}\n"
     "#video{margin:0 0 12px}.cn,:lang(zh-Hans) .tw{display:none}:lang(zh-Hans) .cn{display:inline}\n"
     ".steps span{white-space:nowrap}\n</style></head><body>\n<header>")
# 教學影片：繁體連 YouTube，簡體連 B 站
swap('<section id="seed">\n', '<section id="seed">\n <p id="video" class="small"><span class="mut">第一次用？</span><a class="tw" href="https://youtu.be/tT8dImlBqQQ" target="_blank" rel="noopener">看教學影片（YouTube）</a>'
     '<a class="cn" href="https://www.bilibili.com/video/BV1Ta2ezVEvr/" target="_blank" rel="noopener">看教學影片（B 站）</a></p>\n')
swap('  <div class="row" id="photorow"', (WEB / "extra.html").read_text("utf-8") + '  <div class="row" id="photorow"')
swap('<progress id="prog" max="100" value="0" hidden style="margin-top:12px"></progress></div>', '<progress id="prog" max="100" value="0" hidden style="margin-top:12px"></progress>\n'
     '  <div class="row small" style="margin-top:10px;gap:4px"><span class="mut">跑太慢？</span><button class="link" id="aicopy">複製遺物給 AI 找種子</button></div></div>')
swap('<button id="adduser">新增使用者</button>', '<button id="adduser">新增使用者</button><button id="deluser" hidden>刪除目前的使用者</button>')
i, j = page.index("let ME=(()=>"), page.index("const setUser=u=>")
page = page[:i] + "let ME=WEB.me;\n" + page[page.index("\n", j) + 1:]
swap('$("#user").onchange=()=>setUser($("#user").value);', "")
swap('<div class="card" id="quitcard">', '<div class="card"><h2>運算方式</h2><label><input type="checkbox" id="cpu"> 不用顯示卡，只用處理器</label><p class="mut small" style="margin:6px 0 0">平常不用勾，會自動選比較快的。下次按「開始找種子」時生效。</p><p class="mut small" style="margin:6px 0 0">顯示卡：<span id="gpunote"></span></p></div>\n'
     ' <div class="card"><h2>關於</h2><p class="mut small" style="margin:0">Nightcast 網頁版。全部在你的瀏覽器裡計算，不上傳，也不讀寫遊戲；清單和進度只存在這個瀏覽器。原始碼：<a href="https://github.com/chu0406/nightcast">GitHub</a>，GPL-3.0。想法受 Smillick 的 <a href="https://github.com/Smiunion/Omnitreign">Omnitreign</a> 啟發，發布前已取得他的同意；詞條資料來自 <a href="https://github.com/ip1259/elden-ring-nightreign-legal-relic-generator">ip1259</a>。玩家自製的非官方工具，與 FromSoftware、Bandai Namco、Sony 無關。</p></div>\n <div class="card" id="quitcard">')
i, j = page.index("async function api(path,body={}){"), page.index("/* 確認視窗")
page = page[:i] + "const api=(path,body={})=>WEB.api(path,body);\n" + page[j:]
swap('const onPhone=!["127.0.0.1","localhost"].includes(location.hostname);', "const onPhone=true;   // 網頁版沒有「連接手機」和「結束程式」")
swap('show(onPhone||!SES.seed?"seed"', 'show(!SES.seed?"seed"')
# 頁尾：最近更新日期和更新日誌（web/log.txt）
log = ""
for l in (WEB / "log.txt").read_text("utf-8").splitlines():
    if re.fullmatch(r"\d{4}/\d{1,2}/\d{1,2}", l):
        log += ("</ul>" if log else "") + "<h3>%s</h3><ul>" % l
    elif l[:2] in ("- ", "! "):
        log += "<li>" + ('<b class="warn">要重新操作：</b>' if l[0] == "!" else "") + html.escape(l[2:]) + "</li>"
    else:
        assert not l or l[0] == "#", ("web/log.txt 看不懂這行", l)
swap("</section>\n</main></div>", '</section>\n<footer class="mut small">最近更新：__DATE__・<button class="link" id="logopen">更新日誌</button></footer>\n</main></div>\n'
     '<dialog id="log" aria-labelledby="logtitle"><h2 id="logtitle" tabindex="-1" autofocus>更新日誌</h2><div>' + log + '</ul><p class="mut small">更早的更新：<a href="https://github.com/chu0406/nightcast/releases" target="_blank" rel="noopener">GitHub</a></p></div>'
     '<div class="row" style="justify-content:flex-end;margin-top:12px"><button class="go" id="logclose">關閉</button></div></dialog>\n' + (WEB / "letter.html").read_text("utf-8").rstrip())
swap("找到種子了${", "找到種子了：${s.seed}${")
i = page.rindex("(async()=>{for(const s of document")
page = page[:i] + (WEB / "extra.js").read_text("utf-8") + (WEB / "cam.js").read_text("utf-8") + page[i:]
i = page.index("<script>\nconst $=")
ver = lambda b: hashlib.sha256(b).hexdigest()[:8]   # 網址帶版本，瀏覽器才不會混用舊檔
# 用手機拍：手機打開的頁面，繁體和簡體各一份。trystero.mjs 不在這裡產生，來源見 NOTICE.md
p2p = (WEB / "p2p.js").read_text("utf-8").replace('"./trystero.mjs"', '"./trystero.mjs?v=%s"' % ver((DOCS / "p2p" / "trystero.mjs").read_bytes()))
(DOCS / "p2p" / "link.js").write_text(p2p, "utf-8")
(DOCS / "qrcode.js").write_bytes((ROOT / "data" / "qrcode.js").read_bytes())
cam = (WEB / "cam.html").read_text("utf-8").replace("__VER__", ver(p2p.encode()))
(DOCS / "cam.html").write_text(cam, "utf-8")
for a, b in WORDS:
    cam = cam.replace(a, b)
(DOCS / "cam-cn.html").write_text(t2s(cam).replace("zh-Hant", "zh-Hans").replace('"PingFang TC","Microsoft JhengHei"', '"PingFang SC","Microsoft YaHei"'), "utf-8")
api = 'const OCR_VER = "%s", P2P_VER = "%s";\n' % (ver((WEB / "ocr.js").read_bytes()), ver(p2p.encode())) + (WEB / "photo.js").read_text("utf-8") + (WEB / "api.js").read_text("utf-8")
(DOCS / "api.js").write_text(api, "utf-8")
(DOCS / "ocr" / "worker.js").write_bytes((WEB / "ocr.js").read_bytes())      # 同資料夾的模型檔不在這裡產生，來源見 NOTICE.md
page = page[:i] + '<script src="engine.js?v=%s"></script>\n<script src="api.js?v=%s"></script>\n' % (ver((DOCS / "engine.js").read_bytes()), ver(api.encode())) + page[i:].rstrip() + "\n</body></html>\n"
# 內容和上次一樣就沿用原本的日期，有變才換成今天（台灣時間）
now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
old = (DOCS / "index.html").read_text("utf-8")
m = re.search(r"最近更新：(\d+/\d+/\d+)・", old)
date = m[1] if m and old == page.replace("__DATE__", m[1]) else "%d/%d/%d" % (now.year, now.month, now.day)
(DOCS / "index.html").write_text(page.replace("__DATE__", date), "utf-8")
for n in ("index.html", "engine.js", "api.js"):
    print("docs/" + n, (DOCS / n).stat().st_size)
