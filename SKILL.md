---
name: blender-previz
description: >-
  Blender 白模预演（Previz）与空间调度分技能（源自 memoryoffish/film-director-skill-plugin）。
  用于在 Blender 中按真实尺寸搭场地、摆人偶、架机位、排时间线，出平面图与分镜静帧，校验越轴/遮挡/视线/间距，并将白模转为关键帧与预演参考。
  当用户需要做分镜白模、3D 预演、机位调度、空间阻挡（blocking）或结合 Blender MCP 进行镜头设计与预演渲染时使用。
---

# blender-previz

本技能来自 GitHub 仓库 `memoryoffish/film-director-skill-plugin` 的 `skills/film-director/blender-previz` 子技能。

> **核心执行铁律（必守）**：凡是复刻实拍参考视频，必须严格遵循 **「先从原片反求机位与透视，再把人物动作按帧对一遍（先定机位再定人）」** 标准流程；渲染后必须先出上下对照图做视觉自审，确认零穿模/零翻转后再交付纯净整片工程。

请先阅读完整指南 [GUIDE.md](./GUIDE.md)，并按需查阅以下子目录（所有路径相对于本技能目录）：

- **四步工作流**：
  1. 搭（按真实尺寸搭场地、摆人偶、架机位、排时间线）：[stages/1-build/overview.md](./stages/1-build/overview.md)
  2. 看和算（平面图、每镜静帧、站位描述与空间核验）：[stages/2-look/overview.md](./stages/2-look/overview.md)
  3. 喂（白模转写实关键帧与参考视频喂法）：[stages/3-feed/overview.md](./stages/3-feed/overview.md)
  4. 查（切点、站位、白模痕迹与合理性复核）：[stages/4-check/overview.md](./stages/4-check/overview.md)
- **工具脚本**：[scripts/overview.md](./scripts/overview.md)
- **参考资料与模型特性**：[refs/overview.md](./refs/overview.md)
- **全流程实战避坑与优化手册（3D 动捕 / 防穿模 / 手门联动 / 整片合并 / Blender 5.3 交付规范）**：[refs/production-pitfalls-and-fixes.md](./refs/production-pitfalls-and-fixes.md)
- **实拍范例**：[examples/overview.md](./examples/overview.md)
- **内置免费 3D 资产**：[assets/overview.md](./assets/overview.md)
