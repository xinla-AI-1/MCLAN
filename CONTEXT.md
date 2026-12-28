# CONTEXT — 续接卡

> 给下一次会话/下一个开发者看的**唯一真相源**。以后要改 MCLAN，先读这份，
> 不必重述前面十几轮推演。文件随仓库走，不怕对话上下文被截断。

## 一句话

**MCLAN**：两人专用、用「一次性地址簿文件」完成会合、之后 P2P 直连的
Minecraft Java 版联机工具。不租 MC 服务器、不做端口映射、不注册账号、不常驻中继。

理论链路（已推演收敛）：
虚拟网卡给"同网段虚拟 IP" → 房主一键问公共 STUN 拿反射候选 → 打包成 `.mclan`
文件发给朋友 → 朋友导入后主动敲门 → 打洞成功即 P2P 直连 → MC「对局域网开放」
+「直接连接」输 `虚拟IP:端口`。

用户原话定调：**"没说一定保证通，理论上可以就行，这个东西本来就玄学"**。
所以设计主动**不做中继兜底**：打洞失败就是连不上，不会偷偷降级到任何服务器。

## 死设定（不可协商，代码级）

| 设定 | 落地位置 |
| --- | --- |
| 虚拟网卡只在软件开启后启用 | `mclan/gui/app.py::__init__` 末尾 `nic.enable()` |
| 不开机自启 | 全仓库不写注册表 Run、不注册自动服务、不留守护进程 |
| 软件关闭，网卡立即停用 | `WM_DELETE_WINDOW` → `peer.stop()` + `nic.disable()` |
| 每次用同一块、不多建 | `mclan/nic.py::ensure()` 按 `name == mc-lan0` 幂等复用 |
| 标清名称 | `mc-lan0`，显示名 `MC-LAN P2P (两人联机)` |
| 管理面板 | GUI「虚拟网卡」页：启用 / 禁用 / 重置端点 / 删除（二次确认） |

**注意与官方 WireGuard 的冲突**：`/installtunnelservice` 建的服务默认开机自启。
`WindowsWgBackend.create()` 里已用 `sc config ... start= demand` + `sc stop` 接住，
任何改动都必须保留这两行。

## 已定参数

```
EXPECTED_RTT_MS = 5       # 基准往返，单向约 2.5 ms
NORMAL_BAND_MS  = 2~10    # 同城同运营商、有线、直连成功的正常带
WARN_RTT_MS     = 30      # 超过就查路由 / 跨运营商绕路
PUNCH_BUDGET_MS = 3000
KEEPALIVE_SEC   = 25
MTU             = 1450
DEFAULT_MC_PORT = 25565   # 可自定义，随地址簿发给朋友
DEFAULT_WG_PORT = 51820
HOST_VIP / GUEST_VIP = 10.0.0.1 / 10.0.0.2
STUN = stun.l.google.com:19302, stun.cloudflare.com:3478
```

用户两人相距约 **1.3 km**。光纤物理下限约 0.013 ms RTT（每公里单程 4.9 μs），
5 ms 里 99.7% 是设备转发与排队开销 —— 距离不是瓶颈，降掉的是**中继那一跳**，
不是两家宽带之间的物理距离。

## 关键设计决策（别再推翻）

1. **Java 版游戏数据是 TCP**，UDP 只用于「对局域网开放」的组播报门牌。
   因此需求从二层降到三层：不需要透传组播、不需要 TAP/VXLAN。
   虚拟网卡是三层接口，MC 列表不会自动刷出房间，手动「直接连接」即可。
2. **身份与端点分离**：公钥/预共享密钥/虚拟 IP 是长期身份，留在虚拟网卡里；
   地址簿滚动的只是候选端点提示。WireGuard 用公钥标识对端，收到正确认证包
   即自动更新 Endpoint —— 所以**朋友不需要回传文件**（单向文件成立的前提是
   房主有可被主动连上的锚点：IPv6 GUA 最稳，或公网 IPv4 + 放行）。
3. **会合点无法消灭，只能搬**：本方案把它做成一次文件交换。公共 STUN 是
   唯一的第三方接触，仅一次观测、不常驻、不碰游戏数据。
4. **地址簿一次性**：目录里永远只有一份有效 `.mclan`。生成新版 / 导入新版 →
   上一份立即失效删除；只滚端点提示，不滚网卡身份。
5. **地址簿落在软件自己的文件夹** `data/addressbook/`，GUI 提供「打开文件夹」
   （`explorer /select,` 选中文件）与「复制路径」，方便直接拖给朋友。
6. **图标**：程序化绘制的像素风立体红石块（`tools/make_icon.py`），非官方素材。
   软件名 **MCLAN**，深色灰蓝 GUI + 红色高亮，风格已由用户确认（见 `docs/gui_preview.png`）。
7. 地址簿含预共享密钥，**只发给那一位朋友**，别传公开渠道。

## 文件索引

```
MCLAN.py                 入口
mclan/constants.py       死设定、默认值、延迟基准、RES_DIR/DATA_DIR 分离
mclan/identity.py        长期身份（幂等，只有一份）
mclan/stun.py            RFC 5389 Binding，双服务器判 NAT 类型
mclan/addressbook.py     生成 / 导入 / 作废旧版 / 打开文件夹 / 复制路径
mclan/nic.py             虚拟网卡生命周期 + Linux/Windows/DryRun 后端
mclan/peer.py            同 socket 打洞、端点学习、保活
mclan/gui/app.py         tkinter 界面 + 生命周期接线
mclan/gui/theme.py       深色主题
mclan/winhide.py       Windows 子进程隐藏控制台（CREATE_NO_WINDOW + SW_HIDE）
mclan/bootstrap.py       WireGuard 随包内置 / 首次运行引导
assets/vendor/           随包 MSI（官方 1.1.1 amd64，SHA256 已核，见 docs/WIREGUARD_BUNDLE.md）
assets/                  红石块 png + ico
docs/                    GUI 预览、WireGuard 内置方案
MCLAN.spec               PyInstaller onefile 配置（MSI/图标作为 datas）
.github/workflows/build-windows.yml   Windows CI 构建 + 滚动 release
build.bat                Windows 双击打包入口
tools/build_exe.py       打包与资源自检
tools/test_nic_robust.py _run 健壮性回归测试（CI 门禁）
tools/test_winhide.py    隐藏窗口与身份升级回归测试（CI 门禁）
tools/adopt_root_msi.py  根目录 MSI 校验归位
tools/fetch_vendor.py    下载 / 本地导入 MSI
tools/make_icon.py       图标生成脚本
```

- **exe 产物下载**：`https://github.com/xinla-AI-1/MCLAN/releases/download/MCLAN-latest/MCLAN.exe`
  （滚动 release，每次 push main 由 CI 覆盖；页面 `releases/tag/MCLAN-latest`）。

## 边界与已知坑

- 单向文件成立的前提是房主有可主动连的锚点；两端都在硬 NAT / CGNAT 后需要
  双向候选与同时发包，单向文件不够。
- 对称型 NAT：STUN 报告的端口只对那台 STUN 有效；某些运营商 CGNAT 对特定
  UDP 端口单独分配映射，地址簿里的端口本身就不对。
- **反射 ≠ 可达**；公共 STUN 无 SLA、有限速、会暴露源 IP 与时序信号。
- 地址会变（宽带重拨、IPv6 前缀变化）→ 重新生成/导入一份即可。
- 找不到 WireGuard 驱动时后端降级 DryRun，界面明确标"模拟"，绝不假装连上。
- 真机需 WireGuard（Windows `wg.exe`）+ 管理员/root 权限；防火墙放行
  `java.exe`；游戏版本与模组严格一致；两台别用同一正版账号名；房主退世界全体掉线。
- **管理员权限免不掉**：安装服务与适配器必须提权，内置分发只能省"手动下载"，
  省不了 UAC。`nic.is_admin()` 检测 + GUI 启动日志提示已加；非管理员时
  `create()` 失败信息明确写"右键→以管理员身份运行"。
- **真机崩溃已修（2026-12-28）**：Windows 上 `wireguard.exe` 是 GUI 子系统程序，
  `_run` 的 `(r.stdout or r.stderr).strip()` 在 stdout=""、stderr=None 时抛
  `AttributeError: 'NoneType' object has no attribute 'strip'`，启动直接弹
  "Unhandled exception in script"。现改为 bytes 捕获 + `_decode()`
  （UTF-8→mbcs→GBK→latin-1）兜底，输出永远是字符串；`create()` 失败不再
  误报"已安装为手动服务"；`enable()` 在 ensure 失败时直接返回真实原因。
  回归测试 `tools/test_nic_robust.py` 6 项全绿，已接入 CI 门禁。
- **黑框闪屏已修**：GUI 子系统进程启动 console 程序（wg.exe/netsh/sc/clip）会
  新建控制台窗口。新增 `mclan/winhide.py` 提供 `hidden_window_kwargs()`，
  所有 subprocess 调用点统一 `**` 展开 `CREATE_NO_WINDOW` + `STARTUPINFO(SW_HIDE)`；
  例外：地址簿的 `explorer /select,`（故意显示）与首次安装的 UAC 弹窗（系统 UI）。
- **占位身份隐患同步修掉**：原先 `ID.load_or_create()` 早于 `BOOT.ensure()`，
  首次运行拿不到 `wg genkey`，会永久写入 `key_source=fallback` 的非 Curve25519
  密钥，以后联调必然失败。现 app.py 先引导再载入身份；`load_or_create()` 检测到
  fallback 且 wg 可用时就地升级密钥，保留虚拟 IP / PSK / 创建时间，仍只有一份身份。
- **随包 1.1.1 MSI 已实证兼容**（见 `docs/WIREGUARD_BUNDLE.md` 对应章节）：
  SHA256 与微软 winget 清单逐字一致，OLE 内有数字签名流，构建于 2026-09-20；
  `/installtunnelservice`、`WireGuardTunnel$` 服务名、`wg setconf/show/endpoints`、
  `DO_NOT_LAUNCH`、WireGuardNT 驱动全部核对通过；CAB 内含 wg.exe 与 wireguard.exe。
  此前由此修过 `WindowsWgBackend` 硬编码 `wg.exe` 的 PATH 刷新缺陷。
  未验证项：UAC 提权时序、`sc stop` 与适配器就绪之间的竞态。

## 自测记录

`python3 -m compileall`、身份幂等、STUN 解析器（构造 Binding Response）、
地址簿生成/作废旧版/拒绝旧版导入、DryRun 生命周期、PeerLink 候选解析 —— 全绿；
`xvfb-run` 无头启动源码 GUI 与**打包产物**均无异常；真实 STUN 探测拿到反射地址
（沙盒出口两台 STUN 看到不同公网 IP，判定 symmetric，正好复现"玄学"）。

打包验证（Linux 侧验证资源布局，Windows exe 仍须在 Windows 构建）：
`MCLAN.spec` 实跑成功；CArchive TOC 内确认 `assets/vendor/wireguard-amd64-1.1.1.msi`
+ 两个图标；模拟 `sys.frozen` + `_MEIPASS` 时 `RES_DIR`/`_resources_msi()`/
图标/`DATA_DIR` 定位全通过；打包产物无头启动不崩。
由此发现并修复 `constants.py` 编辑时 `AB_DIR` 被注释吞掉的真实缺陷。
真机崩溃回归后新增 `tools/test_nic_robust.py`（6 项：stdout 空/stderr None、
双 None、仅 stderr、UTF-8 与 GBK 解码、子进程异常、超时），已接入 CI 门禁。
新增 `tools/test_winhide.py`（8 项：隐藏参数透传/缺失降级/explorer 不隐藏/
clip 隐藏/占位身份就地升级/合法身份不动），同样接入 CI 门禁。

## 待办 / 下一步

- [x] 选定 WireGuard 内置方案并落地引导骨架（A 方案 + `bootstrap.py` + `fetch_vendor.py`）
- [x] 受限网络下实测取到兜底 MSI（0.5.3）并随包放入 vendor
- [x] 用户经第三方镜像拿到官方 1.1.1 MSI，校验 SHA256/签名流/CAB 后归位，
  删除 0.5.3 与根目录副本（`tools/adopt_root_msi.py`）
- [x] 打包配置落地并验证：`MCLAN.spec` + `tools/build_exe.py` + `build.bat`，
  MSI 与图标作为 datas 带进 `_MEIPASS/assets`，`RES_DIR` 与 `DATA_DIR` 分离
- [x] GitHub Actions 在 `windows-latest` 上真机构建成功（`.github/workflows/build-windows.yml`）：
  `MCLAN-latest` 滚动 release 的 `MCLAN.exe` 附件 + Actions artifact 双通道；
  修过 Windows cp1252 控制台中文输出崩溃（`PYTHONUTF8` + stdout reconfigure）
- [ ] 两台真机跑 exe：先看 NAT 类型，再生成地址簿
- [ ] 实测 RTT 与 5 ms 基准对照，必要时按运营商调整
