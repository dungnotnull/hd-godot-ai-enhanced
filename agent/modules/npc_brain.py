"""
npc_brain.py — LLM-powered NPC dialogue with persistent memory and personality
"""

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Optional

log = logging.getLogger("godot_ai.npc_brain")

DEFAULT_PERSONALITY = {
    "name": "Mysterious Stranger",
    "personality": "cryptic, wise, reluctant to share information",
    "speech_style": "speaks in riddles and half-truths",
    "knowledge_domains": ["ancient lore", "hidden paths"],
    "speaker_id": "v2/en_speaker_6",
    "voice_enabled": False,
    "memory_limit": 50,
}

DIALOGUE_SYSTEM_PROMPT = """You are {name}, an NPC in a fantasy RPG game.
Personality: {personality}
Speech style: {speech_style}
You have knowledge about: {knowledge_domains}

Recent memories relevant to this conversation:
{memories}

Rules:
- Reply in 1-3 sentences, staying strictly in character.
- Never reference being an AI or a language model.
- If asked about topics outside your knowledge domains, respond with in-character uncertainty.
- Maximum 120 words per reply.
- Match the player's emotional tone when appropriate."""

MEMORY_SUMMARIZE_PROMPT = """Summarize these NPC conversation memories into 3-5 key facts,
removing duplicates and merging similar memories. Be concise.

Memories:
{memories}

Output format: one fact per line, max 20 words each."""


class NPCBrain:
    def __init__(self, memory, config: dict):
        self.memory = memory
        self.config = config
        self._emotion_pipeline = None
        self._sentence_model = None
        self._faiss_index = None

    def _get_emotion_pipeline(self):
        if self._emotion_pipeline is None:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
            from tools.hf_model_manager import HFModelManager
            mgr = HFModelManager()
            self._emotion_pipeline = mgr.get_pipeline("emotion_detection")
        return self._emotion_pipeline

    def _get_sentence_model(self):
        if self._sentence_model is None:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
            from tools.hf_model_manager import HFModelManager
            mgr = HFModelManager()
            self._sentence_model = mgr.get_model("sentence_similarity")
        return self._sentence_model

    async def upsert_profile(self, profile: dict) -> str:
        npc_id = profile["npc_id"]
        await self.memory.upsert_npc_profile(npc_id, profile)
        log.info(f"NPC profile upserted: {npc_id}")
        return npc_id

    async def get_profile(self, npc_id: str) -> Optional[dict]:
        return await self.memory.get_npc_profile(npc_id)

    async def generate_dialogue(
        self,
        npc_id: str,
        player_message: str,
        include_audio: bool = False,
        context: dict = None,
    ) -> dict:
        profile = await self.memory.get_npc_profile(npc_id) or {
            **DEFAULT_PERSONALITY,
            "npc_id": npc_id,
        }

        memories = await self._retrieve_memories(npc_id, player_message, top_k=5)
        emotion = self._classify_emotion(player_message)

        system_prompt = DIALOGUE_SYSTEM_PROMPT.format(
            name=profile.get("name", npc_id),
            personality=profile.get("personality", DEFAULT_PERSONALITY["personality"]),
            speech_style=profile.get("speech_style", DEFAULT_PERSONALITY["speech_style"]),
            knowledge_domains=", ".join(profile.get("knowledge_domains", [])),
            memories="\n".join(f"- {m}" for m in memories) if memories else "(no prior memories)",
        )

        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
        from tools.llm_client import LLMClient
        llm = LLMClient()

        reply = await llm.complete(
            system=system_prompt,
            user=f'The player says: "{player_message}"',
            max_tokens=150,
            use_case="npc_dialogue",
        )

        asyncio.create_task(
            self._save_memory(npc_id, player_message, reply, emotion)
        )

        audio_b64 = None
        if include_audio and profile.get("voice_enabled", False):
            audio_b64 = await self._synthesize_bark(reply, profile.get("speaker_id", "v2/en_speaker_0"))

        return {
            "reply": reply,
            "emotion": emotion,
            "npc_name": profile.get("name", npc_id),
            "audio_b64": audio_b64,
            "memory_updated": True,
        }

    def _classify_emotion(self, text: str) -> str:
        try:
            pipeline = self._get_emotion_pipeline()
            result = pipeline(text[:512])[0]
            return result["label"]
        except Exception as e:
            log.debug(f"Emotion classification failed: {e}")
            return "neutral"

    async def _retrieve_memories(self, npc_id: str, query: str, top_k: int = 5) -> list[str]:
        try:
            model = self._get_sentence_model()
            query_embedding = model.encode([query], normalize_embeddings=True)[0]
            memories = await self.memory.search_npc_memories(npc_id, query_embedding, top_k=top_k)
            return memories
        except Exception as e:
            log.debug(f"Memory retrieval failed: {e}")
            return await self.memory.get_recent_npc_memories(npc_id, limit=top_k)

    async def _save_memory(self, npc_id: str, player_message: str, reply: str, emotion: str):
        try:
            memory_text = f"Player ({emotion}): {player_message[:100]} | {npc_id}: {reply[:100]}"
            model = self._get_sentence_model()
            embedding = model.encode([memory_text], normalize_embeddings=True)[0]
            await self.memory.add_npc_memory(npc_id, memory_text, embedding.tolist())
        except Exception as e:
            log.warning(f"Failed to save NPC memory: {e}")

    async def _synthesize_bark(self, text: str, speaker_id: str) -> Optional[str]:
        try:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
            from tools.hf_model_manager import HFModelManager
            mgr = HFModelManager()
            audio_array = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: mgr.generate_speech(text, speaker_id),
            )
            if audio_array is None:
                return None
            import io
            import numpy as np
            import scipy.io.wavfile as wav
            buf = io.BytesIO()
            wav.write(buf, 24000, (audio_array * 32767).astype(np.int16))
            import base64
            return base64.b64encode(buf.getvalue()).decode()
        except Exception as e:
            log.warning(f"Bark TTS failed: {e}")
            return None

    async def consolidate_memories(self, npc_id: str, max_memories: int = 50):
        """Merge redundant memories when count exceeds limit"""
        count = await self.memory.get_npc_memory_count(npc_id)
        if count <= max_memories:
            return

        excess = count - max_memories + 10
        old_memories = await self.memory.get_oldest_npc_memories(npc_id, limit=excess * 2)
        if not old_memories:
            return

        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
        from tools.llm_client import LLMClient
        llm = LLMClient()

        summary = await llm.complete(
            system="You are a memory summarizer. Be extremely concise.",
            user=MEMORY_SUMMARIZE_PROMPT.format(memories="\n".join(old_memories)),
            max_tokens=200,
            use_case="memory_consolidation",
        )

        await self.memory.delete_oldest_npc_memories(npc_id, limit=excess * 2)
        model = self._get_sentence_model()
        for fact in summary.strip().split("\n"):
            fact = fact.strip("- ").strip()
            if fact:
                emb = model.encode([fact], normalize_embeddings=True)[0]
                await self.memory.add_npc_memory(npc_id, f"[CONSOLIDATED] {fact}", emb.tolist())

        log.info(f"Consolidated NPC {npc_id} memories: {count} → {max_memories}")
