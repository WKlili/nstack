[English](README.md) | **简体中文** · [AI 协议入口 → BOOTSTRAP.md](BOOTSTRAP.md) · [文章](https://wklili.github.io/nemo-portfolio/en/posts/nstack/) · [llms.txt](llms.txt)

# nstack

`nstack` 是一套 **100% 语言无关、面向 AI 而非人类的轻量工程开发栈** —— **8 个单源 Markdown Skill + 极简 `plugin.json` + 零依赖 Python 3 卫生门禁与行为测试**（0 MCP、0 hooks、0 `.codex/` 绑定），在 Antigravity、Claude Code、Cursor、Codex 下开箱即用。

## 为什么做 nstack？

- **动态能力简报，而非静态角色堆砌**：不预写死一堆会过时的 `ts-expert.md` / `pm.md`，`task-framing` 按任务读取一手源码、编译器/工具链配置与锁文件，在内存中现拼 6 字段能力简报。
- **精准术语定框 + 3 行确认**：提炼 3～10 个真正改变实现的专业术语挖深问题（不做大），动第一行代码前用 3 行大白话找你确认。
- **带版本与 TTL 的按需知识缓存**：`.agents/knowledge/` 不自动加载；依赖换版本或 TTL 超期才按需懒刷新（优先 Context7 等版本化文档工具或官方文档），单文件 `≤ 4 KB`。
- **独立零历史证伪，而非自己测自己**：fail-closed `L0～L3` 影响范围门禁 + 零历史 `issue-tester`（仅 4 项最小输入，支持 `write-tests` / `read-only`）动态组合测试 + 只读 `issue-reviewer` 静态把关；Builder 不得单方面宣称 `L0` 免测。
- **项目自包含 + 0-Token 硬门禁**：目标仓库自带 7 个运行时 Skill、按语法家族覆盖的默认零注释门禁（Rust / TS / JS / Go / Python 精确词法 + C/`#`/`--` 家族，永禁压制报错注释）与厂商中立的 `T0～T6` 模型档位（`low`/`medium`/`high`，绝不自动升超 `high`），队友克隆即用，无需装任何插件。

## 3 句复制发给 AI，立刻用起来

1. **本机已登记 `setup-project`（日常推荐）**：
   > “用 `setup-project` 给当前项目接入 `nstack`，然后帮我实现 <你的首个需求>。”
2. **任意新电脑，直接丢 GitHub URL**：
   > “把 `https://github.com/WKlili/nstack` 浅克隆到临时目录，按里面的 `BOOTSTRAP.md` 初始化当前项目，完成后删掉临时目录。”
3. **GitHub 点击 `Use this template` 建仓后**（GitHub Actions 会在首次推送时自动执行 `--in-place --keep-workflows`，删掉源仓多余文件并只保留干净的核心骨架与卫生检查 CI；等待约十几秒 Actions 跑完后克隆/拉取）：
   > “读取 `AGENTS.md` 和 `.agents/project.yaml`，按当前仓库补全命令与项目上下文，然后帮我实现 <你的首个需求>。”
   *（若新仓禁用了 GitHub Actions 且根目录仍存在 `.nstack-root`，则发：“按根目录 `BOOTSTRAP.md` 执行原地初始化（`--in-place`），再告诉我下一步。”）*

## 7 步主流水线

```text
需求输入
  └─► 1. task-router（T0~T6 分级 + 抽象模型档位 + 快车道/完整链路分流）
        ├─[快车道: T0 或极小明确改动]──────────────────────────────┐
        └─[完整链路: T1 / T3~T6 / 模糊或跨领域 T2]                   │
              └─► 2. task-framing                                  │
                    （一手代码与工具链配置                            │
                      + .agents/knowledge/ 命中或按需懒刷新          │
                      + 6 字段能力简报与精准术语重述                  │
                      + 3 行大白话验收确认）                         │
                    └─► 3. spec（有歧义行为/跨模块契约时）            │
                          └─► 4. Builder 实现与最小自测 ◄───────────┘
                                └─► 5. 零历史 issue-tester（独立复核 L0~L3 + 动态实测）
                                      └─► 6. 零历史只读 issue-reviewer（T3~T6 / L3 必跑）
                                            └─► 7. release（精确暂存 + 门禁 + 收尾复利检查）
```

详细角色边界、`L0～L3` 升级矩阵与打回核实规则见 [docs/workflow-contract.zh-CN.md](docs/workflow-contract.zh-CN.md)。

## 本机一次登记（可选，Antigravity / 兼容 `skills.json` 宿主）

```bash
git clone https://github.com/WKlili/nstack.git ~/template/nstack
```

在 `~/.gemini/config/skills.json` 中仅登记 `setup-project`（避免全局污染运行时 Skill）：

```json
{
  "entries": [
    {
      "path": "~/template/nstack/skills",
      "include_only": ["setup-project"]
    }
  ]
}
```

<details>
<summary>底层初始化脚本参考（供 AI 调用）</summary>

```bash
python3 ~/template/nstack/scripts/init_project.py \
  --target ./my-app --name "my-app" --description "一句话简介" \
  --mode new --comment-policy minimal-exceptions --json

python3 ~/template/nstack/scripts/init_project.py \
  --target ./existing-repo --mode adopt --dry-run --json
python3 ~/template/nstack/scripts/init_project.py \
  --target ./existing-repo --mode adopt --json

python3 scripts/init_project.py --target . --name "my-app" --in-place --dry-run --json
python3 scripts/init_project.py --target . --name "my-app" --in-place --json
```

> **`adopt` 模式说明**：`adopt` 既不会生成也不会覆盖既有 `README.md` 与 `.gitignore`（二者保持字节不变且不列在 `skipped` 中；只有重叠的受管模板文件如 `AGENTS.md`、`.agents/project.yaml`、`.agents/knowledge/README.md` 会列在 `skipped` 中）。

</details>

## 8 个 Single-Source Skills

`skills/` 是唯一事实源；初始化时只将其中 **7 个运行时 Skill** 拷入目标项目的 `.agents/skills/`（不拷贝 `setup-project`）。Skill 本体统一采用英文单一事实源（带中英双语触发词），AI 始终按用户的语言回复：

- [skills/setup-project/SKILL.md](skills/setup-project/SKILL.md)：项目初始化（`new` / `adopt` / `--in-place`）、版本升级与首需求无缝接力（仅源仓侧）
- [skills/task-router/SKILL.md](skills/task-router/SKILL.md)：`T0～T6` 分级、`L0～L3` 影响范围、三角色触发矩阵与上下文卫生
- [skills/task-framing/SKILL.md](skills/task-framing/SKILL.md)：`.agents/knowledge/` 懒刷新缓存、6 字段临时能力简报、精准术语重述、3 行验收确认与 Builder 注入
- [skills/spec/SKILL.md](skills/spec/SKILL.md)：轻量增量规格（目标 / `ADDED-MODIFIED-REMOVED` / `WHEN-THEN`）与 Issue 归档
- [skills/issue-tester/SKILL.md](skills/issue-tester/SKILL.md)：零历史独立动态测试、影响面复核、安全事实证明与 4 段证据报告
- [skills/issue-reviewer/SKILL.md](skills/issue-reviewer/SKILL.md)：零历史严格只读静态审校、反过度设计与注释/压制规则审计
- [skills/create-verify-skill/SKILL.md](skills/create-verify-skill/SKILL.md)：先采访代码再端到端自证生成 `.agents/skills/verify-<app>/SKILL.md`
- [skills/release/SKILL.md](skills/release/SKILL.md)：授权边界、精确路径暂存、发布前门禁、回滚预案与收尾复利检查

## 自定义、工具适配与版本升级

- **项目配置**：目标项目 `.agents/project.yaml` 控制 `model_tiers`（`low` / `medium` / `high`）、`tester.mode`（`write-tests` / `read-only`）、`hygiene.comment_policy`（`minimal-exceptions` / `strict` / `off`）、`hygiene.max_knowledge_kb`、`commands` 与 `max_file_lines`；初始化后由 AI 按实际仓库清单与配置填入 `commands.*` 并按需生成精简 CI / lint 配置。
- **可选薄适配**（`init_project.py` 默认不拷入；检测到或用户说明使用 Claude Code 时，`setup-project` 会自动补一行指向 `AGENTS.md` 的 `CLAUDE.md`）：[Claude Code](docs/adapters/claude-code.md)、[Cursor](docs/adapters/cursor.md)、[Codex](docs/adapters/codex.md)。
- **版本升级**：对比目标 `.agents/project.yaml` 的 `template_version` 与本仓 `plugin.json` 的 `version`，按 [skills/setup-project/SKILL.md](skills/setup-project/SKILL.md) 更新 7 个运行时 Skill 与 `scripts/{check_hygiene,hygiene_comments}.py`，完整保留项目 `AGENTS.md`、`.agents/knowledge/`、`verify-*` 与自定义配置。

## 适用场景与同类对比

**适合使用 `nstack` 的情况：**
- 希望在目标仓库内自带精简、自包含的 AI 工程工作流，队友克隆即用，不依赖全局插件或 hooks。
- 希望用一手源码与锁文件按任务合成 6 字段动态能力简报，替代容易过时的静态角色文件堆砌。
- 需要独立零历史动态测试（`issue-tester`）、fail-closed `L0～L3` 影响面门禁与 0-Token 默认零注释硬门禁。

**不太适合 `nstack` 的情况：**
- 需要 50+ 静态敏捷角色、完整迭代仪式或企业级项目管理面板。
- 需要内置浏览器自动化或 iOS / 移动端 UI 控制引擎。
- 希望通过全自动后台 shell hooks 在显式 Skill 协议之外拦截每一次工具调用。

| 项目 | 体积与形态 | 角色模型 | 项目接入方式 | 核心关注点 |
| :--- | :--- | :--- | :--- | :--- |
| **`nstack` (`WKlili/nstack`)** | 8 个 Skill，0 MCP / 0 hooks | 内存动态 6 字段能力简报 | 仓库自包含（拷入 7 个运行时 Skill） | 精准定框、TTL 知识缓存、零历史测试、0-Token 注释门禁、行为评测 |
| `obra/superpowers` | ~15 个 Skill + hooks | 流程型 Skill + subagents | 全局插件 | 严格 TDD、调试纪律、跨宿主插件市场 |
| `cursor/plugins/pstack` | 50+ Skill + 2 agents | Playbooks + 工程原则 | 插件 | 深度工程原则、任务重框、影响半径评估、验证 Skill 生成 |
| `garrytan/gstack` | 70+ 顶层目录 | 静态角色模式（`/qa`、`/review` 等） | 工具套件（Bun） | 含浏览器/UI QA 运行时的端到端工具集 |
| `Fission-AI/OpenSpec` / `github/spec-kit` | CLI + 规格 Skill | 规格驱动工作流 | CLI `init` 进仓 | 结构化增量规格 / 分阶段规格对齐 |
| `bmad-code-org/BMAD-METHOD` | 19+ 静态角色、50+ 工作流 | 静态敏捷角色 | 框架 | 完整企业级敏捷仪式（PRD、Story、复盘） |

## 常见问题（FAQ）

- **`nstack` 和 `superpowers`、`pstack` 有什么区别？** `nstack` 保持在 8 个单源 Markdown Skill、0 MCP、0 hooks，并将 7 个运行时 Skill 直接拷入目标仓库自包含运行，聚焦动态 6 字段能力简报、版本+TTL 知识缓存、零历史测试/审校与 0-Token 注释门禁。
- **`nstack` 需要安装 MCP Server、hooks 或 `.codex/` 吗？** 不需要。所有脚本仅用 Python 3 标准库，零外部依赖、零 hooks、零 MCP，且绝不创建 `.codex/`。
- **`nstack` 支持哪些编程语言？** 100% 语言无关。初始化不写死任何语言模板，由 AI 读取目标仓库真实配置填入 `.agents/project.yaml`，`hygiene_comments.py` 默认覆盖 Rust / TS / JS / Go / Python 及 C/`#`/`--` 语法家族。
- **`nstack` 如何阻止 AI 写废话注释或 `@ts-ignore`？** 目标仓库自带 0-Token 标准库扫描器（`scripts/check_hygiene.py` + `hygiene_comments.py`），默认 `minimal-exceptions` 策略拦截叙事/废代码注释并无条件禁止各语言压制报错注释。
- **`nstack` 如何防止框架/库知识缓存过时？** `.agents/knowledge/` 永不自动加载进上下文；`task-framing` 读取 `≤ 4 KB` 缓存条目前会核对依赖版本与 TTL，版本变更或超期时优先通过 Context7 或官方文档按需懒刷新。
- **本仓库和 GitHub 上其他名为 `nstack` 的项目有关吗？** 无关。`WKlili/nstack` 是 AI 编程工作流工程栈，与 `jserv/nstack` 等同名网络协议栈仓库没有任何关联。

## 自检与行为测试

```bash
python3 scripts/validate_template.py
python3 -m unittest discover -s tests -v
python3 evals/run_evals.py --dry-run
```

- **可核实基线**：`tests/` 包含 `48` 个零依赖单元测试，`evals/cases/` 包含 `8` 条黄金行为用例（首次低档模型 live 基线经 `evals/run_evals.py --runner agy` 实测 `8/8` 通过）。
- `evals/run_evals.py --dry-run` 已接入 CI（0 Token 校验用例与基线卫生）；真实 LLM 行为测试请见 [evals/README.md](evals/README.md)，按需在修改 Skill 后或发版前手动运行（不放入每次提交的 CI）。
- `skills/` 目录结构亦兼容 `npx skills add WKlili/nstack`。

## License

[MIT](LICENSE) © 2026 chen.h
