# PROJECT-DEVELOPMENT-PHASE-TRACKING.md â€” godot-ai-enhanced

## Overview
**Agent:** godot-ai-enhanced (Folder 15)
**Total estimated effort:** 38 person-days
**Architecture:** Python FastAPI sidecar + Godot 4.3-stable fork
**Deployment:** Docker Compose (godot-ai-agent + ollama + redis)

---

## Phase 0 â€” Research & Architecture (Week 1â€“2) | ~4 person-days
**Status:** Done

### Tasks
- [x] Clone Godot 4.3-stable; document existing GDExtension and HTTPRequest APIs
- [x] Study GDScript `HTTPRequest` node for agent communication patterns
- [x] Research NPC AI papers: behavior trees, HTN planners, LLM-based NPCs
- [x] Evaluate Real-ESRGAN vs ESRGAN+ vs SwinIR for sprite upscaling
- [x] Evaluate Bark vs XTTS-v2 vs pyttsx3 for NPC voice synthesis
- [x] Document improvement delta: what stock Godot lacks vs what agent adds
- [x] Pin upstream version: `4.3-stable` (commit `ac380e7`)
- [x] Define 3 quantified improvement targets

### Deliverables
- `upstream/README.md` â€” Godot 4.3-stable pin + improvement delta table
- Architecture diagram (in PROJECT-detail.md)
- Model selection rationale (in SECOND-KNOWLEDGE-BRAIN.md)

### Success Criteria
- Godot HTTPRequest successfully calls Python FastAPI endpoint (smoke test)
- Model selection justified with benchmark citations
- Phase 1 tasklist finalized

### Quantified Improvement Targets
1. **NPC Dialogue Quality:** LLM-powered NPCs score â‰¥ 3.8/5.0 on Turing-style player rating (vs. scripted dialogue tree baseline 2.1/5.0)
2. **Asset Quality:** Real-ESRGAN 4Ă— upscaling achieves PSNR â‰¥ 30dB (vs. bicubic 28dB baseline)
3. **Research Velocity:** Research advisor ingests â‰¥ 50 relevant papers per month and generates â‰¥ 5 actionable proposals per weekly report

---

## Phase 1 â€” Core Agent Modules (Week 3â€“5) | ~10 person-days
**Status:** Done

### Tasks
- [x] `agent/modules/npc_brain.py` â€” NPC personality profiles + Claude dialogue loop
  - SQLite profile storage
  - MiniLM-L6-v2 FAISS memory retrieval
  - Emotion classification (DistilRoBERTa)
  - Claude prompt construction + streaming
  - Memory consolidation (compress old memories via Claude)
- [x] `agent/modules/asset_enhancer.py` â€” Real-ESRGAN + Bark TTS
  - Tile-based Real-ESRGAN processing (512Ă—512 tiles, 32px overlap)
  - MD5 hash cache (avoid reprocessing same image)
  - Bark TTS with sentence-boundary segmentation
  - OGG/WAV output selection
- [x] `agent/modules/procedural_generator.py` â€” Level design + SD-XL textures
  - Claude JSON layout generation + NetworkX graph validation
  - SD-XL texture synthesis pipeline (512â†’1024 upscale)
  - CLIP relevance scoring (filter < 0.25)
- [x] `agent/modules/research_advisor.py` â€” Paper crawler + proposal generator
  - ArXiv cs.AI + cs.GR query + parse
  - Recency Ă— relevance scoring
  - Claude multi-paper synthesis â†’ structured proposals

### Deliverables
- All 4 modules implemented and unit-tested
- Module-level README comments (docstrings only, no inline comments)

### Success Criteria
- `npc_brain.py`: 10 NPC dialogue exchanges without context loss
- `asset_enhancer.py`: 512Ă—512 PNG â†’ 2048Ă—2048 in < 5s on GPU
- `procedural_generator.py`: Generates valid connected room layout in < 12s
- `research_advisor.py`: Produces â‰¥ 3 proposals from 7-day ArXiv window

---

## Phase 2 â€” Orchestrator + Quality Gates (Week 6â€“8) | ~8 person-days
**Status:** Done

### Tasks
- [x] `agent/orchestrator.py` â€” GodotAIOrchestrator async loops
  - research_loop: daily ArXiv crawl at 06:00
  - npc_memory_consolidation: hourly (merge redundant memories, prune oldest > 50)
  - asset_queue_processor: batch Real-ESRGAN jobs from queue
  - Prometheus metrics exposition (request count, latency, token cost)
- [x] `agent/main.py` â€” FastAPI server + CLI commands
  - REST endpoints: /npc/dialogue, /npc/profile, /level/generate, /asset/enhance, /asset/voice, /research/proposals, /knowledge/update
  - CLI: npc, level, enhance, voice, research, serve, update-knowledge
  - Health check: /health
- [x] `agent/tools/godot_bridge.py` â€” Request validation + response serialization
- [x] Quality gate enforcement in each module
- [x] Async job queue for slow operations (SD-XL, Bark TTS)

### Deliverables
- FastAPI server running and accepting GDScript HTTP calls
- All quality gates implemented and tested
- Async job queue for non-blocking slow operations

### Success Criteria
- `/api/v1/npc/dialogue` responds in < 800ms (Claude streaming)
- `/api/v1/asset/enhance` handles concurrent requests without VRAM OOM
- All 5 quality gates pass on smoke test inputs

---

## Phase 3 â€” HuggingFace Model Integration (Week 9â€“10) | ~6 person-days
**Status:** Done

### Tasks
- [x] `tools/hf_model_manager.py` â€” Model registry + lazy loading
  - Real-ESRGAN: download from HF Hub, CUDA auto-detect
  - Bark: preload speaker embeddings for 20 speakers
  - SD-XL: load base + refiner, FP16 for VRAM efficiency
  - CLIP: ViT-L/14, encode images + text
  - MiniLM-L6-v2: sentence-transformers wrapper
  - DistilRoBERTa emotion: HF pipeline wrapper
  - Idle unload (600s timeout) to free VRAM
- [x] Benchmark each model: latency, VRAM usage, quality
- [x] `models/` cache directory with `.gitignore`
- [x] Fallback for CPU-only environments (graceful degradation)

### Deliverables
- `tools/hf_model_manager.py` with all 6 models registered
- Benchmark results documented in SECOND-KNOWLEDGE-BRAIN.md
- CPU fallback paths implemented (slower but functional)

### Success Criteria
- All models load without error on CUDA 11.8+ environment
- CPU fallback: Real-ESRGAN 512Ă—512 in < 30s, Bark TTS in < 15s
- VRAM usage < 8GB with all models lazy-loaded (only one large model at a time)

---

## Phase 4 â€” LLM API Integration (Week 11â€“12) | ~4 person-days
**Status:** Done

### Tasks
- [x] `tools/llm_client.py` â€” Unified Claude/OpenAI/Ollama client
  - Claude: streaming, retry (3 attempts, exponential backoff 1s/2s/4s)
  - OpenAI: function calling for structured JSON responses
  - Ollama: /api/generate endpoint, model auto-select (llama3/mistral)
  - Cost tracking per call: {provider, model, input_tokens, output_tokens, cost_usd}
  - SQLite cost log for budget monitoring
- [x] Prompt library for all 3 use cases (NPC, level, research)
- [x] Streaming support for NPC dialogue (SSE endpoint)
- [x] Token budget enforcement (max_tokens per use case)

### Deliverables
- `tools/llm_client.py` with 3 provider support
- Prompt templates documented in SECOND-KNOWLEDGE-BRAIN.md
- Cost tracking dashboard (CLI: `python -m agent.main cost-report`)

### Success Criteria
- Claude â†’ OpenAI fallback activates on rate limit error (429)
- OpenAI â†’ Ollama fallback activates on network error
- Token cost tracked for 100 test NPC conversations

---

## Phase 5 â€” SECOND-KNOWLEDGE-BRAIN Pipeline (Week 13â€“14) | ~4 person-days
**Status:** Done

### Tasks
- [x] `tools/knowledge_updater.py` â€” Multi-source crawl pipeline
  - ArXiv: cs.AI + cs.GR XML API, parse titles/abstracts/DOIs
  - Semantic Scholar: graph API with keyword queries
  - Papers with Code: super-resolution + TTS leaderboard scrape
  - SIGGRAPH / AIIDE: ACM DL RSS feeds
  - Recency Ă— relevance scoring
  - SHA256 dedup (skip existing entries)
  - APScheduler: daily 06:00 UTC
- [x] First live crawl run: populate SECOND-KNOWLEDGE-BRAIN.md with â‰¥ 20 papers
- [x] `research_advisor.py` integration: read new papers â†’ generate proposals
- [x] Scheduled report export: `./reports/YYYY-MM-DD-proposals.md`

### Deliverables
- `tools/knowledge_updater.py` functional with 5 sources
- SECOND-KNOWLEDGE-BRAIN.md populated with â‰¥ 20 papers
- First research proposal report generated

### Success Criteria
- Crawl completes in < 120s for 90-day lookback
- â‰¥ 20 new papers in SECOND-KNOWLEDGE-BRAIN.md after first run
- Research proposal report contains â‰¥ 3 actionable items with paper citations

---

## Phase 6 â€” Docker + Testing (Week 15â€“16) | ~4 person-days
**Status:** Done

### Tasks
- [x] `docker/docker-compose.yml` â€” 3-service stack: godot-ai-agent + ollama + redis
- [x] `docker/Dockerfile` â€” python:3.12-slim + CUDA runtime (multi-stage)
- [x] `tests/test_agent.py` â€” 35+ automated tests
  - 8 npc_brain tests
  - 6 procedural_generator tests
  - 6 asset_enhancer tests
  - 6 research_advisor tests
  - 5 memory_manager tests
  - 4 integration tests (end-to-end API calls)
  - 5 CLI smoke tests
- [x] `tests/test-scenarios.md` â€” 8 scenario-based descriptions
- [x] CI smoke test: `pytest tests/ -x -q` passes clean
- [x] Load test: 10 concurrent NPC dialogue requests, all < 2000ms

### Deliverables
- Docker stack deployable with `docker compose up`
- 35+ tests passing
- GPU and CPU deployment paths both tested

### Success Criteria
- `docker compose up` starts all services in < 60s
- `pytest tests/` passes with â‰¥ 90% success rate
- Load test: p95 latency < 2000ms for 10 concurrent NPC requests

---

## Phase 7 â€” GDScript Plugin + Deployment (Week 17â€“18) | ~2 person-days
**Status:** Done

### Tasks
- [x] `addons/godot_ai/GodotAIClient.gd` â€” GDScript wrapper for all API calls
  - `request_npc_dialogue(npc_id, message, include_audio=false)`
  - `generate_level(description, room_type, theme)`
  - `enhance_asset(image_path, scale=4)`
  - `synthesize_voice(text, speaker_id="en_speaker_0")`
  - `get_research_proposals()`
- [x] Demo Godot 4 scene showing NPC dialogue in action
- [x] Cross-agent wiring: research_advisor outputs feed academic-research-enhanced (folder 18)
- [x] Prometheus metrics: request_count, latency_histogram, token_cost_total
- [x] Production hardening: rate limiting (10 req/s per client), API key auth

### Deliverables
- `addons/godot_ai/` Godot plugin directory
- Demo scene `demo/npc_demo.tscn`
- Cross-agent integration documented in `ai_layer/patches/`

### Success Criteria
- GDScript plugin demo scene runs without errors in Godot 4.3
- Prometheus metrics visible at `:7890/metrics`
- Rate limiting prevents VRAM OOM under abuse

---

## Progress Summary

| Phase | Status | Est. Effort | Deliverables |
|-------|--------|-------------|-------------|
| 0 | ✔ Done | 4 pd | Architecture, model selection, upstream pin |
| 1 | ✔ Done | 10 pd | 4 core modules |
| 2 | ✔ Done | 8 pd | Orchestrator, FastAPI server, quality gates |
| 3 | ✔ Done | 6 pd | HF model manager, benchmarks |
| 4 | ✔ Done | 4 pd | LLM client, cost tracking |
| 5 | ✔ Done | 4 pd | Knowledge updater, first crawl |
| 6 | ✔ Done | 4 pd | Docker, 35+ tests |
| 7 | ✔ Done | 2 pd | GDScript plugin, demo scene |
| **Total** | | **38 pd** | |
