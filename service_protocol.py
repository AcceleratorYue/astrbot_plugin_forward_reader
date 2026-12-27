"""ForwardReader 官方插件间服务协议（仅支持 AstrBot >= 4.30.4）。"""

from __future__ import annotations

from typing import Protocol

from astrbot.api.star import service_contract


@service_contract("forward-reader")
class ForwardReaderService(Protocol):
    """合并转发内容解析与摘要服务（所有方法均为异步，纯本地查询不调模型）。"""

    async def summarize_event(self, event: object, max_chars: int | None = None) -> str:
        """摘要当前消息顶层携带的合并转发（供场景、门控、档案使用）。"""

    async def expand_event(
        self, event: object, max_chars: int | None = None, max_nodes: int | None = None
    ) -> str:
        """完整展开当前消息顶层携带的合并转发（含引用到的合并转发）。"""

    async def summarize_forward_id(self, forward_id: str, max_chars: int | None = None) -> str:
        """按 forward_id 获取简短摘要。"""

    async def expand_forward_id(
        self, forward_id: str, offset: int = 0, limit: int | None = None, max_chars: int | None = None
    ) -> str:
        """按 forward_id 分页展开合并转发节点（供工具翻页或长包查阅）。"""

    async def has_forward(self, event: object) -> bool:
        """判断事件是否直接带有合并转发（不发起网络请求）。"""
