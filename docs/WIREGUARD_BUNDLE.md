# WireGuard 内置方案选型

目标：**玩家不自己下载 WireGuard**，装了 MCLAN 就能用。

## 先说免不掉的

- **管理员权限**：安装网络适配器 / 隧道服务必须提权。内置分发只能省"手动下载
  安装包"，省不了 UAC 弹窗。
- **驱动签名**：Windows 内核驱动要微软签名，不能自己编译一个塞进去。

## 三条现成路（官方都留了口子）

### A. 随包内嵌官方 MSI（推荐，改动最小）

WireGuard Windows 客户端 **MIT 许可**，amd64 MSI 约 3.3 MB，官方企业文档明确
支持静默部署：`msiexec /i wireguard-amd64-1.1.1.msi /qn DO_NOT_LAUNCH=1`。
装完在 `C:\Program Files\WireGuard\` 得到 `wireguard.exe` 与 `wg.exe`，
正是现有 `WindowsWgBackend` 依赖的两个东西。

- 许可：MIT，允许再分发，保留版权声明即可
- 首次运行 MCLAN 检测不到 `wg.exe` → 从 resources 解出 MSI → 请求提权静默装 →
  `DO_NOT_LAUNCH=1` 不弹官方 UI
- 装完仍走 `/installtunnelservice mc-lan0.conf`，**立刻 `sc config start= demand`
  + `sc stop`** 保持死设定
- 体积代价约 3 MB，最稳、签名现成、无需自己写协议栈

### B. Wintun.dll + wireguard-go（不用装官方客户端）

Wintun 官方原话："we provide precompiled and signed versions that **may be
distributed with your software**"，集成只需包含一个 `wintun.dll`；预编译 DLL
的许可比 GPL 2.0 宽松，允许"随使用 Permitted API 的软件一起分发"（不得单独
转售/再分发）。`wireguard-go` 是 MIT 风格的用户态实现，Windows 构建自带
`wintun.dll`，可用 `wg-go.exe` 配管。

- 优点：不依赖官方安装，MCLAN 自己起用户态守护（仍由软件生命周期管，
  关闭即停）
- 代价：要自己接 `wireguard-go` 进程管理与配置 IPC；Wintun 创建适配器仍需提权
- 许可义务：保留版权/许可声明，别拿 WireGuard/Wintun 名字做背书宣传

### C. embeddable-dll-service（官方推荐给自定义应用）

官方 "Embedding WireGuard in Custom Applications" 明确提供
`embeddable-dll-service`，让第三方创建**完整独立的 Windows 服务**并嵌入
WireGuard；比直接用底层 WireGuardNT 更推荐。适合以后要做成正式产品时换。

## 国内拿不到官方 MSI 时

`download.wireguard.com` 在国内常出现 `ERR_CONNECTION_TIMED_OUT`（`www.wireguard.com`
同样不通）。**MSI 带 Authenticode 数字签名，只要 SHA256 与官方一致，从任何镜像
拿到的都是同一份文件**，所以换来源不降低安全性。

amd64 1.1.1 官方 SHA-256：
`7bfed60ad61b785c914b38b61555a975488e1d3ec472dbfb2fcdf498fca75242`
（arm64 `8336335c…ebd1bd4`，x86 `e3ec714f…8724`；最终以官方下载页为准）

按推荐顺序：
1. Win10/11 自带 winget（微软源仓，国内通常可达）：
   `winget download --id WireGuard.WireGuard --exact --version 1.1.1 --download-directory "%USERPROFILE%\Downloads" --accept-package-agreements --accept-source-agreements --skip-license`
   `download` 子命令默认把安装程序放进 Downloads；也可翻 `%LOCALAPPDATA%\Temp\WinGet` 缓存。
   注意 winget 清单里的 InstallerUrl 仍指向厂商域名，个别网络下也会失败。
2. 换网络 / 换 DNS（223.5.5.5、119.29.29.29）或手机热点重试官方直链。
3. 国内软件下载站的 1.1.1 x64 MSI 本地镜像 —— **必须核 SHA256 + 数字签名**。

拿到文件后一键导入（自动规范命名、清掉同架构旧版、打印校验结论）：
```bash
python3 tools/fetch_vendor.py --from-file "C:\Users\me\Downloads\wireguard-amd64-1.1.1.msi"
```

### 当前随包 MSI：官方 1.1.1 amd64

已由用户从第三方镜像下载、上传到仓库根目录，经 `tools/adopt_root_msi.py`
校验后归位。`bootstrap._vendored_msi()` 用 `wireguard-{arch}-*.msi` 通配，
已确认能认出它。

```
assets/vendor/wireguard-amd64-1.1.1.msi
3,293,184 字节  sha256 7bfed60ad61b785c914b38b61555a975488e1d3ec472dbfb2fcdf498fca75242
```

核验结果（与微软 winget 清单 `WireGuard.WireGuard.installer.yaml` 逐字比对通过）：

- SHA-256 **与官方清单完全一致**，从任何镜像拿到的都是同一份文件
- OLE/MSI 复合文档头；Author `WireGuard LLC`；Template `x64;1033`
- 构建时间 **2026-09-20 14:15:34**，ProductVersion 1.1.1，WiX 3.14.1.8722
- OLE 内存在 `DigitalSignature` / `MsiDigitalSignature` / `MsiDigitalSignatureEx` 流
- MSI 数据库含 `DO_NOT_LAUNCH` 属性与 `InstallExecuteSequence` 条件
- CAB 内含 `wg.exe`(138K) 与 `wireguard.exe`(9.0M)，即引导与后端依赖的两个文件

### 1.1.1 与 MCLAN 的兼容性（二进制实证，非推测）

已从 MSI 内 CAB 解出 `wg.exe` / `wireguard.exe`，逐项核对 `nic.py` 和
`bootstrap.py` 实际用到的接口：

| MCLAN 调用 | 1.1.1 是否含该字符串 | 结论 |
| --- | --- | --- |
| `wireguard.exe /installtunnelservice` | ✓ (2) | 支持 |
| `wireguard.exe /uninstalltunnelservice` | ✓ (2) | 支持 |
| `WireGuardTunnel$mc-lan0` 服务名 | ✓ | 命名规则一致，`sc config/start/stop` 可用 |
| `WireGuardManager` | ✓ | 官方管理服务存在 |
| `wg.exe setconf / show / endpoints / genkey / pubkey` | 全部 ✓ | 配置与查询链路完整 |
| MSI 属性 `DO_NOT_LAUNCH` | ✓ | 静默安装不弹官方 UI |
| `wireguard-nt` / `WireGuardNT` | ✓ (4 / 1) | NT 内核驱动 |

据此修过一个真实缺陷：`WindowsWgBackend` 原本硬编码 `self.wg = "wg.exe"`，
**MSI 首次静默安装后本次进程的 PATH 尚未刷新**，同一次启动里 `wg setconf` 会失败；
现改为取 `bootstrap.detect()` 的绝对路径。

**结论：命令/属性/配置格式层面完全对得上，1.1.1 能驱动 MCLAN 全流程。**
另外 1.1.1 构建于 2026-09-20，此前 0.5.3（2021-12-22）那条"老驱动在较新
Win11 上是否被接受"的风险随之消除。

### 仍需真机确认的两点

1. **首次安装的 UAC 与时序**：`ShellExecuteW(runas)` 弹一次提权，`bootstrap` 轮询
   30×0.5 秒等 `wg.exe` 出现；慢机器上可能超时，界面会明确写"未完成"。
2. **`sc stop` 与适配器竞态**：create 装完立刻把服务改手动并 stop，
   up() 再 `sc start` 重建适配器，随后 `netsh ... admin=enabled`。服务启动到
   适配器就绪之间可能有毫秒级竞态；真机若偶发"启用失败"，重试点一次启用即可。

> 症状对照：若界面显示"模拟"，说明 `detect()` 没找到 `wg.exe`（装失败或权限不足）；
> 若能显示 `mc-lan0` 和公钥指纹，则驱动链路已通。

### 真机首跑暴露的问题（已修）

Windows 上 `wireguard.exe` 属于 GUI 子系统程序，某些环境下 `subprocess.run`
的 stdout 是空串、stderr 是 `None`；旧 `nic._run()` 直接
`(r.stdout or r.stderr).strip()` → `AttributeError` 把整个软件带崩
（"Unhandled exception in script"）。现改为 bytes 捕获 + 多编码兜底解码，
并让 `create()` 失败时明确提示"以管理员身份运行"、不再误报成功。
回归测试见 `tools/test_nic_robust.py`，已接入 CI。

## 结论与落地顺序

**A 方案已落地**：`assets/vendor/wireguard-amd64-1.1.1.msi` 已就位，
`bootstrap.py` 负责检测 → 静默安装 → 校验 `wg.exe` 存在 → 交给 `nic.py`；
死设定靠 `sc config start= demand` 保住。`MCLAN.spec` 把 MSI 与图标作为
datas 带进单文件 exe 的 `_MEIPASS/assets/`，`constants.RES_DIR` 在 frozen
时从那里读，数据仍写在 exe 旁边的 `data/`。构建入口为 `build.bat` /
`tools/build_exe.py`，**只在 Windows 上产出 exe**。

以后若嫌"装了个官方客户端"太重，再换 B：把后端从 `wg.exe` 切到
`wireguard-go.exe` + `wintun.dll`，`bootstrap.py` 只换检测目标。

> 任何方案都不要引入开机自启服务或常驻后台守护：守护进程必须随 MCLAN 进程
> 启动、随 MCLAN 退出而终止。

## 参考资料

- https://www.wintun.net/ （预编译签名 DLL 与再分发许可）
- https://git.zx2c4.com/wireguard-windows/about/docs/enterprise.md （MSI 静默部署、隧道服务）
- https://www.wireguard.com/embedding/ （embeddable-dll-service / WireGuardNT）
- https://git.zx2c4.com/wireguard-go/about/ （用户态实现与许可）
