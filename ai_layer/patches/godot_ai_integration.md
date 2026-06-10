# Godot AI Integration Guide — ai_layer/patches/

## Architecture Overview

The godot-ai-enhanced AI layer runs as a Python FastAPI sidecar at `localhost:7890`. No Godot C++ or GDScript source files are modified. GDScript communicates with the AI sidecar via built-in `HTTPRequest` node.

```
Godot 4.3 Game/Editor
└── addons/godot_ai/GodotAIClient.gd
    └── HTTPRequest node → POST http://localhost:7890/api/v1/...
                              ↓
                    GodotAI Python Server (agent/main.py)
                    ├── npc_brain.py (Claude/GPT dialogue + FAISS)
                    ├── procedural_generator.py (Claude + SD-XL)
                    ├── asset_enhancer.py (Real-ESRGAN + Bark)
                    └── research_advisor.py (ArXiv + proposals)
```

---

## GDScript Plugin: GodotAIClient.gd

```gdscript
# addons/godot_ai/GodotAIClient.gd
# Full GDScript wrapper for godot-ai-enhanced API
# Usage: Add as Autoload singleton in Project Settings

extends Node

const API_BASE = "http://localhost:7890/api/v1"

# ── NPC Dialogue ──────────────────────────────────────────────────────────

signal dialogue_received(npc_id: String, reply: String, emotion: String, audio_b64: String)

func request_npc_dialogue(npc_id: String, player_message: String, include_audio: bool = false) -> void:
    var http = HTTPRequest.new()
    add_child(http)
    http.request_completed.connect(func(result, code, headers, body):
        if code == 200:
            var data = JSON.parse_string(body.get_string_from_utf8())
            dialogue_received.emit(npc_id, data.reply, data.emotion, data.get("audio_b64", ""))
        http.queue_free()
    )
    var body = JSON.stringify({
        "npc_id": npc_id,
        "player_message": player_message,
        "include_audio": include_audio
    })
    http.request(API_BASE + "/npc/dialogue", ["Content-Type: application/json"], HTTPClient.METHOD_POST, body)

# ── Level Generation ──────────────────────────────────────────────────────

signal level_generated(layout: Dictionary, textures: Array)

func generate_level(description: String, room_type: String = "dungeon", theme: String = "dark fantasy") -> void:
    var http = HTTPRequest.new()
    add_child(http)
    http.request_completed.connect(func(result, code, headers, body):
        if code == 200:
            var data = JSON.parse_string(body.get_string_from_utf8())
            level_generated.emit(data.layout, data.textures)
        http.queue_free()
    )
    var req_body = JSON.stringify({
        "description": description,
        "room_type": room_type,
        "theme": theme,
        "include_textures": true
    })
    http.request(API_BASE + "/level/generate", ["Content-Type: application/json"], HTTPClient.METHOD_POST, req_body)

# ── Asset Enhancement ─────────────────────────────────────────────────────

signal asset_enhanced(enhanced_b64: String, original_size: Array, new_size: Array)

func enhance_asset(image_path: String, scale: int = 4) -> void:
    var file = FileAccess.open(image_path, FileAccess.READ)
    if not file:
        push_error("Cannot open: " + image_path)
        return
    var bytes = file.get_buffer(file.get_length())
    file.close()
    
    var http = HTTPRequest.new()
    add_child(http)
    http.request_completed.connect(func(result, code, headers, body):
        if code == 200:
            var data = JSON.parse_string(body.get_string_from_utf8())
            asset_enhanced.emit(data.enhanced_b64, data.original_size, data.new_size)
        http.queue_free()
    )
    var req_body = JSON.stringify({
        "image_b64": Marshalls.raw_to_base64(bytes),
        "scale": scale,
        "denoise_strength": 0.5
    })
    http.request(API_BASE + "/asset/enhance", ["Content-Type: application/json"], HTTPClient.METHOD_POST, req_body)

# ── Voice Synthesis ───────────────────────────────────────────────────────

signal voice_synthesized(audio_b64: String, duration_seconds: float)

func synthesize_voice(text: String, speaker_id: String = "v2/en_speaker_0") -> void:
    var http = HTTPRequest.new()
    add_child(http)
    http.request_completed.connect(func(result, code, headers, body):
        if code == 200:
            var data = JSON.parse_string(body.get_string_from_utf8())
            voice_synthesized.emit(data.audio_b64, data.duration_seconds)
        http.queue_free()
    )
    var req_body = JSON.stringify({
        "text": text,
        "speaker_id": speaker_id,
        "output_format": "wav"
    })
    http.request(API_BASE + "/asset/voice", ["Content-Type: application/json"], HTTPClient.METHOD_POST, req_body)

# ── Helper: play audio from base64 WAV ────────────────────────────────────

func play_audio_b64(audio_b64: String, player: AudioStreamPlayer) -> void:
    var wav_bytes = Marshalls.base64_to_raw(audio_b64)
    var stream = AudioStreamWAV.new()
    # WAV header parsing: channels=1, sample_rate=24000, format=FORMAT_16_BIT
    stream.data = wav_bytes.slice(44)  # skip 44-byte WAV header
    stream.format = AudioStreamWAV.FORMAT_16_BITS
    stream.stereo = false
    stream.mix_rate = 24000
    player.stream = stream
    player.play()
```

---

## Deployment

### Quick Start (Local Development)
```bash
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Set API keys
cp config/.env.example config/.env
# Edit config/.env: add ANTHROPIC_API_KEY

# 3. Start the AI server
python -m agent.main serve --port 7890

# 4. Open Godot 4.3 project
# 5. Enable addons/godot_ai plugin in Project Settings > Plugins
# 6. Use GodotAIClient from any GDScript:
#    GodotAI.request_npc_dialogue("innkeeper", "Hello!")
```

### Docker Deployment (GPU)
```bash
docker compose up godot-ai-agent ollama
```

### Docker Deployment (CPU only)
```bash
docker compose --profile cpu up godot-ai-agent-cpu ollama-cpu
```

---

## Cross-Agent Integration

| Agent | Integration Point |
|-------|-----------------|
| `academic-research-enhanced` (folder 18) | research_advisor.py shares paper crawl results via SECOND-KNOWLEDGE-BRAIN.md append format |
| `life-chronicle-agent` (folder 1) | asset_enhancer.py Bark TTS pipeline reused for narration audio in life chronicle |
| `ai-benchmark-agent` (folder 22) | Wrap godot-ai-agent API calls to benchmark Claude vs GPT vs Ollama for NPC dialogue quality |

---

## Prometheus Metrics

Exposed at `http://localhost:7890/metrics`:

```
godot_ai_npc_requests_total          # Total NPC dialogue API calls
godot_ai_level_requests_total        # Total level generation calls
godot_ai_enhance_requests_total      # Total asset enhancement calls
godot_ai_voice_requests_total        # Total Bark TTS synthesis calls
godot_ai_llm_cost_usd_total          # Cumulative LLM API spend
```

---

## Production Hardening Checklist

- [ ] Rate limiting: 10 requests/second per client IP (nginx upstream or FastAPI middleware)
- [ ] API key authentication: `X-GodotAI-Key` header for production deployments
- [ ] VRAM monitoring: auto-pause SD-XL if GPU memory < 2GB free
- [ ] Cost circuit breaker: stop LLM calls if daily cost exceeds $5.00 budget
- [ ] Log rotation: application logs → `./logs/godot_ai_YYYY-MM-DD.log`
- [ ] Model cache eviction: Real-ESRGAN and SD-XL unloaded after 600s idle
- [ ] Graceful shutdown: drain in-flight requests before terminating
- [ ] Health check: Godot editor plugin polls `/health` every 30s; shows status icon
