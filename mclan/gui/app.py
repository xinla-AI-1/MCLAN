"""MCLAN 桌面端 GUI（tkinter，零第三方 GUI 依赖）。

生命周期死设定在这里落地：
  __init__ 末尾 → nic.enable()
  WM_DELETE_WINDOW / 退出按钮 → peer.stop() + nic.disable() + destroy()
代码里不存在任何开机自启、后台服务或常驻守护进程。
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import addressbook as AB
from .. import bootstrap as BOOT
from .. import constants as C
from .. import identity as ID
from .. import nic as NIC
from .. import peer as PEER
from .. import stun as STUN
from . import theme as T


class MCLANApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{C.APP_NAME} · {C.APP_SUBTITLE}")
        self.geometry("1080x680")
        self.minsize(940, 600)
        self.configure(bg=T.BG)
        self.F = T.fonts(self)

        # 顺序要紧：先引导 WireGuard（含随包静默安装），再生成/载入身份，
        # 否则首次运行会用不上 wg genkey，退化成非法的占位密钥。
        self.boot = BOOT.ensure()
        self.ident = ID.load_or_create()
        self.nic = NIC.VirtualNIC(self.ident)
        self.link: PEER.PeerLink | None = None
        self.logs: list[str] = []

        self._icon()
        self._build()
        self._refresh()
        self._log(f"WireGuard 引导：{self.boot.message}")
        if not NIC.is_admin():
            self._log("⚠ 未以管理员身份运行：创建/启用虚拟网卡可能失败，建议右键→以管理员身份运行")

        # 软件开启 → 虚拟网卡启用（不开机自启）
        ok, msg = self.nic.enable()
        self._log(f"启用虚拟网卡 {C.NIC_NAME}：{msg}")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ——————————————————————— 外观 ———————————————————————
    def _icon(self) -> None:
        try:
            if C.ICON_ICO.exists():
                self.iconbitmap(str(C.ICON_ICO))
            elif C.ICON_PNG.exists():
                self.iconphoto(True, tk.PhotoImage(file=str(C.ICON_PNG)))
        except tk.TclError:
            pass

    def _card(self, parent, title: str | None = None):
        f = tk.Frame(parent, bg=T.CARD, highlightbackground=T.BORDER,
                     highlightthickness=1, padx=18, pady=14)
        if title:
            tk.Label(f, text=title, font=self.F["h2"], fg=T.TEXT, bg=T.CARD).pack(anchor="w")
            tk.Frame(f, height=1, bg=T.BORDER).pack(fill="x", pady=(8, 10))
        return f

    def _row(self, card, key: str, value: str, mono: bool = True):
        r = tk.Frame(card, bg=T.CARD)
        r.pack(fill="x", pady=2)
        tk.Label(r, text=key, font=self.F["body"], fg=T.MUTED, bg=T.CARD,
                 width=16, anchor="w").pack(side="left")
        tk.Label(r, text=value, font=self.F["mono"] if mono else self.F["body"],
                 fg=T.TEXT, bg=T.CARD, anchor="w").pack(side="left")
        return r

    def _btn(self, parent, text: str, cmd, primary=False, danger=False):
        bg = T.ACCENT if primary else (T.ACCENT_DARK if danger else T.CARD_HI)
        fg = "#ffffff" if primary or danger else T.TEXT
        return tk.Button(parent, text=text, command=cmd, font=self.F["body"],
                         bg=bg, fg=fg, activebackground=T.ACCENT,
                         activeforeground="#ffffff", relief="flat",
                         padx=14, pady=7, cursor="hand2", bd=0)

    def _build(self) -> None:
        # 顶部
        head = tk.Frame(self, bg=T.BG, padx=20, pady=14)
        head.pack(fill="x")
        try:
            self._icon_img = tk.PhotoImage(file=str(C.ICON_PNG))
            tk.Label(head, image=self._icon_img, bg=T.BG).pack(side="left", padx=(0, 12))
        except tk.TclError:
            tk.Label(head, text="■", fg=T.ACCENT, bg=T.BG, font=("Arial", 24)).pack(side="left")
        box = tk.Frame(head, bg=T.BG)
        box.pack(side="left")
        tk.Label(box, text=C.APP_NAME, font=("Arial", 19, "bold"), fg=T.TEXT, bg=T.BG).pack(anchor="w")
        tk.Label(box, text=C.APP_SUBTITLE, font=self.F["sub"], fg=T.MUTED, bg=T.BG).pack(anchor="w")
        self.head_state = tk.Label(head, text="", font=self.F["small"], fg=T.OK, bg=T.BG)
        self.head_state.pack(side="right")

        body = tk.Frame(self, bg=T.BG)
        body.pack(fill="both", expand=True, padx=20, pady=(0, 8))

        nav = tk.Frame(body, bg=T.CARD, width=170, highlightbackground=T.BORDER,
                       highlightthickness=1)
        nav.pack(side="left", fill="y", padx=(0, 14))
        nav.pack_propagate(False)
        self.nav_btns = {}
        for key, label in [("nic", "虚拟网卡"), ("book", "地址簿"),
                           ("peer", "连接状态"), ("log", "日志")]:
            b = tk.Button(nav, text="  " + label, font=self.F["nav"],
                          bg=T.CARD, fg=T.MUTED, relief="flat", anchor="w",
                          padx=10, pady=11, bd=0, cursor="hand2",
                          command=lambda k=key: self._switch(k))
            b.pack(fill="x")
            self.nav_btns[key] = b

        self.pages = {}
        for key in self.nav_btns:
            p = tk.Frame(body, bg=T.BG)
            self.pages[key] = p
        self._build_nic()
        self._build_book()
        self._build_peer()
        self._build_log()
        self._switch("nic")

        # 底部状态条：死设定写死在界面上
        foot = tk.Frame(self, bg=T.CARD_HI, padx=20, pady=9)
        foot.pack(fill="x")
        tk.Label(foot, text="不开机自启 · 软件关闭后虚拟网卡立即停用 · 全程仅复用这一块虚拟网卡",
                 font=self.F["small"], fg=T.MUTED, bg=T.CARD_HI).pack(side="left")
        self.foot_state = tk.Label(foot, text="", font=self.F["small"],
                                   fg=T.ACCENT, bg=T.CARD_HI)
        self.foot_state.pack(side="right")

    def _switch(self, key: str) -> None:
        for k, p in self.pages.items():
            p.pack_forget()
        self.pages[key].pack(fill="both", expand=True)
        for k, b in self.nav_btns.items():
            b.configure(bg=T.CARD_HI if k == key else T.CARD,
                        fg=T.TEXT if k == key else T.MUTED)

    # ——————————————————————— 虚拟网卡页 ———————————————————————
    def _build_nic(self) -> None:
        p = self.pages["nic"]
        card = self._card(p, "虚拟网卡")
        card.pack(fill="both", expand=True)

        top = tk.Frame(card, bg=T.CARD)
        top.pack(fill="x")
        tk.Label(top, text=C.NIC_NAME, font=self.F["mono_big"], fg=T.ACCENT,
                 bg=T.CARD).pack(side="left")
        self.nic_state = tk.Label(top, text="", font=self.F["small"],
                                  fg=T.OK, bg=T.CARD)
        self.nic_state.pack(side="left", padx=14)
        tk.Label(card, text=C.NIC_DISPLAY, font=self.F["body"], fg=T.MUTED,
                 bg=T.CARD).pack(anchor="w", pady=(2, 10))

        info = tk.Frame(card, bg=T.CARD)
        info.pack(fill="x")
        self.nic_rows = {}
        for key, label in [("vip", "虚拟 IP"), ("mac", "MAC"), ("port", "监听端口"),
                           ("fp", "公钥指纹"), ("ver", "地址簿版本"),
                           ("mode", "运行模式"), ("created", "创建时间")]:
            self.nic_rows[key] = self._row(info, label, "—")

        bar = tk.Frame(card, bg=T.CARD)
        bar.pack(anchor="w", pady=(18, 4))
        self._btn(bar, "启用", lambda: self._do(self.nic.enable, "启用")).pack(side="left", padx=(0, 8))
        self._btn(bar, "禁用", lambda: self._do(self.nic.disable, "禁用")).pack(side="left", padx=(0, 8))
        self._btn(bar, "重置端点", lambda: self._do(self.nic.reset_endpoint, "重置端点")).pack(side="left", padx=(0, 8))
        self._btn(bar, "删除虚拟网卡", self._delete_nic, danger=True).pack(side="left")

        tk.Label(card, text="删除仅动这一块虚拟网卡，不影响物理网卡；身份（公钥/预共享密钥/虚拟 IP）不随地址簿滚动。",
                 font=self.F["small"], fg=T.MUTED, bg=T.CARD, wraplength=700,
                 justify="left").pack(anchor="w", pady=(14, 0))

    def _delete_nic(self) -> None:
        if not messagebox.askyesno("二次确认", "确定删除虚拟网卡 mc-lan0？\n仅删除此虚拟网卡，不动物理网卡。"):
            return
        self._do(self.nic.delete, "删除虚拟网卡")

    def _do(self, fn, label: str) -> None:
        ok, msg = fn()
        self._log(f"{label}：{msg}")
        self._refresh()

    # ——————————————————————— 地址簿页 ———————————————————————
    def _build_book(self) -> None:
        p = self.pages["book"]
        left = self._card(p, "地址簿")
        left.pack(fill="both", expand=True, side="left")

        bar = tk.Frame(left, bg=T.CARD)
        bar.pack(fill="x", pady=(0, 6))
        self._btn(bar, "一键生成地址簿", self._generate, primary=True).pack(side="left", padx=(0, 8))
        self._btn(bar, "导入地址簿", self._import).pack(side="left", padx=(0, 8))
        self._btn(bar, "打开文件夹", self._open_folder).pack(side="left", padx=(0, 8))
        self._btn(bar, "复制路径", self._copy_path).pack(side="left")

        tk.Label(left, text="文件落在软件自己的文件夹下，目录里永远只留最新一份：",
                 font=self.F["small"], fg=T.MUTED, bg=T.CARD).pack(anchor="w", pady=(8, 2))
        self.book_path_lbl = tk.Label(left, text="—", font=self.F["mono"],
                                      fg=T.ACCENT, bg=T.CARD, wraplength=640,
                                      justify="left", anchor="w")
        self.book_path_lbl.pack(fill="x")
        self.connect_lbl = tk.Label(left, text="—", font=self.F["mono_big"],
                                    fg=T.TEXT, bg=T.CARD, anchor="w")
        self.connect_lbl.pack(fill="x", pady=(8, 0))

        tk.Frame(left, height=1, bg=T.BORDER).pack(fill="x", pady=14)
        cfg = tk.Frame(left, bg=T.CARD)
        cfg.pack(fill="x")
        tk.Label(cfg, text="MC 联机端口", font=self.F["body"], fg=T.MUTED,
                 bg=T.CARD, width=16, anchor="w").pack(side="left")
        self.port_var = tk.StringVar(value=str(AB.load_state().get("mc_port", C.DEFAULT_MC_PORT)))
        tk.Entry(cfg, textvariable=self.port_var, font=self.F["mono"], width=10,
                 bg=T.CARD_HI, fg=T.TEXT, relief="flat", insertbackground=T.TEXT).pack(side="left")
        self._btn(cfg, "保存", self._save_port).pack(side="left", padx=8)
        tk.Label(left, text=f"默认 {C.DEFAULT_MC_PORT}；用模组改端口时同步改这里，并随地址簿发给朋友。",
                 font=self.F["small"], fg=T.MUTED, bg=T.CARD).pack(anchor="w", pady=(4, 0))

        tk.Label(left, text="生成新版 / 导入新版 → 上一份立即失效删除；只滚端点提示，不滚网卡身份。",
                 font=self.F["small"], fg=T.WARN, bg=T.CARD, wraplength=640,
                 justify="left").pack(anchor="w", pady=(14, 0))

        right = self._card(p, "探测与基准")
        right.pack(fill="both", side="left", padx=(14, 0))
        self._row(right, "STUN 节点", C.STUN_SERVERS[0][0] + ":" + str(C.STUN_SERVERS[0][1]), mono=False)
        self._row(right, "", C.STUN_SERVERS[1][0] + ":" + str(C.STUN_SERVERS[1][1]), mono=False)
        self.probe_rows = {}
        for key, label in [("nat", "NAT 类型"), ("cands", "候选数"),
                           ("rtt", "延迟基准"), ("band", "正常带"), ("warn", "告警线"),
                           ("mtu", "MTU")]:
            self.probe_rows[key] = self._row(right, label, "—")
        tk.Label(right, text="1.3 km 的光纤物理下限约 0.013 ms RTT；\n5 ms 里几乎全是设备转发与排队开销。",
                 font=self.F["small"], fg=T.MUTED, bg=T.CARD, justify="left",
                 wraplength=280).pack(anchor="w", pady=(16, 0))

    def _save_port(self) -> None:
        try:
            v = int(self.port_var.get())
            if not (1 <= v <= 65535):
                raise ValueError
        except ValueError:
            messagebox.showerror("端口不合法", "请输入 1~65535 的整数")
            return
        st = AB.load_state()
        st["mc_port"] = v
        AB.save_state(st)
        self._log(f"MC 联机端口设为 {v}（下次生成地址簿时写进文件）")
        self._refresh()

    def _generate(self) -> None:
        if self.nic.status().mode == "dryrun":
            self._log("提示：未检测到 WireGuard 驱动，网卡为模拟模式；地址簿仍可生成")
        self._log("正在向 STUN 节点取反射候选…")

        def job():
            try:
                res = STUN.gather(self.ident.wg_listen_port)
                path = AB.generate(self.ident, int(self.port_var.get()), res)
                self.after(0, lambda: self._on_generated(path, res))
            except Exception as e:  # 网络失败也要把 UI 还给用户
                self.after(0, lambda: self._on_error(str(e)))

        threading.Thread(target=job, daemon=True).start()

    def _on_generated(self, path, res) -> None:
        self._log(f"生成 {path.name}｜NAT {C.NAT_LABELS.get(res.nat_type, res.nat_type)}｜候选 {len(res.candidates)} 个")
        self._log("旧地址簿已失效删除；点「打开文件夹」把文件拖给朋友")
        AB.open_folder(path)
        self._refresh()

    def _on_error(self, msg: str) -> None:
        self._log(f"生成失败：{msg}")
        messagebox.showerror("生成失败", msg)

    def _import(self) -> None:
        path = filedialog.askopenfilename(
            title="选择朋友发来的地址簿",
            initialdir=str(C.AB_DIR),
            filetypes=[("MCLAN 地址簿", "*" + C.AB_SUFFIX), ("所有文件", "*.*")],
        )
        if not path:
            return
        try:
            book = AB.import_book(path)
        except AB.BookError as e:
            messagebox.showerror("导入失败", str(e))
            self._log(f"导入失败：{e}")
            return
        self._log(f"导入 v{book['version']}：旧地址簿已失效删除，MC 端口 {book.get('mc_port')}")
        self.port_var.set(str(book.get("mc_port", C.DEFAULT_MC_PORT)))
        self._refresh()

    def _open_folder(self) -> None:
        st = AB.load_state()
        p = st.get("active_book")
        if not p:
            messagebox.showinfo("还没有地址簿", "先点「一键生成地址簿」或「导入地址簿」")
            return
        AB.open_folder(p)

    def _copy_path(self) -> None:
        st = AB.load_state()
        p = st.get("active_book")
        if not p:
            return
        AB.copy_path(p)
        self._log("路径已复制")

    # ——————————————————————— 连接状态页 ———————————————————————
    def _build_peer(self) -> None:
        p = self.pages["peer"]
        card = self._card(p, "当前连接")
        card.pack(fill="both", expand=True)
        self.conn_rows = {}
        for key, label in [("peer", "对端虚拟 IP"), ("mode", "路径"),
                           ("cand", "实际来源"), ("rtt", "基准 RTT"),
                           ("ver", "地址簿版本"), ("note", "状态说明")]:
            self.conn_rows[key] = self._row(card, label, "—")
        bar = tk.Frame(card, bg=T.CARD)
        bar.pack(anchor="w", pady=(16, 0))
        self._btn(bar, "开始连接", self._connect, primary=True).pack(side="left", padx=(0, 8))
        self._btn(bar, "断开", self._disconnect).pack(side="left")
        tk.Label(card, text="打洞失败就是连不上：本设计没有中继兜底，不会偷偷降级到任何服务器。",
                 font=self.F["small"], fg=T.WARN, bg=T.CARD, wraplength=700,
                 justify="left").pack(anchor="w", pady=(16, 0))

    def _connect(self) -> None:
        book = AB.active_book()
        if not book:
            messagebox.showinfo("缺少地址簿", "先在「地址簿」页生成或导入一份")
            return
        self.link = PEER.PeerLink(self.ident, book, self.nic)
        self.link.punch(on_update=lambda s: self.after(0, self._refresh))
        self._log("开始 P2P 打洞（预算 3 秒）")

    def _disconnect(self) -> None:
        if self.link:
            self.link.stop()
        self._log("已断开")

    # ——————————————————————— 日志页 ———————————————————————
    def _build_log(self) -> None:
        p = self.pages["log"]
        card = self._card(p, "日志")
        card.pack(fill="both", expand=True)
        self.log_text = tk.Text(card, bg=T.CARD_HI, fg=T.TEXT, font=self.F["mono"],
                                relief="flat", bd=0, wrap="word")
        self.log_text.pack(fill="both", expand=True)
        self.log_text.configure(state="disabled")

    def _log(self, msg: str) -> None:
        from datetime import datetime
        line = f"[{datetime.now():%H:%M:%S}] {msg}"
        self.logs.append(line)
        if hasattr(self, "log_text"):
            self.log_text.configure(state="normal")
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

    # ——————————————————————— 刷新 ———————————————————————
    def _set_row(self, rows, key, value, color=None) -> None:
        w = rows[key].winfo_children()[-1]
        w.configure(text=str(value), fg=color or T.TEXT)

    def _refresh(self) -> None:
        s = self.nic.status()
        book = AB.active_book()
        st = AB.load_state()
        mode = "模拟（未装 WireGuard）" if s.mode == "dryrun" else "WireGuard"
        state_txt = "已启用 · 仅本次运行" if s.enabled else "已停用"
        self.nic_state.configure(text=state_txt, fg=T.OK if s.enabled else T.WARN)
        self.head_state.configure(text=f"{C.NIC_NAME}  {state_txt}")
        self.foot_state.configure(text=f"身份指纹 {s.fingerprint}  ·  {mode}")
        self._set_row(self.nic_rows, "vip", s.virtual_ip)
        self._set_row(self.nic_rows, "mac", "不适用（三层接口）", T.MUTED)
        self._set_row(self.nic_rows, "port", s.listen_port)
        self._set_row(self.nic_rows, "fp", s.fingerprint)
        self._set_row(self.nic_rows, "ver", f"v{st.get('active_version', 0)}", T.ACCENT)
        self._set_row(self.nic_rows, "mode", mode)
        self._set_row(self.nic_rows, "created", self.ident.created_at[:19])

        self.book_path_lbl.configure(
            text=st.get("active_book") or "data/addressbook/ 下暂无有效地址簿")
        self.connect_lbl.configure(
            text="MC 直接连接：" + (AB.connect_string(book) if book else "—"))

        nat = (book or {}).get("nat_type", "unknown")
        self._set_row(self.probe_rows, "nat", C.NAT_LABELS.get(nat, nat),
                      T.OK if nat == "cone" else T.WARN)
        self._set_row(self.probe_rows, "cands", len((book or {}).get("candidates", [])))
        self._set_row(self.probe_rows, "rtt", f"{C.EXPECTED_RTT_MS} ms")
        self._set_row(self.probe_rows, "band", f"{C.NORMAL_BAND_MS[0]}~{C.NORMAL_BAND_MS[1]} ms")
        self._set_row(self.probe_rows, "warn", f"> {C.WARN_RTT_MS} ms 排查绕路")
        self._set_row(self.probe_rows, "mtu", C.MTU)

        link = self.link.state if self.link else PEER.PeerState()
        self._set_row(self.conn_rows, "peer", self.ident.peer_virtual_ip)
        self._set_row(self.conn_rows, "mode", "P2P 直连" if link.mode == "direct" else "未建立",
                      T.OK if link.mode == "direct" else T.MUTED)
        self._set_row(self.conn_rows, "cand", link.candidate or "—")
        self._set_row(self.conn_rows, "rtt", f"{C.EXPECTED_RTT_MS} ms（基准，非实测）")
        self._set_row(self.conn_rows, "ver", f"v{st.get('active_version', 0)}")
        self._set_row(self.conn_rows, "note", link.note or "—",
                      T.BAD if link.mode == "failed" else T.MUTED)

    # ——————————————————————— 退出 ———————————————————————
    def _on_close(self) -> None:
        if self.link:
            self.link.stop()
        self.nic.disable()   # 软件关闭，虚拟网卡立即停用
        self._log("虚拟网卡已停用，进程退出")
        self.destroy()


def main() -> None:
    app = MCLANApp()
    app.mainloop()
