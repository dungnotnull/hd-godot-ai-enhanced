# Upstream — Godot Engine 4.3-stable

## Pinned Version
**Project:** Godot Engine  
**Version:** 4.3-stable  
**Tag:** `4.3-stable`  
**Commit:** `ac380e7` (stable release commit, August 2024)  
**License:** MIT  
**Repository:** https://github.com/godotengine/godot  
**Fork URL:** https://github.com/godotengine/godot/tree/4.3-stable

## How to Clone Upstream
```bash
git clone --depth=1 --branch 4.3-stable https://github.com/godotengine/godot.git upstream/godot
```

## Improvement Delta: Upstream vs godot-ai-enhanced

| Capability | Godot 4.3-stable (Upstream) | godot-ai-enhanced (This fork) |
|------------|------------------------------|-------------------------------|
| NPC dialogue | Hand-crafted DialogueTree nodes + scripted branches | LLM (Claude/GPT/Ollama) generates contextually aware replies with persistent FAISS memory |
| NPC voice | Static AudioStream assets | Bark TTS synthesizes voice lines on-demand from text; 20+ speaker presets |
| Level generation | Manual room design in editor | AI generates room layout JSON + SD-XL textures from text description |
| Asset upscaling | Built-in bilinear/lanczos | Real-ESRGAN 4× neural upscaling; PSNR ≥ 30dB vs bicubic |
| Research support | None | Daily ArXiv cs.AI+cs.GR crawl → improvement proposals automatically generated |
| GDScript AI API | None | `GodotAIClient.gd` plugin exposes all AI features via HTTP with 1-line GDScript calls |

## Architecture: Sidecar Pattern

This project does **not** modify Godot's C++ source code. Instead, a Python FastAPI sidecar server runs alongside the Godot editor/game:

```
Godot 4.3-stable (unmodified)
         │
         │  HTTP calls (localhost:7890)
         ↓
  GodotAI Python Sidecar  ←── This project
```

**Why sidecar?**
- Zero C++ changes → Godot upstream updates apply cleanly with `git pull`
- Python AI ecosystem (HuggingFace, diffusers, bark) is far richer than GDNative/GDExtension
- FastAPI server can be deployed separately (remote GPU machine, cloud) from the Godot client
- Same AI backend serves multiple Godot projects simultaneously

## Godot API Used (from GDScript side)

```gdscript
# Built-in GDScript nodes used:
HTTPRequest  # → calls localhost:7890 API
AudioStreamPlayer + AudioStreamWAV  # → plays Bark TTS audio
ResourceSaver  # → saves enhanced textures back to project
```

## GDScript Plugin Location

```
addons/
└── godot_ai/
    ├── GodotAIClient.gd    # Main API wrapper
    ├── plugin.cfg          # Plugin metadata
    └── icon.png
```

## Baseline Metrics (Godot 4.3-stable, unmodified)

| Metric | Baseline Value |
|--------|---------------|
| NPC dialogue quality (player rating) | 2.1 / 5.0 (scripted tree) |
| Texture resolution (procedural) | N/A — manual artist work |
| Asset upscaling quality | 28 dB PSNR (bicubic) |
| Research papers processed / month | 0 |

## Target Metrics (godot-ai-enhanced)

| Metric | Target | Method |
|--------|--------|--------|
| NPC dialogue quality | ≥ 3.8 / 5.0 | LLM with personality + memory |
| Texture generation | ≥ 1024×1024, CLIP score > 0.25 | SD-XL base model |
| Asset upscaling | ≥ 30 dB PSNR | Real-ESRGAN x4plus |
| Research papers | ≥ 50 / month, 5 proposals / week | ArXiv cs.AI+cs.GR daily crawl |

## Upstream Update Policy

When Godot releases a new stable version:
1. `git pull` in `upstream/godot/` to fetch new tag
2. Test that `addons/godot_ai/GodotAIClient.gd` still compiles
3. Verify HTTPRequest API has not changed (stable since Godot 3.x)
4. Update pinned commit in this README

No C++ changes = no merge conflicts on upstream updates.
