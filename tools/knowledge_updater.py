"""
knowledge_updater.py — ArXiv + Semantic Scholar + SIGGRAPH/AIIDE crawl pipeline
Updates SECOND-KNOWLEDGE-BRAIN.md with latest game AI research papers
Schedule: daily at 06:00 UTC (fast-moving domain)
"""

import asyncio
import hashlib
import json
import logging
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from urllib.parse import urlencode
from urllib.request import urlopen, Request
from urllib.error import URLError

log = logging.getLogger("godot_ai.knowledge_updater")

ROOT = Path(__file__).resolve().parent.parent

ARXIV_CATEGORIES = ["cs.AI", "cs.GR", "cs.CV", "cs.LG"]

ARXIV_GAME_AI_KEYWORDS = [
    "NPC", "game AI", "procedural generation", "behavior tree",
    "game agent", "level generation", "game texture", "neural rendering",
    "interactive narrative", "reinforcement learning game",
    "speech synthesis game", "super resolution game",
]

SEMANTIC_SCHOLAR_QUERIES = [
    "NPC behavior trees language model",
    "procedural level generation deep learning",
    "game AI neural rendering real-time",
    "text-to-speech game character voice",
    "super resolution game sprites pixel art",
]

ACM_AIIDE_RSS = "https://dl.acm.org/journal/aiide/rss"
SIGGRAPH_ARXIV_QUERY = "ti:game+OR+ti:rendering+OR+ti:procedural+AND+cat:cs.GR"

KNOWLEDGE_BRAIN_TABLE_HEADER = """
| # | Title | Authors | Year | Venue | DOI/URL | Key Finding | Relevance |
|---|-------|---------|------|-------|---------|-------------|-----------|"""


class KnowledgeUpdater:
    def __init__(self, knowledge_brain_path: Path, db_path: Optional[Path] = None):
        self.knowledge_brain_path = Path(knowledge_brain_path)
        self.db_path = db_path
        self._memory = None

    async def _get_memory(self):
        if self._memory is None and self.db_path:
            sys.path.insert(0, str(ROOT))
            from agent.memory.memory_manager import MemoryManager
            self._memory = MemoryManager(
                db_path=self.db_path,
                faiss_path=self.db_path.parent / "npc_memory.faiss",
            )
            await self._memory.initialize()
        return self._memory

    async def run(self) -> int:
        log.info("Knowledge update started")
        papers = []

        arxiv_papers = await self._crawl_arxiv(days_back=7)
        papers.extend(arxiv_papers)
        log.info(f"ArXiv: {len(arxiv_papers)} papers fetched")

        scholar_papers = await self._crawl_semantic_scholar()
        papers.extend(scholar_papers)
        log.info(f"Semantic Scholar: {len(scholar_papers)} papers fetched")

        new_count = 0
        for paper in papers:
            added = await self._process_paper(paper)
            if added:
                new_count += 1

        if new_count > 0:
            await self._append_to_knowledge_brain(
                [p for p in papers if await self._is_new_paper(p)],
                max_entries=new_count,
            )

        await self._update_log_entry(new_count)
        log.info(f"Knowledge update complete: {new_count} new entries")
        return new_count

    async def _crawl_arxiv(self, days_back: int = 7) -> list[dict]:
        papers = []
        query_parts = [
            f"(ti:{kw.replace(' ', '+').lower()}+OR+abs:{kw.replace(' ', '+').lower()})"
            for kw in ARXIV_GAME_AI_KEYWORDS[:5]
        ]
        cat_filter = "+OR+".join(f"cat:{c}" for c in ARXIV_CATEGORIES)
        query = f"({'+OR+'.join(query_parts)})+AND+({cat_filter})"

        params = urlencode({
            "search_query": query,
            "start": 0,
            "max_results": 50,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        })
        url = f"https://export.arxiv.org/api/query?{params}"

        try:
            req = Request(url, headers={"User-Agent": "godot-ai-enhanced/1.0 (research crawler)"})
            response = await asyncio.get_event_loop().run_in_executor(
                None, lambda: urlopen(req, timeout=30).read().decode("utf-8")
            )
            papers = self._parse_arxiv_xml(response, days_back=days_back)
        except URLError as e:
            log.warning(f"ArXiv crawl failed: {e}")

        return papers

    def _parse_arxiv_xml(self, xml_content: str, days_back: int = 7) -> list[dict]:
        papers = []
        cutoff = datetime.utcnow() - timedelta(days=days_back)
        try:
            root = ET.fromstring(xml_content)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall("atom:entry", ns):
                title = entry.findtext("atom:title", "", ns).strip().replace("\n", " ")
                abstract = entry.findtext("atom:summary", "", ns).strip().replace("\n", " ")
                published = entry.findtext("atom:published", "", ns)[:10]
                arxiv_id = entry.findtext("atom:id", "", ns)

                try:
                    pub_date = datetime.fromisoformat(published)
                    if pub_date < cutoff:
                        continue
                except ValueError:
                    pass

                authors = [
                    a.findtext("atom:name", "", ns)
                    for a in entry.findall("atom:author", ns)
                ]

                keyword_hits = sum(
                    1 for kw in ARXIV_GAME_AI_KEYWORDS
                    if kw.lower() in title.lower() or kw.lower() in abstract.lower()
                )
                if keyword_hits == 0:
                    continue

                papers.append({
                    "title": title,
                    "authors": ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else ""),
                    "year": published[:4],
                    "venue": "ArXiv",
                    "url": arxiv_id,
                    "abstract": abstract[:500],
                    "finding": abstract[:200],
                    "published_date": published,
                    "keyword_hits": keyword_hits,
                })
        except ET.ParseError as e:
            log.warning(f"ArXiv XML parse error: {e}")
        return papers

    async def _crawl_semantic_scholar(self) -> list[dict]:
        papers = []
        for query in SEMANTIC_SCHOLAR_QUERIES[:3]:
            try:
                params = urlencode({
                    "query": query,
                    "fields": "title,authors,year,abstract,externalIds,venue",
                    "limit": 10,
                })
                url = f"https://api.semanticscholar.org/graph/v1/paper/search?{params}"
                req = Request(url, headers={
                    "User-Agent": "godot-ai-enhanced/1.0",
                    "Accept": "application/json",
                })
                response = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: urlopen(req, timeout=20).read().decode("utf-8")
                )
                data = json.loads(response)
                for item in data.get("data", []):
                    if not item.get("title"):
                        continue
                    doi = item.get("externalIds", {}).get("DOI", "")
                    arxiv_id = item.get("externalIds", {}).get("ArXiv", "")
                    url_val = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else (
                        f"https://doi.org/{doi}" if doi else "N/A"
                    )
                    papers.append({
                        "title": item["title"],
                        "authors": ", ".join(
                            a.get("name", "") for a in item.get("authors", [])[:3]
                        ),
                        "year": str(item.get("year", "2024")),
                        "venue": item.get("venue", "Semantic Scholar"),
                        "url": url_val,
                        "abstract": item.get("abstract", "")[:500],
                        "finding": item.get("abstract", "")[:200],
                        "published_date": f"{item.get('year', 2024)}-01-01",
                        "keyword_hits": 1,
                    })
                await asyncio.sleep(0.5)
            except Exception as e:
                log.warning(f"Semantic Scholar query '{query}' failed: {e}")

        return papers

    async def _process_paper(self, paper: dict) -> bool:
        content_hash = hashlib.sha256(
            (paper.get("url", "") + paper.get("title", "")).encode()
        ).hexdigest()
        memory = await self._get_memory()
        if memory is None:
            return True

        if await memory.is_known(content_hash):
            return False
        await memory.mark_known(content_hash, source=paper.get("venue", ""), title=paper.get("title", ""))
        await memory.store_paper(paper)
        return True

    async def _is_new_paper(self, paper: dict) -> bool:
        content_hash = hashlib.sha256(
            (paper.get("url", "") + paper.get("title", "")).encode()
        ).hexdigest()
        memory = await self._get_memory()
        if memory is None:
            return True
        return not await memory.is_known(content_hash)

    async def _append_to_knowledge_brain(self, new_papers: list[dict], max_entries: int = 10):
        if not new_papers:
            return

        content = ""
        if self.knowledge_brain_path.exists():
            content = self.knowledge_brain_path.read_text(encoding="utf-8")

        existing_count = len(re.findall(r"^\| \d+", content, re.MULTILINE))
        new_entries = []
        for i, paper in enumerate(new_papers[:max_entries], start=existing_count + 1):
            relevance = self._compute_relevance_label(paper)
            row = (
                f"| {i} | {paper.get('title', 'N/A')[:60]} | {paper.get('authors', 'N/A')[:40]} "
                f"| {paper.get('year', '?')} | {paper.get('venue', '?')[:20]} "
                f"| [{paper.get('url', 'N/A')[:50]}]({paper.get('url', '#')}) "
                f"| {paper.get('finding', '')[:100]} | {relevance} |"
            )
            new_entries.append(row)

        if new_entries:
            table_marker = "| # | Title | Authors | Year |"
            if table_marker in content:
                insert_point = content.find("\n|---", content.find(table_marker))
                next_section = content.find("\n---\n", insert_point)
                if next_section < 0:
                    next_section = len(content)
                insertion = "\n".join(new_entries) + "\n"
                content = content[:next_section] + insertion + content[next_section:]
            else:
                content += "\n\n" + KNOWLEDGE_BRAIN_TABLE_HEADER + "\n" + "\n".join(new_entries)

            self.knowledge_brain_path.write_text(content, encoding="utf-8")

    def _compute_relevance_label(self, paper: dict) -> str:
        text = f"{paper.get('title', '')} {paper.get('abstract', '')}".lower()
        npc_hits = sum(1 for kw in ["npc", "dialogue", "character", "behavior"] if kw in text)
        pcg_hits = sum(1 for kw in ["procedural", "level", "texture", "generation"] if kw in text)
        asset_hits = sum(1 for kw in ["super resolution", "upscaling", "tts", "speech"] if kw in text)

        if npc_hits >= 2:
            return "NPC brain: improves character AI"
        if pcg_hits >= 2:
            return "Procedural gen: improves level/texture pipeline"
        if asset_hits >= 1:
            return "Asset pipeline: upscaling or TTS improvement"
        return "General game AI relevance"

    async def _update_log_entry(self, new_count: int):
        if not self.knowledge_brain_path.exists():
            return
        content = self.knowledge_brain_path.read_text(encoding="utf-8")
        log_marker = "## Knowledge Update Log"
        entry = f"- **{datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC** — {new_count} new entries added (ArXiv cs.AI+cs.GR + Semantic Scholar)\n"
        if log_marker in content:
            insert_at = content.find("\n", content.find(log_marker)) + 1
            content = content[:insert_at] + entry + content[insert_at:]
        else:
            content += f"\n\n{log_marker}\n{entry}"
        self.knowledge_brain_path.write_text(content, encoding="utf-8")


async def main():
    logging.basicConfig(level=logging.INFO)
    updater = KnowledgeUpdater(
        knowledge_brain_path=ROOT / "SECOND-KNOWLEDGE-BRAIN.md",
        db_path=ROOT / "cache" / "godot_ai.db",
    )
    count = await updater.run()
    print(f"Done: {count} new entries added")


if __name__ == "__main__":
    asyncio.run(main())
