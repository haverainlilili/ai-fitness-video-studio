"""Assemble V4 Feature 1 highlights and Feature 2 motion-locked coaching clips & synchronized comparisons."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.build_v4_coach_motion_locked import V4_DIR, build_coach_item
from backend.run_minimax_h3 import auto_edit_reel

W, H, FPS = 1344, 768, 24


def build_optical_cinema_fallback(src_mp4: Path, out_mp4: Path) -> Path:
    """Deterministic zero-drift Sony FX3 optical cinema enhancement if any H3 clip fails gate."""
    vf = (
        f"scale={W}:{H}:flags=lanczos,"
        "nlmeans=s=2.0:p=5:r=9,"
        "curves=all='0/0 0.15/0.03 0.45/0.42 0.82/0.85 1/1',"
        "eq=contrast=1.08:saturation=1.18:gamma=0.98,"
        "unsharp=5:5:1.10:3:3:0.35,"
        f"fps={FPS}"
    )
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src_mp4),
            "-vf",
            vf,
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
    return out_mp4


def normalize_highlight(inp_mp4: Path, out_mp4: Path) -> Path:
    """Normalize a verified highlight clip cleanly to 1344x768 @ 24fps H.264+AAC."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    has_aud = bool(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(inp_mp4)]
        ).decode().strip()
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(inp_mp4),
    ]
    if not has_aud:
        cmd.extend(["-f", "lavfi", "-i", "anullsrc=r=32000:cl=stereo"])
    cmd.extend([
        "-vf",
        f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,fps={FPS},setsar=1",
        "-af",
        "aresample=32000,pan=stereo|c0=c0|c1=c1",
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
    ])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_mp4


COACH_SPECS: Dict[str, Dict[str, Any]] = {
    "coach01": {
        "coach_id": "coach_01",
        "t_apex": 2.15,
        "t_apex_src": 2.18,
        "src_end_sec": 4.00,
        "crop_norm": (0.02, 0.34, 0.50, 0.50),
        "card_spec": {
            "badge": "错误点 01",
            "header": "3.0s 真实动作特写分析",
            "focus": "上肢出手特写",
            "title": "错误点 01 · 出手仰角偏平 & 肘部微外展",
            "metrics": "肘夹角 108° → 90° | 出手仰角 46° → 52°",
            "issue": "最高点举球略偏额前推射，右肘微外展导致发力链分散，出手弧度偏平。",
            "cue": "保持当前垂直起跳，右肘内收正对篮筐至 90°，柔和压腕抬高入网弧度。",
            "voiceover": "保持垂直起跳，右肘内收九十度对准篮筐，柔和压腕抬高出手弧度。",
        },
        "ar_spec": {
            "pts": {
                "head": (0.285, 0.415),
                "shoulder": (0.295, 0.46),
                "elbow": (0.342, 0.43),
                "wrist": (0.345, 0.36),
                "ball": (0.330, 0.32),
                "hip": (0.302, 0.66),
                "knee": (0.295, 0.77),
                "ankle": (0.288, 0.89),
            },
            "warn_joints": ["elbow", "wrist"],
            "links": [
                ("hip", "shoulder", (0, 229, 255)),
                ("shoulder", "elbow", (255, 169, 40)),
                ("elbow", "wrist", (255, 169, 40)),
                ("wrist", "ball", (0, 229, 255)),
                ("hip", "knee", (0, 229, 255)),
                ("knee", "ankle", (0, 229, 255)),
            ],
            "arcs": [
                ("elbow", 34, 155, 290, (255, 169, 40)),
                ("wrist", 26, 190, 340, (0, 229, 255)),
            ],
            "dashed_guides": [((0.302, 0.66), (0.302, 0.24), (0, 229, 255))],
            "arrows": [
                ((0.382, 0.44), (0.348, 0.43), (255, 169, 40)),
                ((0.36, 0.30), (0.41, 0.22), (0, 229, 255)),
            ],
        },
    },
    "coach02": {
        "coach_id": "coach_02",
        "t_apex": 1.78,
        "t_apex_src": 1.78,
        "src_end_sec": 4.00,
        "crop_norm": (0.13, 0.38, 0.52, 0.52),
        "card_spec": {
            "badge": "错误点 02",
            "header": "3.0s 真实动作特写分析",
            "focus": "下肢蓄力特写",
            "title": "错误点 02 · 下肢蓄力偏浅 & 双膝蹬伸不均",
            "metrics": "双膝蹬伸差 9° → ≤3° | 落地缓冲 13° → 20°",
            "issue": "起跳前屈膝蓄力偏浅且空中左右腿发力略有错位，腾空高度受限并落地偏硬。",
            "cue": "接球同步屈髋屈膝蓄力，双脚等力垂直蹬伸，落地主动微屈膝稳住重心。",
            "voiceover": "起跳前充分屈膝蓄力，双脚等力垂直蹬伸，落地微屈膝稳住重心。",
        },
        "ar_spec": {
            "pts": {
                "shoulder": (0.292, 0.30),
                "hip": (0.295, 0.48),
                "knee_l": (0.285, 0.61),
                "knee_r": (0.312, 0.60),
                "ankle_l": (0.285, 0.72),
                "ankle_r": (0.318, 0.71),
                "ball": (0.335, 0.14),
            },
            "warn_joints": ["knee_l", "knee_r", "ankle_l", "ankle_r"],
            "links": [
                ("shoulder", "hip", (0, 229, 255)),
                ("hip", "knee_l", (255, 169, 40)),
                ("knee_l", "ankle_l", (255, 169, 40)),
                ("hip", "knee_r", (0, 229, 255)),
                ("knee_r", "ankle_r", (0, 229, 255)),
            ],
            "arcs": [
                ("knee_l", 28, 120, 260, (255, 169, 40)),
                ("ankle_l", 24, 150, 320, (255, 169, 40)),
            ],
            "dashed_guides": [((0.295, 0.24), (0.295, 0.79), (0, 229, 255))],
            "arrows": [
                ((0.24, 0.72), (0.24, 0.60), (0, 229, 255)),
                ((0.355, 0.63), (0.355, 0.74), (255, 169, 40)),
            ],
        },
    },
    "coach03": {
        "coach_id": "coach_03",
        "t_apex": 2.48,
        "t_apex_src": 1.85,
        "src_end_sec": 4.05,
        "crop_norm": (0.05, 0.04, 0.80, 0.80),
        "card_spec": {
            "badge": "错误点 03",
            "header": "3.0s 真实动作特写分析",
            "focus": "近景压腕与辅助手特写",
            "title": "错误点 03 · 近景压腕定型偏短 & 辅助手微干扰",
            "metrics": "压腕跟随 50° → 65° | 定型保持 0.18s → 0.50s",
            "issue": "近景垂直起跳稳定无多余后倾，但球离手后压腕定型偏短、左手收手略晚易干扰后旋。",
            "cue": "保持当前垂直起跳节奏，左手轻扶侧面及时撤离，右手充分下压定型半秒。",
            "voiceover": "保持垂直起跳节奏，辅助手及时撤离，右手充分压腕定型零点五秒。",
        },
        "ar_spec": {
            "pts": {
                "shoulder": (0.292, 0.33),
                "elbow": (0.312, 0.29),
                "wrist": (0.308, 0.21),
                "ball": (0.310, 0.14),
                "guide_hand": (0.268, 0.20),
                "hip": (0.245, 0.57),
                "knee": (0.242, 0.75),
                "ankle": (0.232, 0.89),
            },
            "warn_joints": ["wrist", "guide_hand"],
            "links": [
                ("hip", "shoulder", (0, 229, 255)),
                ("shoulder", "elbow", (0, 229, 255)),
                ("elbow", "wrist", (255, 169, 40)),
                ("wrist", "ball", (255, 169, 40)),
                ("hip", "knee", (0, 229, 255)),
                ("knee", "ankle", (0, 229, 255)),
            ],
            "arcs": [
                ("wrist", 26, 200, 350, (255, 169, 40)),
                ("guide_hand", 22, 110, 270, (255, 169, 40)),
            ],
            "dashed_guides": [((0.245, 0.88), (0.245, 0.18), (0, 229, 255))],
            "arrows": [
                ((0.268, 0.20), (0.222, 0.22), (0, 229, 255)),
                ((0.335, 0.17), (0.370, 0.24), (255, 169, 40)),
            ],
        },
    },
}


def assemble_feature1(*, optical_fallback: Sequence[str] = ()) -> None:
    final_dir = V4_DIR / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    norm_paths: List[Path] = []
    for idx, key in enumerate(["hl01", "hl02", "hl03"], start=1):
        out_p = final_dir / f"v3_hl_0{idx}.mp4"
        if key in optical_fallback:
            src_p = V4_DIR / "src_clips" / f"{key}_src_clip.mp4"
            build_optical_cinema_fallback(src_p, out_p)
            print(f"[Feature1] Built optical-cinema fallback -> {out_p}")
        else:
            h3_p = V4_DIR / "h3_out" / f"v4_hl_0{idx}.mp4"
            normalize_highlight(h3_p, out_p)
            print(f"[Feature1] Normalized H3 swish -> {out_p}")
        norm_paths.append(out_p)
    reel = final_dir / "v3_highlight_reel.mp4"
    auto_edit_reel(norm_paths, reel, xfade_sec=0.30)
    print(f"[Feature1] Assembled highlight reel -> {reel}")


def assemble_feature2(*, optical_fallback: Sequence[str] = ()) -> List[Dict[str, Any]]:
    final_dir = V4_DIR / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    reports: List[Dict[str, Any]] = []
    coach_mp4s: List[Path] = []
    src_mp4s: List[Path] = []
    cmp_mp4s: List[Path] = []

    for idx, key in enumerate(["coach01", "coach02", "coach03"], start=1):
        spec = COACH_SPECS[key]
        src_clip = V4_DIR / "src_clips" / f"{key}_src_clip.mp4"
        if key in optical_fallback:
            base_clip = V4_DIR / "h3_out" / f"v4_coach_0{idx}_optical_base.mp4"
            build_optical_cinema_fallback(src_clip, base_clip)
            print(f"[Feature2] Built zero-drift optical base -> {base_clip}")
        else:
            base_clip = V4_DIR / "h3_out" / f"v4_coach_0{idx}_base.mp4"

        rep = build_coach_item(
            coach_id=spec["coach_id"],
            base_mp4=base_clip,
            src_mp4=src_clip,
            t_apex=spec["t_apex"],
            crop_norm=spec["crop_norm"],
            card_spec=spec["card_spec"],
            ar_spec=spec["ar_spec"],
            t_apex_src=spec.get("t_apex_src"),
            src_end_sec=spec.get("src_end_sec"),
        )
        reports.append(rep)
        coach_mp4s.append(Path(rep["out_mp4"]))
        src_mp4s.append(Path(rep["src_sync_mp4"]))
        cmp_mp4s.append(Path(rep["compare_mp4"]))
        print(f"[Feature2] Built {key}: {rep['frames']} ({rep['total_duration']}s, 3.0s showcase={rep['showcase_seconds']}s)")

    auto_edit_reel(coach_mp4s, final_dir / "v3_coaching_breakdown.mp4", xfade_sec=0.25)
    auto_edit_reel(src_mp4s, final_dir / "v3_coaching_src_all.mp4", xfade_sec=0.25)
    auto_edit_reel(cmp_mp4s, final_dir / "v3_coaching_compare_all.mp4", xfade_sec=0.25)
    (V4_DIR / "feature2_build_report.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    return reports


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["f1", "f2", "all"], default="all")
    parser.add_argument("--f1-fallback", nargs="*", default=[])
    parser.add_argument("--f2-fallback", nargs="*", default=[])
    args = parser.parse_args()

    if args.stage in ("f1", "all"):
        assemble_feature1(optical_fallback=args.f1_fallback)
    if args.stage in ("f2", "all"):
        assemble_feature2(optical_fallback=args.f2_fallback)


if __name__ == "__main__":
    main()
