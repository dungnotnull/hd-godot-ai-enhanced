# CLAUDE.md — godot-ai-enhanced

## Agent Identity
**Name:** Godot AI Enhanced  
**Tagline:** LLM-powered NPC brains, procedural generation, and neural asset tools for the Godot 4 game engine  
**Build Phase:** Phase 0 — Architecture & Research  
**Cluster:** E — AI/ML Applications & Research Tools  
**Upstream:** Godot Engine 4.3-stable (MIT License)

---

## Problem Statement
Godot 4 is a powerful open-source game engine but lacks built-in AI capabilities for dynamic NPC behavior, procedural content generation, and intelligent asset optimization. Game developers must hand-craft NPC dialogue trees, manually design levels, and rely on primitive upscaling for low-resolution assets. This agent forks Godot 4.3-stable and adds a Python AI sidecar that exposes a REST API callable from GDScript: NPC AI brain (Claude/GPT-powered dynamic dialogue with long-term memory), procedural level designer (room layout generation + Stable Diffusion XL textures), neural asset enhancer (Real-ESRGAN 4× upscaling + Bark TTS for NPC voices), and a research advisor that continuously ingests game AI papers from ArXiv, SIGGRAPH, and AIIDE to propose optimization improvements. The longer the agent runs, the smarter it becomes.

---

## Agent Architecture

```
GDScript (Godot 4 Game/Editor)
        │  HTTP calls to localhost:7890
        ↓
┌──────────────────────────────────────────────────────┐
│  GodotAI FastAPI Server (agent/main.py)              │
│  ┌────────────────┐  ┌───────────────────────────┐   │
│  │  Orchestrator  │→ │  Module Router            │   │
│  │  (async loops) │  │  /npc /level /asset       │   │
│  └────────────────┘  │  /research /enhance       │   │
│                       └───────────────────────────┘   │
│  ┌──────────────────────────────────────────────────┐ │
│  │  Domain Modules                                  │ │
│  │  npc_brain.py  procedural_generator.py           │ │
│  │  asset_enhancer.py  research_advisor.py          │ │
│  └──────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────┘
        │              │              │
   LLM API        HuggingFace    Knowledge Base
  (llm_client)  (hf_model_mgr)  (SQLite + FAISS)
        │              │              │
   Claude/GPT   Real-ESRGAN/Bark  SECOND-KNOWLEDGE-BRAIN.md
```

**Execution flow:**
1. GDScript triggers HTTP POST to `/api/v1/npc/dialogue` with NPC ID + player message
2. Orchestrator routes to `npc_brain.py` which retrieves NPC memory from SQLite
3. `llm_client.py` calls Claude API with NPC personality + memory context → dynamic reply
4. Bark TTS (`hf_model_manager.py`) converts reply to audio WAV (optional)
5. Orchestrator returns JSON {reply, audio_b64, emotion} to GDScript in < 800ms
6. Research advisor loop (daily) crawls ArXiv cs.AI + cs.GR + SIGGRAPH → appends to SECOND-KNOWLEDGE-BRAIN.md

---

## Module List (`agent/modules/`)

| File | Responsibility |
|------|---------------|
| `npc_brain.py` | LLM-powered NPC dialogue with personality profiles, conversation memory, emotion detection |
| `procedural_generator.py` | AI level layout generation (room graphs + node metadata) + Stable Diffusion XL texture synthesis |
| `asset_enhancer.py` | Real-ESRGAN 4×/8× neural upscaling for sprites/textures + Bark TTS for NPC voice lines |
| `research_advisor.py` | ArXiv/SIGGRAPH/AIIDE paper crawler → improvement proposals for game AI optimization |

---

## Tools Used (`agent/tools/` inside agent/ subdir)

| File | Responsibility |
|------|---------------|
| `godot_bridge.py` | GDScript ↔ Python HTTP bridge helper (request validation, response serialization) |

---

## Supporting Tools (`tools/`)

| File | Responsibility |
|------|---------------|
| `knowledge_updater.py` | Crawls ArXiv cs.AI+cs.GR, SIGGRAPH papers, AIIDE proceedings → SECOND-KNOWLEDGE-BRAIN.md |
| `llm_client.py` | Unified Claude (primary) / OpenAI (fallback) / Ollama (offline) client with retry + streaming |
| `hf_model_manager.py` | Lazy-loads Real-ESRGAN, Bark, SD-XL, CLIP, MiniLM with CUDA auto-detect + idle unload |

---

## HuggingFace Models

| Model ID | Task | Why Chosen |
|----------|------|-----------|
| `ai-forever/Real-ESRGAN` | 4×/8× texture & sprite upscaling | Best OSS super-resolution; MIT license; 4× upscale in <2s on GPU |
| `suno/bark` | NPC voice synthesis (text→WAV) | Zero-shot voice styles, 20+ speakers, no fine-tuning needed |
| `stabilityai/stable-diffusion-xl-base-1.0` | Procedural texture generation | SDXL produces 1024px game-ready textures; strongest open model |
| `openai/clip-vit-large-patch14` | Image-text asset search & scoring | Standard CLIP baseline; used to score generated textures for relevance |
| `sentence-transformers/all-MiniLM-L6-v2` | NPC memory retrieval (FAISS) | Fast 384-dim embeddings for semantic memory lookup |
| `j-hartmann/emotion-english-distilroberta-base` | NPC emotion classification | Best distilled emotion model; 7-class; lightweight enough for real-time |

---

## LLM API Integration

| Provider | Use Case | Model |
|----------|---------|-------|
| Claude (primary) | NPC dialogue generation, level design descriptions, research synthesis | `claude-opus-4-8` |
| OpenAI (fallback) | Multimodal tasks (image+text for texture scoring), JSON function calling | `gpt-4o` |
| Ollama (offline) | Privacy mode, high-volume low-cost NPC responses | `llama3` / `mistral` |

**Priority order:** Claude → OpenAI → Ollama  
**Env vars:** `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OLLAMA_BASE_URL`

---

## Knowledge Crawl Sources

| Source | Categories / Queries | Frequency |
|--------|---------------------|-----------|
| ArXiv API | cs.AI, cs.GR, cs.LG (game AI, procedural generation, neural rendering) | Daily |
| Semantic Scholar | "NPC behavior trees", "procedural level generation", "game AI reinforcement learning" | Weekly |
| Papers with Code | Leaderboards: super-resolution, image generation, text-to-speech | Weekly |
| SIGGRAPH / ACM | game graphics, neural rendering, procedural content | Weekly |
| AIIDE Proceedings | AI in interactive digital entertainment, NPC planning | Weekly |
| GDC AI talks | Game Developer Conference AI summit transcripts | Weekly |

---

## Active Development Tasks

- [x] Agent architecture design & module planning
- [ ] Upstream Godot 4.3-stable fork & baseline documentation
- [ ] `npc_brain.py` — personality profiles + Claude dialogue loop
- [ ] `procedural_generator.py` — room graph + SD-XL texture pipeline
- [ ] `asset_enhancer.py` — Real-ESRGAN + Bark TTS pipeline
- [ ] `research_advisor.py` — ArXiv crawl + improvement proposal generator
- [ ] `agent/memory/memory_manager.py` — SQLite + FAISS NPC memory
- [ ] FastAPI server with GDScript-compatible endpoints
- [ ] `tools/knowledge_updater.py` — first crawl run
- [ ] Docker deployment stack
- [ ] Test suite (5+ scenarios)
- [ ] GDScript example plugin (`addons/godot_ai/`)
