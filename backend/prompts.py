"""Prompt templates, style presets, and default demo biomechanics data."""

from typing import Any, Dict

BIOMECHANICS_ANALYSIS_PROMPT = """你是一位精通运动生物力学与AI视觉重构的顶级职业运动教练。
请分析用户提供的运动关键帧图片，输出严格的 JSON（不要包含 markdown 代码块以外的多余解释），字段结构如下：
{
  "sport": "运动项目中文名，如 篮球跳投",
  "phase": "动作阶段，如 起跳最高点 / 出手瞬间",
  "score": 82,
  "summary": "一句话专业动作总评（25字以内）",
  "joints": {
    "head": {"x": 0.39, "y": 0.24},
    "shoulder": {"x": 0.40, "y": 0.31},
    "elbow": {"x": 0.46, "y": 0.26},
    "wrist": {"x": 0.45, "y": 0.16},
    "ball": {"x": 0.44, "y": 0.11},
    "hip": {"x": 0.39, "y": 0.53},
    "knee": {"x": 0.39, "y": 0.69},
    "ankle": {"x": 0.38, "y": 0.84}
  },
  "angles": [
    {
      "id": "elbow_angle",
      "name": "投篮手肘夹角",
      "joint": "elbow",
      "current_deg": 108,
      "target_deg": 90,
      "status": "warn",
      "short_label": "108° → 90°"
    },
    {
      "id": "knee_drive",
      "name": "起跳垂直对齐度",
      "joint": "knee",
      "current_deg": 172,
      "target_deg": 175,
      "status": "ok",
      "short_label": "CORE 94%"
    }
  ],
  "callouts": [
    {
      "id": "elbow_fix",
      "anchor_joint": "elbow",
      "status": "warn",
      "title": "大臂外展角度偏大",
      "metric": "108° → 90°",
      "detail": "起跳最高点肘关节略微外撇，导致发力链分散，建议内收至 90° 黄金直角。",
      "cue": "肘尖朝向篮筐，手腕正下压拨球",
      "box_pos": {"x": 0.62, "y": 0.52}
    },
    {
      "id": "release_arc",
      "anchor_joint": "ball",
      "status": "ok",
      "title": "出手弧度与核心姿态",
      "metric": "弧度 +6° | 核心 94%",
      "detail": "躯干垂直腾空稳定，若将出手仰角微调 +6°，空心入网容错率可提升约 14%。",
      "cue": "最高点滞空柔和推射，保持指尖跟随",
      "box_pos": {"x": 0.62, "y": 0.24}
    }
  ],
  "trajectory": {
    "current_pts": [
      {"x": 0.443, "y": 0.109},
      {"x": 0.68, "y": 0.08},
      {"x": 0.94, "y": 0.42}
    ],
    "optimal_pts": [
      {"x": 0.443, "y": 0.109},
      {"x": 0.69, "y": -0.02},
      {"x": 0.96, "y": 0.40}
    ]
  },
  "restyle_prompt": "用于图像编辑模型（保姿重构）的英文提示词，强调严格保留人物外貌、服饰与全身骨骼姿态不变，仅升级环境为电影级运动赛场与光影。",
  "video_gen_prompt": "用于下游 I2V/V2V 视频生成模型（如可灵/即梦/Runway）的提示词，描述从原动作进入慢动作定格、光影氛围升级及全息指导特效浮现的连续镜头。"
}

要求：
1. joints 坐标必须是归一化 [0, 1] 浮点坐标，尽可能贴合画面中运动员的实际关键关节点。
2. 必须精准指出至少 1 个需要教练指导纠正的动作问题（status 为 "warn"）和 1 个动作优势/优化建议。
3. 只返回合法 JSON。
"""

STYLE_PRESETS: Dict[str, Dict[str, str]] = {
    "nike_dramatic": {
        "id": "nike_dramatic",
        "name": "耐克商业大片",
        "tag": "顶光聚光 + 暗场赛馆",
        "description": "保留人物五官、球衣与动作 100% 不变，将普通场馆替换为暗调冠军赛馆与体积聚光灯。",
        "prompt": (
            "Edit this sports frame while STRICTLY preserving the exact person, face, hairstyle, "
            "clothing, body posture, limb angles, and object position without changing biomechanics. "
            "Transform the mundane background into a moody dark championship arena: volumetric overhead "
            "spotlight beams, crisp cyan and warm amber-gold rim lighting along the athlete's silhouette, "
            "floating illuminated dust particles, dark polished floor reflections, shallow depth of field."
        ),
    },
    "cyber_arena": {
        "id": "cyber_arena",
        "name": "赛博机甲球馆",
        "tag": "青橙霓虹 + 科技网格",
        "description": "保持主体与动作完全锁定，背景重构为带有高能青蓝光束与地面全息网格的未来科技球场。",
        "prompt": (
            "Edit this sports photo while keeping the athlete's identity, outfit, and exact pose 100% unchanged. "
            "Replace the environment with a sleek futuristic cyberpunk indoor sports arena featuring deep obsidian "
            "architecture, glowing cyan (#00F0FF) floor court lines, volumetric light shafts, subtle holographic "
            "stadium rings in bokeh background, and crisp high-contrast rim lighting."
        ),
    },
    "neon_court": {
        "id": "neon_court",
        "name": "街头黑金夜场",
        "tag": "雨夜反光 + 电影胶片",
        "description": "保留人物动作零漂移，将环境转为带有湿地反光与黑金冷暖对撞光效的电影感夜场。",
        "prompt": (
            "Edit this photo while strictly keeping the athlete's exact pose, face, and outfit identical. "
            "Reconstruct the setting into an atmospheric cinematic night streetball court with dark wet asphalt "
            "reflections, dramatic warm tungsten streetlamp backlight and cool teal fill light, high-end "
            "anamorphic film color grading, sharp focus on the athlete."
        ),
    },
}

DEMO_ANALYSIS_DATA: Dict[str, Any] = {
    "sport": "篮球跳投（急停中投）",
    "phase": "起跳最高点 · 出手前夕",
    "score": 83,
    "summary": "腾空姿态与下肢垂直发力极佳，但投篮手肘略外撇（108°），微调收肘可显著提升出手稳定性。",
    "joints": {
        "head": {"x": 0.388, "y": 0.235},
        "shoulder": {"x": 0.398, "y": 0.313},
        "elbow": {"x": 0.459, "y": 0.262},
        "wrist": {"x": 0.453, "y": 0.161},
        "ball": {"x": 0.443, "y": 0.109},
        "hip": {"x": 0.387, "y": 0.530},
        "knee": {"x": 0.391, "y": 0.692},
        "ankle": {"x": 0.377, "y": 0.840},
    },
    "angles": [
        {
            "id": "elbow_angle",
            "name": "投篮手肘夹角",
            "joint": "elbow",
            "current_deg": 108,
            "target_deg": 90,
            "status": "warn",
            "short_label": "108° → 90°",
        },
        {
            "id": "core_alignment",
            "name": "核心垂直稳定度",
            "joint": "hip",
            "current_deg": 176,
            "target_deg": 180,
            "status": "ok",
            "short_label": "CORE 94%",
        },
    ],
    "callouts": [
        {
            "id": "elbow_fix",
            "anchor_joint": "elbow",
            "status": "warn",
            "title": "大臂外展 · 手肘夹角偏大",
            "metric": "ELBOW: 108° → 90°",
            "detail": "起跳最高点右肘呈 108° 略微外张，导致力线偏离篮筐平面；内收至 90° 黄金直角可减少左右偏差。",
            "cue": "教练指令：大臂贴近躯干中线，小臂垂直上举，肘尖正对篮筐",
            "box_pos": {"x": 0.615, "y": 0.535},
        },
        {
            "id": "release_arc",
            "anchor_joint": "ball",
            "status": "ok",
            "title": "弹道仰角与滞空核心",
            "metric": "RELEASE: +6°  |  CORE: 94%",
            "detail": "空中躯干垂直度保持极稳（94%）；当前出手初角偏平，将最高点出手弧度抬高 +6° 可获得更佳入筐落角。",
            "cue": "教练指令：最高点柔和拨腕（Follow-through），压腕指向篮筐后沿",
            "box_pos": {"x": 0.615, "y": 0.245},
        },
    ],
    "trajectory": {
        "current_pts": [
            {"x": 0.443, "y": 0.109},
            {"x": 0.680, "y": 0.125},
            {"x": 0.945, "y": 0.520},
        ],
        "optimal_pts": [
            {"x": 0.443, "y": 0.109},
            {"x": 0.690, "y": 0.015},
            {"x": 0.960, "y": 0.495},
        ],
    },
    "restyle_prompt": STYLE_PRESETS["nike_dramatic"]["prompt"],
    "video_gen_prompt": (
        "Cinematic sports commercial slow-motion sequence (120fps to 24fps bullet-time freeze). "
        "Keep the exact East Asian basketball player (#7 white-navy jersey) and his exact jump-shot "
        "biomechanics unchanged from the reference keyframe. Smoothly transition from a candid gym jump "
        "into a dramatic dark championship arena with volumetric overhead spotlight beams, cyan and gold "
        "rim lighting. As the athlete reaches peak apex, time slows down 0.25x and glowing holographic "
        "cyan skeletal lines, an amber elbow angle protractor (108° -> 90°), and a dotted optimal shot "
        "trajectory illuminate cleanly around him without covering his face. Camera performs a subtle "
        "5-degree orbital push-in, then resumes normal speed as he releases the ball."
    ),
}
