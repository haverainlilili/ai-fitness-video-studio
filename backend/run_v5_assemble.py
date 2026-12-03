"""Assemble V5 dynamic-camera Feature 2 3.0s close-up Chinese coaching clips & frame-synced comparisons."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.build_v4_coach_motion_locked import build_coach_item
from backend.run_minimax_h3 import auto_edit_reel

V4_SRC_DIR = ROOT_DIR / "runs" / "v4_motion_locked" / "src_clips"
V5_DIR = ROOT_DIR / "runs" / "v5_dynamic_camera"

V5_COACH_SPECS: Dict[str, Dict[str, Any]] = {
    "coach01": {
        "coach_id": "coach_01",
        "t_apex": 2.20,
        "t_apex_src": 2.18,
        "src_end_sec": 4.00,
        "crop_norm": (0.18, 0.00, 0.82, 0.82),
        "card_spec": {
            "badge": "错误点 01",
            "header": "V5 变机位 · 3.0s 特写分析",
            "focus": "3/4 侧后方上肢出手特写",
            "title": "错误点 01 · 出手仰角偏平 & 右肘微外展",
            "metrics": "肘夹角 108° → 90° | 出手仰角 46° → 52°",
            "issue": "最高点举球略偏额前推射，右肘微外展导致发力链分散，出手弧度偏平。",
            "cue": "保持当前垂直起跳，右肘内收正对篮筐至 90°，柔和压腕抬高入网弧度。",
            "voiceover": "保持垂直起跳，右肘内收九十度对准篮筐，柔和压腕抬高出手弧度。",
        },
        "ar_spec": {
            "pts": {
                "head": (0.335, 0.305),
                "shoulder": (0.390, 0.340),
                "elbow": (0.450, 0.300),
                "wrist": (0.445, 0.160),
                "ball": (0.439, 0.095),
                "hip": (0.366, 0.740),
            },
            "warn_joints": ["elbow", "wrist"],
            "links": [
                ("hip", "shoulder", (0, 229, 255)),
                ("shoulder", "elbow", (255, 169, 40)),
                ("elbow", "wrist", (255, 169, 40)),
                ("wrist", "ball", (0, 229, 255)),
            ],
            "arcs": [
                ("elbow", 34, 155, 300, (255, 169, 40)),
                ("wrist", 26, 180, 330, (0, 229, 255)),
            ],
            "dashed_guides": [((0.366, 0.85), (0.366, 0.22), (0, 229, 255))],
            "arrows": [
                ((0.495, 0.31), (0.456, 0.30), (255, 169, 40)),
                ((0.460, 0.10), (0.515, 0.04), (0, 229, 255)),
            ],
        },
    },
    "coach02": {
        "coach_id": "coach_02",
        "t_apex": 2.60,
        "t_apex_src": 1.80,
        "src_end_sec": 4.00,
        "crop_norm": (0.04, 0.04, 0.88, 0.88),
        "card_spec": {
            "badge": "错误点 02",
            "header": "V5 变机位 · 3.0s 特写分析",
            "focus": "低机位下肢蓄力与落地特写",
            "title": "错误点 02 · 下肢蓄力偏浅 & 双膝蹬伸不均",
            "metrics": "双膝蹬伸差 9° → ≤3° | 落地缓冲 13° → 20°",
            "issue": "起跳前屈膝蓄力偏浅且空中左右腿发力略有错位，腾空高度受限并落地偏硬。",
            "cue": "接球同步屈髋屈膝蓄力，双脚等力垂直蹬伸，落地主动微屈膝稳住重心。",
            "voiceover": "起跳前充分屈膝蓄力，双脚等力垂直蹬伸，落地微屈膝稳住重心。",
        },
        "ar_spec": {
            "pts": {
                "shoulder": (0.375, 0.375),
                "hip": (0.378, 0.560),
                "knee_l": (0.362, 0.675),
                "knee_r": (0.388, 0.670),
                "ankle_l": (0.358, 0.775),
                "ankle_r": (0.382, 0.770),
                "ball": (0.392, 0.255),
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
            "dashed_guides": [((0.375, 0.30), (0.375, 0.86), (0, 229, 255))],
            "arrows": [
                ((0.315, 0.78), (0.315, 0.64), (0, 229, 255)),
                ((0.435, 0.66), (0.435, 0.79), (255, 169, 40)),
            ],
        },
    },
    "coach03": {
        "coach_id": "coach_03",
        "t_apex": 2.70,
        "t_apex_src": 1.85,
        "src_end_sec": 4.05,
        "crop_norm": (0.00, 0.00, 0.96, 0.96),
        "card_spec": {
            "badge": "错误点 03",
            "header": "V5 变机位 · 3.0s 特写分析",
            "focus": "3/4 近景压腕与辅助手跟拍",
            "title": "错误点 03 · 近景压腕定型偏短 & 辅助手微干扰",
            "metrics": "压腕跟随 50° → 65° | 定型保持 0.18s → 0.50s",
            "issue": "近景垂直起跳稳定无多余后倾，但球离手后压腕定型偏短、左手收手略晚易干扰后旋。",
            "cue": "保持当前垂直起跳节奏，左手轻扶侧面及时撤离，右手充分下压定型半秒。",
            "voiceover": "保持垂直起跳节奏，辅助手及时撤离，右手充分压腕定型零点五秒。",
        },
        "ar_spec": {
            "pts": {
                "shoulder": (0.290, 0.345),
                "elbow": (0.330, 0.340),
                "wrist": (0.310, 0.250),
                "ball": (0.285, 0.175),
                "guide_hand": (0.260, 0.220),
                "hip": (0.225, 0.675),
            },
            "warn_joints": ["wrist", "guide_hand"],
            "links": [
                ("hip", "shoulder", (0, 229, 255)),
                ("shoulder", "elbow", (0, 229, 255)),
                ("elbow", "wrist", (255, 169, 40)),
                ("wrist", "ball", (255, 169, 40)),
            ],
            "arcs": [
                ("wrist", 26, 195, 345, (255, 169, 40)),
                ("guide_hand", 22, 110, 270, (255, 169, 40)),
            ],
            "dashed_guides": [((0.230, 0.92), (0.230, 0.20), (0, 229, 255))],
            "arrows": [
                ((0.260, 0.220), (0.195, 0.235), (0, 229, 255)),
                ((0.335, 0.215), (0.380, 0.280), (255, 169, 40)),
            ],
        },
    },
}


def main() -> None:
    final_dir = V5_DIR / "final"
    ver_dir = V5_DIR / "verify"
    final_dir.mkdir(parents=True, exist_ok=True)
    ver_dir.mkdir(parents=True, exist_ok=True)

    reports: List[Dict[str, Any]] = []
    coach_mp4s: List[Path] = []
    src_mp4s: List[Path] = []
    cmp_mp4s: List[Path] = []

    for idx, key in enumerate(["coach01", "coach02", "coach03"], start=1):
        spec = V5_COACH_SPECS[key]
        base_clip = V5_DIR / "h3_out" / f"v5_coach_0{idx}_base.mp4"
        src_clip = V4_SRC_DIR / f"{key}_src_clip.mp4"

        rep = build_coach_item(
            coach_id=spec["coach_id"],
            base_mp4=base_clip,
            src_mp4=src_clip,
            t_apex=spec["t_apex"],
            crop_norm=spec["crop_norm"],
            card_spec=spec["card_spec"],
            ar_spec=spec["ar_spec"],
            t_apex_src=spec["t_apex_src"],
            src_end_sec=spec["src_end_sec"],
            work_dir=V5_DIR,
        )
        reports.append(rep)
        coach_mp4s.append(Path(rep["out_mp4"]))
        src_mp4s.append(Path(rep["src_sync_mp4"]))
        cmp_mp4s.append(Path(rep["compare_mp4"]))

        # Extract 12-frame 2x6 comparison storyboard
        dur = float(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", rep["compare_mp4"]]
            )
            .decode()
            .strip()
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                rep["compare_mp4"],
                "-vf",
                f"fps={12.0 / dur:.4f},scale=480:-1,tile=2x6",
                "-frames:v",
                "1",
                str(ver_dir / f"v5_final_cmp_0{idx}_sb.png"),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"[V5-Feature2] Built {key}: frames={rep['frames']} dur={rep['total_duration']}s showcase={rep['showcase_seconds']}s")

    auto_edit_reel(coach_mp4s, final_dir / "v3_coaching_breakdown.mp4", xfade_sec=0.25)
    auto_edit_reel(src_mp4s, final_dir / "v3_coaching_src_all.mp4", xfade_sec=0.25)
    auto_edit_reel(cmp_mp4s, final_dir / "v3_coaching_compare_all.mp4", xfade_sec=0.25)
    (V5_DIR / "feature2_build_report.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[V5-Feature2] All merged coaching reels built cleanly.")


if __name__ == "__main__":
    main()
