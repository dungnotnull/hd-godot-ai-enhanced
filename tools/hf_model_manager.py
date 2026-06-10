"""
hf_model_manager.py — HuggingFace model registry and lazy loader for godot-ai-enhanced
Models: Real-ESRGAN, Bark, SD-XL, CLIP, MiniLM-L6-v2, DistilRoBERTa emotion
"""

import logging
import os
import time
from pathlib import Path
from typing import Optional

import torch

log = logging.getLogger("godot_ai.hf_model_manager")

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

os.environ["TRANSFORMERS_CACHE"] = str(MODELS_DIR)
os.environ["HF_HOME"] = str(MODELS_DIR)

IDLE_UNLOAD_SECONDS = 600

MODEL_REGISTRY = {
    "emotion_detection":   "j-hartmann/emotion-english-distilroberta-base",
    "sentence_similarity": "sentence-transformers/all-MiniLM-L6-v2",
    "image_generation":    "stabilityai/stable-diffusion-xl-base-1.0",
    "image_upscaling":     "ai-forever/Real-ESRGAN",
    "text_to_speech":      "suno/bark",
    "clip":                "openai/clip-vit-large-patch14",
}


def _get_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


DEVICE = _get_device()
log.info(f"HFModelManager: device={DEVICE}")


class _ModelEntry:
    def __init__(self, model, last_used: float):
        self.model = model
        self.last_used = last_used


class HFModelManager:
    _instance = None
    _loaded: dict[str, _ModelEntry] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def _touch(self, key: str):
        if key in self._loaded:
            self._loaded[key].last_used = time.time()

    def _unload_idle(self):
        now = time.time()
        to_unload = [
            k for k, v in self._loaded.items()
            if now - v.last_used > IDLE_UNLOAD_SECONDS
        ]
        for key in to_unload:
            del self._loaded[key]
            if DEVICE == "cuda":
                torch.cuda.empty_cache()
            log.info(f"Unloaded idle model: {key}")

    # ── Sentence Transformers ──────────────────────────────────────────────

    def get_model(self, task: str):
        self._unload_idle()
        if task not in self._loaded:
            model_id = MODEL_REGISTRY.get(task)
            if model_id is None:
                raise ValueError(f"Unknown task: {task}")
            log.info(f"Loading {task}: {model_id}")
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer(model_id, cache_folder=str(MODELS_DIR), device=DEVICE)
            self._loaded[task] = _ModelEntry(model, time.time())
        self._touch(task)
        return self._loaded[task].model

    # ── HF Pipeline (emotion, etc.) ────────────────────────────────────────

    def get_pipeline(self, task: str):
        self._unload_idle()
        if task not in self._loaded:
            model_id = MODEL_REGISTRY.get(task)
            if model_id is None:
                raise ValueError(f"Unknown task: {task}")
            log.info(f"Loading pipeline {task}: {model_id}")
            from transformers import pipeline
            pipe = pipeline(
                "text-classification",
                model=model_id,
                device=0 if DEVICE == "cuda" else -1,
                model_kwargs={"cache_dir": str(MODELS_DIR)},
            )
            self._loaded[task] = _ModelEntry(pipe, time.time())
        self._touch(task)
        return self._loaded[task].model

    # ── Real-ESRGAN ────────────────────────────────────────────────────────

    def upscale_image(self, image, scale: int = 4, denoise_strength: float = 0.5):
        """Upscale PIL image using Real-ESRGAN. Returns PIL Image or None."""
        self._unload_idle()
        key = f"real_esrgan_x{scale}"
        if key not in self._loaded:
            try:
                from basicsr.archs.rrdbnet_arch import RRDBNet
                from realesrgan import RealESRGANer

                model_map = {
                    4: ("RealESRGAN_x4plus", 4, 23),
                    2: ("RealESRGAN_x2plus", 2, 23),
                    8: ("RealESRGAN_x4plus", 4, 23),
                }
                model_name, net_scale, num_block = model_map.get(scale, model_map[4])
                weights_path = MODELS_DIR / f"{model_name}.pth"

                if not weights_path.exists():
                    self._download_esrgan_weights(model_name, weights_path)

                net = RRDBNet(
                    num_in_ch=3, num_out_ch=3, num_feat=64,
                    num_block=num_block, num_grow_ch=32, scale=net_scale,
                )
                upsampler = RealESRGANer(
                    scale=net_scale,
                    model_path=str(weights_path),
                    model=net,
                    tile=512,
                    tile_pad=32,
                    pre_pad=0,
                    half=DEVICE == "cuda",
                    device=torch.device(DEVICE),
                )
                self._loaded[key] = _ModelEntry(upsampler, time.time())
                log.info(f"Real-ESRGAN x{scale} loaded")
            except ImportError:
                log.warning("realesrgan/basicsr not installed; using PIL fallback")
                return self._lanczos_fallback(image, scale)
            except Exception as e:
                log.error(f"Real-ESRGAN load failed: {e}")
                return self._lanczos_fallback(image, scale)

        self._touch(key)
        try:
            upsampler = self._loaded[key].model
            import numpy as np
            img_np = np.array(image)
            output, _ = upsampler.enhance(img_np, outscale=scale)
            from PIL import Image
            enhanced = Image.fromarray(output)
            if scale == 8:
                enhanced = enhanced.resize(
                    (image.width * 8, image.height * 8), resample=Image.LANCZOS
                )
            return enhanced
        except Exception as e:
            log.error(f"Real-ESRGAN inference failed: {e}")
            return self._lanczos_fallback(image, scale)

    def _download_esrgan_weights(self, model_name: str, weights_path: Path):
        import urllib.request
        urls = {
            "RealESRGAN_x4plus": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
            "RealESRGAN_x2plus": "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth",
        }
        url = urls.get(model_name)
        if url:
            log.info(f"Downloading {model_name} weights...")
            urllib.request.urlretrieve(url, str(weights_path))

    def _lanczos_fallback(self, image, scale: int):
        from PIL import Image
        return image.resize((image.width * scale, image.height * scale), Image.LANCZOS)

    # ── Bark TTS ───────────────────────────────────────────────────────────

    def generate_speech(self, text: str, speaker_id: str = "v2/en_speaker_0") -> Optional[object]:
        """Generate speech audio array using Bark. Returns numpy array or None."""
        self._unload_idle()
        if "bark" not in self._loaded:
            try:
                from bark import preload_models
                log.info("Loading Bark TTS models...")
                preload_models(text_use_small=True, coarse_use_small=True)
                self._loaded["bark"] = _ModelEntry("loaded", time.time())
                log.info("Bark TTS loaded")
            except ImportError:
                log.warning("bark package not installed")
                return None
            except Exception as e:
                log.error(f"Bark load failed: {e}")
                return None

        self._touch("bark")
        try:
            from bark import generate_audio, SAMPLE_RATE
            audio_array = generate_audio(
                text,
                history_prompt=speaker_id,
                text_temp=0.7,
                waveform_temp=0.7,
            )
            return audio_array
        except Exception as e:
            log.error(f"Bark inference failed: {e}")
            return None

    # ── Stable Diffusion XL ────────────────────────────────────────────────

    def generate_image(
        self,
        positive_prompt: str,
        negative_prompt: str = "",
        width: int = 1024,
        height: int = 1024,
        num_inference_steps: int = 30,
        guidance_scale: float = 7.5,
    ) -> Optional[object]:
        """Generate image using SD-XL. Returns PIL Image or None."""
        self._unload_idle()
        if "sdxl" not in self._loaded:
            try:
                from diffusers import StableDiffusionXLPipeline
                log.info("Loading Stable Diffusion XL...")
                pipe = StableDiffusionXLPipeline.from_pretrained(
                    MODEL_REGISTRY["image_generation"],
                    torch_dtype=torch.float16 if DEVICE == "cuda" else torch.float32,
                    use_safetensors=True,
                    variant="fp16" if DEVICE == "cuda" else None,
                    cache_dir=str(MODELS_DIR),
                )
                pipe = pipe.to(DEVICE)
                if DEVICE == "cuda":
                    pipe.enable_model_cpu_offload()
                self._loaded["sdxl"] = _ModelEntry(pipe, time.time())
                log.info("SD-XL loaded")
            except ImportError:
                log.warning("diffusers not installed; texture generation unavailable")
                return None
            except Exception as e:
                log.error(f"SD-XL load failed: {e}")
                return None

        self._touch("sdxl")
        try:
            pipe = self._loaded["sdxl"].model
            result = pipe(
                prompt=positive_prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                num_inference_steps=num_inference_steps,
                guidance_scale=guidance_scale,
            )
            return result.images[0]
        except Exception as e:
            log.error(f"SD-XL inference failed: {e}")
            return None

    # ── CLIP Scoring ───────────────────────────────────────────────────────

    def clip_score(self, image, text: str) -> float:
        """Compute CLIP cosine similarity between image and text. Returns score 0.0–1.0."""
        self._unload_idle()
        if "clip" not in self._loaded:
            try:
                from transformers import CLIPProcessor, CLIPModel
                log.info("Loading CLIP model...")
                model_id = MODEL_REGISTRY["clip"]
                processor = CLIPProcessor.from_pretrained(model_id, cache_dir=str(MODELS_DIR))
                model = CLIPModel.from_pretrained(model_id, cache_dir=str(MODELS_DIR)).to(DEVICE)
                self._loaded["clip"] = _ModelEntry((processor, model), time.time())
                log.info("CLIP loaded")
            except ImportError:
                log.warning("transformers not installed; CLIP scoring unavailable")
                return 0.5
            except Exception as e:
                log.error(f"CLIP load failed: {e}")
                return 0.5

        self._touch("clip")
        try:
            processor, model = self._loaded["clip"].model
            inputs = processor(text=[text], images=image, return_tensors="pt", padding=True)
            inputs = {k: v.to(DEVICE) for k, v in inputs.items()}
            with torch.no_grad():
                outputs = model(**inputs)
            similarity = outputs.logits_per_image.softmax(dim=1)[0][0].item()
            return min(1.0, max(0.0, similarity))
        except Exception as e:
            log.error(f"CLIP scoring failed: {e}")
            return 0.5

    def unload_all(self):
        self._loaded.clear()
        if DEVICE == "cuda":
            torch.cuda.empty_cache()
        log.info("All models unloaded")
