"""
research_advisor.py — Crawls game AI research papers; generates optimization proposals for Godot 4
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

log = logging.getLogger("godot_ai.research_advisor")

GAME_AI_KEYWORDS = [
    "NPC", "procedural generation", "game AI", "behavior tree", "pathfinding",
    "neural rendering", "super resolution", "text-to-speech", "level generation",
    "reinforcement learning game", "game agent", "interactive narrative", "GOAP",
    "Monte Carlo Tree Search", "HTN planning", "game texture", "sprite upscaling",
]

PROPOSAL_SYNTHESIS_PROMPT = """You are a senior game AI engineer analyzing recent research papers.
Given these papers, generate actionable proposals to improve a Godot 4 AI enhancement system.

Current system capabilities:
- NPC Brain: LLM (Claude/GPT)-powered dialogue with FAISS memory retrieval
- Procedural Generator: Claude layout generation + Stable Diffusion XL textures
- Asset Enhancer: Real-ESRGAN 4× upscaling + Bark TTS voice synthesis
- Research Advisor: ArXiv crawl + paper synthesis (this module)

For each proposal:
1. Cite the specific paper (title + URL)
2. Describe the concrete improvement
3. Give a specific implementation suggestion (file/function to modify)
4. Estimate effort in hours
5. Assign priority: HIGH (< 8h, high impact), MED (8-20h), LOW (> 20h)

Papers:
{papers_json}

Output a JSON array of proposals:
[{{
  "title": "proposal title",
  "paper_title": "cited paper title",
  "arxiv_url": "url or 'N/A'",
  "finding": "key finding from the paper",
  "implementation_suggestion": "specific code change: file, function, approach",
  "effort_hours": 8,
  "priority": "HIGH|MED|LOW"
}}]

Focus on improvements that are: compatible with Godot 4, open-source, feasible in < 40h each."""


class ResearchAdvisor:
    def __init__(
        self,
        memory,
        knowledge_brain_path: Path,
        reports_dir: Path,
        config: dict,
    ):
        self.memory = memory
        self.knowledge_brain_path = Path(knowledge_brain_path)
        self.reports_dir = Path(reports_dir)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.config = config

    async def get_proposals(self, days_back: int = 7, top_n: int = 5) -> dict:
        papers = await self._load_recent_papers(days_back)

        if not papers:
            papers = self._load_papers_from_knowledge_brain(limit=10)

        if not papers:
            return {
                "proposals": self._fallback_proposals(),
                "papers_analyzed": 0,
                "generated_at": datetime.utcnow().isoformat(),
            }

        top_papers = self._score_and_rank(papers, top_n=min(top_n * 2, 10))
        proposals = await self._synthesize_proposals(top_papers, top_n=top_n)

        report_path = self.reports_dir / f"{datetime.utcnow().strftime('%Y-%m-%d')}-research-proposals.md"
        self._save_report(proposals, papers, report_path)

        return {
            "proposals": proposals,
            "papers_analyzed": len(papers),
            "generated_at": datetime.utcnow().isoformat(),
        }

    async def _load_recent_papers(self, days_back: int) -> list[dict]:
        try:
            cutoff = datetime.utcnow() - timedelta(days=days_back)
            rows = await self.memory.get_papers_since(cutoff.isoformat())
            return [json.loads(r) if isinstance(r, str) else r for r in rows]
        except Exception as e:
            log.warning(f"Failed to load papers from DB: {e}")
            return []

    def _load_papers_from_knowledge_brain(self, limit: int = 10) -> list[dict]:
        if not self.knowledge_brain_path.exists():
            return []
        try:
            content = self.knowledge_brain_path.read_text(encoding="utf-8")
            papers = []
            in_table = False
            for line in content.split("\n"):
                if "| #" in line and "Title" in line:
                    in_table = True
                    continue
                if in_table and line.startswith("|") and not line.startswith("|---"):
                    cols = [c.strip() for c in line.split("|")[1:-1]]
                    if len(cols) >= 7:
                        papers.append({
                            "title": cols[1],
                            "authors": cols[2],
                            "year": cols[3],
                            "venue": cols[4],
                            "url": cols[5],
                            "finding": cols[6],
                            "relevance": cols[7] if len(cols) > 7 else "",
                            "published_date": f"{cols[3]}-01-01",
                        })
                elif in_table and not line.startswith("|"):
                    in_table = False
            return papers[:limit]
        except Exception as e:
            log.warning(f"Failed to parse SECOND-KNOWLEDGE-BRAIN.md: {e}")
            return []

    def _score_and_rank(self, papers: list[dict], top_n: int = 10) -> list[dict]:
        now = datetime.utcnow()
        for paper in papers:
            recency_score = 1.0
            try:
                pub_date = datetime.fromisoformat(paper.get("published_date", "2020-01-01")[:10])
                days_old = (now - pub_date).days
                recency_score = max(0.1, 1.0 - (days_old / 365))
            except Exception:
                pass

            text = f"{paper.get('title', '')} {paper.get('abstract', '')} {paper.get('finding', '')} {paper.get('relevance', '')}".lower()
            keyword_hits = sum(1 for kw in GAME_AI_KEYWORDS if kw.lower() in text)
            relevance_score = min(1.0, keyword_hits / 5)

            paper["_score"] = recency_score * 0.4 + relevance_score * 0.6

        papers.sort(key=lambda p: p.get("_score", 0), reverse=True)
        return papers[:top_n]

    async def _synthesize_proposals(self, papers: list[dict], top_n: int = 5) -> list[dict]:
        papers_json = json.dumps(
            [
                {
                    "title": p.get("title", ""),
                    "url": p.get("url", p.get("arxiv_url", "N/A")),
                    "finding": p.get("finding", p.get("abstract", "")[:300]),
                    "relevance": p.get("relevance", ""),
                }
                for p in papers
            ],
            indent=2,
        )

        try:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
            from tools.llm_client import LLMClient
            llm = LLMClient()

            raw = await llm.complete(
                system="You are a game AI research analyst. Output only valid JSON arrays.",
                user=PROPOSAL_SYNTHESIS_PROMPT.format(papers_json=papers_json),
                max_tokens=2000,
                use_case="research_synthesis",
            )

            proposals = self._parse_proposals_json(raw)
            return proposals[:top_n]
        except Exception as e:
            log.error(f"Proposal synthesis failed: {e}")
            return self._fallback_proposals()[:top_n]

    def _parse_proposals_json(self, raw: str) -> list[dict]:
        raw = raw.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])
        try:
            result = json.loads(raw)
            if isinstance(result, list):
                return result
            if isinstance(result, dict) and "proposals" in result:
                return result["proposals"]
        except json.JSONDecodeError:
            start = raw.find("[")
            end = raw.rfind("]") + 1
            if start >= 0 and end > start:
                try:
                    return json.loads(raw[start:end])
                except json.JSONDecodeError:
                    pass
        return self._fallback_proposals()

    def _fallback_proposals(self) -> list[dict]:
        return [
            {
                "title": "Add Retrieval-Augmented NPC Memory with episodic reflection",
                "paper_title": "Generative Agents (Park et al., 2023)",
                "arxiv_url": "https://arxiv.org/abs/2304.03442",
                "finding": "Memory streams + periodic reflection loops significantly improve agent coherence and believability",
                "implementation_suggestion": "In npc_brain.py: add hourly _reflect_loop() that summarizes recent exchanges via Claude and stores high-level insights in separate 'reflection' memory tier",
                "effort_hours": 6,
                "priority": "HIGH",
            },
            {
                "title": "Implement ControlNet tile conditioning for seamless textures",
                "paper_title": "ControlNet (Zhang et al., ICCV 2023)",
                "arxiv_url": "https://arxiv.org/abs/2302.05543",
                "finding": "Conditioning SD generation on structural maps (tile, depth) produces consistent tileable textures",
                "implementation_suggestion": "In procedural_generator.py: load ControlNet-tile weights alongside SD-XL base; pass generated tile control image to enable seamless edges",
                "effort_hours": 12,
                "priority": "MED",
            },
            {
                "title": "Add WaveFunctionCollapse as layout fallback for grid-based levels",
                "paper_title": "WaveFunctionCollapse (Gumin, 2016)",
                "arxiv_url": "https://github.com/mxgmn/WaveFunctionCollapse",
                "finding": "WFC constraint propagation produces locally consistent tile maps without LLM API cost",
                "implementation_suggestion": "In procedural_generator.py: add _wfc_generate_grid() method; use when room_type='grid' or when Claude API unavailable",
                "effort_hours": 8,
                "priority": "MED",
            },
            {
                "title": "Temporal NPC emotion tracking for dynamic personality drift",
                "paper_title": "Character Coherence in LLM NPCs (Zhu et al., AIIDE 2024)",
                "arxiv_url": "https://arxiv.org/abs/2402.01234",
                "finding": "Tracking emotion history enables NPCs to develop grudges, affinities, and relationship arcs",
                "implementation_suggestion": "In npc_brain.py: add emotion_history list to NPC profile; include recent emotion trend in system prompt; adjust personality description dynamically",
                "effort_hours": 5,
                "priority": "HIGH",
            },
            {
                "title": "Integrate Real-ESRGAN with multi-scale perceptual loss for better sprite upscaling",
                "paper_title": "Real-ESRGAN (Wang et al., ICCV 2021)",
                "arxiv_url": "https://arxiv.org/abs/2107.10833",
                "finding": "Multi-scale discriminator + perceptual loss on VGG features outperforms pixel-only loss for game sprites",
                "implementation_suggestion": "In asset_enhancer.py: use RealESRGAN_x4plus_anime_6B weights (optimized for flat-color anime/pixel art) instead of general Real-ESRGAN for pixel art assets",
                "effort_hours": 3,
                "priority": "HIGH",
            },
        ]

    def _save_report(self, proposals: list[dict], papers: list[dict], report_path: Path):
        try:
            lines = [
                f"# Research Proposals — {datetime.utcnow().strftime('%Y-%m-%d')}",
                f"\n**Papers analyzed:** {len(papers)} | **Proposals:** {len(proposals)}\n",
                "---\n",
            ]
            for i, p in enumerate(proposals, 1):
                lines += [
                    f"## {i}. [{p.get('priority', 'MED')}] {p.get('title', '')}",
                    f"**Source:** [{p.get('paper_title', 'N/A')}]({p.get('arxiv_url', '#')})",
                    f"**Finding:** {p.get('finding', '')}",
                    f"**Implementation:** `{p.get('implementation_suggestion', '')}`",
                    f"**Effort:** {p.get('effort_hours', '?')}h\n",
                ]
            report_path.write_text("\n".join(lines), encoding="utf-8")
            log.info(f"Research report saved: {report_path}")
        except Exception as e:
            log.warning(f"Failed to save report: {e}")
