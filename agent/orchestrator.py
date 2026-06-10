"""
GodotAIOrchestrator — core agent decision loop and module coordinator
Manages async background tasks + routes requests to domain modules
"""

import asyncio
import base64
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

log = logging.getLogger("godot_ai.orchestrator")

ROOT = Path(__file__).resolve().parent.parent


class GodotAIOrchestrator:
    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = config_path or ROOT / "config" / "agent_config.yaml"
        self.config = self._load_config()

        self.npc_brain = None
        self.procedural_generator = None
        self.asset_enhancer = None
        self.research_advisor = None
        self.memory = None

        self._background_tasks: list[asyncio.Task] = []
        self._metrics = {
            "npc_requests": 0,
            "level_requests": 0,
            "enhance_requests": 0,
            "voice_requests": 0,
            "research_requests": 0,
            "total_llm_cost_usd": 0.0,
        }

    def _load_config(self) -> dict:
        try:
            import yaml
            with open(self.config_path) as f:
                return yaml.safe_load(f)
        except Exception:
            return {}

    # ── Lazy Module Initialization ─────────────────────────────────────────

    async def _init_memory(self):
        if self.memory is None:
            from agent.memory.memory_manager import MemoryManager
            self.memory = MemoryManager(
                db_path=ROOT / "cache" / "godot_ai.db",
                faiss_path=ROOT / "cache" / "npc_memory.faiss",
            )
            await self.memory.initialize()

    async def get_npc_brain(self):
        if self.npc_brain is None:
            await self._init_memory()
            from agent.modules.npc_brain import NPCBrain
            self.npc_brain = NPCBrain(memory=self.memory, config=self.config)
        return self.npc_brain

    async def _get_procedural_generator(self):
        if self.procedural_generator is None:
            from agent.modules.procedural_generator import ProceduralGenerator
            self.procedural_generator = ProceduralGenerator(config=self.config)
        return self.procedural_generator

    async def _get_asset_enhancer(self):
        if self.asset_enhancer is None:
            from agent.modules.asset_enhancer import AssetEnhancer
            self.asset_enhancer = AssetEnhancer(
                cache_dir=ROOT / "cache" / "enhanced",
                config=self.config,
            )
        return self.asset_enhancer

    async def _get_research_advisor(self):
        if self.research_advisor is None:
            await self._init_memory()
            from agent.modules.research_advisor import ResearchAdvisor
            self.research_advisor = ResearchAdvisor(
                memory=self.memory,
                knowledge_brain_path=ROOT / "SECOND-KNOWLEDGE-BRAIN.md",
                reports_dir=ROOT / "reports",
                config=self.config,
            )
        return self.research_advisor

    # ── Request Handlers ───────────────────────────────────────────────────

    async def handle_npc_dialogue(
        self,
        npc_id: str,
        player_message: str,
        include_audio: bool = False,
        context: dict = None,
    ) -> dict:
        start_ms = int(time.time() * 1000)
        self._metrics["npc_requests"] += 1

        npc = await self.get_npc_brain()
        result = await npc.generate_dialogue(
            npc_id=npc_id,
            player_message=player_message,
            include_audio=include_audio,
            context=context or {},
        )
        result["response_time_ms"] = int(time.time() * 1000) - start_ms
        return result

    async def generate_level(
        self,
        description: str,
        room_type: str = "dungeon",
        theme: str = "dark fantasy",
        style: str = "pixel art",
        room_count: int = 5,
        include_textures: bool = True,
    ) -> dict:
        start_ms = int(time.time() * 1000)
        self._metrics["level_requests"] += 1

        gen = await self._get_procedural_generator()
        result = await gen.generate(
            description=description,
            room_type=room_type,
            theme=theme,
            style=style,
            room_count=room_count,
            include_textures=include_textures,
        )
        result["generation_time_ms"] = int(time.time() * 1000) - start_ms
        return result

    async def enhance_asset(
        self,
        image_bytes: bytes,
        scale: int = 4,
        denoise_strength: float = 0.5,
        output_format: str = "png",
    ) -> dict:
        start_ms = int(time.time() * 1000)
        self._metrics["enhance_requests"] += 1

        enhancer = await self._get_asset_enhancer()
        result = await enhancer.enhance(
            image_bytes=image_bytes,
            scale=scale,
            denoise_strength=denoise_strength,
            output_format=output_format,
        )
        result["processing_time_ms"] = int(time.time() * 1000) - start_ms
        return result

    async def synthesize_voice(
        self,
        text: str,
        speaker_id: str = "v2/en_speaker_0",
        output_format: str = "wav",
    ) -> dict:
        start_ms = int(time.time() * 1000)
        self._metrics["voice_requests"] += 1

        enhancer = await self._get_asset_enhancer()
        result = await enhancer.synthesize_voice(
            text=text,
            speaker_id=speaker_id,
            output_format=output_format,
        )
        result["processing_time_ms"] = int(time.time() * 1000) - start_ms
        return result

    async def get_research_proposals(
        self,
        days_back: int = 7,
        top_n: int = 5,
    ) -> dict:
        self._metrics["research_requests"] += 1
        advisor = await self._get_research_advisor()
        return await advisor.get_proposals(days_back=days_back, top_n=top_n)

    async def run_knowledge_update(self) -> int:
        sys_path_root = str(ROOT)
        import sys
        if sys_path_root not in sys.path:
            sys.path.insert(0, sys_path_root)
        from tools.knowledge_updater import KnowledgeUpdater
        updater = KnowledgeUpdater(
            knowledge_brain_path=ROOT / "SECOND-KNOWLEDGE-BRAIN.md",
            db_path=ROOT / "cache" / "godot_ai.db",
        )
        count = await updater.run()
        log.info(f"Knowledge update complete: {count} new entries")
        return count

    # ── Background Task Loops ──────────────────────────────────────────────

    async def start_background_tasks(self):
        self._background_tasks = [
            asyncio.create_task(self._research_loop()),
            asyncio.create_task(self._npc_memory_consolidation_loop()),
        ]
        log.info("Background tasks started: research_loop, npc_memory_consolidation_loop")

    async def stop_background_tasks(self):
        for task in self._background_tasks:
            task.cancel()
        await asyncio.gather(*self._background_tasks, return_exceptions=True)
        self._background_tasks.clear()

    async def _research_loop(self):
        """Daily ArXiv crawl at 06:00 UTC + research proposal generation"""
        while True:
            try:
                now = datetime.utcnow()
                next_run = now.replace(hour=6, minute=0, second=0, microsecond=0)
                if now >= next_run:
                    next_run = next_run.replace(day=next_run.day + 1)
                wait_seconds = (next_run - now).total_seconds()
                log.info(f"Research loop: next run in {wait_seconds/3600:.1f}h")
                await asyncio.sleep(wait_seconds)

                log.info("Research loop: starting knowledge update")
                count = await self.run_knowledge_update()

                if count > 0:
                    advisor = await self._get_research_advisor()
                    proposals = await advisor.get_proposals(days_back=1, top_n=5)
                    log.info(f"Research loop: {len(proposals['proposals'])} proposals generated")
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.error(f"Research loop error: {e}")
                await asyncio.sleep(3600)

    async def _npc_memory_consolidation_loop(self):
        """Hourly NPC memory pruning: keep top-50 memories per NPC, merge redundant"""
        while True:
            try:
                await asyncio.sleep(3600)
                if self.memory is not None:
                    await self.memory.consolidate_npc_memories(max_per_npc=50)
                    log.info("NPC memory consolidation complete")
            except asyncio.CancelledError:
                break
            except Exception as e:
                log.error(f"Memory consolidation error: {e}")

    # ── Prometheus Metrics ─────────────────────────────────────────────────

    def get_prometheus_metrics(self) -> str:
        lines = [
            "# HELP godot_ai_npc_requests_total Total NPC dialogue requests",
            "# TYPE godot_ai_npc_requests_total counter",
            f"godot_ai_npc_requests_total {self._metrics['npc_requests']}",
            "# HELP godot_ai_level_requests_total Total level generation requests",
            "# TYPE godot_ai_level_requests_total counter",
            f"godot_ai_level_requests_total {self._metrics['level_requests']}",
            "# HELP godot_ai_enhance_requests_total Total asset enhancement requests",
            "# TYPE godot_ai_enhance_requests_total counter",
            f"godot_ai_enhance_requests_total {self._metrics['enhance_requests']}",
            "# HELP godot_ai_voice_requests_total Total voice synthesis requests",
            "# TYPE godot_ai_voice_requests_total counter",
            f"godot_ai_voice_requests_total {self._metrics['voice_requests']}",
            "# HELP godot_ai_llm_cost_usd_total Total LLM API cost in USD",
            "# TYPE godot_ai_llm_cost_usd_total counter",
            f"godot_ai_llm_cost_usd_total {self._metrics['total_llm_cost_usd']:.6f}",
        ]
        return "\n".join(lines)
