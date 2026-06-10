"""
procedural_generator.py — AI level design and Stable Diffusion XL texture synthesis
"""

import asyncio
import base64
import hashlib
import json
import logging
from io import BytesIO
from pathlib import Path
from typing import Optional

log = logging.getLogger("godot_ai.procedural_generator")

LEVEL_DESIGN_PROMPT = """You are a professional game level designer. Generate a room layout as valid JSON.

Schema:
{{
  "rooms": [
    {{"id": "r1", "type": "entry|corridor|chamber|boss|treasure|trap|puzzle",
      "size": "small|medium|large", "description": "brief description",
      "exits": ["north", "south", "east", "west"], "metadata": {{}}}}
  ],
  "connections": [
    {{"from": "r1", "to": "r2", "type": "door|archway|secret|one_way", "locked": false}}
  ],
  "entry": "r1",
  "exit": "rN",
  "spawn_points": [{{"room_id": "r1", "type": "player|enemy|item"}}]
}}

Requirements:
- {room_count} rooms total
- All rooms must be reachable from entry room via BFS
- Exactly one entry and one exit room
- Maximum 1 secret passage
- Entry room must have at least 2 exits
- Boss room (if any) should have only 1 exit back to previous room

Theme: {theme}
Visual style: {style}
Description: {description}
Room count: {room_count}

Return ONLY valid JSON, no markdown, no explanation."""

TEXTURE_PROMPTS = {
    "dungeon": "stone dungeon floor texture, {theme}, seamless tileable, game asset, top-down view, {style}, dark moss, worn stone, PBR material",
    "chamber": "chamber room texture, {theme}, seamless tileable, game asset, carved stone walls, {style}, atmospheric",
    "corridor": "narrow corridor floor texture, {theme}, seamless tileable, game asset, {style}, worn path",
    "boss": "boss arena floor texture, {theme}, seamless tileable, game asset, dramatic, {style}, blood stains, runes",
    "treasure": "treasure room floor texture, {theme}, seamless tileable, game asset, {style}, gold glint, ornate",
    "trap": "trap room floor texture, {theme}, seamless tileable, game asset, {style}, pressure plates, worn marks",
    "entry": "entrance room floor texture, {theme}, seamless tileable, game asset, {style}, natural light filtering",
    "default": "game floor texture, {theme}, seamless tileable, game asset, {style}, detailed",
}

NEGATIVE_PROMPT = "watermark, text, signature, blur, low quality, distorted, non-seamless, photorealistic face, 3D render"


class ProceduralGenerator:
    def __init__(self, config: dict):
        self.config = config
        self._hf_mgr = None
        self._cache_dir = Path(__file__).resolve().parent.parent.parent / "cache" / "textures"
        self._cache_dir.mkdir(parents=True, exist_ok=True)

    def _get_hf_manager(self):
        if self._hf_mgr is None:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
            from tools.hf_model_manager import HFModelManager
            self._hf_mgr = HFModelManager()
        return self._hf_mgr

    async def generate(
        self,
        description: str,
        room_type: str = "dungeon",
        theme: str = "dark fantasy",
        style: str = "pixel art",
        room_count: int = 5,
        include_textures: bool = True,
    ) -> dict:
        layout = await self._generate_layout(description, room_type, theme, style, room_count)

        textures = []
        if include_textures:
            unique_types = list({r.get("type", "default") for r in layout.get("rooms", [])})
            texture_tasks = [
                self._generate_texture(rt, theme, style)
                for rt in unique_types[:4]  # max 4 texture types to limit generation time
            ]
            texture_results = await asyncio.gather(*texture_tasks, return_exceptions=True)
            for rt, result in zip(unique_types[:4], texture_results):
                if isinstance(result, Exception):
                    log.warning(f"Texture generation failed for {rt}: {result}")
                elif result:
                    textures.append(result)

        return {"layout": layout, "textures": textures}

    async def _generate_layout(
        self,
        description: str,
        room_type: str,
        theme: str,
        style: str,
        room_count: int,
    ) -> dict:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
        from tools.llm_client import LLMClient
        llm = LLMClient()

        prompt = LEVEL_DESIGN_PROMPT.format(
            description=description,
            room_type=room_type,
            theme=theme,
            style=style,
            room_count=max(3, min(10, room_count)),
        )

        raw = await llm.complete(
            system="You are a game level designer that outputs only valid JSON.",
            user=prompt,
            max_tokens=1500,
            use_case="level_design",
        )

        layout = self._parse_layout_json(raw)
        layout = self._validate_and_repair_layout(layout)
        return layout

    def _parse_layout_json(self, raw: str) -> dict:
        raw = raw.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start >= 0 and end > start:
                try:
                    return json.loads(raw[start:end])
                except json.JSONDecodeError:
                    pass
        return self._fallback_layout()

    def _validate_and_repair_layout(self, layout: dict) -> dict:
        if not layout.get("rooms"):
            return self._fallback_layout()

        rooms = {r["id"]: r for r in layout["rooms"] if "id" in r}
        if not rooms:
            return self._fallback_layout()

        entry = layout.get("entry", list(rooms.keys())[0])
        if entry not in rooms:
            entry = list(rooms.keys())[0]
            layout["entry"] = entry

        connections = layout.get("connections", [])
        graph = {rid: set() for rid in rooms}
        for conn in connections:
            f, t = conn.get("from"), conn.get("to")
            if f in graph and t in graph:
                graph[f].add(t)
                graph[t].add(f)

        reachable = self._bfs(graph, entry)
        isolated = set(rooms.keys()) - reachable
        if isolated:
            reachable_list = list(reachable)
            for iso in isolated:
                target = reachable_list[-1]
                connections.append({"from": target, "to": iso, "type": "door", "locked": False})
                reachable_list.append(iso)

        layout["connections"] = connections
        return layout

    def _bfs(self, graph: dict, start: str) -> set:
        visited = {start}
        queue = [start]
        while queue:
            node = queue.pop(0)
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        return visited

    def _fallback_layout(self) -> dict:
        return {
            "rooms": [
                {"id": "r1", "type": "entry", "size": "medium", "description": "The entry hall", "exits": ["north", "east"]},
                {"id": "r2", "type": "corridor", "size": "small", "description": "A narrow corridor", "exits": ["south", "north"]},
                {"id": "r3", "type": "chamber", "size": "large", "description": "A grand chamber", "exits": ["south"]},
                {"id": "r4", "type": "treasure", "size": "small", "description": "A treasure room", "exits": ["west"]},
                {"id": "r5", "type": "boss", "size": "large", "description": "The boss arena", "exits": ["south"]},
            ],
            "connections": [
                {"from": "r1", "to": "r2", "type": "door", "locked": False},
                {"from": "r2", "to": "r3", "type": "archway", "locked": False},
                {"from": "r1", "to": "r4", "type": "door", "locked": True},
                {"from": "r3", "to": "r5", "type": "door", "locked": True},
            ],
            "entry": "r1",
            "exit": "r5",
            "spawn_points": [{"room_id": "r1", "type": "player"}],
        }

    async def _generate_texture(self, room_type: str, theme: str, style: str) -> Optional[dict]:
        prompt_template = TEXTURE_PROMPTS.get(room_type, TEXTURE_PROMPTS["default"])
        positive = prompt_template.format(theme=theme, style=style)

        cache_key = hashlib.md5(f"{positive}|{NEGATIVE_PROMPT}".encode()).hexdigest()
        cache_path = self._cache_dir / f"{cache_key}.png"

        if cache_path.exists():
            image_b64 = base64.b64encode(cache_path.read_bytes()).decode()
            return {
                "room_type": room_type,
                "image_b64": image_b64,
                "relevance_score": 0.85,
                "cached": True,
                "prompt": positive,
            }

        try:
            mgr = self._get_hf_manager()
            image = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: mgr.generate_image(
                    positive_prompt=positive,
                    negative_prompt=NEGATIVE_PROMPT,
                    width=1024,
                    height=1024,
                    num_inference_steps=30,
                    guidance_scale=7.5,
                ),
            )
            if image is None:
                return self._placeholder_texture(room_type)

            buf = BytesIO()
            image.save(buf, format="PNG")
            buf.seek(0)
            image_bytes = buf.read()
            cache_path.write_bytes(image_bytes)

            relevance = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: mgr.clip_score(image, f"{room_type} game texture {theme}"),
            )

            if relevance < 0.25:
                log.warning(f"Generated texture relevance too low ({relevance:.2f}) for {room_type}")
                return self._placeholder_texture(room_type)

            return {
                "room_type": room_type,
                "image_b64": base64.b64encode(image_bytes).decode(),
                "relevance_score": float(relevance),
                "cached": False,
                "prompt": positive,
            }
        except Exception as e:
            log.warning(f"Texture generation failed for {room_type}: {e}")
            return self._placeholder_texture(room_type)

    def _placeholder_texture(self, room_type: str) -> dict:
        from PIL import Image
        import io
        colors = {
            "dungeon": (60, 60, 70), "chamber": (70, 60, 80), "boss": (80, 20, 20),
            "treasure": (80, 70, 20), "entry": (60, 80, 60), "default": (70, 70, 70),
        }
        color = colors.get(room_type, colors["default"])
        img = Image.new("RGB", (256, 256), color)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return {
            "room_type": room_type,
            "image_b64": base64.b64encode(buf.getvalue()).decode(),
            "relevance_score": 0.0,
            "cached": False,
            "prompt": "placeholder",
            "is_placeholder": True,
        }
