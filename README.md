# AI 运动视频教练 · 视觉重构与科幻 HUD 指导 Demo

本项目以**关键帧图像演示 + 动态视频案例 + 可运行 Web 工作台**的形式，完整验证「**运动原片 → 人物与动作锁定美图重构 → 科幻全息教练指导特效 → 导出给下游视频生成模型**」的四段式工作流。

## 演示视频与效果案例

### 1. 动态成片演示（自动播放 GIF + 高清 MP4）

| 户外夜场保姿 + 0.25x 慢镜中文全息 HUD 指导 | 暗场聚光赛馆重构 + 科幻弹道全息特效 |
| :---: | :---: |
| ![AI 教练慢镜全息 HUD 指导](assets/demos/demo_coach_hud.gif) | ![暗场聚光赛馆科幻全息特效](assets/demos/demo_stadium_scifi.gif) |
| 锁定真实户外夜场与人物动作，在出手最高点切入慢镜量角器（肘夹角 `108° → 90°`、仰角 `46° → 52°`）与中文纠错卡片<br/>📥 [高清 MP4 播放 / 下载 (`demo_coach_hud.mp4`, 1.0 MB)](assets/demos/demo_coach_hud.mp4) | 将普通球场一键升级为暗场聚光赛馆，叠加全息骨骼靶标与最优抛物线弹道对比（仰角 `47° → 56°`, `ARC +9°`）<br/>📥 [高清 MP4 播放 / 下载 (`demo_stadium_scifi.mp4`, 338 KB)](assets/demos/demo_stadium_scifi.mp4) |

### 2. 三阶段保姿重构与 HUD 演进（Stage 1 → Stage 2 → Stage 3）

| Stage 1 · 手机原片帧 | Stage 2 · 保姿美图重构 | Stage 3 · 科幻全息 HUD 指导 |
| :---: | :---: | :---: |
| ![Stage 1 手机原片帧](assets/showcase/stage1_original.png) | ![Stage 2 保姿美图重构](assets/showcase/stage2_reconstructed.png) | ![Stage 3 科幻全息 HUD 指导](assets/showcase/stage3_scifi_coach.png) |
| 保留真实运动上下文与原始生物力学姿态锚点（五官、球衣、关节点） | 人物与骨骼姿态 1:1 严格锁定，将普通球馆升级为耐克商业级暗场聚光赛馆 | 叠加能量骨骼、异常角度量角器（`108° → 90°`）与最优出手抛物线轨迹 |

### 3. Web Studio 交互工作台实拍界面

**效果演示（Before / After 分屏滑块对比）** — 支持自由切换 Stage 1 / Stage 2 / Stage 3+ 矢量中文 HUD 图层并左右拖动实时核验姿态对齐度：

![Web Studio 3阶段对比界面](assets/demos/web_showcase_ui.png)

**互动工作台（上传抽帧 + 可拖拽骨骼 HUD + 生物力学评分）** — 支持本地视频自动抽帧、VLM 动作诊断评分、多种风格化保姿重构与一键导出 PNG / Video Gen Prompt JSON：

![Web Studio 互动工作台界面](assets/demos/web_studio_ui.png)

## 核心架构

```text
用户运动视频 / 截图
   │
   ├─► 1. 关键帧抽取（ffmpeg / 浏览器抽帧）
   │      定位发力峰值或动作易错帧（如跳投最高点）
   │
   ├─► 2. VLM 生物力学诊断（/api/analyze）
   │      输出：关节点归一化坐标、异常角度（如肘角 108°→90°）、中文纠正指令、视频生成 Prompt
   │
   ├─► 3. 保姿美图重构（/api/reconstruct）
   │      严格锁定五官、球衣与骨骼姿态不变，将普通场景升级为耐克商业级暗场聚光赛馆
   │
   ├─► 4. 科幻全息 HUD 指导（AI 生图特效 + Canvas 实时矢量标注）
   │      支持全息骨骼线、异常角度量角器、抛物线轨迹对比，支持画布上直接拖拽关节点校准
   │
   └─► 5. 导出给下游视频生成（可灵 / 即梦 / Seedance / Wan / Runway）
          一键导出「纯净美图帧」「科幻指导帧」与「连续镜头 Prompt JSON」
```

## 快速运行

在项目根目录运行：

```bash
python3 backend/app.py
```

启动后在浏览器打开：`http://127.0.0.1:8765`

## 接入真实多模态大模型（可选）

未配置 API Key 时，系统默认使用**本地演示模式**（内置篮球跳投 VLM 诊断模板 + Pillow 电影级保姿光影引擎）。  
如需对任意自定义运动视频/照片进行真实大模型分析与生图重绘，可在页面右上角点击 **API 设置**，填写：

- `Base URL`（支持 OpenAI 官方或自定义 OpenAI 兼容网关地址）
- `API Key`
- `Vision Model`（如 `gpt-4o` / `gemini-2.5-pro`）
- `Image Edit Model`（如 `gpt-image-1`）

## 下游视频生成建议流程（Video Gen Handoff）

1. **首尾帧衔接（I2V / Keyframe-to-Keyframe）**：
   - 导出工作台中的 **「纯净美图帧 (PNG)」** 作为动作起始/高潮帧，**「科幻指导帧 (PNG)」** 作为定格指导帧，配合复制的 `video_gen_prompt` 喂给可灵 / 即梦 / Seedance，即可稳定生成「普通运球起跳 → 赛场变身 → 慢动作定格弹出科幻指导线」的完整成片。
2. **动作零漂移控制**：
   - 将 VLM 输出的 `joints` 骨骼点进一步接给 ControlNet / OpenPose / DWPose 或视频编辑模型的 Pose 引导分支，可保证整段视频人物动作与指导线严丝合缝。

## 远端视频生成配置（MiniMax-H3 可选）

如需调用远端 GPU 节点的视频生成流水线脚本（`backend/run_minimax_h3.py`），通过环境变量指定 SSH 主机与端口，无需硬编码服务器地址：

```bash
export H3_SSH_HOST=your-gpu-server
python3 backend/run_minimax_h3.py --help
```

## 开源许可

本项目代码采用 [MIT License](./LICENSE) 开源。
