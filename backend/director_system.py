"""Normalized 6-layer Director Parameter Compiler & 6-Layer Causal Attribution System for MiniMax-H3 Sports Video Coach."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

DEFAULT_REMOTE_INPUT_DIR = "/nix/services/minimax-h3/inputs/sports_coach_v4"
DEFAULT_MODEL = "MiniMaxAI/MiniMax-H3"

# ==============================================================================
# Layer 1 & Layer 2: Orthogonal Slot Presets
# ==============================================================================

INVARIANT_LOCKS: Dict[str, Dict[str, Any]] = {
    "athlete_identity": {
        "id": "athlete_identity",
        "label": "主角外貌服饰锁定",
        "prompt": (
            "Preserve the exact Chinese male amateur basketball player from <Video 1> and <Picture 1>: "
            "short black hair, sky-blue crew-neck athletic t-shirt, black basketball shorts with white emblem, "
            "and colorful red-blue-white basketball sneakers."
        ),
    },
    "scene_layout": {
        "id": "scene_layout",
        "label": "真实户外社区夜场布局锁定",
        "prompt": (
            "Preserve the exact outdoor Chinese community night basketball court layout: red-orange painted key, "
            "green outer court lines, single right-side basketball hoop with transparent acrylic backboard, red-and-white net, "
            "yellow-orange support arm and blue padded base, dark green chain-link fence, night floodlights behind lush trees, "
            "metal ball cart against the fence, and dim apartment windows in the night background."
        ),
        "forbid": "NO indoor NBA stadium, NO cheering spectators or arena crowd, NO glossy hardwood floor, NO invented second hoop.",
    },
    "motion_lock": {
        "id": "motion_lock",
        "label": "人物真实整体动作轨迹锁定",
        "prompt": (
            "Strictly lock the athlete's real full-body motion, gather footwork, knee bend timing, jump height, "
            "upright torso posture, vertical jump trajectory, arm release rhythm, and landing placement 1:1 to <Video 1>."
        ),
        "forbid": "NO invented backward fadeaway step or drifting, NO teleporting pose, NO altered landing footwork.",
    },
}

BALL_PHYSICS_PRESETS: Dict[str, Dict[str, Any]] = {
    "single_ball_pure_swish": {
        "id": "single_ball_pure_swish",
        "label": "单球连贯空心入网（功能一必需）",
        "prompt": (
            "Track ONLY ONE continuous orange-brown leather basketball from shooter's hands into a high parabolic arc "
            "that drops cleanly THROUGH the orange rim and whips the red-and-white net downward as the single ball falls below."
        ),
        "forbid": "NO duplicate basketballs, NO missed brick/rim bounce-out, NO ball snapping back to hands.",
    },
    "single_ball_natural_release": {
        "id": "single_ball_natural_release",
        "label": "单球自然出手还原（功能二保真）",
        "prompt": (
            "Track ONLY ONE natural orange-brown basketball following the exact release timing and arc of <Video 1> "
            "without duplicating the ball or altering shooter follow-through."
        ),
        "forbid": "NO extra basketballs, NO unnatural mid-air ball freeze.",
    },
}

CAMERA_ANGLES: Dict[str, Dict[str, str]] = {
    "courtside_low_angle_wide": {
        "id": "courtside_low_angle_wide",
        "label": "场边低机位仰拍广角",
        "purpose": "highlight",
        "prompt": (
            "Re-frame the camera from a cinematic low-angle courtside tripod/gimbal position near the left sideline (~0.7m height), "
            "tilted gently upward so the athlete's vertical jump elevation and high shooting arc look heroic against the night floodlights "
            "while keeping both the shooter and the right basketball hoop cleanly inside frame."
        ),
    },
    "diagonal_3q_behind_shooter": {
        "id": "diagonal_3q_behind_shooter",
        "label": "3/4 侧后方动感跟拍机位",
        "purpose": "highlight",
        "prompt": (
            "Place the camera at a dynamic 3/4 diagonal courtside angle slightly behind and to the side of the shooter (waist-height gimbal), "
            "looking diagonally across the red painted key toward the right-side hoop so both shooting form and the ball's swish trajectory read with strong 3D depth."
        ),
    },
    "baseline_under_hoop_hero": {
        "id": "baseline_under_hoop_hero",
        "label": "底线近筐仰拍英雄机位",
        "purpose": "highlight",
        "prompt": (
            "Position the camera forward along the right baseline looking slightly back-left toward the shooter and diagonally up toward the rim, "
            "giving dramatic courtside proximity while preserving the exact outdoor court geometry and night trees."
        ),
    },
    "telephoto_upper_body_closeup": {
        "id": "telephoto_upper_body_closeup",
        "label": "85mm 长焦上肢出手特写机位",
        "purpose": "coaching",
        "prompt": (
            "Shoot from a closer 3/4 front-side telephoto perspective focused tightly on the shooter's torso, shooting shoulder, elbow, wrist, and ball release zone "
            "while keeping his feet visible enough to verify pure vertical elevation with creamy shallow background bokeh."
        ),
    },
    "telephoto_lower_body_stance": {
        "id": "telephoto_lower_body_stance",
        "label": "低机位下肢蓄力与落地特写机位",
        "purpose": "coaching",
        "prompt": (
            "Place the camera at a low knee-height courtside position angled cleanly at the athlete's hips, knees, ankles, and sneaker contact with the court, "
            "accentuating footwork loading, vertical push-off symmetry, and landing knee flexion."
        ),
    },
    "foreground_3q_wrist_closeup": {
        "id": "foreground_3q_wrist_closeup",
        "label": "近景 3/4 压腕与辅助手跟拍机位",
        "purpose": "coaching",
        "prompt": (
            "Use an intimate 3/4 oblique foreground angle slightly closer and lower than <Video 1>, highlighting the right shooting wrist follow-through "
            "and left guide-hand separation cleanly while keeping the athlete's strict vertical jump alignment unmistakable."
        ),
    },
}

CAMERA_MOTIONS: Dict[str, Dict[str, str]] = {
    "dolly_push_in_follow_arc": {
        "id": "dolly_push_in_follow_arc",
        "label": "平滑推进+上摇追球弧线运镜",
        "prompt": (
            "Camera performs a smooth continuous dolly push-in along the left sideline as the shooter gathers and rises vertically, "
            "then smoothly pans slightly right and tilts subtly following the single basketball cleanly through the net in one unbroken take."
        ),
    },
    "gimbal_arc_orbit_track": {
        "id": "gimbal_arc_orbit_track",
        "label": "稳定器微弧形环绕推进运镜",
        "prompt": (
            "Camera glides on a motorized gimbal in a gentle lateral-forward arc orbit (about 15–20 degrees parallax shift) "
            "while the athlete executes his upright jump shot, adding vivid 3D parallax against the outdoor fence and trees in one continuous shot."
        ),
    },
    "dynamic_pushin_to_hoop_cut": {
        "id": "dynamic_pushin_to_hoop_cut",
        "label": "起跳跟拍推近接篮筐空心大特写",
        "prompt": (
            "Camera dynamically tracks and pushes closer toward the shooter during the vertical gather and jump shot release, "
            "then cuts cleanly mid-flight to a crisp close-up of the exact same outdoor orange rim and red-and-white net as the single basketball swishes straight through."
        ),
    },
    "coach_pushin_orbit_closeup": {
        "id": "coach_pushin_orbit_closeup",
        "label": "教练特写平缓推近微绕（零动作漂移）",
        "prompt": (
            "Camera executes a steady, silky gimbal push-in combined with a gentle 10-degree parallax wrap toward the athlete's target biomechanics zone "
            "during the jump shot while strictly holding his true vertical body trajectory rock-solid."
        ),
    },
    "static_tripod_v4_baseline": {
        "id": "static_tripod_v4_baseline",
        "label": "固定三脚架零视角变化（V4 基线）",
        "prompt": (
            "Camera remains completely locked on a static wide tripod matching <Video 1> framing exactly with zero camera movement."
        ),
    },
}

LENS_GRADES: Dict[str, Dict[str, str]] = {
    "sony_fx3_24mm_low_hero": {
        "id": "sony_fx3_24mm_low_hero",
        "label": "Sony FX3 24mm 广角夜场电影光学",
        "prompt": (
            "Shot on Sony FX3 24mm f/1.8 GM: clean deep night sky shadows, crisp jersey fabric weave, subtle floodlight rim separation on shoulders, "
            "dehazed clarity, sharp acrylic backboard reflections, authentic outdoor court bounce and net swish audio."
        ),
    },
    "sony_fx3_50mm_night": {
        "id": "sony_fx3_50mm_night",
        "label": "Sony FX3 50mm 场边电影虚化光学",
        "prompt": (
            "Shot on Sony FX3 50mm f/1.4 GM: natural shallow depth of field softly defocusing the distant chain-link fence and foliage while keeping the player, "
            "ball, and hoop rim razor sharp, balanced floodlight night contrast, realistic sneaker squeak and net swish."
        ),
    },
    "sony_fx3_85mm_shallow_dof": {
        "id": "sony_fx3_85mm_shallow_dof",
        "label": "Sony FX3 85mm 长焦强景深特写光学",
        "prompt": (
            "Shot on Sony FX3 85mm f/1.4 GM telephoto lens: rich background bokeh separating the athlete sharply from night trees and fence, "
            "crisp skin, jersey, and wrist-joint definition, realistic outdoor ambient sound."
        ),
    },
}

CONDITIONING_TOPOLOGIES: Dict[str, Dict[str, Any]] = {
    "ref_v2v_free_camera": {
        "id": "ref_v2v_free_camera",
        "label": "T3 · 自由机位双参考 (<Video 1> + <Picture 1>，去 kf0)",
        "summary": "V5 主力模式：移除 frame_index=0 像素坐标锁帧，以 <Video 1> 锁真实动作、以 <Picture 1> 锁夜场布局/外观，允许机位与镜头自由重构。",
        "uses_video_ref": True,
        "uses_image_ref": True,
        "uses_kf0": False,
        "uses_kf_last": False,
        "replaces_kf0_with_reangled": False,
    },
    "ref_v2v_free_camera_video_only": {
        "id": "ref_v2v_free_camera_video_only",
        "label": "T3b · 强机位变化纯视频参考 (<Video 1> only)",
        "summary": "强机位解耦模式：仅注入 <Video 1> 参考流与自然风格约束词，彻底消除原宽景图片构图拉力，适合需要大角度换机位的镜头。",
        "uses_video_ref": True,
        "uses_image_ref": False,
        "uses_kf0": False,
        "uses_kf_last": False,
        "replaces_kf0_with_reangled": False,
    },
    "ref_v2v_reangled_kf0": {
        "id": "ref_v2v_reangled_kf0",
        "label": "T4 · 新机位锚定 (<Video 1> + 同场新机位首帧 kf0)",
        "summary": "确定性新视角模式：结合 <Video 1> 动作参考与同场地重构的新机位首帧 keyframe[0]（禁止传 -1）。",
        "uses_video_ref": True,
        "uses_image_ref": True,
        "uses_kf0": True,
        "uses_kf_last": False,
        "replaces_kf0_with_reangled": True,
    },
    "ref_v2v_locked_wide": {
        "id": "ref_v2v_locked_wide",
        "label": "T2 · 原机位像素级锁定 (<Video 1> + 原宽景 kf0 · V4基线)",
        "summary": "V4 静态三脚架基线：同时注入原宽景 kf0，机位极难变化，仅用于严格保机位对照归因。",
        "uses_video_ref": True,
        "uses_image_ref": True,
        "uses_kf0": True,
        "uses_kf_last": False,
        "replaces_kf0_with_reangled": False,
    },
}

# ==============================================================================
# Deterministic Compiler
# ==============================================================================


def compile_h3_request(
    shot_cfg: Dict[str, Any],
    *,
    remote_dir: str = DEFAULT_REMOTE_INPUT_DIR,
) -> Dict[str, Any]:
    """Deterministically compile structured 6-layer slots into an exact MiniMax-H3 prompt & /v1/videos payload."""
    topo_id = shot_cfg.get("conditioning_topology", "ref_v2v_free_camera")
    topo = CONDITIONING_TOPOLOGIES[topo_id]
    angle = CAMERA_ANGLES[shot_cfg["camera_angle"]]
    motion = CAMERA_MOTIONS[shot_cfg["camera_motion"]]
    lens = LENS_GRADES[shot_cfg["lens_grade"]]
    ball = BALL_PHYSICS_PRESETS[shot_cfg.get("ball_physics", "single_ball_natural_release")]

    ref_mode_note = (
        "Use <Video 1> as the strict ground-truth source for athlete motion trajectory, footwork timing, "
        "outdoor court architecture, and basketball outcome, and use <Picture 1> strictly for athlete appearance "
        "and outdoor night-court texture fidelity (do NOT copy <Picture 1>'s static wide tripod framing)."
        if topo["uses_image_ref"] and not topo["uses_kf0"]
        else (
            "Follow <Video 1> strictly for the athlete's real physical motion, timing, outdoor night community court layout, "
            "blue t-shirt/black shorts appearance, and ball outcome, while freely applying the new camera placement and lens motion."
            if not topo["uses_image_ref"]
            else "Bind athlete motion strictly to <Video 1> and initial framing/style to <Picture 1>."
        )
    )

    prompt_parts: List[str] = [
        f"[Mode] {ref_mode_note}",
        f"[Camera Placement] {angle['prompt']}",
        f"[Camera Movement] {motion['prompt']}",
        f"[Motion Lock] {INVARIANT_LOCKS['motion_lock']['prompt']}",
        f"[Identity & Court Layout] {INVARIANT_LOCKS['athlete_identity']['prompt']} {INVARIANT_LOCKS['scene_layout']['prompt']}",
        f"[Ball Physics] {ball['prompt']}",
        f"[Optics & Audio] {lens['prompt']}",
        (
            "[Strict Prohibitions] "
            f"{INVARIANT_LOCKS['scene_layout']['forbid']} "
            f"{INVARIANT_LOCKS['motion_lock']['forbid']} "
            f"{ball['forbid']} Zero overlaid UI text or watermarks."
        ),
    ]
    extra_beat = str(shot_cfg.get("action_beat_note") or "").strip()
    if extra_beat:
        prompt_parts.insert(3, f"[Action Beat] {extra_beat}")

    prompt = " ".join(prompt_parts)

    def _uri(fname: str) -> str:
        return f"file://{remote_dir.rstrip('/')}/{fname}"

    conditions: List[Dict[str, Any]] = []
    if topo["uses_video_ref"]:
        conditions.append({"type": "video", "uri": _uri(shot_cfg["src_video"]), "role": "reference"})
    if topo["uses_image_ref"]:
        img_name = shot_cfg.get("reangled_image") if topo.get("replaces_kf0_with_reangled") else shot_cfg["ref_image"]
        conditions.append({"type": "image", "uri": _uri(img_name), "role": "reference"})
    if topo["uses_kf0"]:
        kf_name = shot_cfg.get("reangled_image") if topo.get("replaces_kf0_with_reangled") else shot_cfg["ref_image"]
        conditions.append({"type": "image", "uri": _uri(kf_name), "role": "keyframe", "frame_index": 0})

    seconds = int(shot_cfg.get("seconds", 4))
    payload = {
        "model": DEFAULT_MODEL,
        "prompt": prompt,
        "seconds": seconds,
        "task": "ref2va",
        "conditions": conditions,
        "target": {
            "short_edge": int(shot_cfg.get("short_edge", 768)),
            "aspect_ratio": str(shot_cfg.get("aspect_ratio", "16:9")),
            "duration_seconds": float(seconds),
        },
        "num_outputs_per_prompt": 1,
        "num_inference_steps": int(shot_cfg.get("num_inference_steps", 24)),
        "flow_shift": float(shot_cfg.get("flow_shift", 12.0)),
        "audio_flow_shift": float(shot_cfg.get("audio_flow_shift", 3.0)),
        "seed": int(shot_cfg.get("seed", 5101)),
    }

    return {
        "shot_id": shot_cfg.get("id", "custom"),
        "topology": copy.deepcopy(topo),
        "selected_slots": {
            "conditioning_topology": topo_id,
            "camera_angle": shot_cfg["camera_angle"],
            "camera_motion": shot_cfg["camera_motion"],
            "lens_grade": shot_cfg["lens_grade"],
            "ball_physics": shot_cfg.get("ball_physics", "single_ball_natural_release"),
        },
        "payload": payload,
    }


# ==============================================================================
# Layer 5: 6-Layer Causal Attribution Matrix (Evidence-Backed from V1–V5)
# ==============================================================================

ATTRIBUTION_MATRIX: List[Dict[str, Any]] = [
    {
        "symptom_id": "camera_stuck_wide",
        "symptom": "机位与视角几乎没有变化（仍像原片固定宽景三脚架）",
        "root_layer": "Layer 1 · 条件拓扑过约束 (Conditioning Topology)",
        "mechanism": (
            "同时注入原宽景 keyframe[frame_index=0] 与强构图约束的 <Picture 1> 时，"
            "第 0 帧隐空间像素被原广角彻底锁死，导致 Camera Angle/Motion 提示词无法撬动视角变换。"
        ),
        "evidence": "V4 全量开启 kf0 后 5/6 条镜头保持原机位；去掉 kf0 改为 T3 (ref_v2v_free_camera) 或 T3b (video-only) 可直接解耦机位。",
        "single_var_fix": [
            "第 1 步：单变量将 conditioning_topology 从 ref_v2v_locked_wide 切换为 ref_v2v_free_camera（移除 frame_index=0）。",
            "第 2 步：若仍被 <Picture 1> 拉回宽景，再切换为 ref_v2v_free_camera_video_only 或启用新视角首帧 T4 (reangled_kf0)。",
        ],
        "recommended_slot": {"conditioning_topology": "ref_v2v_free_camera"},
    },
    {
        "symptom_id": "backward_drift_or_pose_warp",
        "symptom": "人物整体动作跑偏（如垂直跳投出现不真实向后漂移/跨步）",
        "root_layer": "Layer 1 条件缺失 + Layer 4 诊断标签误导 (FL2VA 静态补间 / 标签漂移)",
        "mechanism": (
            "未使用 <Video 1> 连续动作条件、仅靠双静态关键帧时，扩散模型自行捏造过渡轨迹；"
            "叠加错误文字暗示（如误写 fadeaway/后仰）会直接引导人物向后移动。"
        ),
        "evidence": "V3 coach_03 未使用 <Video 1> 且含“后仰”误判导致人物向后移动；V4 改为 <Video 1> V2V 并如实标注垂直起跳后向后漂移彻底归零。",
        "single_var_fix": [
            "第 1 步：强制使用含 <Video 1> 的拓扑（T3/T3b），严禁静态双图 FL2VA。",
            "第 2 步：先抽帧核实原片真实姿态，剔除一切与原片相悖的动作动词（如删除 fadeaway/step-back）。",
        ],
        "recommended_slot": {"conditioning_topology": "ref_v2v_free_camera", "motion_lock": "strict_upright_v2v"},
    },
    {
        "symptom_id": "ball_missed_or_duplicated",
        "symptom": "篮球轨迹不对（双球、球弹回手中、未空心入网）",
        "root_layer": "Layer 0 数据筛选 + Layer 1 冲突尾帧 (Dirty Cut / frame_index=-1 冲突)",
        "mechanism": (
            "若源片段本身在结尾打铁或存在剪辑跳切（如原片 47.85s、104.65s），或将 frame_index=-1 锁在出手早期帧，"
            "扩散模型会在“延续飞行入网”与“回退手里”之间撕裂生成双球或错球。"
        ),
        "evidence": "V3 hl_01/03 缺 <Video 1> 导致回手；V4 以 8fps 篮筐特写筛选真进无跳切片段并禁设 frame_index=-1 后，3/3 全部单球空心刷网。",
        "single_var_fix": [
            "第 1 步：用 6–8fps 篮筐裁剪核验原片必须真进且无结尾跳切。",
            "第 2 步：禁止任何 -1 尾帧锁；选用 single_ball_pure_swish 槽位或换 seed 重试 1 次。",
        ],
        "recommended_slot": {"ball_physics": "single_ball_pure_swish"},
    },
    {
        "symptom_id": "scene_hallucination_arena",
        "symptom": "场景不够真实（误变为室内商业 NBA 球馆、木地板、虚构观众）",
        "root_layer": "Layer 4 正反向风格语义污染 (Preset Style Leakage)",
        "mechanism": (
            "提示词或参考图引入 arena / stadium / packed crowd / glossy hardwood 等商业赛馆词汇，"
            "权重盖过户外球场先验导致背景彻底替换。"
        ),
        "evidence": "V2 出现商业木地板赛馆；V3–V5 锁定 Sony FX3 光学词 + 显式户外元素枚举与 scene_layout 负向禁令后 100% 保持社区夜场。",
        "single_var_fix": [
            "保持 lens_grade 为 sony_fx3_* 系列光学描述，严禁引入 stadium/arena/crowd 词，同时保留 scene_layout 显式场景词与负向禁用词。",
        ],
        "recommended_slot": {"lens_grade": "sony_fx3_24mm_low_hero"},
    },
    {
        "symptom_id": "closeup_card_overlap_or_text_garble",
        "symptom": "3 秒特写中文文字模糊/乱码，或遮挡运动员关键肢体",
        "root_layer": "Layer 5 确定性后处理合成与构图安全区 (Compositor & Safe Zone)",
        "mechanism": (
            "让扩散模型直接在视频里生成中文必然产生乱码；且若特写把人物居中放置，右侧分析卡片会盖住投篮手或膝踝。"
        ),
        "evidence": "V4/V5 采用“图内零文字 + 人物左置 x≈0.30 + 右侧 PIL Hiragino Sans GB 玻璃卡片 x=0.565..0.968 + 精确 72 帧 3.00s 定格”方案，100% 清晰无遮挡。",
        "single_var_fix": [
            "调参仅需修改 COACH_SPECS 中的 crop_norm（保证 place_left_x ≈ 0.30）或 ar_spec 关节坐标，无需重跑任何 H3 GPU 任务。",
        ],
        "recommended_slot": {"render_mode": "pil_overlay_left_safe_zone"},
    },
    {
        "symptom_id": "before_after_desync_or_playback_fail",
        "symptom": "原片与 AI 对比不同步，或前端刷新仍播旧视频",
        "root_layer": "Layer 5 帧计数对齐与浏览器缓存 (Temporal Sync & Cache-Busting)",
        "mechanism": (
            "H3 对 seconds=4/5 会生成 4.46s/5.17s 轻微拉长时长，若原片不按实测 [n1, 72, n3] 帧数重映射会导致左右起跳与定格错拍；"
            "静态 MP4 URL 无版本号会被浏览器强缓存。"
        ),
        "evidence": "V4 为 coach_03 分离 t_apex_base 与 t_apex_src 帧映射，并在 /api/h3-v3-demo 自动注入 ?v=<mtime>，浏览器实测毫秒同步。",
        "single_var_fix": [
            "校验 _render_sync_source_clip 的 [n1, n_hold, n3] 对齐日志，并确认 /api/h3-v3-demo 返回带 ?v=<mtime> 最新 URL。",
        ],
        "recommended_slot": {"sync_mode": "frame_locked_mtime_busted"},
    },
]


def diagnose_symptom(symptom_id: str) -> Dict[str, Any]:
    """Return the matching causal attribution entry by symptom_id (or all entries if 'all')."""
    if symptom_id == "all":
        return {"entries": ATTRIBUTION_MATRIX}
    for row in ATTRIBUTION_MATRIX:
        if row["symptom_id"] == symptom_id:
            return row
    raise KeyError(f"Unknown symptom_id: {symptom_id}")


def export_director_catalog() -> Dict[str, Any]:
    """Export all orthogonal slot definitions and attribution rules for API / Web Studio."""
    return {
        "invariant_locks": INVARIANT_LOCKS,
        "ball_physics_presets": BALL_PHYSICS_PRESETS,
        "camera_angles": CAMERA_ANGLES,
        "camera_motions": CAMERA_MOTIONS,
        "lens_grades": LENS_GRADES,
        "conditioning_topologies": CONDITIONING_TOPOLOGIES,
        "attribution_matrix": ATTRIBUTION_MATRIX,
    }
