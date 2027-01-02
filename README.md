<p align="center">
  <img src="Mac版本/icon.png" width="128" height="128" alt="SWUNet Icon" />
</p>

<h1 align="center">SWUNet</h1>

<p align="center">
  <strong>简体中文</strong> &nbsp;|&nbsp; <a href="README_EN.md">English</a>
</p>

<p align="center">
  <strong>西南大学（SWU）校园网自动登录与多设备防互挤助手</strong>
</p>

<p align="center">
  专为西南大学锐捷 ePortal 校园网设计，原生绕过 VPN / Clash TUN 代理劫持，支持双模式防互挤、一键让出名额与无感免认证 MAC 管理。
</p>

---

## 目录结构

- `Mac版本/` — macOS 原生菜单栏应用 + 后台守护进程 + `swunet` 命令行工具（已完成，提供 Release 安装包）
- `Windows版本/` — 预留目录（待开发）
- `安卓版本/` — 预留目录（待开发）

---

## 核心特性（Mac 版本）

1. **绕过 Clash / VPN TUN 劫持 + 认证服务器交叉校验**
   - 直接通过 macOS 底层 `IP_BOUND_IF` 绑定物理网卡（Wi-Fi / 有线网卡）并使用直连 IP 探测与认证，彻底解决开启代理 TUN / FakeIP 时无法触发校园网登录页的问题。
   - 先直连锐捷认证服务器 `getOnlineUserInfo` 核验在线会话，再结合严格外网 HTTP 探针交叉校验，彻底杜绝校园网放行 DNS/白名单 IP 造成的“假在线”误报。
2. **双运行模式自由切换（解决多设备抢 2 个名额痛点）**
   - **模式一：智能防互挤（推荐默认）** — 仅在开机、合盖唤醒、切换/连入校园网 Wi-Fi 时自动登录；若使用途中被你的其他设备挤下线，**不会**把对方顶掉，而是发系统通知提醒，需要用 Mac 时点一下「立即登录」即可 1 秒抢回。
   - **模式二：常驻自动重连** — 后台实时监测，断线自动重连（遇到 10 秒防抢占会自动等待重试），适合挂机下载或长时间任务。
   - **一键让网（暂停 + 主动下线）** — 点击「下线并让出名额」即可暂停自动重连并主动注销本机在线会话，把名额立刻让给其他设备。
3. **安全与零依赖**
   - 账号密码存入 **macOS 系统钥匙串（Keychain）**，不以明文写入脚本或配置。
   - 原生 SwiftUI/AppKit 菜单栏 + 控制面板窗口，Universal 通用二进制，同时支持 **Apple Silicon（M1/M2/M3/M4）** 与 **Intel Mac**。
4. **无感免认证 MAC 管理**
   - 直接在图形界面或命令行查看、绑定、解绑校园网账号下的无感免认证 MAC（MAB）。

---

## 快速安装（推荐：直接下载 Release）

1. 打开本仓库右侧的 **[Releases](../../releases/latest)** 页面。
2. 下载 **`SWUNet-v1.0.1-macOS-Universal.dmg`**（或 `.zip`）。
3. 打开 `.dmg`，将 **`SWUNet.app`** 拖入 **`Applications`（应用程序）** 文件夹。
4. 双击打开 `SWUNet.app`：
   - 点击底部的 **「⚙️ 账号设置」**，输入你的西南大学校园网账号和密码（保存至系统钥匙串）。
   - 点击 **「启用后台自启」**，即可开启后台自动守护与开机自启动。

> **首次打开提示「无法验证开发者 / 已损坏」怎么办？**
> 由于本项目为免费开源个人工具，未使用 Apple 付费开发者证书公证。首次打开若被 macOS Gatekeeper 拦截，在终端执行下面这一行命令解除下载隔离标记后即可正常双击打开：
> ```bash
> xattr -cr /Applications/SWUNet.app
> ```

---

## 从源码编译安装（Mac 版本）

```bash
git clone https://github.com/yuangelaoge/SWUNet.git
cd SWUNet/Mac版本
./install.sh
```

安装后同时获得图形应用 `~/Applications/SWUNet.app` 以及终端命令 `swunet`：

```bash
swunet status            # 查看在线状态、IP、在线设备数与免认证 MAC
swunet login             # 立即登录校园网
swunet yield             # 下线并让出名额（切为暂停模式）
swunet mode smart        # 切换到模式一：智能防互挤
swunet mode keep         # 切换到模式二：常驻自动重连
swunet mode pause        # 暂停自动重连
swunet mab list          # 查看已绑定的无感免认证 MAC
swunet mab bind          # 绑定本机当前 MAC
swunet mab unbind <MAC>  # 解绑指定 MAC
swunet config --username <账号> --password <密码>
swunet logs              # 查看后台运行日志
```

卸载：
```bash
cd SWUNet/Mac版本
./uninstall.sh
```

---

## 小贴士

- **避免随机 MAC 导致频繁重登**：建议在 macOS「系统设置 → Wi-Fi → 校园网右侧详细信息」中将 **私有无线局域网地址** 改为 **关闭** 或 **固定**。
- **多设备突破 2 台上限思路**：校园网后端硬限制单账号同时在线 2 台设备，可通过一台设备开热点/路由器 NAT 共享（只占 1 个名额）实现 3 台及以上同时上网。
