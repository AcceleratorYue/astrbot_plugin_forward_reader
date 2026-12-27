> **⚠️ 已归档并入套件**：合并转发阅读（入站展开、卡片摘要与官方服务 `forward-reader`）已并入 [`astrbot_plugin_better_qq_chat` v0.5.0+](https://github.com/AcceleratorYue/astrbot_plugin_better_qq_chat/releases)。
> 本仓库不再单独维护，保留历史版本供参考。

# 合并转发阅读器 (astrbot_plugin_forward_reader)

让 Bot 真正看懂群里的合并转发：自动展开转发记录、附带图片供主模型理解，并通过 AstrBot 4.30.4+ 官方插件服务为上下文感知、主动门控与长期记忆等插件提供统一的转发解析接口。

## 功能特性

- **自动识别直接发送的合并转发**：当群友直接发送合并转发（即使没写任何文字只 @ 了 Bot）时，插件在入口生成结构清晰的转发摘要写入消息文本，避免内核因「消息文本为空」直接丢弃请求，使主模型能够正常阅读并回应。
- **自动展开被引用的合并转发**：群友引用一条合并转发再发问（如「看看这段说了什么」）时，自动通过 `get_msg` + `get_forward_msg` 找到被引用的转发包并完整注入。
- **看图理解**：主模型阅读合并转发时默认附带其中的 **3 张压缩图片**（压缩至最长边 1024px JPEG base64 内嵌，不依赖云端访问本机路径）；可在设置中调整数量或关闭图片附带（纯文本零图片开销）。
- **兼容多层嵌套与富媒体**：支持 NapCat `parseForward` 内联嵌套转发（缩进展示）、图片、表情文字化、B站/小程序分享卡片标题摘要、文件/语音占位等；同时具备外框闭合标记转义与明确的「历史转发记录」提示，避免把包内旧的 @ 或指令当作当前对 Bot 的指令。
- **内核引用文本去重**：当 AstrBot 内核已把引用链文本拼入请求时自动识别去重，不会重复注入两份。
- **手动查看与模型翻页工具**：
  - 指令 `/查看转发`（回复某条合并转发使用，或直接发送自动查找群内最近的合并转发）：`支持 /查看转发 起始序号 条数`，纯本地文字输出，**不调用任何模型**。
  - 工具 `view_forward_record`：当长转发被截断时，允许主模型主动调用分页读取后续条目。
- **官方插件服务 (`ForwardReaderService`)**：严格基于 AstrBot `>=4.30.4` 的 `context.service` 机制发布，供其它插件按需联动。

## 安装与要求

- **AstrBot 版本要求**：`>=4.30.4,<5`（依赖官方插件间服务接口，不向下兼容低版本）。
- **平台适配器**：`aiocqhttp`（OneBot v11，如 NapCat）。

在 WebUI 插件页上传 Release 中的 zip 包（或放入 `data/plugins` 后启用），无需额外配置依赖库（仅使用 AstrBot 已有依赖与 Pillow）。

## 配置说明

所有配置均可在 WebUI 插件配置面板调整，默认值开箱即用：

| 配置项 | 默认 | 说明 |
| --- | --- | --- |
| `enable_auto_inject` | `true` | 自动向主模型注入合并转发内容 |
| `enable_reply_expand` | `true` | 展开被引用的合并转发 |
| `include_images_on_reply` | `true` | 主模型阅读时附带转发包里的图片（关闭则仅 `[图片]` 文字占位） |
| `max_images_per_forward` | `3` | 每条合并转发最多附带图片数 |
| `max_nodes_render` | `40` | 单次注入最多展示节点数 |
| `max_prompt_chars` | `1600` | 单次注入文本最大字符数 |
| `scene_brief_chars` | `200` | 提供给联动插件的短摘要默认长度 |
| `max_forward_depth` | `4` | 嵌套转发最大展示层数 |
| `enable_warmup_cache` / `cache_size` / `cache_ttl_seconds` | `true` / `300` / `7200` | 本地 LRU 缓存与预热开关 |
| `fetch_timeout_seconds` | `4.0` | NapCat `get_forward_msg` 查询超时，失败安静降级不阻塞聊天 |

## 供其它插件调用（官方服务接口）

服务插件 ID：`acceleratoryue/astrbot_plugin_forward_reader`
服务名称：`forward-reader`

在另一个 AstrBot `>=4.30.4` 插件中通过 `await self.context.service.require("acceleratoryue/astrbot_plugin_forward_reader", "forward-reader", timeout=0)` 获取异步服务句柄（建议配合 `try/except` 容错服务未安装或重载窗口期）：

```python
from astrbot.api.star import ServiceUnavailableError

async def summarize_forward(self, event):
    try:
        reader = await self.context.service.require(
            "acceleratoryue/astrbot_plugin_forward_reader",
            "forward-reader",
            timeout=0,
        )
        return await reader.summarize_event(event, max_chars=200)
    except ServiceUnavailableError:
        return ""
```

可用方法：
- `summarize_event(event, max_chars=None) -> str`
- `expand_event(event, max_chars=None, max_nodes=None) -> str`
- `summarize_forward_id(forward_id, max_chars=None) -> str`
- `expand_forward_id(forward_id, offset=0, limit=None, max_chars=None) -> str`
- `has_forward(event) -> bool`（纯本地组件判断，不发网络请求）

> 类型存根同时收录于 `contract/forward-reader/__init__.pyi`，支持 AstrBot 官方服务发现机制。

## 隐私与费用说明

- 本插件本身**从不主动调用任何模型 API**。合并转发内容拉取只使用 OneBot 标准接口 `get_forward_msg` / `get_msg`（走协议端本地/服务器查询，不产生 LLM token 费用）。
- 只有当合并转发进入主模型对话请求时才增加输入文本；图片仅在 `include_images_on_reply` 开启时按 `max_images_per_forward` 数量内嵌。
