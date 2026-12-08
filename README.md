# Bravia HomeKit (`bravia_homekit`)

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

专为 **Home Assistant + Apple HomeKit** 打造的轻量级 Sony Bravia 电视自定义集成，旨在开箱即用地完整平替 `normen/homebridge-bravia`，让你无需再单独维护 Homebridge。

A lightweight Sony Bravia TV custom integration for Home Assistant tailored for **HomeKit Bridge (Accessory Mode)**, providing a drop-in replacement for `normen/homebridge-bravia`.

---

## 核心特性 / Features

- **统一输入源列表（HDMI / CEC + 已选电视 App）**：
  - 自动发现电视的外部输入源（`extInput:hdmi`、`extInput:cec`）以及已安装的 Android TV / Google TV 应用。
  - 在集成 **配置（Options）** 界面可视化勾选要暴露给 HomeKit 的输入源与 App（例如 `SmartTube`、`Netflix`、`电视家`），保持 Apple Home 下拉列表整洁。
  - 在 HomeKit 中切换时自动路由：外部输入源调用 `set_play_content`，电视 App 调用 `set_active_app` 并维持当前应用状态同步。
- **开箱即用的 iOS 控制中心遥控器**：
  - `media_player` 实体内置监听 HomeKit 的 `homekit_tv_remote_key_pressed` 事件，直接映射 Sony IRCC 按键（上/下/左/右、确认、返回、退出、播放/暂停、快进/快退、上/下一曲、`i` 键），**无需在 HA 中手写任何自动化**。
  - `i`（`information`）键默认映射为 `Home`，可在 Options 中切换为 `Home`、`Options` 或 `Display`。
- **精确音量输出控制**：
  - 支持配置音频输出通道：`speaker`（默认，对应 `homebridge-bravia` 的 `"soundoutput": "speaker"`）、`audioSystem` 或 `headphone`。
- **双模式本地认证**：
  - UI 配置流同时支持 **PSK（预共享密钥，推荐，永不过期）** 与 **PIN（屏幕 4 位配对码，无需修改电视现有配置）**。
- **精简实体设计**：
  - 每台电视仅创建 1 个 `media_player`（`device_class: tv`）和 1 个 `remote` 实体，满足 HomeKit 电视配件及 HA 自动化/仪表板全部需求。

---

## 电视端准备 / TV Prerequisites

1. 在 Sony 电视的 **设置 → 网络** 中开启 **远程启动（Remote Start / Wake-on-LAN）**，确保关机后可通过 HomeKit 唤醒。
2. 如希望使用 **PSK** 认证（推荐）：在 **设置 → 网络 → 家庭网络 → IP 控制** 中将认证设为 **普通和预共享密钥**（或 **预共享密钥**）并设置一个密钥（如 `sony`）。
3. 如不想改动电视设置：可直接使用 **PIN** 模式，添加集成时电视屏幕会自动弹出 4 位配对码。
4. 建议在路由器中为电视分配静态 / DHCP 保留 IP。

---

## 安装步骤 / Installation (HACS)

1. 在 Home Assistant 中打开 **HACS → Integrations（集成）**。
2. 点击右上角 `⋮` → **Custom repositories（自定义存储库）**。
3. 填入仓库地址：`https://github.com/jelinfu/home-assistant-bravia-homekit`，类别选择 **Integration（集成）**，点击添加。
4. 在 HACS 中搜索 **Bravia HomeKit** 并下载，然后**重启 Home Assistant**。

---

## 配置与桥接到 Apple Home / Setup & HomeKit Bridging

### 1. 添加 Bravia HomeKit 集成
1. 前往 **设置 → 设备与服务 → 添加集成**，搜索 **Bravia HomeKit**。
2. 输入电视 IP 地址，选择 **PSK** 或 **PIN** 完成认证。
3. 添加完成后，点击该集成卡片上的 **配置（Configure）**：
   - 勾选需要暴露的 **外部输入源（HDMI / CEC）**。
   - 勾选需要暴露的 **电视应用（Apps）**，例如 `SmartTube`、`Netflix`、`电视家`。
   - 确认 **音量输出目标**（默认为 `speaker`）与 **`i` 键映射**（默认为 `Home`）。

### 2. 通过 HomeKit Bridge（Accessory Mode）暴露到 Apple Home
> Apple HomeKit 规范要求电视（Television）作为独立配件（Accessory Mode）桥接，才能解锁 Apple Home 输入源切换及 iOS 控制中心遥控器（实体音量键 + 方向键）。

1. 前往 **设置 → 设备与服务 → 添加集成**，搜索 **HomeKit Bridge**。
2. 选择包含域时仅勾选 **Media Player**，并**选择「Accessory Mode（配件模式）」**。
3. 在实体列表中只勾选本集成创建的电视 `media_player` 实体（例如 `SONY TV`）。
4. 打开 iPhone **家庭（Home）** App，扫描 HA 通知栏生成的 HomeKit 配对二维码即可完成添加。

---

## 注意事项 / Troubleshooting

- **增删 App 或输入源后 Apple Home 列表未更新**：HomeKit 协议会在本地缓存电视配件的 `InputSource` 列表。在 `Bravia HomeKit` 的选项中增删输入源或 App 后，请前往 **设置 → 设备与服务 → HomeKit Bridge** 对该电视对应的 Bridge 执行一次 **重新加载（Reload）**（若仍未刷新，可重置或重新配对一次该 Bridge）。
- **Android App 当前状态回显**：Sony Bravia 本地 REST API 在运行第三方 Android 应用时通常不返回当前应用名称，因此本集成在通过 HomeKit/HA 启动 App 后会保持乐观状态显示，直到电视切回 HDMI/CEC 或关机。
