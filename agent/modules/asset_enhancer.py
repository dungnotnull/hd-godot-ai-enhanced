"""
asset_enhancer.py — Real-ESRGAN neural upscaling + Bark TTS voice synthesis
"""

import asyncio
import base64
import hashlib
import io
import logging
from pathlib import Path
from typing import Optional

import numpy as np

log = logging.getLogger("godot_ai.asset_enhancer")

BARK_SEGMENT_MAX_CHARS = 280
SUPPORTED_FORMATS = {"png", "jpg", "jpeg", "bmp", "webp", "tiff"}


class AssetEnhancer:
    def __init__(self, cache_dir: Path, config: dict):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        (self.cache_dir / "audio").mkdir(exist_ok=True)
        self.config = config
        self._hf_mgr = None

    def _get_hf_manager(self):
        if self._hf_mgr is None:
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
            from tools.hf_model_manager import HFModelManager
            self._hf_mgr = HFModelManager()
        return self._hf_mgr

    # ── Image Enhancement ──────────────────────────────────────────────────

    async def enhance(
        self,
        image_bytes: bytes,
        scale: int = 4,
        denoise_strength: float = 0.5,
        output_format: str = "png",
    ) -> dict:
        if scale not in (2, 4, 8):
            raise ValueError(f"Unsupported scale: {scale}. Use 2, 4, or 8.")

        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        original_size = list(img.size)

        cache_key = hashlib.md5(image_bytes + f"{scale}_{denoise_strength}".encode()).hexdigest()
        cache_path = self.cache_dir / f"{cache_key}.{output_format}"

        if cache_path.exists():
            enhanced_bytes = cache_path.read_bytes()
            w, h = original_size
            return {
                "enhanced_b64": base64.b64encode(enhanced_bytes).decode(),
                "original_size": original_size,
                "new_size": [w * scale, h * scale],
                "cached": True,
            }

        enhanced_img = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self._run_esrgan(img, scale, denoise_strength),
        )

        if enhanced_img is None:
            enhanced_img = img.resize(
                (img.width * scale, img.height * scale),
                resample=Image.LANCZOS,
            )
            log.warning("Real-ESRGAN unavailable, falling back to Lanczos upscaling")

        buf = io.BytesIO()
        save_format = "JPEG" if output_format.lower() in ("jpg", "jpeg") else output_format.upper()
        enhanced_img.save(buf, format=save_format)
        enhanced_bytes = buf.getvalue()

        cache_path.write_bytes(enhanced_bytes)

        return {
            "enhanced_b64": base64.b64encode(enhanced_bytes).decode(),
            "original_size": original_size,
            "new_size": list(enhanced_img.size),
            "cached": False,
        }

    def _run_esrgan(self, img, scale: int, denoise_strength: float):
        try:
            mgr = self._get_hf_manager()
            return mgr.upscale_image(img, scale=scale, denoise_strength=denoise_strength)
        except Exception as e:
            log.error(f"Real-ESRGAN inference failed: {e}")
            return None

    def _tile_upscale(self, img, scale: int, tile_size: int = 512, overlap: int = 32):
        """Tile-based upscaling to avoid VRAM OOM on large images"""
        from PIL import Image
        w, h = img.size
        result = Image.new("RGB", (w * scale, h * scale))

        for y in range(0, h, tile_size - overlap):
            for x in range(0, w, tile_size - overlap):
                x_end = min(x + tile_size, w)
                y_end = min(y + tile_size, h)
                tile = img.crop((x, y, x_end, y_end))

                mgr = self._get_hf_manager()
                enhanced_tile = mgr.upscale_image(tile, scale=scale)
                if enhanced_tile is None:
                    enhanced_tile = tile.resize(
                        (tile.width * scale, tile.height * scale),
                        Image.LANCZOS,
                    )

                dest_x = x * scale
                dest_y = y * scale
                result.paste(enhanced_tile, (dest_x, dest_y))

        return result

    # ── Voice Synthesis ────────────────────────────────────────────────────

    async def synthesize_voice(
        self,
        text: str,
        speaker_id: str = "v2/en_speaker_0",
        output_format: str = "wav",
    ) -> dict:
        if not text.strip():
            raise ValueError("Text cannot be empty")

        segments = self._split_text(text, max_chars=BARK_SEGMENT_MAX_CHARS)
        log.info(f"Bark TTS: {len(segments)} segment(s) for {len(text)} chars")

        audio_segments = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self._generate_bark_audio(segments, speaker_id),
        )

        if audio_segments is None:
            audio_segments = self._tts_fallback(text)

        audio_array = self._concatenate_segments(audio_segments)
        sample_rate = 24000
        duration_s = len(audio_array) / sample_rate

        audio_bytes = self._array_to_audio(audio_array, sample_rate, output_format)

        cache_key = hashlib.md5(f"{text}{speaker_id}".encode()).hexdigest()
        cache_path = self.cache_dir / "audio" / f"{cache_key}.{output_format}"
        cache_path.write_bytes(audio_bytes)

        return {
            "audio_b64": base64.b64encode(audio_bytes).decode(),
            "duration_seconds": round(duration_s, 2),
            "format": output_format,
        }

    def _split_text(self, text: str, max_chars: int) -> list[str]:
        if len(text) <= max_chars:
            return [text]

        import re
        sentences = re.split(r"(?<=[.!?])\s+", text)
        segments = []
        current = ""
        for sentence in sentences:
            if len(current) + len(sentence) + 1 <= max_chars:
                current = f"{current} {sentence}".strip()
            else:
                if current:
                    segments.append(current)
                current = sentence[:max_chars]
        if current:
            segments.append(current)
        return segments or [text[:max_chars]]

    def _generate_bark_audio(self, segments: list[str], speaker_id: str) -> Optional[list]:
        try:
            mgr = self._get_hf_manager()
            results = []
            for seg in segments:
                audio = mgr.generate_speech(seg, speaker_id)
                if audio is not None:
                    results.append(audio)
            return results if results else None
        except Exception as e:
            log.error(f"Bark TTS failed: {e}")
            return None

    def _tts_fallback(self, text: str) -> list:
        """Silent fallback: return 1 second of silence"""
        log.warning("TTS fallback: returning silence")
        return [np.zeros(24000, dtype=np.float32)]

    def _concatenate_segments(self, segments: list) -> np.ndarray:
        silence = np.zeros(int(24000 * 0.05), dtype=np.float32)
        parts = []
        for i, seg in enumerate(segments):
            arr = np.array(seg, dtype=np.float32)
            if arr.max() > 1.0:
                arr = arr / 32768.0
            parts.append(arr)
            if i < len(segments) - 1:
                parts.append(silence)
        return np.concatenate(parts) if parts else np.zeros(24000, dtype=np.float32)

    def _array_to_audio(self, audio_array: np.ndarray, sample_rate: int, fmt: str) -> bytes:
        import scipy.io.wavfile as wav
        buf = io.BytesIO()
        pcm = (audio_array * 32767).astype(np.int16)
        wav.write(buf, sample_rate, pcm)
        wav_bytes = buf.getvalue()

        if fmt.lower() == "ogg":
            try:
                import subprocess
                result = subprocess.run(
                    ["ffmpeg", "-i", "pipe:0", "-c:a", "libvorbis", "-q:a", "4", "-f", "ogg", "pipe:1"],
                    input=wav_bytes,
                    capture_output=True,
                    timeout=30,
                )
                if result.returncode == 0:
                    return result.stdout
            except Exception as e:
                log.warning(f"OGG conversion failed: {e}; returning WAV")

        return wav_bytes
