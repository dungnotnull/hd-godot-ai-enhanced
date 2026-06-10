"""
godot-ai-enhanced — FastAPI server + CLI entry point
Exposes AI capabilities to Godot 4 GDScript via HTTP at localhost:7890
"""

import asyncio
import base64
import logging
import sys
from pathlib import Path
from typing import Optional

import click
import uvicorn
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent.orchestrator import GodotAIOrchestrator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("godot_ai")

app = FastAPI(
    title="Godot AI Enhanced",
    description="LLM-powered NPC brains, procedural generation, and neural asset tools for Godot 4",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_orchestrator: Optional[GodotAIOrchestrator] = None


def get_orchestrator() -> GodotAIOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = GodotAIOrchestrator()
    return _orchestrator


# ── Request/Response Models ────────────────────────────────────────────────

class DialogueRequest(BaseModel):
    npc_id: str
    player_message: str
    include_audio: bool = False
    context: dict = {}


class DialogueResponse(BaseModel):
    reply: str
    emotion: str
    npc_name: str
    audio_b64: Optional[str] = None
    response_time_ms: int
    memory_updated: bool


class NPCProfileRequest(BaseModel):
    npc_id: str
    name: str
    personality: str
    speech_style: str
    knowledge_domains: list[str]
    speaker_id: str = "v2/en_speaker_0"
    voice_enabled: bool = False


class LevelRequest(BaseModel):
    description: str
    room_type: str = "dungeon"
    theme: str = "dark fantasy"
    style: str = "pixel art"
    room_count: int = 5
    include_textures: bool = True


class LevelResponse(BaseModel):
    layout: dict
    textures: list[dict]
    generation_time_ms: int


class EnhanceRequest(BaseModel):
    image_b64: str
    scale: int = 4
    denoise_strength: float = 0.5
    format: str = "png"


class EnhanceResponse(BaseModel):
    enhanced_b64: str
    original_size: list[int]
    new_size: list[int]
    processing_time_ms: int


class VoiceRequest(BaseModel):
    text: str
    speaker_id: str = "v2/en_speaker_0"
    output_format: str = "wav"


class VoiceResponse(BaseModel):
    audio_b64: str
    duration_seconds: float
    format: str


class ResearchResponse(BaseModel):
    proposals: list[dict]
    papers_analyzed: int
    generated_at: str


# ── API Endpoints ──────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    orch = get_orchestrator()
    return {
        "status": "ok",
        "version": "1.0.0",
        "modules": {
            "npc_brain": orch.npc_brain is not None,
            "procedural_generator": orch.procedural_generator is not None,
            "asset_enhancer": orch.asset_enhancer is not None,
            "research_advisor": orch.research_advisor is not None,
        },
    }


@app.post("/api/v1/npc/dialogue", response_model=DialogueResponse)
async def npc_dialogue(req: DialogueRequest):
    orch = get_orchestrator()
    try:
        result = await orch.handle_npc_dialogue(
            npc_id=req.npc_id,
            player_message=req.player_message,
            include_audio=req.include_audio,
            context=req.context,
        )
        return result
    except Exception as e:
        log.error(f"NPC dialogue error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/npc/profile")
async def create_npc_profile(req: NPCProfileRequest):
    orch = get_orchestrator()
    try:
        npc = await orch.get_npc_brain()
        profile_id = await npc.upsert_profile(req.model_dump())
        return {"npc_id": profile_id, "status": "created"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/npc/profile/{npc_id}")
async def get_npc_profile(npc_id: str):
    orch = get_orchestrator()
    npc = await orch.get_npc_brain()
    profile = await npc.get_profile(npc_id)
    if profile is None:
        raise HTTPException(status_code=404, detail=f"NPC {npc_id} not found")
    return profile


@app.post("/api/v1/level/generate", response_model=LevelResponse)
async def generate_level(req: LevelRequest):
    orch = get_orchestrator()
    try:
        result = await orch.generate_level(
            description=req.description,
            room_type=req.room_type,
            theme=req.theme,
            style=req.style,
            room_count=req.room_count,
            include_textures=req.include_textures,
        )
        return result
    except Exception as e:
        log.error(f"Level generation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/asset/enhance", response_model=EnhanceResponse)
async def enhance_asset(req: EnhanceRequest):
    orch = get_orchestrator()
    try:
        image_bytes = base64.b64decode(req.image_b64)
        result = await orch.enhance_asset(
            image_bytes=image_bytes,
            scale=req.scale,
            denoise_strength=req.denoise_strength,
            output_format=req.format,
        )
        return result
    except Exception as e:
        log.error(f"Asset enhancement error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/asset/voice", response_model=VoiceResponse)
async def synthesize_voice(req: VoiceRequest):
    orch = get_orchestrator()
    try:
        result = await orch.synthesize_voice(
            text=req.text,
            speaker_id=req.speaker_id,
            output_format=req.output_format,
        )
        return result
    except Exception as e:
        log.error(f"Voice synthesis error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/research/proposals", response_model=ResearchResponse)
async def get_research_proposals(days_back: int = 7, top_n: int = 5):
    orch = get_orchestrator()
    try:
        result = await orch.get_research_proposals(days_back=days_back, top_n=top_n)
        return result
    except Exception as e:
        log.error(f"Research proposals error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/knowledge/update")
async def trigger_knowledge_update(background_tasks: BackgroundTasks):
    orch = get_orchestrator()
    background_tasks.add_task(orch.run_knowledge_update)
    return {"status": "update_scheduled", "message": "Knowledge update started in background"}


@app.get("/metrics")
async def prometheus_metrics():
    orch = get_orchestrator()
    return orch.get_prometheus_metrics()


# ── CLI Commands ───────────────────────────────────────────────────────────

@click.group()
def cli():
    """godot-ai-enhanced: AI sidecar for Godot 4 game engine"""
    pass


@cli.command()
@click.option("--host", default="0.0.0.0", help="Server host")
@click.option("--port", default=7890, help="Server port")
@click.option("--reload", is_flag=True, help="Enable auto-reload for development")
def serve(host: str, port: int, reload: bool):
    """Start the FastAPI server for Godot 4 integration"""
    log.info(f"Starting GodotAI server at {host}:{port}")
    uvicorn.run(
        "agent.main:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )


@cli.command()
@click.argument("npc_id")
@click.argument("message")
@click.option("--audio", is_flag=True, help="Include voice synthesis")
def npc(npc_id: str, message: str, audio: bool):
    """Send a message to an NPC and get a reply"""
    async def _run():
        orch = GodotAIOrchestrator()
        result = await orch.handle_npc_dialogue(
            npc_id=npc_id,
            player_message=message,
            include_audio=audio,
        )
        print(f"\n[{result['npc_name']}] {result['reply']}")
        print(f"Emotion: {result['emotion']} | Response time: {result['response_time_ms']}ms")
        if audio and result.get("audio_b64"):
            audio_path = Path(f"./cache/audio/{npc_id}_latest.wav")
            audio_path.parent.mkdir(parents=True, exist_ok=True)
            audio_path.write_bytes(base64.b64decode(result["audio_b64"]))
            print(f"Audio saved: {audio_path}")

    asyncio.run(_run())


@cli.command()
@click.argument("description")
@click.option("--room-type", default="dungeon", help="Room type (dungeon/cave/fortress/temple)")
@click.option("--theme", default="dark fantasy", help="Visual theme")
@click.option("--rooms", default=5, help="Number of rooms")
@click.option("--no-textures", is_flag=True, help="Skip texture generation")
@click.option("--output", default="./output/level.json", help="Output JSON path")
def level(description: str, room_type: str, theme: str, rooms: int, no_textures: bool, output: str):
    """Generate a procedural level layout with AI textures"""
    async def _run():
        orch = GodotAIOrchestrator()
        result = await orch.generate_level(
            description=description,
            room_type=room_type,
            theme=theme,
            style="pixel art",
            room_count=rooms,
            include_textures=not no_textures,
        )
        import json
        out_path = Path(output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w") as f:
            json.dump(result["layout"], f, indent=2)
        print(f"Level layout saved: {out_path}")
        print(f"Textures generated: {len(result['textures'])}")
        print(f"Generation time: {result['generation_time_ms']}ms")

    asyncio.run(_run())


@cli.command()
@click.argument("image_path")
@click.option("--scale", default=4, type=click.Choice(["2", "4", "8"]), help="Upscale factor")
@click.option("--denoise", default=0.5, help="Denoising strength (0.0–1.0)")
@click.option("--output", default=None, help="Output path (default: auto)")
def enhance(image_path: str, scale: str, denoise: float, output: Optional[str]):
    """Upscale a game asset using Real-ESRGAN"""
    async def _run():
        import time
        orch = GodotAIOrchestrator()
        image_bytes = Path(image_path).read_bytes()
        b64 = base64.b64encode(image_bytes).decode()
        result = await orch.enhance_asset(
            image_bytes=image_bytes,
            scale=int(scale),
            denoise_strength=denoise,
        )
        out_path = output or image_path.replace(".", f"_x{scale}.")
        Path(out_path).write_bytes(base64.b64decode(result["enhanced_b64"]))
        print(f"Enhanced: {image_path} → {out_path}")
        print(f"Size: {result['original_size']} → {result['new_size']}")
        print(f"Processing time: {result['processing_time_ms']}ms")

    asyncio.run(_run())


@cli.command()
@click.argument("text")
@click.option("--speaker", default="v2/en_speaker_0", help="Bark speaker ID")
@click.option("--format", "fmt", default="wav", help="Output format (wav/ogg)")
@click.option("--output", default="./output/voice.wav", help="Output audio path")
def voice(text: str, speaker: str, fmt: str, output: str):
    """Synthesize NPC voice using Bark TTS"""
    async def _run():
        orch = GodotAIOrchestrator()
        result = await orch.synthesize_voice(
            text=text,
            speaker_id=speaker,
            output_format=fmt,
        )
        out_path = Path(output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(base64.b64decode(result["audio_b64"]))
        print(f"Voice saved: {out_path}")
        print(f"Duration: {result['duration_seconds']:.1f}s | Format: {result['format']}")

    asyncio.run(_run())


@cli.command()
@click.option("--days", default=7, help="Look back N days for papers")
@click.option("--top", default=5, help="Top N proposals")
@click.option("--output", default=None, help="Save report to file")
def research(days: int, top: int, output: Optional[str]):
    """Get research paper proposals for game AI improvements"""
    async def _run():
        orch = GodotAIOrchestrator()
        result = await orch.get_research_proposals(days_back=days, top_n=top)
        print(f"\n=== Research Proposals ({result['papers_analyzed']} papers analyzed) ===\n")
        for i, p in enumerate(result["proposals"], 1):
            print(f"{i}. [{p.get('priority', 'MED')}] {p['title']}")
            print(f"   Finding: {p['finding']}")
            print(f"   Suggestion: {p['implementation_suggestion']}")
            print(f"   URL: {p.get('arxiv_url', 'N/A')}\n")
        if output:
            import json
            Path(output).write_text(json.dumps(result, indent=2))
            print(f"Report saved: {output}")

    asyncio.run(_run())


@cli.command("update-knowledge")
def update_knowledge():
    """Trigger a manual knowledge base update (crawl ArXiv + SIGGRAPH)"""
    async def _run():
        orch = GodotAIOrchestrator()
        print("Starting knowledge base update...")
        count = await orch.run_knowledge_update()
        print(f"Done. Added {count} new entries to SECOND-KNOWLEDGE-BRAIN.md")

    asyncio.run(_run())


@cli.command("cost-report")
@click.option("--days", default=30, help="Report window in days")
def cost_report(days: int):
    """Show LLM API cost summary"""
    async def _run():
        orch = GodotAIOrchestrator()
        mem = orch.memory
        costs = await mem.get_cost_summary(days=days)
        print(f"\n=== LLM Cost Report (last {days} days) ===")
        for provider, data in costs.items():
            print(f"{provider}: ${data['total_usd']:.4f} ({data['calls']} calls, {data['tokens']} tokens)")

    asyncio.run(_run())


if __name__ == "__main__":
    cli()
