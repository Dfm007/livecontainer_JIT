# livecontainer_JIT

LiveContainer + 内置 StikDebug/StikJIT 二合一版，**不含 SideStore**。

## 这是什么

基于第三方项目 [123huaiyy/LiveContainer-Ultimate](https://github.com/123huaiyy/LiveContainer-Ultimate)
v3.8.15.6-ultimate（固定 commit `9b0f90d963b8bcf002bd5d1fc218886afd6068ce`）修改：

- **LiveContainer 3.8.15**：在一个 App 槽位内运行多个客体应用。
- **内置 StikDebug 3.3.0 / StikJIT 2.0.1**：本机开启 JIT，含离线 DDI 与本机无线自配对。
- **移除了内置 SideStore**：不嵌入 SideStoreApp.framework、不注册 `sidestore://` scheme、
  没有 RefreshAll 快捷指令与 SideStore 小组件扩展（少占一个扩展 App ID）。
  客体应用打开 `sidestore://` 时会放行给外部 SideStore。

本仓库只保存 overlay 修改文件（`overlay/`）和构建 workflow；构建时由 GitHub Actions
克隆上游固定 commit、覆盖 overlay 后编译打包，产物为 `LiveContainer-JIT.ipa`，
发布在 [Releases](../../releases) 中。

## 安装与使用

- 本版**没有自刷新能力**。请用外部 SideStore / AltStore 或签名证书安装与刷新；
  免费 Apple ID 签名 7 天过期，需定期刷新。安装/刷新时如弹窗询问扩展，
  选择「保留扩展（Keep App Extensions）」。
- 使用 JIT 前：开启系统「设置 → 隐私与安全性 → 开发者模式」，连接 LocalDevVPN
  （或配置好的本地回环代理），并完成配对（设置 → 性能与 JIT 中心，支持本机无线自配对）。
- 需要 JIT 的客体应用：长按应用 → 设置 → 开启「Launch with JIT」；
  iOS 26+ 且 A15/M2 以上芯片的设备，多数应用还需选择对应的 JIT 启动脚本。

## 构建

推送到 `main` 或手动运行 Actions 中的 **Build LiveContainer-JIT** workflow 即可。
构建在 macOS 环境（Xcode 27.2）完成，并自动校验 IPA 结构（确认无 SideStore、
含 StikDebug/StikJIT/DDI）后发布 Release。

## 协议

本项目基于 LiveContainer、LiveContainer Ultimate、StikDebug/StikJIT 等开源项目，
遵循 **GNU Affero General Public License v3.0（AGPL-3.0）**，见 [LICENSE](LICENSE)。
上游源码与致谢见 LiveContainer Ultimate 仓库。
