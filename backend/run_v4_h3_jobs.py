"""V4 strict motion-locked MiniMax-H3 Ref2VA V2V runner & verification strip builder."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.run_minimax_h3 import (
    DEFAULT_REF2VA_PORT,
    DEFAULT_SSH_HOST,
    _base_payload,
    _remote_uri,
    run_h3_job,
)

V4_DIR = ROOT_DIR / "runs" / "v4_motion_locked"
REMOTE_DIR = "/nix/services/minimax-h3/inputs/sports_coach_v4"


def build_v4_v2v_payload(
    *,
    prompt: str,
    src_video_name: str,
    ref_image_name: str,
    seconds: int = 4,
    seed: int = 4101,
    num_inference_steps: int = 24,
    use_frame0_keyframe: bool = True,
) -> Dict[str, Any]:
    """Build Ref2VA V2V payload strongly locked to <Video 1> + <Picture 1>, with optional frame 0 lock (never -1)."""
    conditions: List[Dict[str, Any]] = [
        {"type": "video", "uri": _remote_uri(REMOTE_DIR, src_video_name), "role": "reference"},
        {"type": "image", "uri": _remote_uri(REMOTE_DIR, ref_image_name), "role": "reference"},
    ]
    if use_frame0_keyframe:
        conditions.append(
            {
                "type": "image",
                "uri": _remote_uri(REMOTE_DIR, ref_image_name),
                "role": "keyframe",
                "frame_index": 0,
            }
        )
    return _base_payload(
        prompt=prompt,
        task="ref2va",
        conditions=conditions,
        aspect_ratio="16:9",
        seconds=seconds,
        short_edge=768,
        seed=seed,
        num_inference_steps=num_inference_steps,
        flow_shift=12.0,
        audio_flow_shift=3.0,
    )


def build_verify_artifacts(name: str, out_mp4: Path, src_mp4: Path, is_highlight: bool) -> None:
    """Extract full storyboard, hoop close-up (for highlights), and 2x6 src-vs-gen motion strip."""
    verify_dir = V4_DIR / "verify"
    verify_dir.mkdir(parents=True, exist_ok=True)

    dur_str = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(out_mp4),
        ]
    ).decode().strip()
    dur = max(1.0, float(dur_str))

    # 1. 12-frame storyboard (4x3)
    sb_path = verify_dir / f"{name}_storyboard.png"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(out_mp4),
            "-vf",
            f"fps={12.0 / dur:.4f},scale=336:-1,tile=4x3",
            "-frames:v",
            "1",
            str(sb_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # 2. Hoop-cropped last 2.2s @ 6fps (6x2) for highlights
    if is_highlight:
        ss = max(0.0, dur - 2.15)
        hoop_path = verify_dir / f"{name}_hoop.png"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{ss:.2f}",
                "-t",
                "2.15",
                "-i",
                str(out_mp4),
                "-vf",
                "fps=6,crop=iw*0.36:ih*0.55:iw*0.56:ih*0.03,scale=260:-1,tile=6x2",
                "-frames:v",
                "1",
                str(hoop_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    # 3. Motion-lock 2x6 comparison: top row = src_mp4, bottom row = out_mp4
    src_dur = float(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
                str(src_mp4),
            ]
        )
        .decode()
        .strip()
    )
    fps_src = 6.0 / max(1.0, src_dur)
    fps_out = 6.0 / dur
    cmp_path = verify_dir / f"{name}_motion_cmp.png"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src_mp4),
            "-i",
            str(out_mp4),
            "-filter_complex",
            (
                f"[0:v]fps={fps_src:.4f},scale=320:180,tile=6x1[top];"
                f"[1:v]fps={fps_out:.4f},scale=320:180,tile=6x1[bot];"
                "[top][bot]vstack=inputs=2[v]"
            ),
            "-map",
            "[v]",
            "-frames:v",
            "1",
            str(cmp_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


JOB_SPECS: Dict[str, Dict[str, Any]] = {
    "hl01": {
        "src_video": "hl01_src_clip.mp4",
        "ref_image": "v4_hl01_ref.png",
        "out_file": "v4_hl_01.mp4",
        "seconds": 4,
        "seed": 4101,
        "is_highlight": True,
        "prompt": (
            "1:1 motion-locked sports broadcast footage based strictly on <Video 1> and styled with <Picture 1>. "
            "Strictly preserve the exact outdoor Chinese community night basketball court, camera framing, athlete "
            "identity (blue t-shirt, black shorts, sneakers), exact vertical jump shot motion, and exact single "
            "basketball trajectory from <Video 1>. There is only ONE basketball in the entire clip: the shooter "
            "takes one clean top-of-key jump shot, the single ball arcs smoothly into the orange rim and swishes "
            "cleanly through the red-and-white net, falling below the net while he lands. Zero extra basketballs, "
            "zero ball snapping back to hands, zero camera cuts, zero indoor arena or crowd. Sony FX3 night cinema "
            "optics, crisp court textures, realistic outdoor bounce and clean net swish audio."
        ),
    },
    "hl02": {
        "src_video": "hl02_src_clip.mp4",
        "ref_image": "v4_hl02_ref.png",
        "out_file": "v4_hl_02.mp4",
        "seconds": 4,
        "seed": 4102,
        "is_highlight": True,
        "prompt": (
            "1:1 motion-locked sports broadcast footage based strictly on <Video 1> and styled with <Picture 1>. "
            "Strictly preserve the exact outdoor Chinese community night basketball court, camera framing, athlete "
            "identity (blue t-shirt, black shorts, sneakers), exact vertical gather-and-jump-shot biomechanics, and "
            "exact single basketball trajectory from <Video 1>. There is only ONE basketball in the entire clip: "
            "the shooter rises vertically for a smooth pull-up jump shot, releasing one high-arcing ball that swishes "
            "cleanly through the red-and-white net with clear net whip before dropping straight down. Zero extra balls, "
            "zero teleporting basketball, zero camera cuts, zero indoor arena or crowd. Sony FX3 night cinema optics, "
            "authentic outdoor court acoustics and crisp net swish."
        ),
    },
    "hl03": {
        "src_video": "hl03_src_clip.mp4",
        "ref_image": "v4_hl03_ref.png",
        "out_file": "v4_hl_03.mp4",
        "seconds": 4,
        "seed": 4103,
        "is_highlight": True,
        "prompt": (
            "1:1 motion-locked sports broadcast footage based strictly on <Video 1> and styled with <Picture 1>. "
            "Strictly preserve the exact outdoor Chinese community night basketball court, camera framing, athlete "
            "identity (blue t-shirt, black shorts, sneakers), exact catch-and-shoot footwork, vertical jump shot motion, "
            "and exact single basketball trajectory from <Video 1>. There is only ONE basketball in the entire clip: "
            "after gathering the bounce, the player elevates smoothly on the left wing and releases one clean shot "
            "that drops cleanly through the hoop net. Zero extra basketballs, zero snap-back to hands, zero cuts, "
            "zero indoor arena or crowd. Sony FX3 night cinema optics, crisp floodlit contrast, authentic net swish."
        ),
    },
    "coach01": {
        "src_video": "coach01_src_clip.mp4",
        "ref_image": "v4_coach01_ref.png",
        "out_file": "v4_coach_01_base.mp4",
        "seconds": 4,
        "seed": 4201,
        "is_highlight": False,
        "prompt": (
            "1:1 strict motion-locked video-to-video enhancement based on <Video 1> and styled with <Picture 1>. "
            "Keep 100% identical body position, horizontal x-y placement, footwork, vertical jump height, upright torso, "
            "arm mechanics, and single basketball trajectory as <Video 1> on every frame — zero backward fadeaway drift, "
            "zero camera zoom jump, zero altered pose. Maintain the real outdoor Chinese community night basketball court, "
            "upgraded to Sony FX3 cinema clarity with sharp jersey fabric, clean night floodlights, and crisp single basketball."
        ),
    },
    "coach02": {
        "src_video": "coach02_src_clip.mp4",
        "ref_image": "v4_coach02_ref.png",
        "out_file": "v4_coach_02_base.mp4",
        "seconds": 4,
        "seed": 4202,
        "is_highlight": False,
        "prompt": (
            "1:1 strict motion-locked video-to-video enhancement based on <Video 1> and styled with <Picture 1>. "
            "Keep 100% identical body position, foot stance, shallow knee bend, vertical jump trajectory, arm release, "
            "and single basketball flight as <Video 1> on every frame — zero backward drift, zero invented stride, zero cuts. "
            "Maintain the real outdoor Chinese community night basketball court, upgraded to Sony FX3 cinema clarity with "
            "clean shadow separation, sharp sneaker and court lines, and authentic outdoor ambient audio."
        ),
    },
    "coach03": {
        "src_video": "coach03_src_clip.mp4",
        "ref_image": "v4_coach03_ref.png",
        "out_file": "v4_coach_03_base.mp4",
        "seconds": 5,
        "seed": 4203,
        "is_highlight": False,
        "prompt": (
            "1:1 strict motion-locked video-to-video enhancement based on <Video 1> and styled with <Picture 1>. "
            "Keep 100% identical close-range foreground athlete position, two-hand catch, strictly vertical upright jump "
            "with zero backward lean or backward step, wrist release, and single basketball trajectory toward the hoop as "
            "<Video 1> on every frame. Strictly forbid backward fadeaway movement or body drift. Keep the real outdoor Chinese "
            "community night basketball court with Sony FX3 sharp textures and clean night floodlights."
        ),
    },
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("jobs", nargs="+", choices=list(JOB_SPECS.keys()))
    parser.add_argument("--steps", type=int, default=24)
    parser.add_argument("--no-keyframe", action="store_true")
    parser.add_argument("--seed-offset", type=int, default=0)
    args = parser.parse_args()

    out_dir = V4_DIR / "h3_out"
    out_dir.mkdir(parents=True, exist_ok=True)
    results_path = V4_DIR / "h3_results.json"
    existing: Dict[str, Any] = {}
    if results_path.is_file():
        existing = json.loads(results_path.read_text(encoding="utf-8"))

    for key in args.jobs:
        spec = JOB_SPECS[key]
        payload = build_v4_v2v_payload(
            prompt=spec["prompt"],
            src_video_name=spec["src_video"],
            ref_image_name=spec["ref_image"],
            seconds=spec["seconds"],
            seed=spec["seed"] + args.seed_offset,
            num_inference_steps=args.steps,
            use_frame0_keyframe=not args.no_keyframe,
        )
        out_mp4 = out_dir / spec["out_file"]
        src_mp4 = V4_DIR / "src_clips" / spec["src_video"]
        res = run_h3_job(
            f"v4_{key}",
            payload,
            out_mp4,
            ssh_host=DEFAULT_SSH_HOST,
            port=DEFAULT_REF2VA_PORT,
            poll_interval=4.0,
            timeout=1800.0,
        )
        build_verify_artifacts(key, out_mp4, src_mp4, spec["is_highlight"])
        existing[key] = res
        results_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[{key}] Completed in {res['wall_time_s']}s -> {out_mp4}", flush=True)


if __name__ == "__main__":
    main()
