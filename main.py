"""合并转发阅读器 (AstrBot >= 4.30.4) — 独立插件入口。"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from astrbot import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.provider import ProviderRequest
from astrbot.api.star import Context, Star
from astrbot.core.message.components import Plain

try:
    from .core.fetcher import ForwardFetcher
    from .core.renderer import (
        collect_forward_ids_from_event,
        collect_images,
        prepare_images,
        render_brief,
        render_full_page,
        render_standard,
    )
    from .core.resolver import resolve_event_forwards
    from .service_protocol import ForwardReaderService
except ImportError:  # pragma: no cover
    from core.fetcher import ForwardFetcher  # type: ignore
    from core.renderer import (  # type: ignore
        collect_forward_ids_from_event,
        collect_images,
        prepare_images,
        render_brief,
        render_full_page,
        render_standard,
    )
    from core.resolver import resolve_event_forwards  # type: ignore
    from service_protocol import ForwardReaderService  # type: ignore

LOG = "[ForwardReader]"
SERVICE_PLUGIN_ID = "acceleratoryue/astrbot_plugin_forward_reader"
SERVICE_ID = "forward-reader"
INJECT_MARK = "【合并转发内容开始】"
END_MARK = "【合并转发内容结束】"
EXTRA_BRIEF_KEY = "_forward_reader_brief_block"


class _ForwardReaderServiceImpl(ForwardReaderService):
    """Implements the official ForwardReaderService protocol via internal plugin instance."""

    def __init__(self, plugin: Main) -> None:
        self._plugin = plugin

    async def summarize_event(self, event: object, max_chars: int | None = None) -> str:
        return await self._plugin.service_summarize_event(event, max_chars=max_chars)

    async def expand_event(
        self, event: object, max_chars: int | None = None, max_nodes: int | None = None
    ) -> str:
        return await self._plugin.service_expand_event(event, max_chars=max_chars, max_nodes=max_nodes)

    async def summarize_forward_id(self, forward_id: str, max_chars: int | None = None) -> str:
        p = await self._plugin._fetcher.fetch_forward(forward_id)
        return render_brief(p, max_chars=max_chars or self._plugin._scene_brief_chars())

    async def expand_forward_id(
        self, forward_id: str, offset: int = 0, limit: int | None = None, max_chars: int | None = None
    ) -> str:
        p = await self._plugin._fetcher.fetch_forward(forward_id)
        if offset > 0 or limit is not None:
            return render_full_page(p, offset=offset, limit=limit or 25, max_chars=max_chars or 4000)
        return render_standard(
            p, max_chars=max_chars or self._plugin._max_prompt_chars(), max_nodes=self._plugin._max_nodes()
        )

    async def has_forward(self, event: object) -> bool:
        return bool(collect_forward_ids_from_event(event))


class Main(Star):
    def __init__(self, context: Context, config: Any = None) -> None:
        super().__init__(context)
        self.context = context
        self.config = config if config is not None else {}
        self._conf = self._load_cfg(self.config)
        self._fetcher = self._make_fetcher()

    @staticmethod
    def _load_cfg(raw: Any) -> dict[str, Any]:
        defaults: dict[str, Any] = {
            "enable_auto_inject": True,
            "enable_reply_expand": True,
            "include_images_on_reply": True,
            "max_images_per_forward": 3,
            "max_nodes_render": 40,
            "max_prompt_chars": 1600,
            "scene_brief_chars": 200,
            "max_forward_depth": 4,
            "max_get_forward_calls": 6,
            "enable_warmup_cache": True,
            "cache_size": 300,
            "cache_ttl_seconds": 7200,
            "fetch_timeout_seconds": 4.0,
            "enable_manual_command": True,
            "enable_llm_tool": True,
        }
        out = dict(defaults)
        if isinstance(raw, dict):
            for k in out:
                if k in raw and raw[k] is not None:
                    out[k] = raw[k]
        elif raw is not None:
            getter = getattr(raw, "get", None)
            if callable(getter):
                for k in out:
                    v = getter(k, None)
                    if v is not None:
                        out[k] = v
        for bkey in (
            "enable_auto_inject",
            "enable_reply_expand",
            "include_images_on_reply",
            "enable_warmup_cache",
            "enable_manual_command",
            "enable_llm_tool",
        ):
            val = out[bkey]
            out[bkey] = val if isinstance(val, bool) else str(val).strip().lower() in ("true", "1", "yes", "on")
        for ikey in (
            "max_images_per_forward",
            "max_nodes_render",
            "max_prompt_chars",
            "scene_brief_chars",
            "max_forward_depth",
            "max_get_forward_calls",
            "cache_size",
            "cache_ttl_seconds",
        ):
            try:
                out[ikey] = int(out[ikey])
            except Exception:  # noqa: BLE001
                pass
        try:
            out["fetch_timeout_seconds"] = float(out["fetch_timeout_seconds"])
        except Exception:  # noqa: BLE001
            out["fetch_timeout_seconds"] = 4.0
        return out

    def _make_fetcher(self) -> ForwardFetcher:
        return ForwardFetcher(
            cache_size=max(20, self._cfg_int("cache_size", 300)),
            cache_ttl=max(60.0, float(self._cfg_int("cache_ttl_seconds", 7200))),
            timeout_seconds=max(1.0, float(self._conf.get("fetch_timeout_seconds", 4.0))),
            max_network_calls=max(1, self._cfg_int("max_get_forward_calls", 6)),
        )

    def _get_cfg(self, key: str, default: Any = None) -> Any:
        return self._conf.get(key, default)

    def _cfg_int(self, key: str, default: int) -> int:
        try:
            return int(self._conf.get(key, default))
        except Exception:  # noqa: BLE001
            return default

    def _scene_brief_chars(self) -> int:
        return max(80, self._cfg_int("scene_brief_chars", 200))

    def _max_prompt_chars(self) -> int:
        return max(200, self._cfg_int("max_prompt_chars", 1600))

    def _max_nodes(self) -> int:
        return max(5, self._cfg_int("max_nodes_render", 40))

    # ------------------------------------------------------------------
    # Lifecycle (official plugin service >=4.30.4)
    # ------------------------------------------------------------------
    async def initialize(self) -> None:
        try:
            self.context.service.provide((ForwardReaderService, _ForwardReaderServiceImpl(self)))
            logger.info(f"{LOG} 官方插件服务已发布: {SERVICE_PLUGIN_ID}:{SERVICE_ID}")
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"{LOG} 发布官方插件服务失败: {exc}")

    async def terminate(self) -> None:
        self._fetcher.clear_cache()

    # ------------------------------------------------------------------
    # Observation & prompt injection
    # ------------------------------------------------------------------
    @filter.event_message_type(filter.EventMessageType.ALL, priority=500000)
    async def on_message_observe(self, event: AstrMessageEvent) -> None:
        """高优先级入口：对顶层直接携带的合并转发注入精简文本并预热缓存。

        目的：
        1) 纯合并转发（event.message_str 原为空字符串）不会被内核 pipeline 以「空消息」丢弃，
           群友发「合并转发 + @Bot」时主模型能够正常收到请求；
        2) 将精简外框文本写入字符串属性（不往 message 列表新增组件、不覆盖用户原文字），
           使下游 context_aware 等场景插件也能看到转发概要。
        """
        if not self._get_cfg("enable_auto_inject", True):
            return
        try:
            direct_fids = collect_forward_ids_from_event(event)
            if not direct_fids:
                return
            max_chars = min(800, max(200, self._scene_brief_chars() * 3))
            direct, _ = await resolve_event_forwards(self._fetcher, event, include_reply=False)
            if not direct:
                return
            blocks = [
                render_standard(
                    p,
                    label="合并转发",
                    max_chars=max_chars,
                    max_nodes=20,
                    max_depth=self._cfg_int("max_forward_depth", 4),
                )
                for p in direct[:2]
            ]
            block_text = "\n\n".join(blocks)
            event.set_extra(EXTRA_BRIEF_KEY, block_text)
            current_ms = str(getattr(event, "message_str", "") or "").strip()
            if INJECT_MARK not in current_ms:
                try:
                    event.message_str = f"{current_ms}\n\n{block_text}".strip() if current_ms else block_text
                except Exception:  # noqa: BLE001
                    pass
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"{LOG} on_message_observe 失败（已忽略）: {type(exc).__name__}: {exc}")

    @filter.on_llm_request(priority=80000)
    async def on_llm_request_inject(self, event: AstrMessageEvent, req: ProviderRequest) -> None:
        """主模型请求前确保完整转发内容注入，并附带包内压缩图片（默认 3 张，可配开关与数量）。"""
        if not self._get_cfg("enable_auto_inject", True):
            return
        try:
            include_reply = bool(self._get_cfg("enable_reply_expand", True))
            direct, quoted = await resolve_event_forwards(self._fetcher, event, include_reply=include_reply)
            all_payloads = list(direct) + list(quoted)
            if not all_payloads:
                return

            prompt = str(getattr(req, "prompt", "") or "")
            # If on_message_observe injected a brief block into message_str (hence req.prompt), replace it
            # with the richer full block so main model gets complete context without duplicate blocks.
            saved_brief = str(event.get_extra(EXTRA_BRIEF_KEY) or "")
            if saved_brief and saved_brief in prompt:
                prompt = prompt.replace(saved_brief, "", 1).strip()

            append_blocks: list[str] = []
            for p in direct:
                if self._already_in_kernel_quoted(p, prompt):
                    continue
                append_blocks.append(
                    render_standard(
                        p,
                        max_chars=self._max_prompt_chars(),
                        max_nodes=self._max_nodes(),
                        max_depth=self._cfg_int("max_forward_depth", 4),
                    )
                )

            for p in quoted if include_reply else []:
                if self._already_in_kernel_quoted(p, prompt):
                    continue
                append_blocks.append(
                    render_standard(
                        p,
                        label="被引用的合并转发",
                        max_chars=self._max_prompt_chars(),
                        max_nodes=self._max_nodes(),
                        max_depth=self._cfg_int("max_forward_depth", 4),
                    )
                )

            req.prompt = (prompt.rstrip() + "\n\n" + "\n\n".join(append_blocks)).strip() if append_blocks else prompt

            # Attach compressed images from forward content
            if self._get_cfg("include_images_on_reply", True):
                try:
                    max_imgs = max(0, self._cfg_int("max_images_per_forward", 3))
                    if max_imgs > 0 and self._model_supports_image(event, req):
                        srcs: list[str] = []
                        for p in all_payloads:
                            for s in collect_images(p.nodes, max_imgs):
                                if s not in srcs:
                                    srcs.append(s)
                        uris = await prepare_images(srcs[:max_imgs], event)
                        if uris:
                            existing = [str(u) for u in (getattr(req, "image_urls", None) or []) if str(u)]
                            merged = list(existing)
                            for u in uris:
                                if u not in merged:
                                    merged.append(u)
                            req.image_urls = merged[:12]
                            note = f"[提示：图片列表后部额外附带了合并转发中的 {len(uris)} 张图片供查看。]\n"
                            if note not in req.prompt:
                                req.prompt = note + req.prompt
                except Exception as exc:  # noqa: BLE001
                    logger.debug(f"{LOG} 附带转发图片失败（已忽略，不影响文本阅读）: {exc}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"{LOG} on_llm_request 注入合并转发失败（不影响主请求）: {type(exc).__name__}: {exc}")

    def _model_supports_image(self, event: AstrMessageEvent, req: ProviderRequest) -> bool:
        """Best-effort provider modalities check; permissive True when unknown."""
        try:
            provider = None
            req_model = getattr(req, "model", None)
            if req_model and callable(getattr(self.context, "get_provider_by_id", None)):
                provider = self.context.get_provider_by_id(req_model)
            if provider is None:
                ev_prov = event.get_extra("_forward_reader_provider")
                if ev_prov is not None:
                    provider = ev_prov
            pcfg = getattr(provider, "provider_config", None) if provider is not None else None
            if isinstance(pcfg, dict):
                modalities = pcfg.get("modalities")
                if isinstance(modalities, list) and modalities:
                    return "image" in modalities
        except Exception:  # noqa: BLE001
            pass
        return True

    @staticmethod
    def _already_in_kernel_quoted(p: Any, text: str) -> bool:
        """Detect whether kernel <Quoted Message> already expanded these forward texts."""
        if "<Quoted Message>" not in text or not p.ok or not p.nodes:
            return False
        bits: list[str] = []
        for nd in p.nodes[:4]:
            body = "".join(nd.segments).replace("\n", " ").strip()[:25]
            if len(body) >= 5 and not body.startswith("["):
                bits.append(body)
        if len(bits) < 2:
            return False
        qpart = text.split("<Quoted Message>")[1]
        if "</Quoted Message>" in qpart:
            qpart = qpart.split("</Quoted Message>")[0]
        hits = sum(1 for b in bits if b in qpart)
        return hits >= max(2, len(bits) - 1)

    # ------------------------------------------------------------------
    # Service implementation helpers
    # ------------------------------------------------------------------
    async def service_summarize_event(self, event: object, max_chars: int | None = None) -> str:
        try:
            direct, quoted = await resolve_event_forwards(self._fetcher, event, include_reply=True)
            items = direct or quoted
            if not items:
                return ""
            mc = max_chars or self._scene_brief_chars()
            return " ".join(render_brief(p, max_chars=mc, max_depth=self._cfg_int("max_forward_depth", 4)) for p in items[:2])
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"{LOG} service_summarize_event error: {exc}")
            return ""

    async def service_expand_event(
        self, event: object, max_chars: int | None = None, max_nodes: int | None = None
    ) -> str:
        try:
            direct, quoted = await resolve_event_forwards(self._fetcher, event, include_reply=True)
            all_p = direct + quoted
            if not all_p:
                return ""
            mc = max_chars or self._max_prompt_chars()
            mn = max_nodes or self._max_nodes()
            return "\n\n".join(
                render_standard(p, max_chars=mc, max_nodes=mn, max_depth=self._cfg_int("max_forward_depth", 4))
                for p in all_p[:4]
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"{LOG} service_expand_event error: {exc}")
            return ""

    # ------------------------------------------------------------------
    # Manual command & LLM tool
    # ------------------------------------------------------------------
    async def _find_recent_forward_in_buffer(self, event: AstrMessageEvent) -> str:
        """Find most recent forward id from recent group message history (NapCat local API, no model)."""
        bot = getattr(event, "bot", None)
        ca = getattr(getattr(bot, "api", None), "call_action", None) or getattr(bot, "call_action", None)
        gid = str(event.get_group_id() or "")
        if not callable(ca) or not gid:
            return ""
        try:
            ret = await asyncio.wait_for(
                ca("get_group_msg_history", group_id=int(gid) if gid.isdigit() else gid, count=40, parse_mult_msg=False),
                timeout=self._fetcher.timeout_seconds,
            )
            data = ret.get("data") if isinstance(ret, dict) and isinstance(ret.get("data"), dict) else ret
            msgs = data.get("messages") if isinstance(data, dict) else []
            if not isinstance(msgs, list):
                return ""
            for m in reversed(msgs):
                chain = (m.get("message") or []) if isinstance(m, dict) else []
                if isinstance(chain, str):
                    mm = re.search(r"\[CQ:forward,id=([^\]]+)\]", chain)
                    if mm:
                        return mm.group(1).strip()
                elif isinstance(chain, list):
                    for seg in chain:
                        if isinstance(seg, dict) and str(seg.get("type") or "").lower() == "forward":
                            fid = str((seg.get("data") or {}).get("id") or "")
                            if fid:
                                return fid
        except Exception:  # noqa: BLE001
            return ""
        return ""

    async def _read_target_forward_payload(self, event: AstrMessageEvent):
        direct_fids = collect_forward_ids_from_event(event)
        outer_mid = str(getattr(getattr(event, "message_obj", None), "message_id", "") or "")
        if direct_fids:
            return await self._fetcher.fetch_forward(direct_fids[0], event=event, outer_message_id=outer_mid)
        _direct, quoted = await resolve_event_forwards(self._fetcher, event, include_reply=True)
        if quoted:
            return quoted[0]
        fid = await self._find_recent_forward_in_buffer(event)
        if fid:
            return await self._fetcher.fetch_forward(fid, event=event)
        return None

    @filter.command("查看转发", priority=100)
    async def cmd_view_forward(self, event: AstrMessageEvent, offset: int = 0, limit: int = 30):
        """查看合并转发的文字内容（回复合并转发使用，或 /查看转发 起始序号 条数）。"""
        if not self._get_cfg("enable_manual_command", True):
            return
        try:
            offset_v = max(0, int(offset or 0))
        except Exception:  # noqa: BLE001
            offset_v = 0
        try:
            limit_v = max(1, min(100, int(limit or 30)))
        except Exception:  # noqa: BLE001
            limit_v = 30

        payload = await self._read_target_forward_payload(event)
        if payload is None or not payload.ok or not payload.nodes:
            yield event.chain_result([Plain("没有读到可展开的合并转发（未找到转发包，或转发已过期）。")])
            return
        text = render_full_page(payload, offset=offset_v, limit=limit_v, max_chars=3000)
        chunks: list[str] = []
        cur = ""
        for line in text.splitlines():
            if len(cur) + len(line) + 1 > 1400 and cur:
                chunks.append(cur)
                cur = line
            else:
                cur = f"{cur}\n{line}" if cur else line
        if cur:
            chunks.append(cur)
        for ch in chunks[:4]:
            yield event.chain_result([Plain(ch)])

    @filter.llm_tool(name="view_forward_record")
    async def tool_view_forward_record(
        self,
        event: AstrMessageEvent,
        offset: int = 0,
        limit: int = 25,
    ):
        """分页读取当前对话中的合并转发原文，用于当合并转发内容被截断时继续查看后面的记录。纯文本查询，不额外注入图片。

        Args:
            offset(int): 从第几条记录开始读取（从 0 开始，首次补看省略部分可填提示中的剩余起始序号）。
            limit(int): 本次读取多少条（建议 15～30 条，最大 60 条）。
        """
        from mcp.types import CallToolResult, TextContent

        def _ret(txt: str) -> CallToolResult:
            return CallToolResult(content=[TextContent(type="text", text=txt)])

        if not self._get_cfg("enable_llm_tool", True):
            return _ret("合并转发翻页工具未开启。")
        try:
            off = max(0, int(offset or 0))
            lim = max(1, min(60, int(limit or 25)))
        except Exception:  # noqa: BLE001
            off, lim = 0, 25

        payload = await self._read_target_forward_payload(event)
        if payload is None or not payload.ok or not payload.nodes:
            return _ret("未能获取到当前对话中的合并转发内容（可能没有转发包，或该转发已过期不可读取）。")
        return _ret(render_full_page(payload, offset=off, limit=lim, max_chars=4500))
