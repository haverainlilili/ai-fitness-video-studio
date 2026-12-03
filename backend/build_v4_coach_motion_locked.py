"""V4 Feature 2 deterministic motion-locked Push-In -> 3.00s Closeup AR + Chinese Card -> Pull-Out compositor."""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.build_v3_comparisons import _build_side_by_side, _make_badge_png
from backend.overlay_coach_text import render_coach_overlay_png
from backend.run_minimax_h3 import auto_edit_reel

V4_DIR = ROOT_DIR / "runs" / "v4_motion_locked"
W, H, FPS = 1344, 768, 24


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def _probe_duration(mp4: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)]
    ).decode().strip()
    return float(out)


def _extract_exact_frame(mp4: Path, t_sec: float, out_png: Path, size: Tuple[int, int] = (W, H)) -> Path:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{t_sec:.3f}",
            "-i",
            str(mp4),
            "-vf",
            f"scale={size[0]}:{size[1]}:flags=lanczos",
            "-frames:v",
            "1",
            str(out_png),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return out_png


def _compute_crop_box(
    athlete_cx: float,
    athlete_cy: float,
    scale_frac: float,
    *,
    place_left_x: float = 0.30,
) -> Tuple[float, float, float, float]:
    """Compute normalized (x0, y0, cw, ch) 16:9 crop box placing athlete at place_left_x (<0.55) away from right card."""
    cw = max(0.32, min(0.85, scale_frac))
    ch = cw
    x0 = athlete_cx - place_left_x * cw
    y0 = athlete_cy - 0.50 * ch
    x0 = max(0.0, min(1.0 - cw, x0))
    y0 = max(0.0, min(1.0 - ch, y0))
    return x0, y0, cw, ch


def make_closeup_crop(
    frame_png: Path,
    crop_norm: Tuple[float, float, float, float],
    out_png: Path,
) -> Path:
    """Create crisp 1344x768 optical close-up crop from apex frame."""
    im = Image.open(frame_png).convert("RGB")
    iw, ih = im.size
    x0, y0, cw, ch = crop_norm
    box = (
        int(round(x0 * iw)),
        int(round(y0 * ih)),
        int(round((x0 + cw) * iw)),
        int(round((y0 + ch) * ih)),
    )
    cropped = im.crop(box).resize((W, H), Image.Resampling.LANCZOS)
    cropped = cropped.filter(ImageFilter.UnsharpMask(radius=1.4, percent=135, threshold=3))
    cropped = ImageEnhance.Contrast(cropped).enhance(1.05)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(out_png, format="PNG")
    return out_png


def render_vector_ar_closeup(
    closeup_raw_png: Path,
    out_png: Path,
    ar_spec: Dict[str, Any],
) -> Path:
    """Apply subtle cinema depth glow + crisp vector biomechanical joint arcs/arrows (no text in image)."""
    base = Image.open(closeup_raw_png).convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Soft vignette emphasizing left athlete zone
    pts: Dict[str, Tuple[int, int]] = {
        k: (int(v[0] * W), int(v[1] * H)) for k, v in ar_spec["pts"].items()
    }

    # Draw bone links
    for a, b, color in ar_spec.get("links", []):
        p1, p2 = pts[a], pts[b]
        draw.line([p1, p2], fill=(color[0], color[1], color[2], 70), width=10)
        draw.line([p1, p2], fill=(color[0], color[1], color[2], 230), width=4)

    # Draw dashed target guideline if present
    for p1n, p2n, color in ar_spec.get("dashed_guides", []):
        p1 = (int(p1n[0] * W), int(p1n[1] * H))
        p2 = (int(p2n[0] * W), int(p2n[1] * H))
        steps = 12
        for i in range(0, steps, 2):
            t0, t1 = i / steps, min(1.0, (i + 1) / steps)
            q1 = (int(p1[0] + (p2[0] - p1[0]) * t0), int(p1[1] + (p2[1] - p1[1]) * t0))
            q2 = (int(p1[0] + (p2[0] - p1[0]) * t1), int(p1[1] + (p2[1] - p1[1]) * t1))
            draw.line([q1, q2], fill=(color[0], color[1], color[2], 220), width=4)

    # Draw focus arcs around target joints
    for joint_key, r, start_deg, end_deg, color in ar_spec.get("arcs", []):
        cx, cy = pts[joint_key]
        bbox = (cx - r, cy - r, cx + r, cy + r)
        draw.arc(bbox, start=start_deg, end=end_deg, fill=(color[0], color[1], color[2], 235), width=5)

    # Draw curved/straight correction vector arrows
    for p1n, p2n, color in ar_spec.get("arrows", []):
        p1 = (int(p1n[0] * W), int(p1n[1] * H))
        p2 = (int(p2n[0] * W), int(p2n[1] * H))
        draw.line([p1, p2], fill=(color[0], color[1], color[2], 95), width=10)
        draw.line([p1, p2], fill=(color[0], color[1], color[2], 245), width=4)
        ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
        ah = 15
        left = (int(p2[0] - ah * math.cos(ang - 0.5)), int(p2[1] - ah * math.sin(ang - 0.5)))
        right = (int(p2[0] - ah * math.cos(ang + 0.5)), int(p2[1] - ah * math.sin(ang + 0.5)))
        draw.polygon([p2, left, right], fill=(color[0], color[1], color[2], 245))

    # Draw crisp glowing joint nodes
    for name, (cx, cy) in pts.items():
        is_warn = name in ar_spec.get("warn_joints", [])
        col = (255, 169, 40) if is_warn else (0, 229, 255)
        draw.ellipse((cx - 12, cy - 12, cx + 12, cy + 12), fill=(*col, 70), outline=(*col, 240), width=2)
        draw.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(255, 255, 255, 250))

    overlay_glow = overlay.filter(ImageFilter.GaussianBlur(4))
    merged = Image.alpha_composite(base, overlay_glow)
    merged = Image.alpha_composite(merged, overlay).convert("RGB")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    merged.save(out_png, format="PNG")
    return out_png


def synthesize_chinese_voice(text: str, out_wav: Path, max_dur: float = 2.85) -> Path:
    """Generate clean Mandarin Chinese voiceover using macOS Tingting voice, fit cleanly within max_dur."""
    with tempfile.TemporaryDirectory() as td:
        aiff = Path(td) / "tts.aiff"
        raw_wav = Path(td) / "tts_raw.wav"
        subprocess.run(["say", "-v", "Tingting", "-r", "215", "-o", str(aiff), text], check=True)
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(aiff), "-ar", "32000", "-ac", "2", str(raw_wav)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        dur = _probe_duration(raw_wav)
        tempo = 1.0 if dur <= max_dur else min(1.45, dur / max_dur)
        af = f"atempo={tempo:.3f},afade=t=in:st=0:d=0.05" if tempo > 1.01 else "afade=t=in:st=0:d=0.05"
        out_wav.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(raw_wav),
                "-af",
                f"{af},apad",
                "-t",
                f"{max_dur:.3f}",
                "-ar",
                "32000",
                "-ac",
                "2",
                str(out_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return out_wav


def _render_motion_segment(
    src_mp4: Path,
    t_start: float,
    t_end: float,
    crop_norm: Tuple[float, float, float, float],
    mode: str,
    out_mp4: Path,
) -> int:
    """Render Segment 1 (push_in: 1.0->zoom over last 0.70s) or Segment 3 (pull_out: zoom->1.0 over first 0.65s)."""
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        frames_dir = tmp / "frames"
        frames_dir.mkdir()
        dur = max(0.25, t_end - t_start)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{t_start:.3f}",
                "-t",
                f"{dur:.3f}",
                "-i",
                str(src_mp4),
                "-vf",
                f"fps={FPS},scale={W}:{H}:flags=lanczos",
                str(frames_dir / "f_%04d.png"),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        frame_files = sorted(frames_dir.glob("f_*.png"))
        n_frames = len(frame_files)
        x0, y0, cw, ch = crop_norm

        zoom_frames = max(6, min(n_frames, int(round((0.70 if mode == "push_in" else 0.65) * FPS))))
        out_frames_dir = tmp / "out_frames"
        out_frames_dir.mkdir()

        for idx, fpath in enumerate(frame_files):
            im = Image.open(fpath).convert("RGB")
            iw, ih = im.size
            if mode == "push_in":
                start_zoom_idx = n_frames - zoom_frames
                alpha = 0.0 if idx <= start_zoom_idx else _ease_in_out((idx - start_zoom_idx) / max(1, zoom_frames - 1))
            else:  # pull_out
                alpha = 1.0 - _ease_in_out(idx / max(1, zoom_frames - 1)) if idx < zoom_frames else 0.0

            cx0 = x0 * alpha
            cy0 = y0 * alpha
            ccw = 1.0 + (cw - 1.0) * alpha
            cch = 1.0 + (ch - 1.0) * alpha
            box = (
                int(round(cx0 * iw)),
                int(round(cy0 * ih)),
                int(round((cx0 + ccw) * iw)),
                int(round((cy0 + cch) * ih)),
            )
            frame_out = im.crop(box).resize((W, H), Image.Resampling.LANCZOS) if alpha > 0.001 else im
            frame_out.save(out_frames_dir / fpath.name, format="PNG")

        # Extract matching audio slice (or generate silence if none)
        aud_wav = tmp / "aud.wav"
        has_aud = bool(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(src_mp4)]
            ).decode().strip()
        )
        seg_dur = n_frames / FPS
        if has_aud:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    f"{t_start:.3f}",
                    "-t",
                    f"{seg_dur:.3f}",
                    "-i",
                    str(src_mp4),
                    "-vn",
                    "-af",
                    "aresample=32000,pan=stereo|c0=c0|c1=c1,apad",
                    "-t",
                    f"{seg_dur:.3f}",
                    str(aud_wav),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=32000:cl=stereo",
                    "-t",
                    f"{seg_dur:.3f}",
                    str(aud_wav),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                str(FPS),
                "-i",
                str(out_frames_dir / "f_%04d.png"),
                "-i",
                str(aud_wav),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "veryfast",
                "-crf",
                "17",
                "-c:a",
                "aac",
                "-ar",
                "32000",
                "-ac",
                "2",
                "-b:a",
                "128k",
                "-shortest",
                str(out_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return n_frames


def _render_3s_closeup_segment(
    closeup_ar_png: Path,
    card_png: Path,
    voice_wav: Path,
    out_mp4: Path,
    *,
    showcase_frames: int = 72,
) -> int:
    """Render exact 3.00s (72 frames @ 24fps) closeup AR showcase with subtle 1.00->1.03x breath zoom + crisp Chinese card."""
    with tempfile.TemporaryDirectory() as td:
        frames_dir = Path(td) / "frames"
        frames_dir.mkdir()
        bg = Image.open(closeup_ar_png).convert("RGBA")
        card = Image.open(card_png).convert("RGBA")

        for i in range(showcase_frames):
            t = i / max(1, showcase_frames - 1)
            # Subtle breathing zoom 1.00 -> 1.035 anchored on left athlete side
            zoom = 1.0 + 0.035 * math.sin(math.pi * t * 0.5)
            cw = W / zoom
            ch = H / zoom
            cx0 = max(0.0, (W - cw) * 0.28)
            cy0 = max(0.0, (H - ch) * 0.50)
            frame = bg.crop((int(cx0), int(cy0), int(cx0 + cw), int(cy0 + ch))).resize((W, H), Image.Resampling.LANCZOS)

            # Fade card in smoothly over first 4 frames (0.16s) and hold solid through end
            alpha_scale = min(1.0, (i + 1) / 4.0)
            if alpha_scale < 0.999:
                c_mod = card.copy()
                r, g, b, a = c_mod.split()
                a = a.point(lambda p: int(p * alpha_scale))
                c_mod.putalpha(a)
            else:
                c_mod = card
            composed = Image.alpha_composite(frame, c_mod).convert("RGB")
            composed.save(frames_dir / f"f_{i+1:04d}.png", format="PNG")

        dur = showcase_frames / FPS
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                str(FPS),
                "-i",
                str(frames_dir / "f_%04d.png"),
                "-i",
                str(voice_wav),
                "-filter_complex",
                f"[1:a]adelay=80|80,apad[aout]",
                "-map",
                "0:v",
                "-map",
                "[aout]",
                "-t",
                f"{dur:.3f}",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "veryfast",
                "-crf",
                "17",
                "-c:a",
                "aac",
                "-ar",
                "32000",
                "-ac",
                "2",
                "-b:a",
                "128k",
                str(out_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return showcase_frames


def _render_sync_source_clip(
    src_mp4: Path,
    t_apex_src: float,
    src_end_sec: Optional[float],
    n1: int,
    n_hold: int,
    n3: int,
    out_mp4: Path,
) -> None:
    """Build frame-exact synchronized raw source video: N1 mapped 0..t_apex -> N_hold freeze -> N3 mapped t_apex..end."""
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        badge_png = tmp / "sync_badge.png"
        sub_badge = tmp / "sub_badge.png"
        _make_badge_png("原片同步对比 · 核对人物动作 1:1 一致 (3.0s)", sub_badge, (0, 240, 255))
        b_im = Image.open(sub_badge).convert("RGBA").resize((W, H), Image.Resampling.LANCZOS)
        b_im.save(badge_png, format="PNG")

        src_dur = _probe_duration(src_mp4)
        s_end = min(src_dur, src_end_sec) if src_end_sec is not None else src_dur
        s1_dur = max(0.25, t_apex_src)
        s3_dur = max(0.25, s_end - t_apex_src)

        # Extract apex frame from src_mp4
        apex_png = tmp / "src_apex.png"
        _extract_exact_frame(src_mp4, t_apex_src, apex_png)
        apex_rgba = Image.alpha_composite(Image.open(apex_png).convert("RGBA"), b_im).convert("RGB")

        # Sample exactly n1 frames across [0, t_apex_src] and n3 frames across [t_apex_src, s_end]
        seg1_frames = tmp / "seg1"
        seg1_frames.mkdir()
        fps1 = max(4.0, n1 / s1_dur)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-t",
                f"{s1_dur:.3f}",
                "-i",
                str(src_mp4),
                "-vf",
                f"fps={fps1:.4f},scale={W}:{H}:flags=lanczos",
                "-frames:v",
                str(n1),
                str(seg1_frames / "f_%04d.png"),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        seg3_frames = tmp / "seg3"
        seg3_frames.mkdir()
        fps3 = max(4.0, n3 / s3_dur)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{t_apex_src:.3f}",
                "-t",
                f"{s3_dur:.3f}",
                "-i",
                str(src_mp4),
                "-vf",
                f"fps={fps3:.4f},scale={W}:{H}:flags=lanczos",
                "-frames:v",
                str(n3),
                str(seg3_frames / "f_%04d.png"),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        all_frames = tmp / "all"
        all_frames.mkdir()
        idx = 1
        s1_list = sorted(seg1_frames.glob("f_*.png"))
        for p in s1_list:
            p.replace(all_frames / f"f_{idx:04d}.png")
            idx += 1
        while idx <= n1:
            Image.open(all_frames / f"f_{idx-1:04d}.png").save(all_frames / f"f_{idx:04d}.png")
            idx += 1
        for _ in range(n_hold):
            apex_rgba.save(all_frames / f"f_{idx:04d}.png")
            idx += 1
        s3_list = sorted(seg3_frames.glob("f_*.png"))
        for p in s3_list:
            p.replace(all_frames / f"f_{idx:04d}.png")
            idx += 1
        while idx <= n1 + n_hold + n3:
            Image.open(all_frames / f"f_{idx-1:04d}.png").save(all_frames / f"f_{idx:04d}.png")
            idx += 1

        total_dur = (n1 + n_hold + n3) / FPS
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        d1, dh, d3 = n1 / FPS, n_hold / FPS, n3 / FPS
        tempo1 = max(0.5, min(2.0, s1_dur / max(0.25, d1)))
        tempo3 = max(0.5, min(2.0, s3_dur / max(0.25, d3)))
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-framerate",
                str(FPS),
                "-i",
                str(all_frames / "f_%04d.png"),
                "-i",
                str(src_mp4),
                "-f",
                "lavfi",
                "-i",
                f"anullsrc=r=32000:cl=stereo:d={dh:.3f}",
                "-filter_complex",
                (
                    f"[1:a]atrim=0:{s1_dur:.3f},asetpts=PTS-STARTPTS,atempo={tempo1:.3f},aresample=32000,pan=stereo|c0=c0|c1=c1,apad,atrim=0:{d1:.3f}[a1];"
                    f"[1:a]atrim={t_apex_src:.3f}:{s_end:.3f},asetpts=PTS-STARTPTS,atempo={tempo3:.3f},aresample=32000,pan=stereo|c0=c0|c1=c1,apad,atrim=0:{d3:.3f}[a3];"
                    "[a1][2:a][a3]concat=n=3:v=0:a=1,apad[aout]"
                ),
                "-map",
                "0:v",
                "-map",
                "[aout]",
                "-t",
                f"{total_dur:.3f}",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "veryfast",
                "-crf",
                "17",
                "-c:a",
                "aac",
                "-ar",
                "32000",
                "-ac",
                "2",
                "-b:a",
                "128k",
                str(out_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def build_coach_item(
    coach_id: str,
    base_mp4: Path,
    src_mp4: Path,
    t_apex: float,
    crop_norm: Tuple[float, float, float, float],
    card_spec: Dict[str, Any],
    ar_spec: Dict[str, Any],
    *,
    t_apex_src: Optional[float] = None,
    src_end_sec: Optional[float] = None,
    closeup_ar_override: Optional[Path] = None,
    work_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Assemble full Feature 2 clip + synchronized source clip + side-by-side comparison."""
    dur = _probe_duration(base_mp4)
    target_root = work_dir or V4_DIR
    final_dir = target_root / "final"
    closeups_dir = target_root / "closeups"
    final_dir.mkdir(parents=True, exist_ok=True)
    closeups_dir.mkdir(parents=True, exist_ok=True)

    apex_full = closeups_dir / f"v4_{coach_id}_apex_full.png"
    _extract_exact_frame(base_mp4, t_apex, apex_full)

    closeup_raw = closeups_dir / f"v4_{coach_id}_closeup_raw.png"
    make_closeup_crop(apex_full, crop_norm, closeup_raw)

    closeup_ar = closeups_dir / f"v4_{coach_id}_closeup_ar.png"
    if closeup_ar_override and closeup_ar_override.is_file():
        Image.open(closeup_ar_override).convert("RGB").resize((W, H), Image.Resampling.LANCZOS).save(closeup_ar)
    else:
        render_vector_ar_closeup(closeup_raw, closeup_ar, ar_spec)

    card_png = closeups_dir / f"v4_{coach_id}_card.png"
    render_coach_overlay_png(card_spec, card_png, width=W, height=H)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        seg1_mp4 = tmp / "seg1.mp4"
        seg2_mp4 = tmp / "seg2.mp4"
        seg3_mp4 = tmp / "seg3.mp4"
        voice_wav = tmp / "voice.wav"

        synthesize_chinese_voice(card_spec["voiceover"], voice_wav, max_dur=2.85)
        n1 = _render_motion_segment(base_mp4, 0.0, t_apex, crop_norm, "push_in", seg1_mp4)
        n2 = _render_3s_closeup_segment(closeup_ar, card_png, voice_wav, seg2_mp4, showcase_frames=72)
        n3 = _render_motion_segment(base_mp4, t_apex, dur, crop_norm, "pull_out", seg3_mp4)

        out_coach_mp4 = final_dir / f"v3_{coach_id}.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(seg1_mp4),
                "-i",
                str(seg2_mp4),
                "-i",
                str(seg3_mp4),
                "-filter_complex",
                "[0:v][0:a][1:v][1:a][2:v][2:a]concat=n=3:v=1:a=1[v][a]",
                "-map",
                "[v]",
                "-map",
                "[a]",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "veryfast",
                "-crf",
                "17",
                "-c:a",
                "aac",
                "-ar",
                "32000",
                "-ac",
                "2",
                "-b:a",
                "128k",
                str(out_coach_mp4),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        out_src_sync = final_dir / f"v3_{coach_id}_src.mp4"
        _render_sync_source_clip(
            src_mp4,
            t_apex_src if t_apex_src is not None else t_apex,
            src_end_sec,
            n1,
            n2,
            n3,
            out_src_sync,
        )

        out_cmp = final_dir / f"v3_{coach_id}_compare.mp4"
        _build_side_by_side(
            out_src_sync,
            out_coach_mp4,
            out_cmp,
            left_label=f"原片 · {card_spec['badge']} 真实动作对比",
            right_label=f"AI 1:1动作锁 · {card_spec['focus']} (3.0s指导)",
        )

    return {
        "coach_id": coach_id,
        "frames": [n1, n2, n3],
        "total_duration": round((n1 + n2 + n3) / FPS, 3),
        "showcase_seconds": round(n2 / FPS, 3),
        "out_mp4": str(out_coach_mp4),
        "src_sync_mp4": str(out_src_sync),
        "compare_mp4": str(out_cmp),
        "closeup_ar_png": str(closeup_ar),
    }


if __name__ == "__main__":
    print("build_v4_coach_motion_locked ready.")
