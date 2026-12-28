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

## 结论与落地顺序

**先做 A**：把 MSI 放进 `assets/vendor/`，`bootstrap.py` 负责检测 → 静默安装 →
校验 `wg.exe` 存在 → 交给 `nic.py`。这样现有代码几乎不动，死设定靠已有的
`sc config start= demand` 保住。

以后若嫌"装了个官方客户端"太重，再换 B：把后端从 `wg.exe` 切到
`wireguard-go.exe` + `wintun.dll`，`bootstrap.py` 只换检测目标。

> 任何方案都不要引入开机自启服务或常驻后台守护：守护进程必须随 MCLAN 进程
> 启动、随 MCLAN 退出而终止。

## 参考资料

- https://www.wintun.net/ （预编译签名 DLL 与再分发许可）
- https://git.zx2c4.com/wireguard-windows/about/docs/enterprise.md （MSI 静默部署、隧道服务）
- https://www.wireguard.com/embedding/ （embeddable-dll-service / WireGuardNT）
- https://git.zx2c4.com/wireguard-go/about/ （用户态实现与许可）
