import Cocoa
import Network

struct MabItem: Codable {
    let mac: String
    let create_time: String?
    let device_name: String?
}

struct StatusSnapshot: Codable {
    let mode: String?
    let username: String?
    let state: String?
    let raw_state: String?
    let detail: String?
    let iface: String?
    let local_ip: String?
    let local_mac: String?
    let portal_mac: String?
    let online_devices: String?
    let package: String?
    let max_leaving_time: String?
    let has_mab_info: Bool?
    let mab_max: Int?
    let mab_list: [MabItem]?
    let last_login_at: String?
    let checked_at: String?
    let daemon_pid: Int32?
}

let kBundleID = "com.swunet.menubar"
let kShowWindowNotification = Notification.Name("com.swunet.showWindow")

class ControlWindowController: NSWindowController {
    weak var appDelegate: AppDelegate?

    let statusTitleLabel = NSTextField(labelWithString: "状态获取中...")
    let statusDetailLabel = NSTextField(wrappingLabelWithString: "")
    let metaLabel = NSTextField(wrappingLabelWithString: "")
    let mabLabel = NSTextField(wrappingLabelWithString: "")
    let modeRadioSmart = NSButton(radioButtonWithTitle: "模式一：智能防互挤（唤醒/连网自动登，被挤不互顶）", target: nil, action: nil)
    let modeRadioKeep = NSButton(radioButtonWithTitle: "模式二：常驻自动重连（掉线秒连）", target: nil, action: nil)
    let modeRadioPause = NSButton(radioButtonWithTitle: "已暂停（纯手动登录）", target: nil, action: nil)
    let loginBtn = NSButton(title: "⚡ 立即登录（抢回网络）", target: nil, action: nil)
    let yieldBtn = NSButton(title: "🤝 下线并让出名额", target: nil, action: nil)
    let accountBtn = NSButton(title: "⚙️ 账号设置", target: nil, action: nil)
    let autostartBtn = NSButton(title: "启用后台自启", target: nil, action: nil)
    let refreshBtn = NSButton(title: "刷新状态", target: nil, action: nil)
    let logBtn = NSButton(title: "查看日志", target: nil, action: nil)
    let mabBindBtn = NSButton(title: "绑定本机 MAC", target: nil, action: nil)
    let mabUnbindPopup = NSPopUpButton(frame: .zero, pullsDown: false)
    let mabUnbindBtn = NSButton(title: "解绑选中 MAC", target: nil, action: nil)

    init(delegate: AppDelegate) {
        self.appDelegate = delegate
        let win = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 490, height: 505),
            styleMask: [.titled, .closable, .miniaturizable],
            backing: .buffered,
            defer: false
        )
        win.title = "SWUNet · 西南大学校园网助手"
        win.isReleasedWhenClosed = false
        win.center()
        super.init(window: win)
        setupUI()
    }

    required init?(coder: NSCoder) { fatalError() }

    func setupUI() {
        guard let content = window?.contentView else { return }

        let root = NSStackView()
        root.orientation = .vertical
        root.alignment = .leading
        root.spacing = 12
        root.edgeInsets = NSEdgeInsets(top: 18, left: 20, bottom: 18, right: 20)
        root.translatesAutoresizingMaskIntoConstraints = false
        content.addSubview(root)
        NSLayoutConstraint.activate([
            root.topAnchor.constraint(equalTo: content.topAnchor),
            root.leadingAnchor.constraint(equalTo: content.leadingAnchor),
            root.trailingAnchor.constraint(equalTo: content.trailingAnchor),
            root.bottomAnchor.constraint(lessThanOrEqualTo: content.bottomAnchor),
        ])

        // Status Card
        let statusBox = NSBox()
        statusBox.title = "当前连接状态"
        let statusStack = NSStackView()
        statusStack.orientation = .vertical
        statusStack.alignment = .leading
        statusStack.spacing = 6
        statusStack.edgeInsets = NSEdgeInsets(top: 8, left: 10, bottom: 8, right: 10)
        statusTitleLabel.font = NSFont.boldSystemFont(ofSize: 15)
        statusDetailLabel.font = NSFont.systemFont(ofSize: 12)
        statusDetailLabel.textColor = .secondaryLabelColor
        metaLabel.font = NSFont.monospacedSystemFont(ofSize: 11.5, weight: .regular)
        metaLabel.textColor = .secondaryLabelColor
        statusStack.addArrangedSubview(statusTitleLabel)
        statusStack.addArrangedSubview(statusDetailLabel)
        statusStack.addArrangedSubview(metaLabel)
        statusBox.contentView = statusStack
        root.addArrangedSubview(statusBox)
        statusBox.widthAnchor.constraint(equalTo: root.widthAnchor, constant: -40).isActive = true

        // Primary Action Buttons
        let btnRow = NSStackView()
        btnRow.orientation = .horizontal
        btnRow.distribution = .fillEqually
        btnRow.spacing = 10
        loginBtn.bezelStyle = .rounded
        loginBtn.keyEquivalent = "\r"
        loginBtn.target = appDelegate
        loginBtn.action = #selector(AppDelegate.actionLogin)
        yieldBtn.bezelStyle = .rounded
        yieldBtn.target = appDelegate
        yieldBtn.action = #selector(AppDelegate.actionYield)
        btnRow.addArrangedSubview(loginBtn)
        btnRow.addArrangedSubview(yieldBtn)
        root.addArrangedSubview(btnRow)
        btnRow.widthAnchor.constraint(equalTo: root.widthAnchor, constant: -40).isActive = true

        // Mode Box
        let modeBox = NSBox()
        modeBox.title = "运行模式（实时生效）"
        let modeStack = NSStackView()
        modeStack.orientation = .vertical
        modeStack.alignment = .leading
        modeStack.spacing = 8
        modeStack.edgeInsets = NSEdgeInsets(top: 8, left: 10, bottom: 8, right: 10)

        modeRadioSmart.target = appDelegate
        modeRadioSmart.action = #selector(AppDelegate.actionModeSmart)
        modeRadioKeep.target = appDelegate
        modeRadioKeep.action = #selector(AppDelegate.actionModeKeep)
        modeRadioPause.target = appDelegate
        modeRadioPause.action = #selector(AppDelegate.actionModePause)

        modeStack.addArrangedSubview(modeRadioSmart)
        modeStack.addArrangedSubview(modeRadioKeep)
        modeStack.addArrangedSubview(modeRadioPause)
        modeBox.contentView = modeStack
        root.addArrangedSubview(modeBox)
        modeBox.widthAnchor.constraint(equalTo: root.widthAnchor, constant: -40).isActive = true

        // MAB Box
        let mabBox = NSBox()
        mabBox.title = "无感免认证 MAC 管理"
        let mabStack = NSStackView()
        mabStack.orientation = .vertical
        mabStack.alignment = .leading
        mabStack.spacing = 8
        mabStack.edgeInsets = NSEdgeInsets(top: 8, left: 10, bottom: 8, right: 10)

        mabLabel.font = NSFont.monospacedSystemFont(ofSize: 11.5, weight: .regular)
        mabLabel.textColor = .secondaryLabelColor
        mabStack.addArrangedSubview(mabLabel)

        let mabRow = NSStackView()
        mabRow.orientation = .horizontal
        mabRow.spacing = 8
        mabUnbindBtn.bezelStyle = .rounded
        mabUnbindBtn.target = self
        mabUnbindBtn.action = #selector(unbindSelectedMac)
        mabBindBtn.bezelStyle = .rounded
        mabBindBtn.target = appDelegate
        mabBindBtn.action = #selector(AppDelegate.actionBindMac)
        mabRow.addArrangedSubview(mabUnbindPopup)
        mabRow.addArrangedSubview(mabUnbindBtn)
        mabRow.addArrangedSubview(mabBindBtn)
        mabStack.addArrangedSubview(mabRow)

        mabBox.contentView = mabStack
        root.addArrangedSubview(mabBox)
        mabBox.widthAnchor.constraint(equalTo: root.widthAnchor, constant: -40).isActive = true

        // Footer row
        let footRow = NSStackView()
        footRow.orientation = .horizontal
        footRow.spacing = 8
        accountBtn.bezelStyle = .rounded
        accountBtn.target = appDelegate
        accountBtn.action = #selector(AppDelegate.actionConfigureAccount)
        autostartBtn.bezelStyle = .rounded
        autostartBtn.target = appDelegate
        autostartBtn.action = #selector(AppDelegate.actionInstallAgents)
        refreshBtn.bezelStyle = .rounded
        refreshBtn.target = appDelegate
        refreshBtn.action = #selector(AppDelegate.actionRefresh)
        logBtn.bezelStyle = .rounded
        logBtn.target = appDelegate
        logBtn.action = #selector(AppDelegate.actionOpenLogs)

        footRow.addArrangedSubview(accountBtn)
        footRow.addArrangedSubview(autostartBtn)
        footRow.addArrangedSubview(refreshBtn)
        footRow.addArrangedSubview(logBtn)
        root.addArrangedSubview(footRow)
    }

    @objc func unbindSelectedMac() {
        guard let mac = mabUnbindPopup.selectedItem?.representedObject as? String else { return }
        appDelegate?.confirmAndUnbind(mac: mac)
    }

    func update(with snap: StatusSnapshot?, busy: String?, daemonRunning: Bool) {
        let state = snap?.state ?? "unknown"
        let mode = snap?.mode ?? "smart"

        if let b = busy {
            statusTitleLabel.stringValue = "⏳ \(b)..."
        } else {
            switch state {
            case "online": statusTitleLabel.stringValue = "🟢 校园网在线"
            case "kicked": statusTitleLabel.stringValue = "🟠 已被其他设备挤下线（模式一未抢网）"
            case "captive": statusTitleLabel.stringValue = "🟡 需要认证登录"
            case "paused_captive": statusTitleLabel.stringValue = "⏸️ 未登录（自动重连已暂停）"
            case "offline_unknown": statusTitleLabel.stringValue = "⚠️ 未认证或外网异常"
            case "off_campus": statusTitleLabel.stringValue = "⚪ 非西南大学校园网"
            case "no_network": statusTitleLabel.stringValue = "⚪ 未连接网络"
            case "error": statusTitleLabel.stringValue = "🔴 认证异常"
            default: statusTitleLabel.stringValue = "⚪ 正在获取状态..."
            }
        }

        statusDetailLabel.stringValue = snap?.detail ?? ""

        let userStr = (snap?.username?.isEmpty == false) ? snap!.username! : "未配置（请点下方「账号设置」）"
        var metaLines: [String] = []
        metaLines.append("账号: \(userStr)   后台守护: \(daemonRunning ? "运行中" : "未启动")")
        metaLines.append("网卡: \(snap?.iface ?? "-")   IP: \(snap?.local_ip ?? "-")   本机MAC: \(snap?.local_mac ?? "-")")
        if let devs = snap?.online_devices {
            metaLines.append("在线设备: \(devs)/2   套餐: \(snap?.package ?? "-")   剩余: \(snap?.max_leaving_time ?? "-")")
        }
        if let checked = snap?.checked_at {
            metaLines.append("更新时间: \(checked)")
        }
        metaLabel.stringValue = metaLines.joined(separator: "\n")

        autostartBtn.title = daemonRunning ? "✓ 后台自启已开启" : "启用后台自启"

        modeRadioSmart.state = (mode == "smart") ? .on : .off
        modeRadioKeep.state = (mode == "keep") ? .on : .off
        modeRadioPause.state = (mode == "pause") ? .on : .off

        let mabs = snap?.mab_list ?? []
        let mabMax = snap?.mab_max.map(String.init) ?? "2"
        let boundMark = (snap?.has_mab_info == true) ? "已绑定" : "未绑定"
        var mabLines = ["当前认证 MAC: \(snap?.portal_mac ?? "-") (\(boundMark))  ·  已绑 \(mabs.count)/\(mabMax)"]
        for m in mabs {
            mabLines.append("• \(m.mac)  (\(m.create_time ?? "-"))")
        }
        mabLabel.stringValue = mabLines.joined(separator: "\n")

        let prevSelected = mabUnbindPopup.selectedItem?.representedObject as? String
        mabUnbindPopup.removeAllItems()
        if mabs.isEmpty {
            mabUnbindPopup.addItem(withTitle: "无可解绑 MAC")
            mabUnbindPopup.isEnabled = false
            mabUnbindBtn.isEnabled = false
        } else {
            mabUnbindPopup.isEnabled = true
            mabUnbindBtn.isEnabled = true
            for m in mabs {
                mabUnbindPopup.addItem(withTitle: m.mac)
                mabUnbindPopup.lastItem?.representedObject = m.mac
            }
            if let prev = prevSelected, let idx = mabs.firstIndex(where: { $0.mac == prev }) {
                mabUnbindPopup.selectItem(at: idx)
            }
        }
    }
}

class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate {
    var statusItem: NSStatusItem!
    var windowController: ControlWindowController?
    var refreshTimer: Timer?
    var pathMonitor: NWPathMonitor?
    let monitorQueue = DispatchQueue(label: "com.swunet.pathmonitor")
    let actionQueue = DispatchQueue(label: "com.swunet.actions", qos: .userInitiated)

    let appDir = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/SWUNet")
    var statusURL: URL { appDir.appendingPathComponent("status.json") }
    var pidURL: URL { appDir.appendingPathComponent("daemon.pid") }
    var logURL: URL { appDir.appendingPathComponent("swunet.log") }
    var swunetPy: String {
        if let bundled = Bundle.main.resourceURL?.appendingPathComponent("swunet.py").path,
           FileManager.default.fileExists(atPath: bundled) {
            return bundled
        }
        return appDir.appendingPathComponent("swunet.py").path
    }

    var currentStatus: StatusSnapshot?
    var busyMessage: String?

    func isDaemonAlive() -> Bool {
        guard let pidText = try? String(contentsOf: pidURL, encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines),
              let pid = Int32(pidText), pid > 0 else { return false }
        return kill(pid, 0) == 0
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let isBackground = CommandLine.arguments.contains("--background")

        let myPid = ProcessInfo.processInfo.processIdentifier
        let running = NSRunningApplication.runningApplications(withBundleIdentifier: kBundleID)
            .filter { $0.processIdentifier != myPid }
        if !running.isEmpty {
            if !isBackground {
                DistributedNotificationCenter.default().postNotificationName(
                    kShowWindowNotification,
                    object: nil,
                    userInfo: nil,
                    deliverImmediately: true
                )
            }
            NSApp.terminate(nil)
            return
        }

        DistributedNotificationCenter.default().addObserver(
            self,
            selector: #selector(showControlWindow),
            name: kShowWindowNotification,
            object: nil
        )

        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        let menu = NSMenu()
        menu.delegate = self
        statusItem.menu = menu

        NSWorkspace.shared.notificationCenter.addObserver(
            self,
            selector: #selector(handleWake),
            name: NSWorkspace.didWakeNotification,
            object: nil
        )
        NSWorkspace.shared.notificationCenter.addObserver(
            self,
            selector: #selector(handleWake),
            name: NSWorkspace.screensDidWakeNotification,
            object: nil
        )

        let monitor = NWPathMonitor()
        var firstPath = true
        monitor.pathUpdateHandler = { [weak self] _ in
            if firstPath {
                firstPath = false
                return
            }
            self?.signalDaemon(SIGUSR1)
        }
        monitor.start(queue: monitorQueue)
        self.pathMonitor = monitor

        updateFromDisk()
        // If no status file yet (first run after fresh download), refresh immediately
        if currentStatus == nil {
            runCLI(["status"], busyLabel: nil)
        }

        refreshTimer = Timer.scheduledTimer(withTimeInterval: 2.0, repeats: true) { [weak self] _ in
            self?.updateFromDisk()
        }

        if !isBackground {
            showControlWindow()
        }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showControlWindow()
        return true
    }

    @objc func showControlWindow() {
        if windowController == nil {
            windowController = ControlWindowController(delegate: self)
        }
        updateFromDisk()
        windowController?.showWindow(nil)
        windowController?.window?.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc func handleWake() {
        signalDaemon(SIGUSR2)
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) { [weak self] in
            self?.signalDaemon(SIGUSR2)
        }
    }

    func signalDaemon(_ sig: Int32) {
        guard let pidText = try? String(contentsOf: pidURL, encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines),
              let pid = Int32(pidText) else { return }
        kill(pid, sig)
    }

    func updateFromDisk() {
        if let data = try? Data(contentsOf: statusURL),
           let snap = try? JSONDecoder().decode(StatusSnapshot.self, from: data) {
            self.currentStatus = snap
        }
        updateStatusButton()
        windowController?.update(with: currentStatus, busy: busyMessage, daemonRunning: isDaemonAlive())
    }

    func updateStatusButton() {
        guard let button = statusItem.button else { return }
        if let busy = busyMessage {
            button.image = makeSymbol("arrow.triangle.2.circlepath")
            button.title = " \(busy)"
            return
        }

        let state = currentStatus?.state ?? "unknown"
        let mode = currentStatus?.mode ?? "smart"

        switch state {
        case "online":
            if mode == "pause" {
                button.image = makeSymbol("pause.circle")
                button.title = " SWU"
            } else if mode == "keep" {
                button.image = makeSymbol("bolt.horizontal.circle.fill")
                button.title = " SWU"
            } else {
                button.image = makeSymbol("wifi")
                button.title = " SWU"
            }
        case "kicked":
            button.image = makeSymbol("wifi.exclamationmark")
            button.title = " 被挤"
        case "captive", "error":
            button.image = makeSymbol("wifi.exclamationmark")
            button.title = " 待连"
        case "offline_unknown":
            button.image = makeSymbol("wifi.exclamationmark")
            button.title = " 异常"
        case "paused_captive":
            button.image = makeSymbol("pause.circle")
            button.title = " 暂停"
        case "off_campus", "no_network":
            button.image = makeSymbol("wifi.slash")
            button.title = ""
        default:
            button.image = makeSymbol("wifi.slash")
            button.title = " ..."
        }
    }

    func makeSymbol(_ name: String) -> NSImage? {
        let img = NSImage(systemSymbolName: name, accessibilityDescription: "SWUNet")
        img?.isTemplate = true
        return img
    }

    func menuWillOpen(_ menu: NSMenu) {
        updateFromDisk()
        rebuildMenu(menu)
    }

    func rebuildMenu(_ menu: NSMenu) {
        menu.removeAllItems()

        let snap = currentStatus
        let state = snap?.state ?? "unknown"
        let mode = snap?.mode ?? "smart"

        let stateLabel: String
        switch state {
        case "online": stateLabel = "🟢 校园网在线"
        case "kicked": stateLabel = "🟠 已被其他设备挤下线（未抢网）"
        case "captive": stateLabel = "🟡 需要认证登录"
        case "paused_captive": stateLabel = "⏸️ 未登录（已暂停自动重连）"
        case "offline_unknown": stateLabel = "⚠️ 未认证或外网异常"
        case "off_campus": stateLabel = "⚪ 非西南大学校园网"
        case "no_network": stateLabel = "⚪ 未连接网络"
        case "error": stateLabel = "🔴 认证异常"
        default: stateLabel = "⚪ 状态获取中..."
        }

        let header = NSMenuItem(title: stateLabel, action: nil, keyEquivalent: "")
        header.isEnabled = false
        menu.addItem(header)

        if let detail = snap?.detail, !detail.isEmpty {
            let item = NSMenuItem(title: "  \(detail)", action: nil, keyEquivalent: "")
            item.isEnabled = false
            menu.addItem(item)
        }

        var metaParts: [String] = []
        if let ip = snap?.local_ip, !ip.isEmpty { metaParts.append("IP: \(ip)") }
        if let devs = snap?.online_devices, !devs.isEmpty { metaParts.append("在线设备: \(devs)/2") }
        if !metaParts.isEmpty {
            let meta = NSMenuItem(title: "  " + metaParts.joined(separator: "  |  "), action: nil, keyEquivalent: "")
            meta.isEnabled = false
            menu.addItem(meta)
        }

        if let remain = snap?.max_leaving_time, !remain.isEmpty {
            let pkg = snap?.package ?? "套餐"
            let remainItem = NSMenuItem(title: "  \(pkg) · 剩余 \(remain)", action: nil, keyEquivalent: "")
            remainItem.isEnabled = false
            menu.addItem(remainItem)
        }

        menu.addItem(NSMenuItem.separator())

        let openPanel = NSMenuItem(title: "打开控制面板...", action: #selector(showControlWindow), keyEquivalent: "o")
        openPanel.target = self
        menu.addItem(openPanel)

        let loginItem = NSMenuItem(title: "⚡ 立即登录（抢回网络）", action: #selector(actionLogin), keyEquivalent: "l")
        loginItem.target = self
        menu.addItem(loginItem)

        let yieldItem = NSMenuItem(title: "🤝 下线并让出名额（暂停自动连）", action: #selector(actionYield), keyEquivalent: "y")
        yieldItem.target = self
        menu.addItem(yieldItem)

        menu.addItem(NSMenuItem.separator())

        let modeHeader = NSMenuItem(title: "运行模式", action: nil, keyEquivalent: "")
        modeHeader.isEnabled = false
        menu.addItem(modeHeader)

        let mSmart = NSMenuItem(title: "模式一：智能防互挤（唤醒/连网自动登）", action: #selector(actionModeSmart), keyEquivalent: "1")
        mSmart.target = self
        mSmart.state = (mode == "smart") ? .on : .off
        menu.addItem(mSmart)

        let mKeep = NSMenuItem(title: "模式二：常驻自动重连（掉线秒连）", action: #selector(actionModeKeep), keyEquivalent: "2")
        mKeep.target = self
        mKeep.state = (mode == "keep") ? .on : .off
        menu.addItem(mKeep)

        let mPause = NSMenuItem(title: "已暂停（纯手动登录）", action: #selector(actionModePause), keyEquivalent: "0")
        mPause.target = self
        mPause.state = (mode == "pause") ? .on : .off
        menu.addItem(mPause)

        menu.addItem(NSMenuItem.separator())

        let mabs = snap?.mab_list ?? []
        let mabMax = snap?.mab_max.map(String.init) ?? "2"
        let mabParent = NSMenuItem(title: "无感免认证 MAC (\(mabs.count)/\(mabMax))", action: nil, keyEquivalent: "")
        let mabMenu = NSMenu()
        if let curMac = snap?.local_mac, !curMac.isEmpty {
            let curItem = NSMenuItem(title: "本机网卡 MAC: \(curMac)", action: nil, keyEquivalent: "")
            curItem.isEnabled = false
            mabMenu.addItem(curItem)
        }
        if let pMac = snap?.portal_mac, !pMac.isEmpty {
            let boundStr = (snap?.has_mab_info == true) ? "已绑定" : "未绑定"
            let pItem = NSMenuItem(title: "当前认证 MAC: \(pMac) (\(boundStr))", action: nil, keyEquivalent: "")
            pItem.isEnabled = false
            mabMenu.addItem(pItem)
        }
        mabMenu.addItem(NSMenuItem.separator())

        if mabs.isEmpty {
            let emptyItem = NSMenuItem(title: "暂无已绑定免认证设备", action: nil, keyEquivalent: "")
            emptyItem.isEnabled = false
            mabMenu.addItem(emptyItem)
        } else {
            for m in mabs {
                let dateStr = m.create_time ?? ""
                let unbind = NSMenuItem(
                    title: "解绑 \(m.mac) (\(dateStr))",
                    action: #selector(actionUnbindMac(_:)),
                    keyEquivalent: ""
                )
                unbind.target = self
                unbind.representedObject = m.mac
                mabMenu.addItem(unbind)
            }
        }
        mabMenu.addItem(NSMenuItem.separator())
        let bindItem = NSMenuItem(title: "绑定本机当前 MAC 为免认证", action: #selector(actionBindMac), keyEquivalent: "")
        bindItem.target = self
        mabMenu.addItem(bindItem)

        mabParent.submenu = mabMenu
        menu.addItem(mabParent)

        let acctItem = NSMenuItem(title: "⚙️ 账号密码设置...", action: #selector(actionConfigureAccount), keyEquivalent: ",")
        acctItem.target = self
        menu.addItem(acctItem)

        menu.addItem(NSMenuItem.separator())

        let refreshItem = NSMenuItem(title: "刷新状态", action: #selector(actionRefresh), keyEquivalent: "r")
        refreshItem.target = self
        menu.addItem(refreshItem)

        let logItem = NSMenuItem(title: "打开运行日志", action: #selector(actionOpenLogs), keyEquivalent: "")
        logItem.target = self
        menu.addItem(logItem)

        let quitItem = NSMenuItem(title: "退出菜单栏图标", action: #selector(actionQuit), keyEquivalent: "q")
        quitItem.target = self
        menu.addItem(quitItem)
    }

    func runCLI(_ args: [String], busyLabel: String?, notifyTitle: String? = nil) {
        if let label = busyLabel {
            DispatchQueue.main.async {
                self.busyMessage = label
                self.updateStatusButton()
                self.windowController?.update(with: self.currentStatus, busy: label, daemonRunning: self.isDaemonAlive())
            }
        }
        actionQueue.async {
            let proc = Process()
            proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
            proc.arguments = [self.swunetPy] + args
            let pipe = Pipe()
            proc.standardOutput = pipe
            proc.standardError = pipe
            do {
                try proc.run()
                proc.waitUntilExit()
            } catch {
                // ignore
            }
            let outData = pipe.fileHandleForReading.readDataToEndOfFile()
            let output = String(data: outData, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""

            DispatchQueue.main.async {
                self.busyMessage = nil
                self.updateFromDisk()
                if let title = notifyTitle, !output.isEmpty {
                    self.showNotification(title: title, body: output)
                }
            }
        }
    }

    func showNotification(title: String, body: String) {
        let escapedTitle = title.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
        let escapedBody = body.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\"")
        let script = "display notification \"\(escapedBody)\" with title \"\(escapedTitle)\""
        actionQueue.async {
            let p = Process()
            p.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
            p.arguments = ["-e", script]
            try? p.run()
            p.waitUntilExit()
        }
    }

    @objc func actionConfigureAccount() {
        let alert = NSAlert()
        alert.messageText = "设置西南大学校园网账号"
        alert.informativeText = "密码将安全保存在 macOS 系统钥匙串中，不以明文存储。"
        alert.addButton(withTitle: "保存")
        alert.addButton(withTitle: "取消")

        let stack = NSStackView(frame: NSRect(x: 0, y: 0, width: 280, height: 62))
        stack.orientation = .vertical
        stack.spacing = 8

        let userField = NSTextField(frame: NSRect(x: 0, y: 0, width: 280, height: 24))
        userField.placeholderString = "校园网账号（如学号/拼音账号）"
        userField.stringValue = currentStatus?.username ?? ""

        let passField = NSSecureTextField(frame: NSRect(x: 0, y: 0, width: 280, height: 24))
        passField.placeholderString = "校园网密码"

        stack.addArrangedSubview(userField)
        stack.addArrangedSubview(passField)
        alert.accessoryView = stack

        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertFirstButtonReturn {
            let u = userField.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
            let p = passField.stringValue
            if u.isEmpty {
                showNotification(title: "SWUNet", body: "账号不能为空")
                return
            }
            var args = ["config", "--username", u]
            if !p.isEmpty {
                args += ["--password", p]
            }
            runCLI(args, busyLabel: "保存中", notifyTitle: "SWUNet 账号设置")
        }
    }

    @objc func actionInstallAgents() {
        let home = FileManager.default.homeDirectoryForCurrentUser
        let launchDir = home.appendingPathComponent("Library/LaunchAgents")
        let appExe = Bundle.main.executablePath ?? home.appendingPathComponent("Applications/SWUNet.app/Contents/MacOS/SWUNet").path
        let pyPath = swunetPy
        let uid = getuid()

        let daemonPlist = """
        <?xml version="1.0" encoding="UTF-8"?>
        <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
        <plist version="1.0">
        <dict>
            <key>Label</key>
            <string>com.swunet.daemon</string>
            <key>ProgramArguments</key>
            <array>
                <string>/usr/bin/python3</string>
                <string>\(pyPath)</string>
                <string>daemon</string>
            </array>
            <key>RunAtLoad</key>
            <true/>
            <key>KeepAlive</key>
            <true/>
            <key>StandardOutPath</key>
            <string>\(appDir.path)/daemon.stdout.log</string>
            <key>StandardErrorPath</key>
            <string>\(appDir.path)/daemon.stderr.log</string>
        </dict>
        </plist>
        """

        let menuPlist = """
        <?xml version="1.0" encoding="UTF-8"?>
        <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
        <plist version="1.0">
        <dict>
            <key>Label</key>
            <string>com.swunet.menubar</string>
            <key>ProgramArguments</key>
            <array>
                <string>\(appExe)</string>
                <string>--background</string>
            </array>
            <key>RunAtLoad</key>
            <true/>
            <key>KeepAlive</key>
            <false/>
            <key>LimitLoadToSessionType</key>
            <string>Aqua</string>
        </dict>
        </plist>
        """

        actionQueue.async {
            do {
                try FileManager.default.createDirectory(at: launchDir, withIntermediateDirectories: true)
                try FileManager.default.createDirectory(at: self.appDir, withIntermediateDirectories: true)
                let dPath = launchDir.appendingPathComponent("com.swunet.daemon.plist")
                let mPath = launchDir.appendingPathComponent("com.swunet.menubar.plist")
                try daemonPlist.write(to: dPath, atomically: true, encoding: .utf8)
                try menuPlist.write(to: mPath, atomically: true, encoding: .utf8)

                for oldLabel in ["com.david.swunet.daemon", "com.swunet.daemon"] {
                    let p = Process()
                    p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
                    p.arguments = ["bootout", "gui/\(uid)/\(oldLabel)"]
                    try? p.run()
                    p.waitUntilExit()
                }
                let boot = Process()
                boot.executableURL = URL(fileURLWithPath: "/bin/launchctl")
                boot.arguments = ["bootstrap", "gui/\(uid)", dPath.path]
                try? boot.run()
                boot.waitUntilExit()

                DispatchQueue.main.async {
                    self.updateFromDisk()
                    self.showNotification(title: "SWUNet", body: "已启用后台自动守护与开机自启")
                }
            } catch {
                DispatchQueue.main.async {
                    self.showNotification(title: "SWUNet", body: "启用自启失败：\(error.localizedDescription)")
                }
            }
        }
    }

    @objc func actionLogin() {
        runCLI(["login"], busyLabel: "登录中", notifyTitle: "SWUNet 校园网")
    }

    @objc func actionYield() {
        let alert = NSAlert()
        alert.messageText = "确认下线并让出名额？"
        alert.informativeText = "这会暂停本机自动重连并主动退出当前校园网登录，把名额腾给其他设备。"
        alert.addButton(withTitle: "确认让网")
        alert.addButton(withTitle: "取消")
        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertFirstButtonReturn {
            runCLI(["yield"], busyLabel: "下线中", notifyTitle: "SWUNet 校园网")
        }
    }

    @objc func actionModeSmart() {
        runCLI(["mode", "smart"], busyLabel: nil, notifyTitle: "SWUNet 模式切换")
    }

    @objc func actionModeKeep() {
        runCLI(["mode", "keep"], busyLabel: nil, notifyTitle: "SWUNet 模式切换")
    }

    @objc func actionModePause() {
        runCLI(["mode", "pause"], busyLabel: nil, notifyTitle: "SWUNet 模式切换")
    }

    @objc func actionBindMac() {
        let alert = NSAlert()
        alert.messageText = "绑定本机 MAC 为无感免认证？"
        alert.informativeText = "建议先在系统设置 → Wi-Fi 中关闭「私有无线局域网地址」，否则 MAC 变化后免认证会失效。如果已满 2 个名额，需先解绑一个旧 MAC。"
        alert.addButton(withTitle: "确认绑定")
        alert.addButton(withTitle: "取消")
        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertFirstButtonReturn {
            runCLI(["mab", "bind"], busyLabel: "绑定中", notifyTitle: "SWUNet 免认证 MAC")
        }
    }

    @objc func actionUnbindMac(_ sender: NSMenuItem) {
        guard let mac = sender.representedObject as? String else { return }
        confirmAndUnbind(mac: mac)
    }

    func confirmAndUnbind(mac: String) {
        let alert = NSAlert()
        alert.messageText = "解绑免认证 MAC：\(mac)？"
        alert.informativeText = "解绑后该设备下次连接校园网可能需要重新认证。"
        alert.addButton(withTitle: "确认解绑")
        alert.addButton(withTitle: "取消")
        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertFirstButtonReturn {
            runCLI(["mab", "unbind", mac], busyLabel: "解绑中", notifyTitle: "SWUNet 免认证 MAC")
        }
    }

    @objc func actionRefresh() {
        runCLI(["status"], busyLabel: "刷新中")
    }

    @objc func actionOpenLogs() {
        NSWorkspace.shared.open(logURL)
    }

    @objc func actionQuit() {
        NSApplication.shared.terminate(nil)
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let delegate = AppDelegate()
app.delegate = delegate
app.run()
