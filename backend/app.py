"""FastAPI backend for the AI Sports Video Coach demo."""

import base64
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from PIL import Image, ImageChops, ImageEnhance, ImageFilter
from pydantic import BaseModel

from backend.director_system import compile_h3_request, export_director_catalog
from backend.prompts import (
    BIOMECHANICS_ANALYSIS_PROMPT,
    DEMO_ANALYSIS_DATA,
    STYLE_PRESETS,
)

ASSETS_DIR = ROOT_DIR / "assets"
H3_DEMO_DIR = ASSETS_DIR / "h3_demo"
H3_V2_DIR = ASSETS_DIR / "h3_v2"
H3_V3_DIR = ASSETS_DIR / "h3_v3"
FRONTEND_DIR = ROOT_DIR / "frontend"
V5_SHOTS_CONFIG = ROOT_DIR / "configs" / "v5_director_shots.json"
V5_MANIFEST_PATH = ROOT_DIR / "runs" / "v5_dynamic_camera" / "run_manifest.json"

app = FastAPI(title="AI 运动视频教练 Demo", version="0.1.0")

if ASSETS_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


class AnalyzeRequest(BaseModel):
    """Request payload for multimodal biomechanics analysis."""

    image_base64: str
    sport_hint: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None


class ReconstructRequest(BaseModel):
    """Request payload for pose-preserving cinematic image reconstruction."""

    image_base64: str
    style_preset: str = "nike_dramatic"
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    image_model: Optional[str] = None


class DirectorCompileRequest(BaseModel):
    """Structured 6-layer slot payload for normalized MiniMax-H3 compilation."""

    shot_id: str = "hl01"
    conditioning_topology: Optional[str] = None
    camera_angle: Optional[str] = None
    camera_motion: Optional[str] = None
    lens_grade: Optional[str] = None
    ball_physics: Optional[str] = None
    seed: Optional[int] = None
    action_beat_note: Optional[str] = None


def _strip_data_url_prefix(data: str) -> bytes:
    """Decode a base64 string or data URL into raw bytes."""
    if "," in data and data.lstrip().startswith("data:"):
        data = data.split(",", 1)[1]
    return base64.b64decode(data.strip())


def _encode_pil_to_data_url(img: Image.Image) -> str:
    """Encode a PIL Image to a PNG base64 data URL."""
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _extract_json_object(text: str) -> Dict[str, Any]:
    """Extract and parse a JSON object from LLM text output."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def _probe_video_duration(video_path: str) -> float:
    """Probe video duration in seconds using ffprobe, defaulting to 3.0s on failure."""
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                video_path,
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        val = float(res.stdout.strip())
        if math.isfinite(val) and val > 0:
            return val
    except Exception:
        pass
    return 3.0


def _local_cinematic_enhance(img: Image.Image, style_preset: str) -> Image.Image:
    """Apply pose-preserving cinematic lighting and grading locally with Pillow."""
    rgb = img.convert("RGB")
    w, h = rgb.size

    # 1. Subtle S-curve contrast LUT preserving skin & jersey detail
    lut = []
    for i in range(256):
        x = i / 255.0
        # Gentle sigmoidal S-curve
        y = 0.5 + 0.5 * math.tanh(2.5 * (x - 0.5)) / math.tanh(1.25)
        lut.append(max(0, min(255, int(round(y * 255)))))
    graded = rgb.point(lut * 3)

    # 2. Split-toning based on selected preset
    r, g, b = graded.split()
    if style_preset == "cyber_arena":
        # Cool cyan shadow lift + crisp electric blue highlights
        r = r.point(lambda p: int(max(0, min(255, p * 0.88))))
        g = g.point(lambda p: int(max(0, min(255, p * 1.02 + (12 if p < 90 else 0)))))
        b = b.point(lambda p: int(max(0, min(255, p * 1.12 + (22 if p < 100 else 8)))))
        spot_color = (0, 210, 255)
    elif style_preset == "neon_court":
        # Dark teal shadows + warm tungsten highlights
        r = r.point(lambda p: int(max(0, min(255, p * 1.07 if p > 128 else p * 0.86))))
        g = g.point(lambda p: int(max(0, min(255, p * 0.98 + (8 if p < 80 else 0)))))
        b = b.point(lambda p: int(max(0, min(255, p * 0.88 if p > 128 else p * 1.12 + 10))))
        spot_color = (255, 170, 70)
    else:
        # nike_dramatic: moody slate shadows + warm dramatic highlight punch
        r = r.point(lambda p: int(max(0, min(255, p * 1.05 if p > 130 else p * 0.84))))
        g = g.point(lambda p: int(max(0, min(255, p * 0.96))))
        b = b.point(lambda p: int(max(0, min(255, p * 0.92 if p > 130 else p * 1.08 + 8))))
        spot_color = (140, 225, 255)

    graded = Image.merge("RGB", (r, g, b))
    graded = ImageEnhance.Contrast(graded).enhance(1.16)
    graded = ImageEnhance.Color(graded).enhance(1.12)

    # 3. Highlight bloom (screen blend of blurred bright regions)
    luma = graded.convert("L")
    bright_mask = luma.point(lambda p: 255 if p > 185 else 0).filter(
        ImageFilter.GaussianBlur(radius=max(6, w // 90))
    )
    bloom_layer = ImageChops.multiply(graded, bright_mask.convert("RGB"))
    bloom_layer = bloom_layer.filter(ImageFilter.GaussianBlur(radius=max(8, w // 65)))
    graded = ImageChops.screen(
        graded, ImageEnhance.Brightness(bloom_layer).enhance(0.45)
    )

    # 4. Dramatic vignette + subtle overhead spotlight beam
    # Build low-res gradient mask for speed and smooth interpolation
    gw, gh = 160, 90
    vignette_pixels = bytearray(gw * gh)
    spot_pixels = bytearray(gw * gh)
    for py in range(gh):
        ny = py / max(1, gh - 1)
        for px in range(gw):
            nx = px / max(1, gw - 1)
            dx = (nx - 0.45) * 1.25
            dy = (ny - 0.42) * 1.15
            dist = math.sqrt(dx * dx + dy * dy)
            vig = max(0.32, min(1.0, 1.08 - 0.62 * (dist ** 1.45)))
            vignette_pixels[py * gw + px] = int(vig * 255)

            # Overhead spotlight cone centered slightly left of center
            cone_dist = abs(nx - 0.42) / (0.14 + 0.35 * ny)
            cone = max(0.0, 1.0 - cone_dist) * (1.0 - 0.55 * ny)
            spot_pixels[py * gw + px] = int(min(255, cone * 52))

    vig_mask = Image.frombytes("L", (gw, gh), bytes(vignette_pixels)).resize(
        (w, h), Image.Resampling.BICUBIC
    )
    dark_base = Image.new("RGB", (w, h), (4, 8, 18))
    graded = Image.composite(graded, dark_base, vig_mask)

    spot_alpha = Image.frombytes("L", (gw, gh), bytes(spot_pixels)).resize(
        (w, h), Image.Resampling.BICUBIC
    )
    spot_layer = Image.new("RGB", (w, h), spot_color)
    spot_masked = Image.composite(
        spot_layer, Image.new("RGB", (w, h), (0, 0, 0)), spot_alpha
    )
    graded = ImageChops.screen(graded, spot_masked)

    # 5. Crisp local clarity sharpening
    graded = graded.filter(ImageFilter.UnsharpMask(radius=1.6, percent=125, threshold=3))
    return graded


@app.get("/")
async def index() -> FileResponse:
    """Serve the main single-page web studio."""
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(str(index_path))


@app.get("/api/demo-data")
async def get_demo_data() -> JSONResponse:
    """Return pre-generated showcase asset URLs, style presets, and analysis JSON."""
    return JSONResponse(
        {
            "assets": {
                "stage1": "/assets/stage1_original.png",
                "stage2": "/assets/stage2_reconstructed.png",
                "stage3": "/assets/stage3_scifi_coach.png",
            },
            "styles": list(STYLE_PRESETS.values()),
            "analysis": DEMO_ANALYSIS_DATA,
        }
    )


H3_DEMO_ASSET_FILES: Dict[str, str] = {
    "source_clip": "source_clip.mp4",
    "comparison_before_after": "comparison_before_after.mp4",
    "h3_ref2va_v2v": "h3_ref2va_v2v.mp4",
    "h3_fl2va_keyframe": "h3_fl2va_keyframe.mp4",
    "h3_ref2va_hybrid": "h3_ref2va_hybrid.mp4",
    "frame_start": "frame_start.png",
    "frame_apex": "frame_apex.png",
    "reconstructed_start": "reconstructed_start.png",
    "reconstructed_apex": "reconstructed_apex.png",
    "scifi_coach_apex": "scifi_coach_apex.png",
    "storyboard_ref2va": "storyboard_ref2va.png",
    "storyboard_fl2va": "storyboard_fl2va.png",
    "storyboard_hybrid": "storyboard_hybrid.png",
}


@app.get("/api/h3-demo")
async def get_h3_demo() -> JSONResponse:
    """Return available MiniMax-H3 real-video demo assets and parsed VLM analysis."""
    assets: Dict[str, str] = {}
    for key, filename in H3_DEMO_ASSET_FILES.items():
        if (H3_DEMO_DIR / filename).is_file():
            assets[key] = f"/assets/h3_demo/{filename}"

    vlm_analysis: Optional[Dict[str, Any]] = None
    vlm_error: Optional[str] = None
    vlm_path = H3_DEMO_DIR / "vlm_analysis.json"
    if vlm_path.is_file():
        try:
            vlm_analysis = json.loads(vlm_path.read_text(encoding="utf-8"))
        except Exception as exc:
            vlm_error = str(exc)

    core_ready = all(
        k in assets
        for k in ("source_clip", "comparison_before_after", "h3_ref2va_v2v", "h3_fl2va_keyframe")
    )
    return JSONResponse(
        {
            "ready": core_ready,
            "assets": assets,
            "analysis": vlm_analysis,
            "analysis_error": vlm_error,
        }
    )


H3_V2_VIDEO_FILES: Dict[str, str] = {
    "full_session_2min": "full_session_2min.mp4",
    "highlight_reel": "highlight_reel.mp4",
    "coaching_breakdown": "coaching_breakdown.mp4",
    "hl_01": "hl_01.mp4",
    "hl_02": "hl_02.mp4",
    "hl_03": "hl_03.mp4",
    "coach_01_closeup": "coach_01_closeup.mp4",
    "coach_02_closeup": "coach_02_closeup.mp4",
}


H3_V3_VIDEO_FILES: Dict[str, str] = {
    "full_session_2min": "full_session_2min.mp4",
    "v3_highlight_reel": "v3_highlight_reel.mp4",
    "v3_coaching_breakdown": "v3_coaching_breakdown.mp4",
    "v3_coaching_src_all": "v3_coaching_src_all.mp4",
    "v3_coaching_compare_all": "v3_coaching_compare_all.mp4",
    "v3_hl_01": "v3_hl_01.mp4",
    "v3_hl_02": "v3_hl_02.mp4",
    "v3_hl_03": "v3_hl_03.mp4",
    "v3_coach_01": "v3_coach_01.mp4",
    "v3_coach_02": "v3_coach_02.mp4",
    "v3_coach_03": "v3_coach_03.mp4",
    "v3_coach_01_src": "v3_coach_01_src.mp4",
    "v3_coach_02_src": "v3_coach_02_src.mp4",
    "v3_coach_03_src": "v3_coach_03_src.mp4",
    "v3_coach_01_compare": "v3_coach_01_compare.mp4",
    "v3_coach_02_compare": "v3_coach_02_compare.mp4",
    "v3_coach_03_compare": "v3_coach_03_compare.mp4",
}


def _scan_long_video_demo(
    demo_dir: Path,
    url_prefix: str,
    video_files: Dict[str, str],
    timeline_filename: str,
    required_keys: tuple[str, ...],
) -> Dict[str, Any]:
    """Scan a long-video demo asset folder for MP4s, PNG keyframes/storyboards, and timeline JSON."""
    assets: Dict[str, str] = {}
    for key, filename in video_files.items():
        fpath = demo_dir / filename
        if fpath.is_file():
            ver = int(fpath.stat().st_mtime)
            assets[key] = f"{url_prefix}/{filename}?v={ver}"

    keyframes: Dict[str, str] = {}
    storyboards: Dict[str, str] = {}
    if demo_dir.is_dir():
        for png_path in sorted(demo_dir.rglob("*.png")):
            rel = png_path.relative_to(demo_dir).as_posix()
            ver = int(png_path.stat().st_mtime)
            url = f"{url_prefix}/{rel}?v={ver}"
            stem = png_path.stem
            assets[stem] = url
            if "storyboard" in stem.lower():
                storyboards[stem] = url
            else:
                keyframes[stem] = url

    timeline: Optional[Dict[str, Any]] = None
    timeline_error: Optional[str] = None
    timeline_path = demo_dir / timeline_filename
    if timeline_path.is_file():
        try:
            timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
        except Exception as exc:
            timeline_error = str(exc)

    core_ready = bool(timeline) and all(k in assets for k in required_keys)
    return {
        "ready": core_ready,
        "assets": assets,
        "keyframes": keyframes,
        "storyboards": storyboards,
        "timeline": timeline,
        "timeline_error": timeline_error,
    }


@app.get("/api/h3-v2-demo")
async def get_h3_v2_demo() -> JSONResponse:
    """Return V2 2-minute long-video dual-mode assets and session_timeline.json."""
    return JSONResponse(
        _scan_long_video_demo(
            H3_V2_DIR,
            "/assets/h3_v2",
            H3_V2_VIDEO_FILES,
            "session_timeline.json",
            ("full_session_2min", "highlight_reel", "coaching_breakdown"),
        )
    )


@app.get("/api/h3-v3-demo")
async def get_h3_v3_demo() -> JSONResponse:
    """Return V3/V5 hyper-realistic outdoor-court assets and analyst_timeline.json."""
    return JSONResponse(
        _scan_long_video_demo(
            H3_V3_DIR,
            "/assets/h3_v3",
            H3_V3_VIDEO_FILES,
            "analyst_timeline.json",
            ("full_session_2min", "v3_highlight_reel", "v3_coaching_breakdown"),
        )
    )


def _load_v5_shots_config() -> Dict[str, Any]:
    if V5_SHOTS_CONFIG.is_file():
        return json.loads(V5_SHOTS_CONFIG.read_text(encoding="utf-8"))
    return {"version": "v5_dynamic_director", "remote_input_dir": "/nix/services/minimax-h3/inputs/sports_coach_v4", "defaults": {}, "shots": {}}


@app.get("/api/director-config")
async def get_director_config() -> JSONResponse:
    """Return 6-layer orthogonal director presets, V5 shot declarations, manifest, and causal attribution matrix."""
    shots_cfg = _load_v5_shots_config()
    manifest: Dict[str, Any] = {}
    if V5_MANIFEST_PATH.is_file():
        try:
            manifest = json.loads(V5_MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}
    return JSONResponse(
        {
            "catalog": export_director_catalog(),
            "shots_config": shots_cfg,
            "manifest": manifest,
        }
    )


@app.post("/api/director-compile")
async def post_director_compile(req: DirectorCompileRequest) -> JSONResponse:
    """Compile structured camera/topology/lens slots into exact MiniMax-H3 prompt and payload JSON."""
    shots_cfg = _load_v5_shots_config()
    shots = shots_cfg.get("shots", {})
    if req.shot_id not in shots:
        raise HTTPException(status_code=400, detail=f"Unknown shot_id: {req.shot_id}")
    merged = {**shots_cfg.get("defaults", {}), **shots[req.shot_id]}
    for field in ("conditioning_topology", "camera_angle", "camera_motion", "lens_grade", "ball_physics", "seed", "action_beat_note"):
        val = getattr(req, field, None)
        if val is not None and val != "":
            merged[field] = val
    try:
        compiled = compile_h3_request(
            merged,
            remote_dir=shots_cfg.get("remote_input_dir", "/nix/services/minimax-h3/inputs/sports_coach_v4"),
        )
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid director slot preset: {exc}") from exc
    return JSONResponse(compiled)


@app.post("/api/extract-frames")
async def extract_frames(request: Request) -> JSONResponse:
    """Extract up to 6 evenly spaced keyframes from an uploaded video via ffmpeg."""
    content_type = request.headers.get("content-type", "")
    filename = request.headers.get("x-filename", "upload.mp4")

    if "application/json" in content_type:
        payload = await request.json()
        video_b64 = payload.get("video_base64")
        if not video_b64:
            raise HTTPException(status_code=400, detail="Missing video_base64")
        video_bytes = _strip_data_url_prefix(video_b64)
        filename = payload.get("filename", filename)
    else:
        video_bytes = await request.body()

    if not video_bytes:
        raise HTTPException(status_code=400, detail="Empty video payload")

    suffix = Path(filename).suffix or ".mp4"
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        in_file = tmp_path / f"input{suffix}"
        in_file.write_bytes(video_bytes)

        duration = _probe_video_duration(str(in_file))
        target_count = 6
        fps_rate = max(0.25, target_count / max(0.5, duration))
        out_pattern = str(tmp_path / "frame_%02d.png")

        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(in_file),
                "-vf",
                f"fps={fps_rate:.4f},scale='min(1280,iw)':-2",
                "-frames:v",
                str(target_count),
                out_pattern,
            ],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        if proc.returncode != 0:
            raise HTTPException(
                status_code=500,
                detail=f"ffmpeg frame extraction failed: {proc.stderr[-300:]}",
            )

        frame_files = sorted(tmp_path.glob("frame_*.png"))
        if not frame_files:
            raise HTTPException(status_code=500, detail="No frames extracted from video")

        frames: List[Dict[str, Any]] = []
        n = len(frame_files)
        for idx, fpath in enumerate(frame_files):
            with Image.open(fpath) as im:
                data_url = _encode_pil_to_data_url(im)
            ts = (duration * (idx + 0.5)) / max(1, n)
            needs_coaching = idx in {max(1, n // 2 - 1), n // 2}
            frames.append(
                {
                    "index": idx,
                    "timestamp": round(ts, 2),
                    "label": f"关键帧 #{idx + 1:02d} ({ts:.1f}s)",
                    "needs_coaching": needs_coaching,
                    "coach_tag": "动作峰值 · 需指导" if needs_coaching else "过渡帧",
                    "image_base64": data_url,
                }
            )

        return JSONResponse({"duration": round(duration, 2), "frames": frames})


@app.post("/api/analyze")
async def analyze_frame(req: AnalyzeRequest) -> JSONResponse:
    """Analyze a sports keyframe via VLM API or return structured Demo analysis."""
    if not req.image_base64:
        raise HTTPException(status_code=400, detail="image_base64 is required")

    if not req.api_key:
        demo = json.loads(json.dumps(DEMO_ANALYSIS_DATA))
        if req.sport_hint:
            demo["sport"] = req.sport_hint
        return JSONResponse({"mode": "demo", "analysis": demo})

    model_name = req.model or "gpt-4o"
    base_url = (req.base_url or "https://api.openai.com/v1").rstrip("/")
    image_url = (
        req.image_base64
        if req.image_base64.startswith("data:")
        else f"data:image/png;base64,{req.image_base64}"
    )

    user_text = "请对这张运动关键帧进行生物力学动作分析与科幻教练标注规划。"
    if req.sport_hint:
        user_text += f" 运动类型参考：{req.sport_hint}。"

    try:
        client = OpenAI(api_key=req.api_key, base_url=base_url)
        resp = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": BIOMECHANICS_ANALYSIS_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                },
            ],
            temperature=0.2,
            max_tokens=1400,
        )
        content = resp.choices[0].message.content or ""
        parsed = _extract_json_object(content)
        return JSONResponse({"mode": "live", "analysis": parsed})
    except Exception as exc:
        demo = json.loads(json.dumps(DEMO_ANALYSIS_DATA))
        return JSONResponse(
            {
                "mode": "demo_fallback",
                "warning": f"多模态 API 调用失败，已回退本地分析模板：{exc}",
                "analysis": demo,
            }
        )


@app.post("/api/reconstruct")
async def reconstruct_frame(req: ReconstructRequest) -> JSONResponse:
    """Reconstruct frame aesthetics while preserving subject and pose."""
    if not req.image_base64:
        raise HTTPException(status_code=400, detail="image_base64 is required")

    preset = STYLE_PRESETS.get(req.style_preset, STYLE_PRESETS["nike_dramatic"])
    raw_bytes = _strip_data_url_prefix(req.image_base64)

    if req.api_key:
        base_url = (req.base_url or "https://api.openai.com/v1").rstrip("/")
        image_model = req.image_model or "gpt-image-1"
        try:
            client = OpenAI(api_key=req.api_key, base_url=base_url)
            buf = io.BytesIO(raw_bytes)
            buf.name = "frame.png"
            result = client.images.edit(
                model=image_model,
                image=buf,
                prompt=preset["prompt"],
            )
            item = result.data[0]
            if getattr(item, "b64_json", None):
                out_url = f"data:image/png;base64,{item.b64_json}"
                return JSONResponse(
                    {"mode": "live", "style_preset": preset["id"], "image_base64": out_url}
                )
            if getattr(item, "url", None):
                r = httpx.get(item.url, timeout=30)
                r.raise_for_status()
                b64 = base64.b64encode(r.content).decode("ascii")
                return JSONResponse(
                    {
                        "mode": "live",
                        "style_preset": preset["id"],
                        "image_base64": f"data:image/png;base64,{b64}",
                    }
                )
        except Exception as exc:
            with Image.open(io.BytesIO(raw_bytes)) as src:
                enhanced = _local_cinematic_enhance(src, preset["id"])
                return JSONResponse(
                    {
                        "mode": "local_fallback",
                        "style_preset": preset["id"],
                        "warning": f"图像编辑 API 调用失败，已使用本地电影级保姿光影引擎：{exc}",
                        "image_base64": _encode_pil_to_data_url(enhanced),
                    }
                )

    with Image.open(io.BytesIO(raw_bytes)) as src:
        enhanced = _local_cinematic_enhance(src, preset["id"])
        return JSONResponse(
            {
                "mode": "local",
                "style_preset": preset["id"],
                "image_base64": _encode_pil_to_data_url(enhanced),
            }
        )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    uvicorn.run("backend.app:app", host="127.0.0.1", port=port, reload=False)
