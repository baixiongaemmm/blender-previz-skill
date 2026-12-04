---
name: blender-previz
description: >-
  Blender 白模预演（Previz）、空间调度与实拍 1:1 三维重建总控技能（融合 film-director-skill-plugin、实拍转十块人偶客户统一制作标准 live-action-block-previs，以及纯数学相机反求与 BVHTree 零穿模流水线）。
  用于在 Blender 中按真实尺寸搭场地、追加标准十块人偶、按语义配色、数学反求原片机位与轨迹、排时间线，出平面图/分镜静帧/上下无缝对比与可编辑整片工程。
  当用户需要做分镜白模、实拍转三维预演、机位调度、局部返修、空间阻挡（blocking）或结合 Blender MCP 进行镜头设计与预演渲染时使用。
---

# blender-previz

本技能整合了三大模块：**原始导演级四步预演框架**（`film-director-skill-plugin`）、**实拍转十块人偶客户统一制作标准**（`live-action-block-previs`）以及**1:1 像素级数学反求与防幻觉工程流水线**。

> **核心执行铁律（必守）**：
> 1. **默认优先调用高精度 3D 动捕**：凡是复刻实拍参考视频，完成精确切镜检测（像素绝对差尖峰 + 人工抽帧复核）后，**默认按分镜优先调用本地高精度 3D 全身动捕管线（GVHMR + YOLOv8 + ViTPose-H + HMR2，见 [scripts/run_gvhmr_extract.py](./scripts/run_gvhmr_extract.py)）** 提取逐帧 22 关节 3D 旋转与相机内参，严禁凭空手编大段复杂动作关键帧；随后对重遮挡区间做单帧噪声滤除，并用共轭肘部校正 + yaw 解缠绕 + 四元数连续化重定向至十块人偶。
> 2. **先定机位与验场，再摆人（Stage-0 纯建筑前置门禁）**：先从原片反求真实相机参数（焦距、高度、俯仰、逐帧轨道/旋转），用全景量尺（[scripts/build_street_panorama.py](./scripts/build_street_panorama.py)）或射线反投 + 参数化建筑组件库（[scripts/arch_prefabs.py](./scripts/arch_prefabs.py)）搭好场景；**放人物前必须先出首/中/转场/尾纯建筑 50% 叠图核验**，确认门窗、光源边界、立柱零渗光、首尾无穿帮后再摆人与对动作。
> 3. **可编辑三维优先**：必须交付可编辑 Blender 场景、标准十块人偶关节与真实动作数据，禁止用生成式视频或 2D 贴纸替代。
> 4. **量化与视觉双门禁 + `.blend` 专业工程化去脚本感规范**：渲染后必须经 **50% 半透明叠图 / 上下对照图（含关键过渡段逐单帧/奇数帧检查）+ `BVHTree` 零穿模体检（必须纳入动态交互道具网格）**，局部返修使用 `ONLY_SHOTS` / `PATCH_RANGE` 隔离；最终 `.blend` 工程必须满足 **五项专业工程检查**：① 规范集合分组与语义命名（零 `Cube.001`）；② 保留非破坏性 `BEVEL` 等修改器栈；③ 材质采用 `AO + Noise Roughness` 轻量节点树（告别纯色平涂空节点）；④ 动画曲线经 `simplify_fcurves_to_bezier()` 抽稀为稀疏 `BEZIER` 缓动曲线（告别全帧密点烘焙）；⑤ 清空 `bpy.data.texts`（零残留生成脚本）与 `MovieClip` 并重新打开复检。

请先阅读完整指南 [GUIDE.md](./GUIDE.md)，并按任务类型查阅以下子目录（所有路径相对于本技能目录）：

## 一、白模交付标准与客户规范（最新版本优先）
- **最新白模交付标准（附件二：4K / ≥18Mbps / 音频 16或32-bit 禁24-bit / L2&L3分级 / 十色语义表 / 命名与清单）**：[refs/delivery-standard-annex2.md](./refs/delivery-standard-annex2.md)
- **实拍转十块人偶标准总览**：[refs/live-action-standard/overview.md](./refs/live-action-standard/overview.md)
- **核心规范文档**：
  - 制作标准与可见错误判定：[refs/live-action-standard/standards.md](./refs/live-action-standard/standards.md)
  - 十块人偶 V5 比例与语义色板：[refs/live-action-standard/model-and-palette.md](./refs/live-action-standard/model-and-palette.md)
  - 6 步标准制作流程：[refs/live-action-standard/workflow.md](./refs/live-action-standard/workflow.md)
  - 局部返修红线与常见失败案例：[refs/live-action-standard/revisions.md](./refs/live-action-standard/revisions.md)
  - 验收、重开检查与交付清单：[refs/live-action-standard/acceptance-and-delivery.md](./refs/live-action-standard/acceptance-and-delivery.md)
  - 历史需求演变与决策追溯：[refs/live-action-standard/conversation-decisions.md](./refs/live-action-standard/conversation-decisions.md)
- **标准资产与重建脚本**：
  - 已批准十块人偶模板：`assets/live-action-standard/approved-ten-part-mannequin.blend`（集合 `APPROVED_TEN_PART`，`+Z` 向上、`-Y` 朝前）
  - 比例与语义色 JSON：`assets/live-action-standard/model-profile.json` / `assets/live-action-standard/semantic-palette.json` / `assets/live-action-standard/client-palette.jpg`
  - 独立人偶生成脚本：[scripts/create_mannequin.py](./scripts/create_mannequin.py)

## 二、1:1 像素级重建架构与实战避坑手册
- **1:1 像素级三维重建与防幻觉工程流水线**（管线解耦 / 视觉预处理 / `Code→Render→Inspect` 闭环 / 程序化资产库 / 四模块防幻觉代码规范 / 纯数学单应相机反求 / `BVHTree` / 50% 叠图）：[refs/exact-1to1-reconstruction-pipeline.md](./refs/exact-1to1-reconstruction-pipeline.md)
- **全流程实战避坑与优化手册**（3D 动捕 / 骨骼轴向 / 手臂半厚防穿桌 / 门洞挖空防闪烁 / 手门联动 / 整片合并 / Blender 5.3 兼容）：[refs/production-pitfalls-and-fixes.md](./refs/production-pitfalls-and-fixes.md)
- **实测工程脚本**：
  - 高精度 3D 全身动捕默认入口（GVHMR + ViTPose-H + HMR2）：[scripts/run_gvhmr_extract.py](./scripts/run_gvhmr_extract.py)
  - 纯数学多视图相机与人物 3D 轨迹反求：[scripts/solve_cam_homography.py](./scripts/solve_cam_homography.py)
  - 横移立面全景拼接与米制量尺：[scripts/build_street_panorama.py](./scripts/build_street_panorama.py)
  - 参数化建筑组件积木库（防闪烁挖空墙 / 凹进门 / 硬边界橱窗 / `scene_layout.json`）：[scripts/arch_prefabs.py](./scripts/arch_prefabs.py)
  - Blender `BVHTree` 零穿模与接地自动体检：[scripts/bvh_collision_audit.py](./scripts/bvh_collision_audit.py)

## 三、导演级四步白模预演框架与通用资产
- **四步工作流**：
  1. 搭（按真实尺寸搭场地、摆人偶、架机位、排时间线）：[stages/1-build/overview.md](./stages/1-build/overview.md)
  2. 看和算（平面图、每镜静帧、站位描述与空间核验）：[stages/2-look/overview.md](./stages/2-look/overview.md)
  3. 喂（白模转写实关键帧与参考视频喂法）：[stages/3-feed/overview.md](./stages/3-feed/overview.md)
  4. 查（切点、站位、白模痕迹与合理性复核）：[stages/4-check/overview.md](./stages/4-check/overview.md)
- **通用工具脚本**：[scripts/overview.md](./scripts/overview.md)
- **参考资料与模型特性**：[refs/overview.md](./refs/overview.md)
- **实拍范例**：[examples/overview.md](./examples/overview.md)
- **内置免费 3D 家具资产**：[assets/overview.md](./assets/overview.md)
