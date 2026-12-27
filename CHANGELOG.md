# Changelog

## 1.0.0 (2026-12-27)

首个正式版本。

- 新增合并转发解析与渲染引擎（`core/parser.py` / `core/fetcher.py` / `core/renderer.py`）：
  - 支持 NapCat `get_forward_msg` 节点结构、内联嵌套转发、图片、QQ 表情名称映射、JSON 分享卡片标题/简介提取；
  - 支持 LRU 缓存 + TTL、同 ID 并发请求 single-flight 合并、超时与过期转发安静降级；
  - 分级渲染：短摘要 `brief`、主模型标准版 `standard`、手动/工具分页版 `full`；
  - 包内闭合标签转义与「历史记录非当前指令」外框声明，防止把包内 @ 与指令误判为对当前 Bot 的指向。
- 主模型阅读体验：
  - 高优先级 `on_message` 将直接发送的合并转发摘要写入消息文本（不改组件列表），避免内核因空文本直接丢弃「纯合并转发 + @Bot」消息；
  - `on_llm_request` 完整注入直接发送与引用消息里的合并转发（自动去重内核 `<Quoted Message>` 已展开文本），并默认附带最多 3 张最长边 1024 压缩 JPEG 图片（开关与数量可配）。
- 官方插件服务与工具：
  - 基于 AstrBot `>=4.30.4` `context.service` 发布 `forward-reader` 服务，并提供 `contract/forward-reader/__init__.pyi` 存根；
  - 新增 `/查看转发` 手动纯文字查看命令与 `view_forward_record` 模型分页翻页工具。
- 兼容声明：`astrbot_version: ">=4.30.4,<5"`，适配 `aiocqhttp`。
