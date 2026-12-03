"""Chinese 3.0s error-analysis glass-card compositor for MiniMax-H3 close-up coaching clips."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_BOLD_CANDIDATES = (
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 2),
    ("/System/Library/Fonts/STHeiti Medium.ttc", 1),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
)
FONT_REG_CANDIDATES = (
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
    ("/System/Library/Fonts/STHeiti Light.ttc", 1),
    ("/System/Library/Fonts/STHeiti Medium.ttc", 1),
)


def _load_font(candidates: Sequence[Tuple[str, int]], size: int) -> ImageFont.FreeTypeFont:
    """Load the first available macOS CJK font at the requested pixel size."""
    for path_str, index in candidates:
        path = Path(path_str)
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size, index=index)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text_by_width(
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> List[str]:
    """Wrap CJK + ASCII text cleanly so every rendered line fits within max_width pixels."""
    lines: List[str] = []
    for paragraph in text.splitlines():
        para = paragraph.strip()
        if not para:
            continue
        current = ""
        for ch in para:
            candidate = current + ch
            if font.getlength(candidate) <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = ch
        if current:
            lines.append(current)
    return lines


def _draw_pill(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    *,
    fill: Tuple[int, int, int, int],
    outline: Tuple[int, int, int, int],
    text_color: Tuple[int, int, int, int],
    pad_x: int = 14,
    pad_y: int = 7,
) -> Tuple[int, int, int, int]:
    """Draw a rounded pill badge at xy=(x, y) and return its bounding box (x0, y0, x1, y1)."""
    x, y = xy
    bbox = font.getbbox(text)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    w = int(tw + pad_x * 2)
    h = int(th + pad_y * 2 + 2)
    box = (x, y, x + w, y + h)
    draw.rounded_rectangle(box, radius=h // 2, fill=fill, outline=outline, width=2)
    draw.text((x + pad_x - bbox[0], y + pad_y - bbox[1]), text, font=font, fill=text_color)
    return box


def render_coach_overlay_png(
    card_spec: Dict[str, Any],
    out_png: Path,
    *,
    width: int = 1344,
    height: int = 768,
) -> Path:
    """Render a 1344x768 transparent RGBA overlay with a right-side Chinese coaching card."""
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)

    font_pill = _load_font(FONT_BOLD_CANDIDATES, 17)
    font_title = _load_font(FONT_BOLD_CANDIDATES, 22)
    font_metric = _load_font(FONT_BOLD_CANDIDATES, 17)
    font_label = _load_font(FONT_BOLD_CANDIDATES, 19)
    font_body = _load_font(FONT_REG_CANDIDATES, 19)

    card_x0 = int(width * 0.565)
    card_x1 = int(width * 0.968)
    card_w = card_x1 - card_x0
    pad_x = 24
    inner_w = card_w - pad_x * 2

    badge = str(card_spec.get("badge") or "错误点 01")
    header_label = str(card_spec.get("header") or "3.0s 错误动作特写分析")
    title = str(card_spec.get("title") or "")
    metrics_raw = str(card_spec.get("metrics") or "")
    issue = str(card_spec.get("issue") or "")
    cue = str(card_spec.get("cue") or "")

    title_lines = _wrap_text_by_width(title, font_title, inner_w)
    metric_items = [m.strip() for m in metrics_raw.split("|") if m.strip()]
    issue_lines = _wrap_text_by_width(issue, font_body, inner_w)
    cue_lines = _wrap_text_by_width(cue, font_body, inner_w)

    # Measure total vertical height dynamically so text is never clipped.
    y_cursor = 22
    y_cursor += 38 + 16  # top pills
    y_cursor += len(title_lines) * 32 + 14

    if metric_items:
        row_x = 0
        rows = 1
        for item in metric_items:
            pw = int(font_metric.getlength(item) + 28)
            if row_x > 0 and row_x + pw > inner_w:
                rows += 1
                row_x = 0
            row_x += pw + 10
        y_cursor += rows * 38 + 12

    y_cursor += 14  # divider
    if issue_lines:
        y_cursor += 28 + len(issue_lines) * 28 + 14
    if cue_lines:
        y_cursor += 28 + len(cue_lines) * 28 + 14
    card_h = max(350, y_cursor + 12)
    card_y0 = max(36, (height - card_h) // 2)
    card_y1 = min(height - 36, card_y0 + card_h)

    # Shadow layer
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow)
    s_draw.rounded_rectangle(
        (card_x0 + 4, card_y0 + 8, card_x1 + 4, card_y1 + 8),
        radius=20,
        fill=(0, 0, 0, 175),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))

    canvas = Image.alpha_composite(Image.new("RGBA", (width, height), (0, 0, 0, 0)), shadow)
    draw = ImageDraw.Draw(canvas)

    # High-contrast translucent dark glass panel (keeps text crisp over any court backdrop)
    draw.rounded_rectangle(
        (card_x0, card_y0, card_x1, card_y1),
        radius=20,
        fill=(9, 15, 29, 240),
        outline=(56, 189, 248, 195),
        width=2,
    )
    # Subtle top accent bar
    draw.rounded_rectangle(
        (card_x0 + 18, card_y0 + 2, card_x1 - 18, card_y0 + 5),
        radius=2,
        fill=(0, 229, 255, 235),
    )

    cy = card_y0 + 22
    cx = card_x0 + pad_x

    # Header pill + error badge (solid dark tinted fills avoid alpha punching holes in panel)
    b_box = _draw_pill(
        draw,
        (cx, cy),
        badge,
        font_pill,
        fill=(58, 34, 8, 248),
        outline=(255, 169, 40, 245),
        text_color=(255, 206, 118, 255),
    )
    _draw_pill(
        draw,
        (b_box[2] + 10, cy),
        header_label,
        font_pill,
        fill=(8, 48, 66, 248),
        outline=(0, 229, 255, 225),
        text_color=(155, 246, 255, 255),
    )
    cy += 48

    # Title
    for line in title_lines:
        draw.text((cx, cy), line, font=font_title, fill=(248, 250, 252, 255))
        cy += 32
    cy += 10

    # Metric pills
    if metric_items:
        mx = cx
        for idx, item in enumerate(metric_items):
            pw = int(font_metric.getlength(item) + 28)
            if mx > cx and mx + pw > card_x1 - pad_x:
                mx = cx
                cy += 38
            is_warn = idx == 0
            box = _draw_pill(
                draw,
                (mx, cy),
                item,
                font_metric,
                fill=(52, 34, 10, 248) if is_warn else (10, 44, 66, 248),
                outline=(251, 191, 36, 235) if is_warn else (56, 189, 248, 235),
                text_color=(254, 228, 152, 255) if is_warn else (175, 244, 255, 255),
                pad_x=12,
                pad_y=6,
            )
            mx = box[2] + 10
        cy += 44

    # Divider
    draw.line((cx, cy, card_x1 - pad_x, cy), fill=(148, 163, 184, 70), width=1)
    cy += 14

    # Issue block
    if issue_lines:
        draw.text((cx, cy), "原片问题：", font=font_label, fill=(251, 191, 36, 255))
        cy += 28
        for line in issue_lines:
            draw.text((cx, cy), line, font=font_body, fill=(226, 232, 240, 255))
            cy += 28
        cy += 10

    # Cue block
    if cue_lines:
        draw.text((cx, cy), "纠正建议：", font=font_label, fill=(56, 229, 255, 255))
        cy += 28
        for line in cue_lines:
            draw.text((cx, cy), line, font=font_body, fill=(241, 245, 249, 255))
            cy += 28

    canvas.save(out_png, format="PNG")
    return out_png


def _probe_stream_info(video_path: Path) -> Tuple[float, bool]:
    """Return (duration_seconds, has_audio) via ffprobe."""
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
    dur = float(raw.get("format", {}).get("duration", 0.0))
    has_audio = any(s.get("codec_type") == "audio" for s in raw.get("streams", []))
    return dur, has_audio


def apply_3s_error_overlay(
    raw_mp4: Path,
    out_mp4: Path,
    card_spec: Dict[str, Any],
    *,
    showcase_seconds: float = 3.0,
    overlay_png: Optional[Path] = None,
) -> Path:
    """Guarantee >=3.0s close-up showcase window and composite Chinese error-analysis PNG."""
    raw_mp4 = Path(raw_mp4)
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    duration, has_audio = _probe_stream_info(raw_mp4)
    if duration <= 0.5:
        raise ValueError(f"Invalid video duration ({duration}s) for {raw_mp4}")

    # Split into push-in (first ~2.0s) and close-up showcase tail; slow tail gently so
    # close-up inspection is guaranteed >= showcase_seconds + 0.35s without cutting audio.
    push_end = round(min(2.05, max(1.4, duration * 0.40)), 3)
    tail_raw = max(0.5, duration - push_end)
    min_tail = showcase_seconds + 0.45
    slow_factor = max(1.15, min(1.85, min_tail / tail_raw))
    tail_out = tail_raw * slow_factor
    total_out = push_end + tail_out

    start_3s = round(push_end + 0.25, 3)
    end_3s = round(total_out, 3)
    if end_3s - start_3s < showcase_seconds:
        start_3s = round(max(0.2, total_out - showcase_seconds), 3)

    with tempfile.TemporaryDirectory(prefix="v3_overlay_") as tmpdir:
        png_path = Path(overlay_png) if overlay_png else (Path(tmpdir) / "overlay.png")
        render_coach_overlay_png(card_spec, png_path, width=1344, height=768)

        filter_parts = [
            "[0:v]scale=1344:768:force_original_aspect_ratio=decrease,"
            "pad=1344:768:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,format=yuv420p,split=2[vp_in][vt_in]",
            f"[vp_in]trim=start=0:end={push_end:.3f},setpts=PTS-STARTPTS[vp]",
            f"[vt_in]trim=start={push_end:.3f},setpts={slow_factor:.4f}*(PTS-STARTPTS)[vt]",
            "[vp][vt]concat=n=2:v=1:a=0[vmain]",
            f"[1:v]format=rgba,fade=t=in:st={start_3s:.3f}:d=0.25:alpha=1[ov]",
            f"[vmain][ov]overlay=0:0:enable='between(t,{start_3s:.3f},{end_3s:.3f})'[vout]",
        ]

        cmd = ["ffmpeg", "-y", "-i", str(raw_mp4), "-loop", "1", "-t", f"{total_out:.3f}", "-i", str(png_path)]
        if has_audio:
            filter_parts.append(
                f"[0:a]aresample=32000,aformat=channel_layouts=stereo,apad=whole_dur={total_out:.3f},"
                f"atrim=0:{total_out:.3f},asetpts=PTS-STARTPTS[aout]"
            )
        else:
            cmd.extend(
                [
                    "-f",
                    "lavfi",
                    "-t",
                    f"{total_out:.3f}",
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=32000",
                ]
            )
            filter_parts.append("[2:a]asetpts=PTS-STARTPTS[aout]")

        cmd.extend(
            [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-t",
                f"{total_out:.3f}",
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
                str(out_mp4),
            ]
        )
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            raise RuntimeError(
                f"ffmpeg overlay compositor failed: {proc.stderr.decode('utf-8', errors='replace')}"
            )
    return out_mp4


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render & composite 3.0s Chinese coaching overlay.")
    parser.add_argument("raw_mp4", type=Path)
    parser.add_argument("out_mp4", type=Path)
    parser.add_argument("--badge", default="错误点 01")
    parser.add_argument("--title", required=True)
    parser.add_argument("--metrics", required=True)
    parser.add_argument("--issue", required=True)
    parser.add_argument("--cue", required=True)
    parser.add_argument("--showcase-seconds", type=float, default=3.0)
    parser.add_argument("--save-overlay-png", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    spec = {
        "badge": args.badge,
        "title": args.title,
        "metrics": args.metrics,
        "issue": args.issue,
        "cue": args.cue,
    }
    out = apply_3s_error_overlay(
        args.raw_mp4,
        args.out_mp4,
        spec,
        showcase_seconds=args.showcase_seconds,
        overlay_png=args.save_overlay_png,
    )
    dur, has_audio = _probe_stream_info(out)
    print(json.dumps({"out_mp4": str(out), "duration_s": round(dur, 3), "has_audio": has_audio}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
