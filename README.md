# MCLAN

![MCLAN 图标](assets/redstone_block.png)

<details>
<summary>GUI 效果预览（点击展开）</summary>

![MCLAN GUI 预览](docs/gui_preview.png)

风格示意；图内个别小字是渲染示意，数值以实际界面为准。

</details>

**两人专用 · 虚拟局域网联机**。软件名叫 **MCLAN**，图标是程序化绘制的像素风立体红石块（`tools/make_icon.py` 生成，非官方素材）。

目标：不租 MC 服务器、不做端口映射、不注册账号、不常驻中继，用一份**一次性地址簿文件**完成会合，之后游戏数据走 P2P 直连，MC 里用本地局域网的方式加入世界。

> 只求"理论上能通"，不保证通。NAT 这件事本来就玄学，本设计**主动不做中继兜底**：打洞失败就是连不上，不会偷偷降级到任何服务器。

---

## 它解决什么

MC Java 版游戏数据是 **TCP**；UDP 只用于「对局域网开放」的组播报门牌。所以不需要把组播搬过虚拟网络——只要虚拟 IP 三层可达，手动「直接连接」输 `虚拟IP:端口` 就能进服。

于是需求从二层降到三层：软件造一块虚拟网卡，两台机器拿到同网段虚拟 IP（`10.0.0.1` / `10.0.0.2`），房主照常点「对局域网开放」，朋友输地址进世界。

**会合点**用文件交换替代：房主一键问公共 STUN 拿到"外部看见的 IP:端口"，打包成地址簿发朋友；朋友导入后主动敲门。第三方只出现在这一次观测，之后数据面纯 P2P。

---

## 死设定（代码级）

| 设定 | 落地位置 |
| --- | --- |
| 虚拟网卡只在软件开启后启用 | `gui/app.py::__init__` 末尾 `nic.enable()` |
| 不开机自启 | 全仓库不写注册表 Run、不注册自动服务、不留守护进程 |
| 软件关闭，网卡立即停用 | `WM_DELETE_WINDOW` → `peer.stop()` + `nic.disable()` |
| 每次用同一块、不多建 | `nic.py::ensure()` 按 `name == mc-lan0` 幂等复用 |
| 标清名称 | `mc-lan0`，显示名 `MC-LAN P2P (两人联机)` |
| 管理面板 | GUI「虚拟网卡」页：启用 / 禁用 / 重置端点 / 删除（二次确认） |

Windows 后端把 WireGuard 隧道服务设为**手动启动**并停止，由 MCLAN 接管启停，避免开机自启；删除接口只在用户主动点按钮时发生。

**身份与端点分离**：公钥、预共享密钥、虚拟 IP 是长期身份，留在虚拟网卡里；地址簿版本滚动的只是候选端点提示。WireGuard 用公钥标识对端，Endpoint 只是"它目前在哪"——房主收到正确认证包即自动更新来源地址，所以**朋友不需要回传文件**。

---

## 目录与文件

```
MCLAN/
├─ MCLAN.py                 入口
├─ MCLAN.spec               PyInstaller 单文件打包配置
├─ build.bat                Windows 双击打包入口
├─ mclan/
│  ├─ constants.py          死设定、默认值、延迟基准、资源目录
│  ├─ bootstrap.py          WireGuard 随包引导（检测 → 静默安装 → 校验）
│  ├─ identity.py           长期身份（幂等，只有一份）
│  ├─ stun.py               RFC 5389 Binding，双服务器判 NAT 类型
│  ├─ addressbook.py        生成 / 导入 / 作废旧版 / 打开文件夹
│  ├─ nic.py                虚拟网卡生命周期与多平台后端
│  ├─ peer.py               同 socket 打洞、端点学习、保活
│  └─ gui/                  深色主题界面
├─ assets/
│  ├─ redstone_block.png / MCLAN.ico   红石块图标
│  └─ vendor/wireguard-amd64-1.1.1.msi  随包官方 MSI（SHA256 已核）
├─ tools/
│  ├─ build_exe.py          打包与资源自检
│  ├─ adopt_root_msi.py     根目录 MSI 校验归位
│  ├─ fetch_vendor.py       下载 / 本地导入 MSI
│  └─ make_icon.py          图标生成脚本
└─ data/
   ├─ identity.json         本机长期身份（含密钥，不进仓库）
   ├─ state.json            当前地址簿版本与端口（不进仓库）
   ├─ addressbook/
   │  └─ MCLAN地址簿_v3.mclan   ← 目录里永远只有这一份有效
   └─ wg/                   运行期生成配置
```

**地址簿文件**是 JSON，落在软件自己的 `data/addressbook/` 下。GUI 的「打开文件夹」直接 `explorer /select,` 选中文件，拖进微信/QQ 就发给朋友；「复制路径」给另一条路。生成新版或导入新版，上一份立即失效删除。

文件字段：`version`、`created_at`、`host_public_key`、`preshared_key`、`fingerprint`、`mc_port`、`wg_listen_port`、`candidates`（host / srflx）、`nat_type`、`mtu`、延迟基准。

> 地址簿含预共享密钥，**只发给那一位朋友**，别传公开渠道。

---

## WireGuard 内置（玩家不用自己下）

`mclan/bootstrap.py` 在软件启动时检测 `wg.exe`；检测不到就从随包资源里解出官方
MSI 并**静默安装**（`msiexec /i ... /qn DO_NOT_LAUNCH=1`），装完立刻交给
`nic.py` 接管。方案选型、许可与三条备选路线见 `docs/WIREGUARD_BUNDLE.md`。

**仓库里已经放好官方 1.1.1 amd64 MSI**（`assets/vendor/`），SHA-256
`7bfed60a…a75242` 与微软 winget 清单逐字一致；构建于 2026-09-20，内含签名流、
`DO_NOT_LAUNCH`，CAB 里是 `wg.exe` + `wireguard.exe`。命令接口已逐项二进制实证。

```bash
python3 tools/fetch_vendor.py --from-file "<下载到的 MSI>"   # 换版本时导入
python3 tools/adopt_root_msi.py                             # 上传根目录后归位
```

- 官方 Windows 客户端为 **MIT 许可**，允许随软件再分发；预编译签名
  `wintun.dll` 的许可允许"随使用 Permitted API 的软件一起分发"。
- **管理员权限免不掉**：安装适配器/服务必须提权，内置只省"手动下载"，省不了 UAC。
- 官方 `/installtunnelservice` 建的服务默认开机自启，本仓库已用
  `sc config ... start= demand` + `sc stop` 改成手动，**死设定不受影响**。
- 没驱动也没 MSI 时降级 DryRun，界面标"模拟"，绝不假装已连上。

> 长期凭据/密钥不进仓库：`data/identity.json`、`data/state.json`、
> `data/addressbook/*.mclan`、`data/wg/*.conf` 全在 `.gitignore` 里。

---

## 打包成单个 exe

Windows 上双击 `build.bat`（或 `python tools/build_exe.py`），产物
`dist/MCLAN.exe`。构建机需要 Python 3.10+ 与 pyinstaller；**PyInstaller 不支持
交叉编译，Windows exe 必须在 Windows 上构建**。

- `MCLAN.spec` 把图标与 `assets/vendor/*.msi` 作为 datas 带进 `_MEIPASS/assets/`
- `constants.RES_DIR` 在 frozen 时指向解包目录读资源；`DATA_DIR` 仍落在 **exe 所在目录**
  → exe 单独放桌面也能用，数据写在旁边的 `data/` 里
- `console=False`、`upx=False`（不对 MSI 做 UPX，减少杀软误报）、`icon=MCLAN.ico`
- 不注册开机自启、不留守护进程：exe 进程就是 MCLAN 进程本身

实测验证：打包产物 TOC 内确有 `assets/vendor/wireguard-amd64-1.1.1.msi` 与两个图标；
模拟 frozen 环境下 `RES_DIR`/`_resources_msi()`/图标/数据目录定位全部通过；
无头启动打包后的 GUI 不崩溃。

### 直接下载已构建好的 exe（推荐）

不必自己装 Python / PyInstaller：`.github/workflows/build-windows.yml` 在
GitHub 托管的 `windows-latest` 上构建，**每次推送 main 自动覆盖**同名附件。

- 下载页：https://github.com/xinla-AI-1/MCLAN/releases/tag/MCLAN-latest
- 直链：https://github.com/xinla-AI-1/MCLAN/releases/download/MCLAN-latest/MCLAN.exe
- 备用：Actions 最新一次 run 的 `MCLAN-windows-x64` artifact（需登录 GitHub）

CI 构建前会校验随包 MSI 的 SHA-256 与官方清单一致；产物约 14 MB，
含 WireGuard 1.1.1 MSI 与红石块图标。首次运行会弹一次 UAC 提权。

**不闪黑框**：所有 `subprocess` 调用（`wg` / `netsh` / `sc` / `clip` /
`wireguard.exe`）统一带 `CREATE_NO_WINDOW` + `STARTUPINFO(SW_HIDE)`，
见 `mclan/winhide.py`。两个例外：「打开文件夹」是用户主动要的窗口，
以及首次安装时的 UAC 同意弹窗（系统安全 UI，只有一次）。

---

## 使用步骤

1. 在 Windows 上跑 `build.bat` 得到 `dist/MCLAN.exe`，两人各放到自己的空文件夹里
   （数据会写在 exe 旁边的 `data/`）。
2. 两台都运行 `MCLAN.exe`：首次会弹 **一次 UAC 提权**，静默装随包的 WireGuard；
   之后软件启动即启用 `mc-lan0`，退出即停用。以管理员身份运行最省事。
3. 房主：地址簿页设好 **MC 联机端口**（默认 `25565`，用模组改端口时同步改这里并保存）→ 点「一键生成地址簿」→ 自动打开文件夹 → 把 `.mclan` 文件发给朋友。
4. 朋友：点「导入地址簿」选文件；软件自动把端口设成房主写进文件的那个值。
5. 房主：进单人世界 → Esc →「对局域网开放」→ 端口框填与软件一致的固定值（1.19.3+ 可自填）。
6. 朋友：多人游戏 →「直接连接」→ 输界面上显示的 `10.0.0.1:端口`。「连接状态」页可点「开始连接」触发打洞。

**前置与老坑**：Windows 防火墙放行 `java.exe`；游戏版本与模组严格一致；两台别用同一个正版账号名；房主退世界就全体掉线；虚拟接口 MTU 1450。

---

## 参数

```
EXPECTED_RTT_MS = 5       # 基准往返，单向约 2.5 ms
NORMAL_BAND_MS  = 2~10    # 同城同运营商、有线、直连成功的正常带
WARN_RTT_MS     = 30      # 超过就查路由 / 跨运营商绕路
PUNCH_BUDGET_MS = 3000
KEEPALIVE_SEC   = 25
MTU             = 1450
```

约 1.3 km 距离：光在光纤里约 204,000 km/s，每公里单程 4.9 μs，物理下限约 **0.013 ms RTT**。5 ms 里 99.7% 是光猫、路由器、城域网设备的转发与排队开销——距离完全不是瓶颈，虚拟网卡封装也只多一点处理开销。降掉的是**中继那一跳**，不是两家宽带之间的物理距离。

STUN 节点：`stun.l.google.com:19302`、`stun.cloudflare.com:3478`（免费、无需账号）。全程复用同一个 UDP socket；两台服务器看到相同公网端口判为锥形，不同端口判为对称型并提示大概率不通。

---

## 边界（诚实清单）

- **单向文件成立的前提**：房主有可被主动连上的锚点（IPv6 全球单播最稳，或公网 IPv4 + 放行）。若两端都在硬 NAT / CGNAT 后，UDP 打洞要求双向候选与同时发包，单向文件不够。
- **对称型 NAT**：STUN 报告的端口只对那台 STUN 有效；某些运营商 CGNAT 还会对特定 UDP 端口单独分配映射，地址簿里的端口本身就不对。
- **反射 ≠ 可达**：STUN 只是镜子，不保证入向包进得来。
- **无 SLA**：公共 STUN 可用性、限速、隐私（源 IP 与时序信号交给第三方）都要心里有数。
- **地址会变**：宽带重拨、IPv6 前缀变化后旧文件作废，重新生成/导入一份即可；作废的是端点提示，不是网卡身份。
- **找不到驱动时**：后端降级为 DryRun，界面明确标"模拟"，绝不假装已连上。
- **MC 组播不会自动刷出房间**：虚拟网卡是三层接口（界面里 MAC 显示"不适用"），列表不出现属正常，手动「直接连接」即可。

本软件只管理接口与配置，不实现加密协议栈；加密与漫游由系统 WireGuard 提供。
