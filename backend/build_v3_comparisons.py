"""Build Before/After source and side-by-side comparison MP4s for V3 Feature 2."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.run_minimax_h3 import auto_edit_reel

ASSETS_V3 = ROOT_DIR / "assets" / "h3_v3"
FONT_PATH = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def _make_badge_png(text: str, out_path: Path, accent_rgb: tuple[int, int, int]) -> None:
    """Render a crisp translucent Chinese pill badge at 672x44 for side-by-side headers."""
    img = Image.new("RGBA", (960, 548), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_PATH, 20)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    pad_x, pad_y = 14, 8
    x0, y0 = 16, 14
    x1, y1 = x0 + tw + pad_x * 2, y0 + th + pad_y * 2
    draw.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=16,
        fill=(6, 12, 26, 195),
        outline=(*accent_rgb, 210),
        width=2,
    )
    draw.text((x0 + pad_x, y0 + pad_y - 2), text, font=font, fill=(241, 245, 249, 255))
    img.save(out_path, format="PNG")


def _cut_matching_src(
    full_mp4: Path,
    start_sec: float,
    duration_sec: float,
    target_frames: int,
    out_mp4: Path,
) -> None:
    """Extract source clip at 1344x768, 24fps, padded to match target_frames cleanly."""
    pad_dur = max(0.0, target_frames / 24.0 - duration_sec + 0.1)
    vf = (
        f"scale=1344:768:force_original_aspect_ratio=decrease,"
        f"pad=1344:768:(ow-iw)/2:(oh-ih)/2:black,"
        f"fps=24,tpad=stop_mode=clone:stop_duration={pad_dur:.3f}"
    )
    af = "aresample=32000,pan=stereo|c0=c0|c1=c1,apad"
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start_sec:.3f}",
        "-t",
        f"{duration_sec:.3f}",
        "-i",
        str(full_mp4),
        "-vf",
        vf,
        "-af",
        af,
        "-frames:v",
        str(target_frames),
        "-t",
        f"{target_frames / 24.0:.3f}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-c:a",
        "aac",
        "-ar",
        "32000",
        "-ac",
        "2",
        "-b:a",
        "128k",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def _build_side_by_side(
    src_mp4: Path,
    coach_mp4: Path,
    out_mp4: Path,
    left_label: str,
    right_label: str,
) -> None:
    """Create a 1920x548 side-by-side Before/After comparison MP4 with Chinese labels."""
    with tempfile.TemporaryDirectory() as td:
        left_badge = Path(td) / "left.png"
        right_badge = Path(td) / "right.png"
        _make_badge_png(left_label, left_badge, (0, 240, 255))
        _make_badge_png(right_label, right_badge, (255, 107, 0))

        filter_complex = (
            "[0:v]scale=960:548,setsar=1[v0];"
            "[1:v]scale=960:548,setsar=1[v1];"
            "[v0][2:v]overlay=0:0[vl];"
            "[v1][3:v]overlay=0:0[vr];"
            "[vl][vr]hstack=inputs=2[vout]"
        )
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(src_mp4),
            "-i",
            str(coach_mp4),
            "-i",
            str(left_badge),
            "-i",
            str(right_badge),
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "1:a?",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "18",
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
        ]
        subprocess.run(cmd, check=True, capture_output=True)


def main() -> None:
    timeline = json.loads((ASSETS_V3 / "analyst_timeline.json").read_text(encoding="utf-8"))
    full_mp4 = ASSETS_V3 / "full_session_2min.mp4"

    src_clips = []
    cmp_clips = []
    for idx, pt in enumerate(timeline["coaching_points"], start=1):
        cid = pt["id"]
        start_sec = float(pt["start_sec"])
        end_sec = float(pt["end_sec"])
        dur = end_sec - start_sec
        coach_mp4 = ASSETS_V3 / f"v3_{cid}.mp4"
        src_mp4 = ASSETS_V3 / f"v3_{cid}_src.mp4"
        cmp_mp4 = ASSETS_V3 / f"v3_{cid}_compare.mp4"

        # Probe exact frame count of v3_coach_0X.mp4 (136 frames = 5.667s at 24fps)
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-count_frames",
                "-show_entries",
                "stream=nb_read_frames",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(coach_mp4),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        nb_frames = int(probe.stdout.strip() or "136")

        _cut_matching_src(full_mp4, start_sec, dur, nb_frames, src_mp4)
        s_lbl = f"{int(start_sec // 60)}:{int(start_sec % 60):02d}–{int(end_sec // 60)}:{int(end_sec % 60):02d}"
        _build_side_by_side(
            src_mp4,
            coach_mp4,
            cmp_mp4,
            f"原片实拍 · {s_lbl}",
            f"V3 3秒特写中文指导 · 错误点 0{idx}",
        )
        src_clips.append(src_mp4)
        cmp_clips.append(cmp_mp4)
        print(f"Built {src_mp4.name} & {cmp_mp4.name} ({nb_frames} frames)")

    auto_edit_reel(
        src_clips,
        ASSETS_V3 / "v3_coaching_src_all.mp4",
        xfade_sec=0.25,
    )
    _build_side_by_side(
        ASSETS_V3 / "v3_coaching_src_all.mp4",
        ASSETS_V3 / "v3_coaching_breakdown.mp4",
        ASSETS_V3 / "v3_coaching_compare_all.mp4",
        "原片对应实拍（3 段串联）",
        "V3 3秒特写中文指导（完整串烧）",
    )
    print("Built v3_coaching_src_all.mp4 & v3_coaching_compare_all.mp4")


if __name__ == "__main__":
    main()
