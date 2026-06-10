# PROJECT-detail.md — godot-ai-enhanced

## Executive Summary

godot-ai-enhanced forks Godot Engine 4.3-stable (MIT) and layers a Python AI sidecar server on top. Game developers access AI capabilities directly from GDScript via HTTP calls to a local FastAPI server running at `localhost:7890`. The AI layer adds four core capabilities not present in stock Godot: (1) LLM-powered NPC brain with persistent long-term memory and dynamic dialogue, (2) AI procedural level designer that generates room graphs and Stable Diffusion XL textures from text descriptions, (3) neural asset enhancer using Real-ESRGAN upscaling and Bark TTS for NPC voice synthesis, and (4) a research advisor agent that crawls ArXiv, SIGGRAPH, and AIIDE daily to ingest the latest game AI papers and propose concrete optimization improvements — feeding a self-improving SECOND-KNOWLEDGE-BRAIN.md knowledge base.

**Upstream fork:** Godot Engine 4.3-stable (commit tag `4.3-stable`, August 2024)  
**Improvement delta:** Zero modifications to Godot's C++/GDScript source. All AI features live in the Python sidecar. GDScript communicates via `HTTPRequest` node calls to `http://localhost:7890/api/v1/`.

---

## Target Users & Use Cases

| User | Trigger | Agent Response |
|------|---------|---------------|
| Game developer | NPC receives player dialogue in-game | Agent returns LLM-generated contextual reply with NPC personality + memory in < 800ms |
| Game developer | Describe a dungeon room type in the editor | Agent returns JSON room layout graph + spawns Stable Diffusion XL texture variants |
| Artist | Drop low-res 256×256 sprite into Godot editor | Agent returns 1024×1024 Real-ESRGAN enhanced sprite in < 3s |
| Game developer | NPC needs voiced dialogue lines | Agent synthesizes Bark TTS audio WAV from text, returns base64 encoded |
| Technical director | Weekly | Research advisor report lands in `/reports/` with top-5 game AI improvement proposals from latest papers |

---

## Agent Architecture (ASCII)

```
┌─────────────────────────────────────────────────────────────────┐
│  Godot 4.3 Editor / Game Runtime (GDScript)                    │
│  addons/godot_ai/GodotAIClient.gd                              │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  GodotAIClient.request_npc_dialogue(npc_id, message)    │  │
│  │  GodotAIClient.generate_level(description, room_type)   │  │
│  │  GodotAIClient.enhance_asset(image_path, scale=4)       │  │
│  │  GodotAIClient.synthesize_voice(text, speaker_id)       │  │
│  └──────────────────┬───────────────────────────────────────┘  │
└─────────────────────┼───────────────────────────────────────────┘
                      │  HTTP POST (JSON)
                      ↓  localhost:7890
┌─────────────────────────────────────────────────────────────────┐
│  GodotAI FastAPI Server (agent/main.py)                        │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │  GodotAIOrchestrator (agent/orchestrator.py)               │ │
│  │  - research_loop: daily ArXiv crawl + proposal generation  │ │
│  │  - npc_memory_consolidation: hourly SQLite compaction      │ │
│  │  - asset_queue_processor: batch Real-ESRGAN jobs           │ │
│  └──────────────────┬─────────────────────────────────────────┘ │
│                     │ lazy init                                   │
│  ┌──────────────────┼─────────────────────────────────────────┐ │
│  │  Domain Modules  ↓                                         │ │
│  │  ┌─────────────────┐  ┌──────────────────────────────────┐ │ │
│  │  │  npc_brain.py   │  │  procedural_generator.py         │ │ │
│  │  │  - personality  │  │  - room graph (NetworkX)         │ │ │
│  │  │  - memory FAISS │  │  - SD-XL texture synthesis       │ │ │
│  │  │  - emotion cls  │  │  - CLIP relevance scoring        │ │ │
│  │  │  - Claude call  │  │  - JSON layout export            │ │ │
│  │  └─────────────────┘  └──────────────────────────────────┘ │ │
│  │  ┌─────────────────┐  ┌──────────────────────────────────┐ │ │
│  │  │ asset_enhancer  │  │  research_advisor.py             │ │ │
│  │  │ - Real-ESRGAN   │  │  - ArXiv/SIGGRAPH crawl          │ │ │
│  │  │ - Bark TTS      │  │  - paper scoring + ranking       │ │ │
│  │  │ - batch queue   │  │  - LLM proposal generation       │ │ │
│  │  └─────────────────┘  └──────────────────────────────────┘ │ │
│  └────────────────────────────────────────────────────────────┘ │
└──────────────┬──────────────────┬──────────────────────────────┘
               │                  │
     ┌─────────▼────────┐  ┌─────▼──────────────────┐
     │  LLM API         │  │  HuggingFace Models    │
     │  Claude/GPT/Ollama│  │  Real-ESRGAN/Bark      │
     │  (tools/llm_client│  │  SD-XL/CLIP/MiniLM    │
     └──────────────────┘  └────────────────────────┘
               │                  │
     ┌─────────▼──────────────────▼──────────────────┐
     │  Memory Layer                                  │
     │  SQLite: npc_profiles, conversations,          │
     │          level_layouts, asset_cache            │
     │  FAISS:  NPC memory semantic index             │
     │  Files:  SECOND-KNOWLEDGE-BRAIN.md             │
     └────────────────────────────────────────────────┘
```

---

## Full Module Catalog

### `agent/modules/npc_brain.py`
**Responsibility:** LLM-powered NPC dialogue system with persistent memory and personality  
**Inputs:** npc_id (str), player_message (str), context (dict, optional)  
**Outputs:** {reply: str, emotion: str, audio_b64: str|null, memory_updated: bool}  
**Tools called:** llm_client.py (Claude), hf_model_manager.py (Bark TTS, emotion classifier), memory_manager.py  
**Quality gate:** Reply must be < 400 tokens; emotion confidence > 0.6; latency < 800ms (GPU) / 2000ms (CPU)

**NPC Profile structure:**
```json
{
  "npc_id": "innkeeper_mira",
  "name": "Mira",
  "personality": "warm, gossip-prone, secretly knows about the thieves guild",
  "speech_style": "casual with old-world expressions",
  "knowledge_domains": ["local politics", "tavern rumors", "merchant routes"],
  "speaker_id": "bark_v9/en_speaker_1",
  "memory_limit": 50
}
```

**Dialogue flow:**
1. Load NPC profile from SQLite (or create if first encounter)
2. Retrieve top-5 relevant memories via FAISS cosine similarity
3. Classify player message emotion (DistilRoBERTa)
4. Build Claude prompt: system=personality+memories, user=player_message
5. Call Claude API → get reply (streaming, stop at 400 tokens)
6. Update NPC memory with this exchange (embed + store in FAISS)
7. Optionally call Bark TTS → return audio WAV as base64
8. Return JSON response

### `agent/modules/procedural_generator.py`
**Responsibility:** AI level design (room layout graphs) + Stable Diffusion XL texture generation  
**Inputs:** description (str), room_type (str), theme (str), width/height (int), style_prompt (str)  
**Outputs:** {layout: dict (NetworkX graph), textures: list[{name, image_b64, relevance_score}]}  
**Tools called:** llm_client.py (Claude room description → layout JSON), hf_model_manager.py (SD-XL, CLIP)  
**Quality gate:** Layout must have valid connectivity (all rooms reachable); CLIP relevance score > 0.25; textures ≥ 1024×1024

**Layout generation flow:**
1. Claude generates room layout as JSON: {rooms: [...], connections: [...], spawn_points: [...]}
2. Build NetworkX DiGraph from JSON; validate connectivity (BFS from entry)
3. For each room type, generate texture prompt: f"{theme} {room_type} game texture, tileable, {style}"
4. SD-XL generates 1024×1024 textures (2 variants per room type)
5. CLIP scores each texture against the room description (filter score < 0.25)
6. Return layout graph + top-1 texture per room type

### `agent/modules/asset_enhancer.py`
**Responsibility:** Real-ESRGAN 4×/8× neural upscaling + Bark TTS voice synthesis  
**Inputs (enhance):** image_path (str), scale (int, 4|8), denoise_strength (float)  
**Inputs (tts):** text (str), speaker_id (str), output_format ("wav"|"ogg")  
**Outputs:** {enhanced_path: str, original_size: tuple, new_size: tuple} | {audio_b64: str, duration_s: float}  
**Tools called:** hf_model_manager.py (Real-ESRGAN, Bark)  
**Quality gate:** PSNR improvement > 2dB vs bicubic baseline; TTS audio > 8kHz sample rate; processing < 5s per 512×512 image

**Enhancement pipeline:**
1. Load image with PIL; validate format (PNG/JPG/BMP/WebP)
2. Real-ESRGAN model: tile-based processing for large images (tile_size=512, overlap=32)
3. Post-process: sharpen filter if denoise_strength > 0.5
4. Save to `./cache/enhanced/` with hash-based filename (avoid reprocessing)
5. Return path + size metadata

**TTS pipeline:**
1. Validate text length (< 300 chars per Bark segment limit)
2. Split long text at sentence boundaries (NLTK punkt)
3. Generate audio segments with Bark; concatenate with 50ms silence
4. Optionally convert to OGG (Vorbis) for Godot AudioStreamOGGVorbis
5. Return base64-encoded audio

### `agent/modules/research_advisor.py`
**Responsibility:** Crawls game AI research papers; generates concrete optimization proposals  
**Inputs:** query (str, optional), days_back (int, default=7), top_n (int, default=5)  
**Outputs:** {proposals: list[{title, finding, implementation_suggestion, priority, arxiv_url}]}  
**Tools called:** knowledge_updater.py (crawl trigger), llm_client.py (Claude synthesis)  
**Quality gate:** Proposals must cite specific paper + include concrete implementation step; minimum 3 proposals per run

**Research flow:**
1. Trigger `knowledge_updater.py` crawl for ArXiv cs.AI + cs.GR (last N days)
2. Load new papers from SECOND-KNOWLEDGE-BRAIN.md (since last_crawl timestamp)
3. Score by recency × relevance (game AI keywords: NPC, pathfinding, procedural, neural rendering)
4. Top-10 papers → Claude synthesis prompt → structured JSON proposals
5. Each proposal: title, finding, implementation_suggestion, estimated_effort, priority (HIGH/MED/LOW)
6. Save to `./reports/YYYY-MM-DD-research-proposals.md`

---

## HuggingFace Model Selection

| Model ID | Task | Benchmark | Reason vs Alternatives |
|----------|------|-----------|------------------------|
| `ai-forever/Real-ESRGAN` | 4× upscaling | PSNR 32.5dB on Set5 | Best OSS super-res; MIT; faster than ESRGAN+ |
| `suno/bark` | TTS voice synthesis | MOS 4.1 (human-like) | Zero-shot speaker styles; no fine-tuning; best open TTS for games |
| `stabilityai/stable-diffusion-xl-base-1.0` | Texture generation | FID 8.5 | Strongest open model; 1024px native; ControlNet-compatible |
| `openai/clip-vit-large-patch14` | Texture relevance scoring | ImageNet 76.2% zero-shot | Gold standard CLIP; best zero-shot image-text matching |
| `sentence-transformers/all-MiniLM-L6-v2` | NPC memory embedding | MTEB 56.2 | 384-dim, fast; perfect for real-time semantic memory lookup |
| `j-hartmann/emotion-english-distilroberta-base` | NPC emotion classification | F1 0.66 (7-class) | Distilled; 7-class Ekman emotions; <10ms inference |

---

## LLM API Integration Spec

### NPC Dialogue (Claude primary)
```
System: You are {npc_name}, a {personality} character in a fantasy RPG.
  Speech style: {speech_style}
  You know about: {knowledge_domains}
  Recent memories: {top5_memories}
  Constraints: Reply in 1-3 sentences. Stay in character. Max 400 tokens.
User: The player says: "{player_message}"
```
**Token budget:** ~800 tokens total (system ~600, user ~100, reply ~100)  
**Fallback (Ollama):** Same prompt, llama3:8b, increased timeout to 3s

### Level Design (Claude)
```
System: You are a game level designer. Generate a room layout as valid JSON.
  Schema: {rooms: [{id, type, size, description, exits: [dir]}], connections: [{from, to, type}]}
  Theme: {theme}, Style: {visual_style}
User: Generate a {room_type} room. Description: {description}
```

### Research Synthesis (Claude)
```
System: You are a game AI research analyst. Given these papers, generate actionable proposals.
  Each proposal must: cite specific paper, suggest concrete code-level implementation, estimate effort (hours).
User: Papers (JSON): {top10_papers}
  Target engine: Godot 4. Focus on: NPC AI, procedural generation, performance.
```

---

## E2E Execution Flow

### NPC Dialogue (< 800ms target)
1. GDScript POST `/api/v1/npc/dialogue` → {npc_id, player_message, include_audio=false}
2. Orchestrator routes to `npc_brain.handle_dialogue()`
3. SQLite: load NPC profile (cache hit ~1ms)
4. FAISS: retrieve top-5 memories by embedding similarity (~5ms)
5. Emotion classification on player_message (~10ms on CPU)
6. Build Claude prompt → stream response (300-500ms typical)
7. Save new memory to SQLite + FAISS async (non-blocking)
8. Return JSON: {reply, emotion, npc_name, response_time_ms}
9. If include_audio=true: Bark TTS (adds ~1-2s) → return audio_b64

### Asset Enhancement (< 5s for 512×512)
1. GDScript POST `/api/v1/asset/enhance` → {image_b64, scale=4, denoise=0.5}
2. Decode base64 → PIL Image → validate format
3. Check cache (MD5 hash): return cached if hit (~5ms)
4. Real-ESRGAN inference: tile-based (tile=512, overlap=32) (~2-4s GPU)
5. Save to cache; return {enhanced_b64, original_size, new_size, psnr_improvement}

### Procedural Level Generation (< 10s total)
1. GDScript POST `/api/v1/level/generate` → {description, room_type, theme, style}
2. Claude: description → JSON layout (1-2s)
3. Validate layout graph: BFS connectivity check
4. SD-XL: generate 2 texture variants per unique room type (~3-5s per texture on GPU)
5. CLIP: score textures → keep score > 0.25
6. Return {layout_json, textures: [{name, image_b64, relevance_score}]}

---

## SECOND-KNOWLEDGE-BRAIN Integration

**Sources:**
- ArXiv: cs.AI (artificial intelligence), cs.GR (computer graphics & game design)
- Semantic Scholar: queries ["NPC behavior", "game AI", "procedural generation", "neural rendering", "game texture synthesis"]
- Papers with Code: leaderboards for super-resolution, text-to-speech, image generation
- SIGGRAPH / ACM Digital Library: annual papers on real-time graphics + AI
- AIIDE: AI in Interactive Digital Entertainment proceedings

**Crawl schedule:** Daily (game AI moves fast; daily ArXiv cs.AI+cs.GR)  
**Dedup:** SHA256 hash of DOI/URL; skip if already in knowledge base

---

## Quality Gates

1. **NPC Dialogue:** Reply in-character (manual spot-check); emotion confidence > 0.6; latency < 800ms GPU / 2000ms CPU
2. **Level Layout:** All rooms reachable via BFS from entry; valid JSON schema; 3-10 rooms per layout
3. **Texture Generation:** CLIP relevance score > 0.25; resolution ≥ 1024×1024; tileable (edge-match test)
4. **Asset Upscaling:** Output ≥ 4× input resolution; no visible tiling artifacts; PSNR > bicubic baseline
5. **Research Proposals:** Each proposal cites a real paper (URL included); concrete implementation suggestion present; minimum 3 proposals per weekly run

---

## Test Scenarios

See `tests/test-scenarios.md` for 8 detailed end-to-end scenarios.

---

## Key Design Decisions

1. **Sidecar architecture (no Godot C++ changes):** All AI runs in a Python FastAPI server. GDScript uses built-in `HTTPRequest` node. Zero upstream modifications required — Godot updates cleanly.
2. **Real-ESRGAN tile-based processing:** Avoids VRAM OOM for large sprites by splitting into 512×512 tiles with 32px overlap.
3. **Bark TTS opt-in (async):** TTS is off by default (adds 1-2s). Enabled per NPC profile via `voice_enabled: true`.
4. **FAISS NPC memory (not vector DB):** IndexFlatIP with MiniLM-L6-v2 (384-dim) fits 10k memories in < 10MB RAM — no external dependency.
5. **Claude for layout, SD-XL for textures:** Claude excels at structured JSON generation; SD-XL at image synthesis. Never ask Claude to generate images or SD-XL to generate text.
6. **Daily ArXiv crawl (not weekly):** Game AI and neural rendering move fast; weekly would miss key papers before game jams or conferences.
