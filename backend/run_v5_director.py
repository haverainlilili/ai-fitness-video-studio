"""V5 Director Pipeline Runner: compiles structured configs -> runs <H3_SSH_HOST>:30012 -> builds audit strips & manifest."""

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

from backend.director_system import compile_h3_request
from backend.run_minimax_h3 import DEFAULT_REF2VA_PORT, DEFAULT_SSH_HOST, run_h3_job

V4_SRC_DIR = ROOT_DIR / "runs" / "v4_motion_locked" / "src_clips"
V5_DIR = ROOT_DIR / "runs" / "v5_dynamic_camera"
CONFIG_PATH = ROOT_DIR / "configs" / "v5_director_shots.json"


def _probe_duration(mp4: Path) -> float:
    return float(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)]
        )
        .decode()
        .strip()
    )


def build_v5_verify_strips(shot_id: str, out_mp4: Path, src_mp4: Path, is_highlight: bool) -> Dict[str, str]:
    """Generate 12-frame storyboard, 2x6 src-vs-V5 comparison strip, and full-tail hoop/trajectory strip."""
    ver = V5_DIR / "verify"
    ver.mkdir(parents=True, exist_ok=True)
    dur = max(1.0, _probe_duration(out_mp4))
    src_dur = max(1.0, _probe_duration(src_mp4))

    sb = ver / f"{shot_id}_storyboard.png"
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
            str(sb),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    cmp_strip = ver / f"{shot_id}_motion_cmp.png"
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
                f"[0:v]fps={6.0 / src_dur:.4f},scale=320:180,tile=6x1[top];"
                f"[1:v]fps={6.0 / dur:.4f},scale=320:180,tile=6x1[bot];"
                "[top][bot]vstack=inputs=2[v]"
            ),
            "-map",
            "[v]",
            "-frames:v",
            "1",
            str(cmp_strip),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    artifacts = {"storyboard": str(sb), "motion_cmp": str(cmp_strip)}
    if is_highlight:
        # Tail 2.4s full-frame 5fps (12 frames = 4x3) so even re-angled shots show hoop + ball cleanly
        ss = max(0.0, dur - 2.40)
        tail_strip = ver / f"{shot_id}_tail_make.png"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{ss:.2f}",
                "-t",
                "2.40",
                "-i",
                str(out_mp4),
                "-vf",
                "fps=5,scale=336:-1,tile=4x3",
                "-frames:v",
                "1",
                str(tail_strip),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        artifacts["tail_make"] = str(tail_strip)
    return artifacts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("shots", nargs="+")
    parser.add_argument("--topology", help="Single-variable override for conditioning_topology")
    parser.add_argument("--camera-angle", help="Single-variable override for camera_angle")
    parser.add_argument("--camera-motion", help="Single-variable override for camera_motion")
    parser.add_argument("--seed-offset", type=int, default=0)
    parser.add_argument("--steps", type=int, help="Override num_inference_steps")
    parser.add_argument("--dry-run", action="store_true", help="Compile & print payload without submitting")
    args = parser.parse_args()

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    remote_dir = cfg.get("remote_input_dir", "/nix/services/minimax-h3/inputs/sports_coach_v4")
    defaults = cfg.get("defaults", {})
    manifest_path = V5_DIR / "run_manifest.json"
    manifest: Dict[str, Any] = {}
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    (V5_DIR / "h3_out").mkdir(parents=True, exist_ok=True)

    for sid in args.shots:
        if sid not in cfg["shots"]:
            raise SystemExit(f"Unknown shot id: {sid}")
        shot = {**defaults, **cfg["shots"][sid]}
        if args.topology:
            shot["conditioning_topology"] = args.topology
        if args.camera_angle:
            shot["camera_angle"] = args.camera_angle
        if args.camera_motion:
            shot["camera_motion"] = args.camera_motion
        if args.steps:
            shot["num_inference_steps"] = args.steps
        shot["seed"] = int(shot.get("seed", 5100)) + args.seed_offset

        compiled = compile_h3_request(shot, remote_dir=remote_dir)
        out_mp4 = V5_DIR / "h3_out" / shot["out_file"]
        src_mp4 = V4_SRC_DIR / shot["src_video"]

        if args.dry_run:
            print(f"=== DRY RUN: {sid} ===")
            print(json.dumps(compiled, ensure_ascii=False, indent=2))
            continue

        t0 = time.monotonic()
        res = run_h3_job(
            f"v5_{sid}_{shot['conditioning_topology']}",
            compiled["payload"],
            out_mp4,
            ssh_host=DEFAULT_SSH_HOST,
            port=DEFAULT_REF2VA_PORT,
            poll_interval=4.0,
            timeout=1800.0,
        )
        strips = build_v5_verify_strips(sid, out_mp4, src_mp4, shot["feature"] == "highlight")
        manifest[sid] = {
            "shot_id": sid,
            "title": shot["title"],
            "selected_slots": compiled["selected_slots"],
            "conditions": compiled["payload"]["conditions"],
            "seed": compiled["payload"]["seed"],
            "prompt": compiled["payload"]["prompt"],
            "job_result": res,
            "verify_strips": strips,
            "wall_s": round(time.monotonic() - t0, 2),
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[V5:{sid}] Done in {res['wall_time_s']}s -> {out_mp4}", flush=True)


if __name__ == "__main__":
    main()
