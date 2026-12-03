# blender-previz-skill

Blender 白模预演（Previz）、空间调度与**实拍 1:1 三维重建** Agent Skill。

本仓库在 `memoryoffish/film-director-skill-plugin` 的 `blender-previz` 子技能基础上，完整融合了：
1. **实拍转十块人偶客户统一制作标准（`live-action-block-previs`）**：包含 V5 已批准十块人偶 `.blend` 模板、精确语义色卡、6 篇制作/返修/验收规范及参考图。
2. **1:1 像素级三维重建与防幻觉工程流水线**：包含 5 大解耦架构、纯数学 SIFT 单应相机反求、`BVHTree` 零穿模体检、50% 半透明叠图量化门禁与 `ONLY_SHOTS` 镜头锁。
3. **3D 动捕 + Blender 5.3 多镜头实战避坑手册**：涵盖坐标系/骨骼轴向速查、手门联动、门洞挖空防闪烁、单文件整片连播合并与纯净交付标准。

## 核心入口

- **技能主入口**：[SKILL.md](./SKILL.md)
- **完整指南**：[GUIDE.md](./GUIDE.md)

## 模块导航

### 1. 实拍转十块人偶客户统一标准
- 总览：[refs/live-action-standard/overview.md](./refs/live-action-standard/overview.md)
- 规范文档：`standards.md` / `model-and-palette.md` / `workflow.md` / `revisions.md` / `acceptance-and-delivery.md` / `conversation-decisions.md`
- 基准资产：`assets/live-action-standard/`（含 `approved-ten-part-mannequin.blend`、`model-profile.json`、`semantic-palette.json`、`client-palette.jpg` 与参考图）
- 模板重建脚本：[scripts/create_mannequin.py](./scripts/create_mannequin.py)

### 2. 1:1 像素级重建流水线与实战避坑
- 1:1 重建与防幻觉架构：[refs/exact-1to1-reconstruction-pipeline.md](./refs/exact-1to1-reconstruction-pipeline.md)
- 全流程实战避坑手册：[refs/production-pitfalls-and-fixes.md](./refs/production-pitfalls-and-fixes.md)
- 相机反求工具：[scripts/solve_cam_homography.py](./scripts/solve_cam_homography.py)
- `BVHTree` 穿模与接地体检：[scripts/bvh_collision_audit.py](./scripts/bvh_collision_audit.py)

### 3. 四步导演预演工作流与内置资产
1. 搭：[stages/1-build/overview.md](./stages/1-build/overview.md)
2. 看和算：[stages/2-look/overview.md](./stages/2-look/overview.md)
3. 喂：[stages/3-feed/overview.md](./stages/3-feed/overview.md)
4. 查：[stages/4-check/overview.md](./stages/4-check/overview.md)
- 工具脚本与免费家具资产：[scripts/overview.md](./scripts/overview.md) / [assets/overview.md](./assets/overview.md)
