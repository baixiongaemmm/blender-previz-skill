# blender-previz-skill

Blender 白模预演（Previz）与空间调度 Agent Skill（基于 `memoryoffish/film-director-skill-plugin` 的 `blender-previz` 子技能扩展，新增 **3D 动捕 + Blender 5.3 多镜头复刻全流程实战避坑与优化手册**）。

## 核心内容

- **技能入口**：[SKILL.md](./SKILL.md)
- **完整指南**：[GUIDE.md](./GUIDE.md)
- **四步工作流**：
  1. 搭：[stages/1-build/overview.md](./stages/1-build/overview.md)
  2. 看和算：[stages/2-look/overview.md](./stages/2-look/overview.md)
  3. 喂：[stages/3-feed/overview.md](./stages/3-feed/overview.md)
  4. 查：[stages/4-check/overview.md](./stages/4-check/overview.md)
- **全流程实战避坑与优化手册（新增）**：[refs/production-pitfalls-and-fixes.md](./refs/production-pitfalls-and-fixes.md)
  - 视觉自审闭环与 `ONLY_SHOTS` 局部重渲防误伤规范
  - SMPL / SMPL-X → Blender 坐标系与骨骼轴向速查
  - 单目动捕（GVHMR）单帧正反面翻转与遮挡畸变治理
  - 禁用 `hide_render` 防闪现与视场角画外步入公式
  - 前后排人物与过道家具安全物理净距红线
  - 追踪镜头 `Target + TRACK_TO` 与手门实时圆弧绑定（`atan2`）
  - 单个整片 450 帧连播 `.blend` 合并与纯净交付标准（Timeline Camera Markers / 无原片叠影）
  - Blender 5.3 API 与 Windows 免编译环境避坑
- **工具脚本与资产**：[scripts/overview.md](./scripts/overview.md) / [assets/overview.md](./assets/overview.md)
