# Changelog

## 0.3.4 - 2026-12-02

- 新增 Milky 协议（`nonebot-adapter-milky`）Alconna 兼容支持，运行时保持零适配器强依赖：
  - 新增可选配置 `KUWO_MILKY_MUSIC_SIGN_URL`（兼容 NapCat / LLBot 通用 `musicSignUrl` POST JSON 规范，不内置第三方地址、不走 `KUWO_TRACK_PROXY_URL`，并对日志中的凭据和查询参数脱敏）
  - 通过插件私有 Alconna `MilkyLightApp` 消息段与 `@custom_handler` 惰性导出 Milky `light_app` 音乐卡片，不污染全局 `MusicShare` 导出器
  - Milky 下未配置签名服务、签名接口异常、适配器缺少 `light_app` 或协议端发送 `light_app` 失败时，自动记录警告并降级为 `text` 图文输出，避免回退发送 `[musicshare]`
  - `record` 与 `file` 沿用 Alconna 原生 `MilkyMessageExporter` 路径（`Voice(url=...)` 与 `File(path=..., name=...)`），并在文档中说明 `file://` 同机/共享挂载前提
- 安全与稳定性修复：
  - 为歌曲直链与封面 URL 增加严格的 `http://` / `https://` Scheme 校验（拦截非 HTTP(S) 直链并丢弃非 HTTP(S) 封面或异常相对路径），防止明文上游异常或篡改导致向协议端注入 `file://` URI
  - 补齐 `files.py` 中 `.mgg -> .ogg` 解密分支，与 `SPEC.md` 保持一致
  - 为 `file` 模式发送期间增加缓存文件引用计数 Pin 保护（`pin_track_file`），防止并发缓存清理误删正在上传的文件；并统一收敛缓存与解密路径的 `OSError` 异常处理
- 开发依赖组新增 `nonebot-adapter-milky>=1.2.0`，补充真实 `MilkyMessageExporter` 端到端回归测试与安全/缓存回归测试

## 0.3.3 - 2026-11-10

- 为所有命令增加 `-m/--mode` 参数，允许单次命令临时切换输出方式，不修改全局配置；不传参数时沿用原有默认模式
- 同步 Python / Rust 项目版本与锁文件，Release 工作流使用 maturin `1.16.0`，源码包构建按锁文件同步依赖

## 0.3.2 - 2026-10-27

- 将卡片来源改为`KuwoMusic`。

## 0.3.1 - 2026-10-25

- 将 HTTP 客户端连接超时从 5 秒放宽到 10 秒；读取、写入和连接池等待超时保持 10 秒，不增加自动重试

## 0.3.0 - 2026-10-25

- **Breaking Changes**：搜索结果图片从 `nonebot-plugin-htmlrender` 迁移到 SVG 模板与 Rust `resvg` 渲染，移除 Playwright / Chromium 依赖，不再需要 `RENDER_BACKEND=playwright`
- 插件与发布包不内置字体；使用 `KUWO_RENDER_CUSTOM_FONT` 指定 localstore 插件配置目录中的字体文件名，替代 `KUWO_RENDER_FONT_FILES` / `KUWO_RENDER_FONT_DIRS`；启动时自动生成目录并记录实际路径，配置示例见 `.env.example`
- 自定义字体优先于系统字体，系统字体用于缺字回退；未配置时自动选择可用的 CJK 系统字体，并缓存字体数据库
- 图片列表复用搜索接口封面并发下载后内嵌，增加矢量占位图、`m:ss` 时长和长文本裁剪；搜索结果遵守配置的条数上限
- 限制封面下载大小、解码尺寸、SVG 大小、渲染缩放和画布像素，拒绝压缩封面响应并清理 XML 非法字符；封面异常时使用占位图，没有可用字体或渲染失败时回退文本
- `/kw` 与 `/kwid` 统一使用详情 `albumPic` 作为封面；`/kw` 获取详情封面失败或为空时回退搜索封面，保留音频直链输出
- 歌曲文件下载增加 512 MiB 上限并拒绝压缩响应，失败或取消时清理临时文件；校验歌曲 ID 和缓存路径，缓存清理跳过符号链接
- 图片渲染与 QMC 解密在线程中执行，各自串行处理；任务取消时等待原生工作结束后再释放锁，避免阻塞事件循环或并发操作缓存文件
- 修复 QMC 畸形密钥的 TEA 长度下溢、UTF-8 尾部切片和偏移溢出；远程数字字段为空或畸形时统一返回接口响应异常
- 补充音乐卡片 `MusicShare` JSON、音质与媒体信息的 DEBUG 日志，以及命令、接口返回 ID 和封面来源日志，便于排查歌曲输出异常
- 简化配置校验、命令编排与原生扩展加载，缓存/下载/解密集中于 `files.py`，HTTP 请求保持集中；更新 Python 开发依赖与锁文件
- 完善命令、输出模式、接口异常、缓存、渲染和原生解密回归测试；字体测试使用宿主字体，不分发测试字体

## 0.2.7 - 2026-10-03

- 刷新 Python 与 Rust 依赖锁文件，运行依赖升级至 `nonebot-plugin-alconna>=0.62.1`，Rust 绑定升级至 `pyo3 0.29.3`
- 因 `nonebot-plugin-htmlrender` 0.8 系列存在破坏性更新，暂时将依赖限定为 `>=0.7.1,<0.8` 并重新解析锁文件
- 同步开发依赖版本：`fastapi>=0.142.2,<1.0.0`、`maturin>=1.15.0,<2.0`、`ruff>=0.16.10`、`uvicorn>=0.54.0,<1.0.0`
- 统一构建后端与 Release 工作流的 maturin 版本，CI / sdist 依赖同步增加 `--locked` 约束
- 适配 Ruff 0.16 默认检查规则：清理失效的 `E402` 忽略注释，明确图片渲染失败回退的异常捕获例外，并为测试断言中的拼接字符串补充括号
- 更新开发环境与依赖刷新说明，使用 Python `3.13.16` / Rust `1.99.0` 验证构建和测试

## 0.2.6 - 2026-07-01

- `file` 模式上传文件名改为 `[quality]歌曲名 - 歌手.扩展名`，并保留 Alconna `uniseg` 跨适配器发送路径
- 新增 `KUWO_TRACK_PROXY_URL`，支持仅对歌曲直链接口使用 HTTP/HTTPS 代理并脱敏记录代理认证信息

## 0.2.5 - 2026-06-21

- 升级并验证 `nonebot-plugin-htmlrender>=0.7.1`，图片列表继续使用 `render_html`，未配置 `RENDER_BACKEND=playwright` 时保留文本回退
- 升级并验证 `maturin>=1.14.1`，确认 `maturin develop --release` 可构建并安装 `cp310-abi3` Rust 扩展
- 升级 Rust 扩展依赖 `pyo3` 到 `0.29.0`，并刷新 `Cargo.lock`

## 0.2.4 - 2026-06-18

- 迁移直链接口域名，恢复海外访问
- 移除全局 `X-Forwarded-For` 请求头，不再伪造客户端来源
- 直链接口 `user` 参数改为每次请求随机生成 16 位小写字母/数字字符串
- `file` 模式下载音频直链时使用 `User-Agent: Lavf/57.83.100`，避免 CDN 拒绝默认 HTTP 客户端请求头
- `kwsearch` 图片渲染迁移到 `nonebot-plugin-htmlrender` 0.7.0 推荐的 `render_html` API，并补充 `RENDER_BACKEND=playwright` 配置说明
- 定制 GitHub Issue 模板，按酷我插件命令、输出模式、依赖版本、配置和脱敏日志收集反馈信息

## 0.2.3 - 2026-04-28

- 调整 GitHub Actions 触发条件，`CI` 响应分支 push / PR，但忽略 `v*` tag push，避免发布时同一提交触发重复 CI
- 修复跨平台 CI 中 `nonebot-plugin-htmlrender` 通过 `playwright` 导入时缺少 `greenlet` 的问题，改为正式跨平台运行时依赖

## 0.2.2 - 2026-04-28

- 命令测试改为适配器无关，不再要求测试环境安装 `nonebot-adapter-onebot`
- 按 NoneBot 官方插件规范重构插件入口，顶层固定 `require("nonebot_plugin_alconna")`，并继承其适配器支持列表
- 运行时彻底移除对 `nonebot-adapter-onebot` 的直接依赖，消息发送统一改用 `uniseg`
- 配置统一改为 `get_plugin_config(Config)`，去掉手动读 `.env` 的历史思路
- 配置与数据模型清理为兼容 Pydantic v1 的写法，移除无意义的兼容分支和 `ConfigDict` 风格写法
- `nonebot-plugin-localstore` 改为惰性解析并缓存一次插件缓存目录，避免导入期误调用
- `kwsearch` / `kw` / `kwid` 的用户提示文本统一修正为 UTF-8 正常内容
- 测试基建重写，修复插件在测试收集阶段被提前导入的问题
- 测试环境显式隔离 `localstore` 路径，并在 nonebug 中移除 htmlrender 的 Playwright 生命周期钩子

## 0.2.1 - 2026-04-22

- 新增 `KUWO_TRACK_CACHE_RETENTION_DAYS` 与 `KUWO_TRACK_CACHE_MAX_SIZE_MB`，为 `file` 模式缓存提供按时间和按大小的自动清理策略
- `file` 模式缓存命中时会刷新文件时间，容量清理按最旧文件优先淘汰
- `.mflac` 解密成功后会立即删除中间缓存，减少双份占用
- `0` 值可分别禁用按天数或按大小清理，两个值都为 `0` 时完全关闭自动清理

## 0.2.0 - 2026-04-20

- 为 Rust 原生扩展补充 `_qmc_rs.pyi` 与 `py.typed`，修复 Pylance 对 `_qmc_rs` 的未知导入符号提示
- 强化 CI / Release 工作流，补齐 Rust 格式检查与锁文件约束
- Release 工作流显式固定 Linux `manylinux2014`，并使用 `--compatibility pypi`
- 补充 Rust 原生 `derive_qmc_key` 与 `decrypt_qmc_bytes` 的直接样本测试
- 将 `nonebot_plugin_kuwo/qmc.py` 的核心算法整体迁移为 Rust 扩展
- 使用 `PyO3 + maturin` 暴露原生扩展模块 `nonebot_plugin_kuwo._qmc_rs`
- 保留 Python 包装层 `nonebot_plugin_kuwo/qmc.py`，维持原有 Python API 形状
- `decrypt_mflac_file` 现在由 Rust 原生代码执行，并在原生层释放 GIL
- `pyproject.toml` 切换为 `maturin` build backend，并增加开发依赖 `maturin`
- 更新 `.gitignore`，忽略 Rust 构建产物与本地扩展文件
- 新增 GitHub Actions 工作流，用于 CI 和跨平台 PyPI 发布

## 0.1.3 - 2026-04-19

- 为 `/kw` 和 `/kwid` 增加 `-q/--quality` 选项
- `text` / `card` 输出模式接入音质参数
- 新增 `record` 输出模式
- `record` 模式强制使用 `standard` 音质
- 补充 `record` 模式相关命令测试和配置测试

## 0.1.2 - 2026-04-19

- 为 `/kw` 和 `/kwid` 增加 OneBot V11 自定义音乐卡片输出
- 自定义音乐卡片使用音乐直链作为 `url` 与 `audio`
- 新增 `KUWO_TRACK_RENDER_MODE=text|card`
- 搜索列表渲染配置重命名为 `KUWO_LIST_RENDER_MODE=text|image`
- 增加 `KUWO_TRACK_RENDER_MODE=card` 时的 `kwsearch -> image` 默认联动

## 0.1.1 - 2026-04-09

- 为 `kwsearch` 增加基于 `nonebot-plugin-htmlrender` 的图片列表渲染
- 搜索结果模型新增 `web_albumpic_short` 并支持直接拼接封面 URL
- 图片列表改为直接复用搜索接口封面信息
- 图片渲染失败时自动回退为文本模式
- 为 `kwsearch` 图片链路补充 `debug` / `info` 日志

## 0.1.0 - 2026-04-08

- 使用 `uv` 初始化项目并补齐基础依赖
- 新增 `nonebot_plugin_kuwo` 插件骨架
- 实现 `kwsearch` / `kw搜索` 搜索命令
- 实现 `kw <关键词>` 首条歌曲直链命令
- 实现 `kwid <rid>` 详情与直链命令
- 新增搜索响应模型、异步数据源和文本渲染逻辑
- 新增音质到 `br` 的映射与运行时配置读取
- 增加并发获取封面与单曲信息的链路
- 按 NoneBot 官方发布规范补齐 `require("nonebot_plugin_alconna")` 与适配器继承元数据
- 增加基础单元测试和 nonebug 命令测试
