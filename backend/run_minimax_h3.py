"""MiniMax-H3 remote inference runner over SSH (`H3_SSH_HOST`) and media post-processing.

Provides clean job submission, polling, MP4 download, ffprobe inspection,
storyboard extraction, and side-by-side Before/After comparison generation.
"""

from __future__ import annotations

import os
import argparse
import concurrent.futures
import json
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

DEFAULT_SSH_HOST = os.environ.get("H3_SSH_HOST", "gpu-server")
DEFAULT_FL2VA_PORT = 30010
DEFAULT_REF2VA_PORT = 30012
DEFAULT_REMOTE_INPUT_DIR = "/nix/services/minimax-h3/inputs/sports_coach_demo"
DEFAULT_V2_REMOTE_INPUT_DIR = "/nix/services/minimax-h3/inputs/sports_coach_v2"
DEFAULT_MODEL = "MiniMaxAI/MiniMax-H3"


def _run_ssh_command(
    ssh_host: str,
    remote_cmd: str,
    *,
    stdin_bytes: Optional[bytes] = None,
    timeout: float = 120.0,
) -> bytes:
    """Execute a shell command on the remote host via SSH and return stdout bytes."""
    proc = subprocess.run(
        [
            "ssh",
            "-o",
            "ConnectTimeout=15",
            "-o",
            "ServerAliveInterval=15",
            ssh_host,
            remote_cmd,
        ],
        input=stdin_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
    )
    if proc.returncode != 0:
        err_msg = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"SSH command failed ({proc.returncode}): {err_msg}")
    return proc.stdout


def _ssh_curl_json(
    ssh_host: str,
    port: int,
    path: str,
    *,
    method: str = "GET",
    payload: Optional[Dict[str, Any]] = None,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Send an HTTP JSON request to localhost:<port> on the SSH host and parse JSON."""
    url = f"http://127.0.0.1:{port}{path}"
    if payload is not None:
        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        cmd = (
            f"curl -sS -w '\\n%{{http_code}}' -X {shlex.quote(method)} "
            f"-H 'Content-Type: application/json' --data-binary @- {shlex.quote(url)}"
        )
        raw = _run_ssh_command(ssh_host, cmd, stdin_bytes=body_bytes, timeout=timeout)
    else:
        cmd = f"curl -sS -w '\\n%{{http_code}}' -X {shlex.quote(method)} {shlex.quote(url)}"
        raw = _run_ssh_command(ssh_host, cmd, timeout=timeout)

    text = raw.decode("utf-8", errors="replace")
    if "\n" not in text:
        raise RuntimeError(f"Unexpected HTTP response from {url}: {text!r}")
    body_str, code_str = text.rsplit("\n", 1)
    status_code = int(code_str.strip())
    if status_code >= 400:
        raise RuntimeError(f"HTTP {status_code} from {url}: {body_str}")
    if not body_str.strip():
        return {"http_status": status_code}
    return json.loads(body_str)


def check_health(ssh_host: str = DEFAULT_SSH_HOST, port: int = DEFAULT_FL2VA_PORT) -> bool:
    """Verify that the MiniMax-H3 HTTP endpoint returns HTTP 200 on /health."""
    cmd = (
        f"curl -s -o /dev/null -w '%{{http_code}}' "
        f"{shlex.quote(f'http://127.0.0.1:{port}/health')} || true"
    )
    try:
        out = _run_ssh_command(ssh_host, cmd, timeout=30.0).decode("utf-8").strip()
    except RuntimeError:
        return False
    return out == "200"


def submit_video_job(
    payload: Dict[str, Any],
    *,
    ssh_host: str = DEFAULT_SSH_HOST,
    port: int = DEFAULT_REF2VA_PORT,
) -> Dict[str, Any]:
    """Submit a canonical MiniMax-H3 video generation job via POST /v1/videos."""
    resp = _ssh_curl_json(ssh_host, port, "/v1/videos", method="POST", payload=payload)
    if "id" not in resp:
        raise RuntimeError(f"Missing video id in POST /v1/videos response: {resp}")
    return resp


def poll_video_job(
    video_id: str,
    *,
    ssh_host: str = DEFAULT_SSH_HOST,
    port: int = DEFAULT_REF2VA_PORT,
    poll_interval: float = 4.0,
    timeout: float = 3600.0,
) -> Dict[str, Any]:
    """Poll GET /v1/videos/{video_id} until completed or raise on error/timeout."""
    deadline = time.monotonic() + timeout
    last_status = None
    consecutive_errors = 0
    while time.monotonic() < deadline:
        try:
            info = _ssh_curl_json(ssh_host, port, f"/v1/videos/{video_id}", method="GET")
            consecutive_errors = 0
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            consecutive_errors += 1
            if consecutive_errors >= 12:
                raise
            print(f"[H3:{port}] transient poll error ({consecutive_errors}/12): {exc}", flush=True)
            time.sleep(min(10.0, poll_interval * 2))
            continue
        status = info.get("status")
        if status != last_status:
            print(
                f"[H3:{port}] job={video_id} status={status} progress={info.get('progress')}",
                flush=True,
            )
            last_status = status
        if status == "completed":
            return info
        if status in ("failed", "cancelled", "error"):
            raise RuntimeError(f"Job {video_id} failed: {json.dumps(info, ensure_ascii=False)}")
        time.sleep(poll_interval)
    raise TimeoutError(f"Timed out waiting for job {video_id} after {timeout}s")


def download_video_content(
    video_id: str,
    output_path: Path,
    *,
    ssh_host: str = DEFAULT_SSH_HOST,
    port: int = DEFAULT_REF2VA_PORT,
    timeout: float = 300.0,
) -> Path:
    """Download MP4 bytes from GET /v1/videos/{video_id}/content into output_path."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".mp4.part")
    url = f"http://127.0.0.1:{port}/v1/videos/{video_id}/content"
    cmd = f"curl -sS -f {shlex.quote(url)}"
    data = _run_ssh_command(ssh_host, cmd, timeout=timeout)
    if len(data) < 1024:
        raise RuntimeError(f"Downloaded video {video_id} is unexpectedly small ({len(data)} bytes)")
    tmp_path.write_bytes(data)
    tmp_path.replace(output_path)
    return output_path


def run_h3_job(
    label: str,
    payload: Dict[str, Any],
    output_path: Path,
    *,
    ssh_host: str = DEFAULT_SSH_HOST,
    port: int = DEFAULT_REF2VA_PORT,
    poll_interval: float = 3.0,
    timeout: float = 3600.0,
) -> Dict[str, Any]:
    """Submit, poll, and download a MiniMax-H3 video generation job."""
    t0 = time.monotonic()
    created = submit_video_job(payload, ssh_host=ssh_host, port=port)
    video_id = created["id"]
    print(f"[{label}] Submitted job {video_id} on port {port}", flush=True)
    completed = poll_video_job(
        video_id,
        ssh_host=ssh_host,
        port=port,
        poll_interval=poll_interval,
        timeout=timeout,
    )
    saved_path = download_video_content(
        video_id,
        output_path,
        ssh_host=ssh_host,
        port=port,
    )
    wall_s = round(time.monotonic() - t0, 2)
    return {
        "label": label,
        "port": port,
        "id": video_id,
        "output_path": str(saved_path),
        "wall_time_s": wall_s,
        "inference_time_s": completed.get("inference_time_s"),
        "peak_memory_mb": completed.get("peak_memory_mb"),
        "size": completed.get("size"),
        "seconds": completed.get("seconds"),
    }


def _remote_uri(remote_dir: str, filename: str) -> str:
    """Build a canonical file:// URI for an uploaded input file on the inference host."""
    return f"file://{remote_dir.rstrip('/')}/{filename}"


def _base_payload(
    *,
    prompt: str,
    task: str,
    conditions: List[Dict[str, Any]],
    aspect_ratio: str,
    seconds: int = 5,
    short_edge: int = 768,
    num_inference_steps: int = 50,
    flow_shift: float = 12.0,
    audio_flow_shift: float = 3.0,
    seed: int = 2101,
) -> Dict[str, Any]:
    """Construct the canonical MiniMax-H3 /v1/videos JSON request payload."""
    return {
        "model": DEFAULT_MODEL,
        "prompt": prompt,
        "seconds": seconds,
        "task": task,
        "conditions": conditions,
        "target": {
            "short_edge": short_edge,
            "aspect_ratio": aspect_ratio,
            "duration_seconds": float(seconds),
        },
        "num_outputs_per_prompt": 1,
        "num_inference_steps": num_inference_steps,
        "flow_shift": flow_shift,
        "audio_flow_shift": audio_flow_shift,
        "seed": seed,
    }


def build_ref2va_payload(
    *,
    prompt: str,
    remote_dir: str = DEFAULT_REMOTE_INPUT_DIR,
    source_video_name: str = "source_clip.mp4",
    ref_arena_name: str = "reconstructed_apex.png",
    ref_hud_name: Optional[str] = "scifi_coach_apex.png",
    seconds: int = 5,
    short_edge: int = 768,
    seed: int = 2101,
    num_inference_steps: int = 50,
    flow_shift: float = 12.0,
    audio_flow_shift: float = 3.0,
) -> Dict[str, Any]:
    """Build Ref2VA V2V payload preserving <Video 1> motion with <Picture 1/2> style/HUD."""
    conditions: List[Dict[str, Any]] = [
        {"type": "video", "uri": _remote_uri(remote_dir, source_video_name), "role": "reference"},
        {"type": "image", "uri": _remote_uri(remote_dir, ref_arena_name), "role": "reference"},
    ]
    if ref_hud_name:
        conditions.append(
            {"type": "image", "uri": _remote_uri(remote_dir, ref_hud_name), "role": "reference"}
        )
    return _base_payload(
        prompt=prompt,
        task="ref2va",
        conditions=conditions,
        aspect_ratio="16:9",
        seconds=seconds,
        short_edge=short_edge,
        seed=seed,
        num_inference_steps=num_inference_steps,
        flow_shift=flow_shift,
        audio_flow_shift=audio_flow_shift,
    )


def build_fl2va_payload(
    *,
    prompt: str,
    remote_dir: str = DEFAULT_REMOTE_INPUT_DIR,
    start_frame_name: str = "reconstructed_start.png",
    end_frame_name: str = "scifi_coach_apex.png",
    seconds: int = 5,
    short_edge: int = 768,
    seed: int = 2102,
    num_inference_steps: int = 50,
    flow_shift: float = 12.0,
    audio_flow_shift: float = 3.0,
) -> Dict[str, Any]:
    """Build FL2VA keyframe-to-keyframe payload bridging start and end keyframes."""
    conditions = [
        {
            "type": "image",
            "uri": _remote_uri(remote_dir, start_frame_name),
            "role": "keyframe",
            "frame_index": 0,
        },
        {
            "type": "image",
            "uri": _remote_uri(remote_dir, end_frame_name),
            "role": "keyframe",
            "frame_index": -1,
        },
    ]
    return _base_payload(
        prompt=prompt,
        task="fl2va",
        conditions=conditions,
        aspect_ratio="auto",
        seconds=seconds,
        short_edge=short_edge,
        seed=seed,
        num_inference_steps=num_inference_steps,
        flow_shift=flow_shift,
        audio_flow_shift=audio_flow_shift,
    )


def build_hybrid_ref2va_payload(
    *,
    prompt: str,
    remote_dir: str = DEFAULT_REMOTE_INPUT_DIR,
    source_video_name: str = "source_clip.mp4",
    ref_arena_name: str = "reconstructed_apex.png",
    end_hud_name: str = "scifi_coach_apex.png",
    seconds: int = 5,
    short_edge: int = 768,
    seed: int = 2103,
    num_inference_steps: int = 50,
    flow_shift: float = 12.0,
    audio_flow_shift: float = 3.0,
) -> Dict[str, Any]:
    """Build Hybrid Ref2VA payload locking final frame to end_hud_name."""
    conditions = [
        {"type": "video", "uri": _remote_uri(remote_dir, source_video_name), "role": "reference"},
        {"type": "image", "uri": _remote_uri(remote_dir, ref_arena_name), "role": "reference"},
        {
            "type": "image",
            "uri": _remote_uri(remote_dir, end_hud_name),
            "role": "keyframe",
            "frame_index": -1,
        },
    ]
    return _base_payload(
        prompt=prompt,
        task="ref2va",
        conditions=conditions,
        aspect_ratio="16:9",
        seconds=seconds,
        short_edge=short_edge,
        seed=seed,
        num_inference_steps=num_inference_steps,
        flow_shift=flow_shift,
        audio_flow_shift=audio_flow_shift,
    )


def build_ref2va_keyframe_payload(
    *,
    prompt: str,
    remote_dir: str = DEFAULT_V2_REMOTE_INPUT_DIR,
    start_frame_name: str,
    end_frame_name: str,
    reference_image_name: Optional[str] = None,
    seconds: int = 4,
    short_edge: int = 768,
    seed: int = 2201,
    num_inference_steps: int = 36,
    flow_shift: float = 12.0,
    audio_flow_shift: float = 3.0,
) -> Dict[str, Any]:
    """Build Ref2VA payload bridging start/end keyframes with an image reference (<Picture 1>)."""
    ref_name = reference_image_name or end_frame_name
    conditions = [
        {
            "type": "image",
            "uri": _remote_uri(remote_dir, start_frame_name),
            "role": "keyframe",
            "frame_index": 0,
        },
        {
            "type": "image",
            "uri": _remote_uri(remote_dir, end_frame_name),
            "role": "keyframe",
            "frame_index": -1,
        },
        {
            "type": "image",
            "uri": _remote_uri(remote_dir, ref_name),
            "role": "reference",
        },
    ]
    return _base_payload(
        prompt=prompt,
        task="ref2va",
        conditions=conditions,
        aspect_ratio="16:9",
        seconds=seconds,
        short_edge=short_edge,
        seed=seed,
        num_inference_steps=num_inference_steps,
        flow_shift=flow_shift,
        audio_flow_shift=audio_flow_shift,
    )


def ffprobe_metadata(video_path: Path) -> Dict[str, Any]:
    """Extract duration, resolution, fps, video/audio codecs, and bitrate via ffprobe."""
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(video_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    raw = json.loads(proc.stdout.decode("utf-8"))
    video_stream = next((s for s in raw.get("streams", []) if s.get("codec_type") == "video"), {})
    audio_stream = next((s for s in raw.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = raw.get("format", {})
    return {
        "file": str(video_path),
        "size_bytes": int(fmt.get("size", 0)),
        "duration_s": round(float(fmt.get("duration", 0.0)), 3),
        "bit_rate": int(fmt.get("bit_rate", 0)) if fmt.get("bit_rate") else None,
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
        "r_frame_rate": video_stream.get("r_frame_rate"),
        "video_codec": video_stream.get("codec_name"),
        "has_audio": audio_stream is not None,
        "audio_codec": audio_stream.get("codec_name") if audio_stream else None,
        "audio_sample_rate": audio_stream.get("sample_rate") if audio_stream else None,
    }


def extract_storyboard(
    video_path: Path,
    output_png: Path,
    *,
    num_frames: int = 6,
    tile_cols: int = 3,
    tile_width: int = 480,
) -> Path:
    """Extract evenly spaced frames from video_path and assemble a labeled contact sheet."""
    output_png = Path(output_png)
    output_png.parent.mkdir(parents=True, exist_ok=True)
    meta = ffprobe_metadata(video_path)
    duration = max(float(meta["duration_s"]), 0.5)
    tile_rows = (num_frames + tile_cols - 1) // tile_cols
    fps_expr = f"{num_frames}/{duration:.4f}"
    vf = (
        f"fps={fps_expr},scale={tile_width}:-1,"
        f"drawtext=text='%{{pts\\:hms}}':x=10:y=10:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.65,"
        f"tile={tile_cols}x{tile_rows}:padding=6:color=0x0b1020"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vf",
        vf,
        "-frames:v",
        "1",
        str(output_png),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        # Fallback without drawtext if libfreetype is missing in ffmpeg build.
        vf_simple = f"fps={fps_expr},scale={tile_width}:-1,tile={tile_cols}x{tile_rows}:padding=6:color=0x0b1020"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(video_path), "-vf", vf_simple, "-frames:v", "1", str(output_png)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
    return output_png


def build_side_by_side_comparison(
    left_video: Path,
    right_video: Path,
    output_video: Path,
    *,
    target_height: int = 720,
) -> Path:
    """Build a side-by-side Before/After MP4 using audio from right_video."""
    output_video = Path(output_video)
    output_video.parent.mkdir(parents=True, exist_ok=True)
    right_meta = ffprobe_metadata(right_video)
    left_meta = ffprobe_metadata(left_video)
    duration = min(float(left_meta["duration_s"]), float(right_meta["duration_s"]))
    if duration <= 0:
        duration = float(right_meta["duration_s"] or 5.0)

    filter_complex = (
        f"[0:v]scale=-2:{target_height},fps=24,setsar=1[leftv];"
        f"[1:v]scale=-2:{target_height},fps=24,setsar=1[rightv];"
        f"[leftv][rightv]hstack=inputs=2[v]"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(left_video),
        "-i",
        str(right_video),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
    ]
    if right_meta["has_audio"]:
        cmd.extend(["-map", "1:a:0", "-c:a", "aac", "-b:a", "192k"])
    cmd.extend(
        [
            "-t",
            f"{duration:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output_video),
        ]
    )
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg hstack failed: {proc.stderr.decode('utf-8', errors='replace')}"
        )
    return output_video


def _normalize_clip_for_reel(src: Path, dst: Path) -> float:
    """Normalize a clip to 1344x768 24fps yuv420p and loudnorm stereo 32kHz PCM intermediate."""
    meta = ffprobe_metadata(src)
    vf = (
        "scale=1344:768:force_original_aspect_ratio=decrease,"
        "pad=1344:768:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,format=yuv420p"
    )
    cmd = ["ffmpeg", "-y", "-i", str(src)]
    if meta["has_audio"]:
        cmd.extend(
            [
                "-vf",
                vf,
                "-af",
                "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=32000,aformat=channel_layouts=stereo",
            ]
        )
    else:
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=32000",
                "-shortest",
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-vf",
                vf,
            ]
        )
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "14",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "pcm_s16le",
            str(dst),
        ]
    )
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise RuntimeError(
            f"ffmpeg normalize failed for {src}: {proc.stderr.decode('utf-8', errors='replace')}"
        )
    return float(ffprobe_metadata(dst)["duration_s"])


def auto_edit_reel(
    clip_paths: Sequence[Path],
    out_path: Path,
    *,
    xfade_sec: float = 0.25,
) -> Path:
    """Normalize clips to 1344x768 24fps stereo AAC 32kHz (loudnorm) and join with xfade/acrossfade."""
    paths = [Path(p) for p in clip_paths]
    if not paths:
        raise ValueError("clip_paths must contain at least one video file")
    for p in paths:
        if not p.exists():
            raise FileNotFoundError(f"Clip not found: {p}")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="h3_reel_") as tmpdir:
        tmp = Path(tmpdir)
        norm_paths: List[Path] = []
        durations: List[float] = []
        for idx, src in enumerate(paths):
            norm_file = tmp / f"norm_{idx:02d}.mov"
            dur = _normalize_clip_for_reel(src, norm_file)
            norm_paths.append(norm_file)
            durations.append(dur)

        if len(norm_paths) == 1:
            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(norm_paths[0]),
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-r",
                "24",
                "-c:a",
                "aac",
                "-ar",
                "32000",
                "-ac",
                "2",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(out_path),
            ]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"ffmpeg encode failed: {proc.stderr.decode('utf-8', errors='replace')}"
                )
            return out_path

        xfade = min(float(xfade_sec), min(durations) * 0.4)
        filter_parts: List[str] = []
        for idx in range(len(norm_paths)):
            filter_parts.append(f"[{idx}:v]settb=AVTB,setpts=PTS-STARTPTS[vin{idx}]")
            filter_parts.append(f"[{idx}:a]asetpts=PTS-STARTPTS[ain{idx}]")

        v_prev = "vin0"
        a_prev = "ain0"
        cum_dur = durations[0]
        for idx in range(1, len(norm_paths)):
            offset = max(0.0, cum_dur - xfade)
            v_next = f"vx{idx}"
            a_next = f"ax{idx}"
            filter_parts.append(
                f"[{v_prev}][vin{idx}]xfade=transition=fade:duration={xfade:.4f}:offset={offset:.4f}[{v_next}]"
            )
            filter_parts.append(
                f"[{a_prev}][ain{idx}]acrossfade=d={xfade:.4f}:c1=tri:c2=tri[{a_next}]"
            )
            v_prev = v_next
            a_prev = a_next
            cum_dur = cum_dur + durations[idx] - xfade

        cmd = ["ffmpeg", "-y"]
        for np in norm_paths:
            cmd.extend(["-i", str(np)])
        cmd.extend(
            [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                f"[{v_prev}]",
                "-map",
                f"[{a_prev}]",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-r",
                "24",
                "-c:a",
                "aac",
                "-ar",
                "32000",
                "-ac",
                "2",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(out_path),
            ]
        )
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            raise RuntimeError(
                f"ffmpeg auto_edit_reel failed: {proc.stderr.decode('utf-8', errors='replace')}"
            )
    return out_path


def default_ref2va_prompt(voiceover_zh: str) -> str:
    """Build canonical Job A Ref2VA prompt referencing <Video 1>, <Picture 1>, <Picture 2>."""
    return (
        "Preserve the exact solo basketball player, blue shirt, black shorts, and jump-shot "
        "motion trajectory from <Video 1>; upgrade the outdoor court and lighting to the "
        "dramatic dark championship arena with overhead spotlights and cyan-gold rim light "
        "from <Picture 1>; at the jump-shot apex, briefly emphasize with subtle slow-motion "
        "and materialize the glowing cyan skeletal wireframe, orange angle protractor, and "
        "optimal parabolic trajectory arc from <Picture 2> anchored cleanly to his joints "
        "without covering his face; add realistic sneaker squeak, crisp ball swish, subtle "
        f"sci-fi UI hum, and clear Chinese coach voiceover <d>[Chinese] {voiceover_zh}</d>."
    )


def default_fl2va_prompt(voiceover_zh: str) -> str:
    """Build canonical Job B FL2VA prompt animating crouch start frame to sci-fi HUD apex frame."""
    return (
        "Smoothly animate the basketball player rising from the crouch gather into the peak "
        "jump-shot release in cinematic slow-motion as the sci-fi holographic biomechanics "
        "HUD, cyan skeletal wireframe, orange angle protractor, and optimal trajectory arc "
        "lock cleanly onto his joints on the final frame, keeping his identity and arena "
        "spotlights consistent, with arena ambiance, sci-fi HUD lock-on sound, and clear "
        f"Chinese coach voiceover <d>[Chinese] {voiceover_zh}</d>."
    )


def default_hybrid_prompt(voiceover_zh: str) -> str:
    """Build canonical Job C Hybrid Ref2VA prompt locking final frame to sci-fi HUD apex."""
    return (
        "Follow the exact solo basketball player, blue shirt, black shorts, and jump-shot "
        "motion from <Video 1> inside the dramatic dark championship spotlight arena from "
        "<Picture 1>, keeping the exact wide-angle court framing with both the shooter on "
        "the left and the basketball hoop on the right (no camera zoom-in), transitioning "
        "smoothly into slow-motion at the jump-shot apex so the glowing cyan skeletal "
        "wireframe, orange angle protractor, optimal parabolic trajectory arc, and "
        "telemetry card lock onto his joints cleanly on the final frame without covering "
        "his face; include sneaker squeak, ball swish, subtle sci-fi HUD lock-on hum, and "
        f"clear Chinese coach voiceover <d>[Chinese] {voiceover_zh}</d>."
    )


def run_parallel_jobs(
    jobs: Sequence[Dict[str, Any]],
    *,
    ssh_host: str = DEFAULT_SSH_HOST,
    per_port_serial: bool = False,
) -> List[Dict[str, Any]]:
    """Run MiniMax-H3 jobs concurrently across ports (optionally serializing within each port)."""
    if not jobs:
        return []

    def _run_one(job: Dict[str, Any]) -> Dict[str, Any]:
        res = run_h3_job(
            job["label"],
            job["payload"],
            Path(job["output_path"]),
            ssh_host=ssh_host,
            port=int(job["port"]),
        )
        res["ffprobe"] = ffprobe_metadata(Path(res["output_path"]))
        return res

    if not per_port_serial:
        results: List[Dict[str, Any]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            futures = [pool.submit(_run_one, job) for job in jobs]
            for fut in concurrent.futures.as_completed(futures):
                results.append(fut.result())
        return results

    by_port: Dict[int, List[Dict[str, Any]]] = {}
    for job in jobs:
        by_port.setdefault(int(job["port"]), []).append(job)

    def _run_port_queue(port_jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [_run_one(job) for job in port_jobs]

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(by_port)) as pool:
        futures = [pool.submit(_run_port_queue, pjobs) for pjobs in by_port.values()]
        for fut in concurrent.futures.as_completed(futures):
            results.extend(fut.result())
    order = {job["label"]: idx for idx, job in enumerate(jobs)}
    results.sort(key=lambda r: order.get(r["label"], 0))
    return results


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="MiniMax-H3 remote runner over SSH.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_health = sub.add_parser("health", help="Check FL2VA (30010) and Ref2VA (30012) health.")
    p_health.add_argument("--ssh-host", default=DEFAULT_SSH_HOST)

    p_demo = sub.add_parser("run-demo", help="Run Ref2VA and/or FL2VA demo jobs.")
    p_demo.add_argument("--mode", choices=["both", "ref2va", "fl2va", "hybrid"], default="both")
    p_demo.add_argument("--voiceover", required=True, help="Short Chinese coaching line.")
    p_demo.add_argument("--out-dir", type=Path, required=True)
    p_demo.add_argument("--ssh-host", default=DEFAULT_SSH_HOST)
    p_demo.add_argument("--remote-dir", default=DEFAULT_REMOTE_INPUT_DIR)
    p_demo.add_argument("--seconds", type=int, default=5)
    p_demo.add_argument("--steps", type=int, default=50)

    p_batch = sub.add_parser("run-batch", help="Run a JSON manifest of H3 jobs across 30010/30012.")
    p_batch.add_argument("manifest", type=Path, help="JSON list of {label, port, output_path, payload}.")
    p_batch.add_argument("--ssh-host", default=DEFAULT_SSH_HOST)
    p_batch.add_argument("--concurrent-same-port", action="store_true")

    p_edit = sub.add_parser("auto-edit", help="Normalize and xfade-join clips into one reel MP4.")
    p_edit.add_argument("output", type=Path)
    p_edit.add_argument("clips", nargs="+", type=Path)
    p_edit.add_argument("--xfade", type=float, default=0.25)

    p_sb = sub.add_parser("storyboard", help="Extract a 6-frame storyboard PNG.")
    p_sb.add_argument("video", type=Path)
    p_sb.add_argument("output", type=Path)

    p_cmp = sub.add_parser("compare", help="Create side-by-side comparison MP4.")
    p_cmp.add_argument("left_video", type=Path)
    p_cmp.add_argument("right_video", type=Path)
    p_cmp.add_argument("output", type=Path)

    p_fetch = sub.add_parser("fetch", help="Poll an existing video ID until complete and download it.")
    p_fetch.add_argument("video_id")
    p_fetch.add_argument("output", type=Path)
    p_fetch.add_argument("--port", type=int, default=DEFAULT_REF2VA_PORT)
    p_fetch.add_argument("--ssh-host", default=DEFAULT_SSH_HOST)
    p_fetch.add_argument("--timeout", type=float, default=3600.0)

    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    if args.command == "health":
        fl_ok = check_health(args.ssh_host, DEFAULT_FL2VA_PORT)
        ref_ok = check_health(args.ssh_host, DEFAULT_REF2VA_PORT)
        print(json.dumps({"fl2va_30010": fl_ok, "ref2va_30012": ref_ok}))
        return 0 if (fl_ok and ref_ok) else 1

    if args.command == "run-demo":
        out_dir: Path = args.out_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        jobs: List[Dict[str, Any]] = []
        if args.mode in ("both", "ref2va"):
            jobs.append(
                {
                    "label": "ref2va_v2v",
                    "port": DEFAULT_REF2VA_PORT,
                    "output_path": out_dir / "h3_ref2va_v2v.mp4",
                    "payload": build_ref2va_payload(
                        prompt=default_ref2va_prompt(args.voiceover),
                        remote_dir=args.remote_dir,
                        seconds=args.seconds,
                        num_inference_steps=args.steps,
                    ),
                }
            )
        if args.mode in ("both", "fl2va"):
            jobs.append(
                {
                    "label": "fl2va_keyframe",
                    "port": DEFAULT_FL2VA_PORT,
                    "output_path": out_dir / "h3_fl2va_keyframe.mp4",
                    "payload": build_fl2va_payload(
                        prompt=default_fl2va_prompt(args.voiceover),
                        remote_dir=args.remote_dir,
                        seconds=args.seconds,
                        num_inference_steps=args.steps,
                    ),
                }
            )
        if args.mode == "hybrid":
            jobs.append(
                {
                    "label": "ref2va_hybrid",
                    "port": DEFAULT_REF2VA_PORT,
                    "output_path": out_dir / "h3_ref2va_hybrid.mp4",
                    "payload": build_hybrid_ref2va_payload(
                        prompt=default_hybrid_prompt(args.voiceover),
                        remote_dir=args.remote_dir,
                        seconds=args.seconds,
                        num_inference_steps=args.steps,
                    ),
                }
            )
        results = run_parallel_jobs(jobs, ssh_host=args.ssh_host)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    if args.command == "run-batch":
        manifest_jobs = json.loads(args.manifest.read_text(encoding="utf-8"))
        results = run_parallel_jobs(
            manifest_jobs,
            ssh_host=args.ssh_host,
            per_port_serial=not args.concurrent_same_port,
        )
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    if args.command == "auto-edit":
        out = auto_edit_reel(args.clips, args.output, xfade_sec=args.xfade)
        print(json.dumps(ffprobe_metadata(out), ensure_ascii=False, indent=2))
        return 0

    if args.command == "storyboard":
        out = extract_storyboard(args.video, args.output)
        print(str(out))
        return 0

    if args.command == "compare":
        out = build_side_by_side_comparison(args.left_video, args.right_video, args.output)
        print(json.dumps(ffprobe_metadata(out), ensure_ascii=False, indent=2))
        return 0

    if args.command == "fetch":
        completed = poll_video_job(
            args.video_id,
            ssh_host=args.ssh_host,
            port=args.port,
            timeout=args.timeout,
        )
        saved = download_video_content(
            args.video_id,
            args.output,
            ssh_host=args.ssh_host,
            port=args.port,
        )
        out_info = {
            "id": args.video_id,
            "port": args.port,
            "output_path": str(saved),
            "inference_time_s": completed.get("inference_time_s"),
            "peak_memory_mb": completed.get("peak_memory_mb"),
            "size": completed.get("size"),
            "seconds": completed.get("seconds"),
            "ffprobe": ffprobe_metadata(saved),
        }
        print(json.dumps(out_info, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
