#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""跑輪小視窗（Mac）：透過 chiaki-ng 自動「跑 N 輪」，也就是重複長按 R1 到第 4 頁再放開。
只送鍵盤按鍵給最前面的 chiaki-ng 視窗，不碰遊戲、存檔或封包。

由 app.py 打開（--app）：stdin 每行一個輪數，填進視窗後回 ok，正在跑就回 busy；stdin 關閉就跟著結束。
也可以單獨執行 python3 pager.py。"""
import ctypes, json, os, queue, subprocess, sys, threading, time

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "跑輪")
LOG, CONF = os.path.join(HERE, "紀錄.txt"), os.path.join(HERE, "設定.json")
BUNDLE = "org.streetpea.chiaking"
KEY_3 = 20                          # chiaki-ng 預設：數字 3 ＝ R1
HOLD, GAP = 600, 100                # 毫秒
HELP = (("✕ 確認", "Return"), ("○ 返回", "Delete"), ("□ 喜愛", "\\"), ("△", "C"),
        ("R1 下一頁", "3"), ("L1 上一頁", "2"), ("打開地圖", "T"), ("麥克風", "⌘M"))     # chiaki-ng 的預設按鍵
FW = "/System/Library/Frameworks/"


def log(*a):
    """只記這個工具自己的狀態，方便出問題時查原因。"""
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            print(time.strftime("%m-%d %H:%M:%S"), *a, file=f)
    except OSError:
        pass


class Problem(Exception):
    """還沒開始按就不能繼續。"""


class Lost(Exception):
    """chiaki-ng 不在最前面，或使用者按了停止。"""


class Mac:
    """所有會碰到 macOS 的動作。"""
    def __init__(self):
        self.stop = threading.Event()
        self.seen = None
        self.q = q = ctypes.CDLL(FW + "ApplicationServices.framework/ApplicationServices")
        self.cf = ctypes.CDLL(FW + "CoreFoundation.framework/CoreFoundation")
        # 有些 Python 沒有 time.clock_gettime_ns，直接用系統的（8 ＝ CLOCK_UPTIME_RAW）
        self.now = ctypes.CDLL("/usr/lib/libSystem.B.dylib").clock_gettime_nsec_np
        self.now.restype = ctypes.c_uint64
        self.now.argtypes = [ctypes.c_int]
        q.AXIsProcessTrusted.restype = ctypes.c_bool
        q.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
        q.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
        q.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        q.CGEventSetTimestamp.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
        q.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        self.cf.CFRelease.argtypes = [ctypes.c_void_p]

    def trusted(self):
        return self.q.AXIsProcessTrusted()

    def key(self, down):
        e = self.q.CGEventCreateKeyboardEvent(None, KEY_3, down)
        if not e:
            raise OSError("送不出按鍵")
        self.q.CGEventSetFlags(e, 0)
        self.q.CGEventSetTimestamp(e, self.now(8))      # chiaki-ng 會忽略沒有時間的按鍵
        self.q.CGEventPost(0, e)
        self.cf.CFRelease(e)

    def activate(self):
        subprocess.run(["open", "-b", BUNDLE], capture_output=True)

    def front(self):
        asn = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True).stdout.strip()
        out = subprocess.run(["lsappinfo", "info", "-only", "bundleid", asn],
                             capture_output=True, text=True).stdout
        if (asn, out) != self.seen:     # 最前面的程式換了才記
            self.seen = asn, out
            log("最前面：", asn, out.strip())
        return "chiak" in out.lower()

    def english(self):
        """另開程序查輸入法，才會拿到切到 chiaki-ng 之後的狀態。"""
        code = ("import ctypes as c\n"
                "h=c.CDLL('" + FW + "Carbon.framework/Carbon')\n"
                "h.TISCopyCurrentKeyboardInputSource.restype=c.c_void_p\n"
                "h.TISGetInputSourceProperty.restype=c.c_void_p\n"
                "h.TISGetInputSourceProperty.argtypes=[c.c_void_p]*2\n"
                "h.CFStringGetCString.argtypes=[c.c_void_p,c.c_char_p,c.c_long,c.c_uint32]\n"
                "k=c.c_void_p.in_dll(h,'kTISPropertyInputSourceID')\n"
                "b=c.create_string_buffer(256)\n"
                "s=h.TISGetInputSourceProperty(h.TISCopyCurrentKeyboardInputSource(),k)\n"
                "h.CFStringGetCString(s,b,256,0x08000100)\n"
                "print(b.value.decode())")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        log("輸入法：", r.stdout.strip(), r.stderr.strip()[-300:])
        return r.stdout.strip().startswith("com.apple.keylayout.")

    sleep = staticmethod(time.sleep)
    clock = staticmethod(time.monotonic)


def bring(m, limit=5):
    """把 chiaki-ng 切到最前面。"""
    m.activate()
    end = m.clock() + limit
    while not m.front():
        if m.clock() > end:
            return False
        m.sleep(0.1)
    return True


def wait(m, end):
    """等到 end；每 0.2 秒確認一次 chiaki-ng 還在最前面。檢查花的時間算在等待裡。"""
    while m.clock() < end:
        if m.stop.is_set() or not m.front():
            raise Lost
        m.sleep(max(0, min(0.2, end - m.clock())))


def free(m):
    """確定 chiaki-ng 收到放開 R1：不在最前面就先切回去。"""
    for _ in range(3):
        if not m.front() and not bring(m):
            return False
        m.key(False)
        if m.front():
            return True
    return False


def run(m, n, hold, gap, tell=lambda done: None):
    """hold、gap 是秒。回傳 (跑完幾輪, 狀態)：done＝全部跑完，stopped＝中斷但輪數確定，unsure＝最後一輪不確定。"""
    done = 0
    if not free(m):                         # 先清掉可能卡住的 R1
        return 0, "stopped"
    try:
        wait(m, m.clock() + 0.5)
        while done < n:
            if m.stop.is_set() or not m.front():    # 按下去之前一定再看一次
                raise Lost
            m.key(True)
            t = m.clock()
            if not m.front():               # 按下去的當下就不在最前面，不知道 chiaki-ng 有沒有收到
                free(m)
                return done, "unsure"
            try:
                wait(m, t + hold)
            except Lost:
                # 切回去之前 R1 會一直按著，遊戲停在第 4 頁，所以這一輪還是完整的
                back = bring(m)
                m.sleep(max(0, t + hold - m.clock()))
                if not back:
                    return done, "unsure"
                m.key(False)
                done += 1
                tell(done)
                raise
            m.key(False)
            up = m.clock()
            done += 1
            tell(done)
            if done < n:
                wait(m, up + gap)
    except Lost:
        pass
    if not free(m):
        return done, "unsure"
    return done, "done" if done == n else "stopped"


def session(m, n, hold, gap, tell):
    """從按下「開始」到結束；回傳要顯示的文字和剩下的輪數。"""
    log("開始", n, "輪 按住", hold, "間隔", gap, sys.version.split()[0])
    if not m.trusted():
        raise Problem("沒有送按鍵的權限。到 系統設定 → 隱私權與安全性 → 輔助使用，打開「終端機」，再用 Cmd+Q 結束終端機，重開 Nightcast。")
    if not bring(m):
        raise Problem("切不到 chiaki-ng。先打開它並連上 PS5。")
    if not m.english():
        raise Problem("輸入法不是 ABC，什麼都沒按。點一下 chiaki-ng，切到 ABC 再開始。")
    awake = subprocess.Popen(["caffeinate", "-di"])
    try:
        done, how = run(m, n, hold, gap, tell)
    finally:
        awake.terminate()
    log("結束", how, "完成", done, "共", n)
    if how == "done":
        return "✓ %d 輪跑完，停在第 4 頁。自己按一下 3 回第 1 頁。" % n, 0
    if how == "stopped":
        return "停了，完整跑完 %d 輪，還剩 %d 輪。直接按開始會接著跑。" % (done, n - done), n - done
    return ("⚠ 停了，確定跑完 %d 輪，第 %d 輪不確定。先點 chiaki-ng 按一下 3 看有沒有翻頁，"
            "再買遺物用「不一樣」找回位置。" % (done, done + 1)), None


def number(s, lo, hi, name):
    try:
        v = int(s.strip())
    except ValueError:
        raise Problem(name + "要填整數。")
    if not lo <= v <= hi:
        raise Problem("%s要在 %d～%d。" % (name, lo, hi))
    return v


def clock_text(s):
    return "%d 分 %02d 秒" % divmod(int(round(s)), 60)


class Window:
    def __init__(self, tk, mac, app=False):
        self.tk, self.m, self.q, self.busy, self.closing = tk, mac, queue.Queue(), False, False
        try:
            with open(CONF, encoding="utf-8") as f:
                c = json.load(f)
            hold, gap = int(c["hold"]), int(c["gap"])
        except (OSError, ValueError, KeyError, TypeError):
            hold, gap = HOLD, GAP
        self.root = r = tk.Tk()
        r.title("跑輪")
        r.resizable(False, False)
        r.attributes("-topmost", True)
        box = tk.Frame(r, padx=12, pady=10)
        box.pack()
        self.n, self.hold, self.gap = tk.StringVar(), tk.StringVar(value=hold), tk.StringVar(value=gap)
        top = tk.Frame(box)
        top.pack(anchor="w")
        tk.Label(top, text="跑").pack(side="left")
        self.entry = tk.Entry(top, textvariable=self.n, width=7, font=("Helvetica", 20), justify="center")
        self.entry.pack(side="left", padx=6)
        tk.Label(top, text="輪").pack(side="left")
        self.button = tk.Button(top, text="開始", width=6, command=self.click)
        self.button.pack(side="left", padx=(12, 0))
        low = tk.Frame(box)
        low.pack(anchor="w", pady=(8, 0))
        self.fields = [self.entry]
        for name, var in (("按住", self.hold), ("間隔", self.gap)):
            tk.Label(low, text=name).pack(side="left")
            e = tk.Entry(low, textvariable=var, width=5, justify="center")
            e.pack(side="left", padx=(4, 4))
            self.fields.append(e)
            tk.Label(low, text="ms").pack(side="left", padx=(0, 10))
        self.text = tk.Label(box, text="停在第 1 或第 4 頁，填輪數按開始。", justify="left", anchor="w", wraplength=270)
        self.text.pack(anchor="w", fill="x", pady=(8, 0))
        tk.Frame(box, height=1, bg="#999999").pack(fill="x", pady=(10, 6))
        keys = tk.Frame(box)
        keys.pack(anchor="w")
        for i, (what, key) in enumerate(HELP):
            row, col = divmod(i, 2)
            tk.Label(keys, text=what, font=("Helvetica", 12)).grid(row=row, column=col * 2, sticky="w")
            tk.Label(keys, text=key, font=("Helvetica", 12, "bold")).grid(row=row, column=col * 2 + 1, sticky="w", padx=(6, 18))
        r.bind("<Return>", lambda e: None if self.busy else self.click())
        r.protocol("WM_DELETE_WINDOW", self.close)
        self.entry.focus_set()
        r.after(100, self.poll)
        if app:
            threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        for line in sys.stdin:
            self.q.put(("set", line.strip()))
        self.q.put(("quit", ""))

    def click(self):
        if self.busy:
            self.m.stop.set()
            self.button.config(state="disabled")
            return
        try:
            n = number(self.n.get(), 1, 99999, "輪數")
            hold, gap = number(self.hold.get(), 300, 10000, "按住"), number(self.gap.get(), 50, 10000, "間隔")
        except Problem as e:
            self.text.config(text=str(e))
            return
        try:
            with open(CONF, "w", encoding="utf-8") as f:
                json.dump({"hold": hold, "gap": gap}, f)
        except OSError:
            pass
        self.busy = True
        self.m.stop.clear()
        for e in self.fields:               # 跑的時候鎖住，按鍵不會打進欄位
            e.config(state="disabled")
        self.button.config(text="停止")
        self.text.config(text="切到 chiaki-ng…")
        each = (hold + gap) / 1000
        tell = lambda d: self.q.put(("text", "%d／%d 輪，剩約 %s" % (d, n, clock_text((n - d) * each))))
        threading.Thread(target=self.work, args=(n, hold / 1000, gap / 1000, tell), daemon=True).start()

    def work(self, *a):
        try:
            self.q.put(("end",) + session(self.m, *a))
        except Problem as e:
            log("沒開始：", e)
            self.q.put(("end", str(e), a[0]))
        except Exception as e:
            log("錯誤：", repr(e))
            self.q.put(("end", "⚠ 出錯停了：%s。先不要買東西。" % e, None))

    def poll(self):
        try:
            while True:
                kind, text, *rest = self.q.get_nowait()
                if kind == "set":               # 從 app 帶入輪數，不會自己開始
                    if not self.busy:
                        self.n.set(text)
                        self.text.config(text="已帶入 %s 輪。停在第 1 頁，按開始。" % text)
                        self.root.deiconify()
                        self.root.lift()
                    print("busy" if self.busy else "ok", flush=True)
                    continue
                if kind == "quit":
                    self.close()
                    if not self.busy:
                        return
                    continue
                self.text.config(text=text)
                if kind == "end":
                    if self.closing:
                        self.root.destroy()
                        return
                    self.busy = False
                    for e in self.fields:
                        e.config(state="normal")
                    self.n.set(rest[0] or "")
                    self.button.config(text="開始", state="normal")
                    self.root.bell()
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    def close(self):
        if not self.busy:
            return self.root.destroy()
        self.closing = True                 # 先把 R1 放開再關
        self.m.stop.set()


def main():
    if sys.platform != "darwin":
        sys.exit("這個工具只能在 Mac 上用。")
    try:
        import tkinter
    except ImportError:
        sys.exit("這個 Python 沒有視窗功能（tkinter），開不了小視窗。用 Homebrew 的 Python 請安裝 python-tk。")
    os.makedirs(HERE, exist_ok=True)
    Window(tkinter, Mac(), "--app" in sys.argv).root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("錯誤：", repr(e))
        raise
