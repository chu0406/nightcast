#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""把 core/ 的引擎編成 WebAssembly，和詞條清單一起寫進 web/engine.js。需要：pip install ziglang"""
import base64, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import cli, ocr
out = ROOT / "work" / "web.wasm"
out.parent.mkdir(exist_ok=True)
subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", "wasm32-wasi", "-mcpu=generic+simd128", "-O3", "-w", "-mexec-model=reactor",
                "-lwasi-emulated-signal", "-Wl,--strip-all", str(ROOT / "web/web.c"), "-o", str(out)], check=True)
w = cli.word_lists()
deep = list(dict.fromkeys(w["深夜強詞條"] + w["深夜弱詞條"]))
data = {"normal": w["普通"], "deep": deep, "strong": w["深夜強詞條"], "fold": {chr(a): chr(b) for a, b in ocr.FOLD.items()},
        "wasm": base64.b64encode(out.read_bytes()).decode()}
(ROOT / "web/engine.js").write_text("/* 由 web/build.py 產生，原始碼在 core/ 與 web/web.c，GPL-3.0-only */\nconst ENGINE = " +
                                    json.dumps(data, ensure_ascii=False, indent=0) + ";\n", "utf-8")
print("web/engine.js", (ROOT / "web/engine.js").stat().st_size)
