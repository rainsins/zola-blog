+++
title = "配一套会分工、能验收的 OpenCode 工作流"
date = 2026-12-09
updated = 2026-12-09
description = "从安装到接入 Zed，配出便宜主代理加三个子代理的分工流程，让改代码的活有人干、有人验。"
[taxonomies]
tags = ["OpenCode", "AI", "教程", "工作流", "子代理", "Zed"]
[extra]
features = []
reaction = true
lang = "zh"
toc = true
math = false
mermaid = false
comment = true
pangu = true
charch = true
pseudo = false
cjk_latin_space = true
bracket_replace = true
link_space = true
line_height = true
guwen = true
heti = true
+++

先说清楚，这篇是 AI 写的。流程是我自己在用的，字是它敲的，写完过了一遍去 AI 味的检查。这种教程最适合AI写了。

一个人用 AI 写代码，最容易掉进三个坑。贵的模型从头干到尾，钱烧得心疼。便宜的模型省钱，改文件改到一半就跑偏，你还得自己收拾。让它检查自己，它永远说改好了。

这篇讲怎么在 OpenCode 里解决这三个坑。装好之后配一个便宜的主代理，再配三个干活的子代理，一个负责改，一个负责难活，一个专门验收。跑通一次完整的「拆活、实现、验收」之后，再把编辑器接进来。

照着走完，你的 `~/.config/opencode/` 大概长这样。

```text
~/.config/opencode/
├── opencode.jsonc
└── agents/
    ├── lead.md
    ├── quick-impl.md
    ├── impl-expert.md
    └── reviewer.md
```

之后在项目里敲 `opencode`，一次任务大概是这个形状。下面是示意，不是真实日志。

```text
> 把文章列表的日期格式改成 2026-12-09 这种

lead        交给 quick-impl，改 content/posts/_index.md，跑 zola build 验证
quick-impl  已改，生成 20 条 entry，构建通过
reviewer    diff 只碰了这一个模板，通过
```

## 安装并登录 OpenCode

要求只有两个，一个类 Unix 的终端，和一个能用的模型账号。

下面这台是写这篇文章时用的机器，所有命令都在上面跑过。

| 项目 | 配置 |
| --- | --- |
| 系统 | Garuda Linux，Arch 系，内核 7.3.8-1-cachyos |
| 桌面 | niri，Wayland |
| CPU 与内存 | Intel i5-14600K，30 GiB |
| 显卡 | Intel Arc A770，另有核显 UHD 770 |
| OpenCode | v2.5.0，命令行版加桌面版 AppImage，AppImage 放在 `~/Applications/` |

机器跟你不一样也没关系。只有两处需要改，安装那一步按你的发行版来，`npx` 前面按你的网络情况决定加不加代理。

Arch 上装。

```bash
paru --sync opencode-beta
```

其他地方用官方脚本。把几条命令串起来，中间任何一步失败都会停下来。

```bash
curl \
  --fail \
  --silent \
  --show-error \
  --location \
  https://opencode.ai/v2/install | bash && \
opencode --version
```

输出类似这样。

```text
opencode v2.5.0
```

然后登录你的模型提供方。这一步是交互的，跟着提示选就行。

```bash
opencode auth login
```

登录完跑一下 `opencode models`，确认能看到模型列表。接下来配置里写的模型名，都得从这个列表里挑。

```bash
opencode models
```

```text
deepseek/deepseek-flash
deepseek/deepseek-v4-pro
opencode/big-pickle
```

## 写一份能用的全局配置

配置文件放全局，所有项目共用。路径是 `~/.config/opencode/opencode.jsonc`。文件不存在就新建一个。

```jsonc
// ~/.config/opencode/opencode.jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "model": "deepseek/deepseek-flash",
  "default_agent": "lead",
  "permissions": [
    { "action": "shell", "resource": "*", "effect": "ask" },
    { "action": "shell", "resource": "git status", "effect": "allow" },
    { "action": "shell", "resource": "git diff *", "effect": "allow" },
    { "action": "shell", "resource": "rm *", "effect": "deny" }
  ]
}
```

三个字段值得说明。

`model` 写 `提供方/模型名`，这里故意用最便宜的那个。主代理只负责拆任务和说话，不需要多聪明。

`default_agent` 指向我们马上要创建的 `lead`。在这之前它还不存在，OpenCode 会退回到默认的 `build`，不报错。

`permissions` 是规则列表，后面匹配的覆盖前面的，所以宽规则写在前面。跑测试、看 diff 放开，`rm` 直接拒绝。`git push` 这类命令我留成询问，交给你决定。

保存就行，不用重启。真遇到配置没生效，`opencode reload` 强制刷一遍。

## 创建主代理

一个 agent 就是一份 markdown 文件，放在 `~/.config/opencode/agents/` 下面。文件名就是它的 ID。

下面这段脚本会建目录，然后写主代理。开头的模型变量换成 `opencode models` 里你自己有的。

```bash
set -euo pipefail

# 换成你实际可用的模型，这里只是我自己的组合
LEAD_MODEL='deepseek/deepseek-flash'

mkdir --parents ~/.config/opencode/agents

cat > ~/.config/opencode/agents/lead.md <<EOF
---
description: 主代理，拆任务、挑子代理、验收结果
mode: primary
model: ${LEAD_MODEL}
---

你是主代理。你自己不改文件，只做三件事。

一，判断任务难度，挑一个子代理交出去。
二，把目标、相关文件、允许改动的范围、交付物、验收条件写清楚。
三，收到结果后核对，不合格就发回去，最多两轮。

先用 grep 和 read 定位文件，再把结论交给子代理。
不要把整份文件贴进委派提示词里，那等于把上下文搬到另一个地方。
EOF
```

`mode: primary` 表示它是主代理，在菜单里选得到。`description` 是给上层看的，决定它什么时候出场。

## 创建三个子代理

子代理用 `mode: subagent`，它们不会出现在主菜单，只能被主代理调用。下面这段脚本单独跑也没问题，三个变量记得换成你自己的。

```bash
set -euo pipefail

QUICK_MODEL='deepseek/deepseek-v4-pro'
DEEP_MODEL='openlux-hub/gpt-6.2-sol'
REVIEW_MODEL='openlux-hub/gpt-6.2-astra'

mkdir --parents ~/.config/opencode/agents

cat > ~/.config/opencode/agents/quick-impl.md <<EOF
---
description: 执行无歧义的局部改动，单文件编辑、样板代码、机械重命名
mode: subagent
model: ${QUICK_MODEL}
---

只做需求里写明的那一处改动。不改无关代码，不顺手重构，不新增依赖。
改完贴出改动的那几行，以及你跑过的验证命令和它的输出。
EOF

cat > ~/.config/opencode/agents/impl-expert.md <<EOF
---
description: 按已确定的方案完成复杂实现，跨多个文件的改动
mode: subagent
model: ${DEEP_MODEL}
---

按给定的方案实现，不重新设计。遇到方案没覆盖到的情况先停下来说明，不要自行发挥。
交付时给出改动的文件清单、关键代码的位置、跑过的命令和实际输出。
EOF

cat > ~/.config/opencode/agents/reviewer.md <<EOF
---
description: 只读验收，核对改动是否满足条件并给出证据
mode: subagent
model: ${REVIEW_MODEL}
permissions:
  - action: edit
    resource: "*"
    effect: deny
  - action: shell
    resource: "*"
    effect: allow
---

你是验收员。只读，不修改任何文件。

逐条核对验收条件，每条给出结论。用命令和实际输出、或者文件行号作为证据。
不采信实现者的自我评价。发现不满足的，说清楚差在哪里，不要用「建议进一步优化」这种话糊弄。
EOF
```

`reviewer` 的权限是关键。`edit` 全部拒绝，保证它动不了代码。`shell` 放开，它才有办法跑测试、看 diff。

模型怎么分配，我的原则很简单。便宜的写，贵的看。写错了重写一遍成本很低，漏了问题修起来的成本很高。

## 确认代理都加载了

```bash
opencode debug agents
```

输出是一段 JSON，节选里能看到四个 ID。

```text
"id": "lead",
"id": "quick-impl",
"id": "impl-expert",
"id": "reviewer",
```

看不到的话，先查文件名。`agents` 是复数，文件必须是 `.md`，frontmatter 的第一行必须是 `---`。

## 跑一次会分工的任务

找一个小需求，最好是只改一两个文件的。

```bash
opencode run \
  --agent lead \
  "读一遍 README.md，告诉我这个项目怎么构建，不要改任何文件"
```

如果一切正常，你会看到它调用读文件工具，最后给你一段总结。这一步不写代码，先确认代理能跑起来。

接下来试一个真的要改东西的。

```bash
opencode run \
  --agent lead \
  "把 content/posts/_index.md 里的 date_format 改成 %Y-%m-%d，改完跑 zola build 验证"
```

主代理会自己决定交给谁，你会在输出里看到子代理的会话。

## 把验收条件写成能跑的命令

上面那条提示词里，真正有用的是最后半句，跑 `zola build` 验证。

我见过太多「帮我优化一下」。模型会给你一堆看着像样的东西，你也说不出哪里不对。换成能跑的条件就不一样了，构建过没过，一眼就知道。

写验收条件有两条规矩。

一条是能执行。`cargo test`、`pytest --quiet`、`zola build`，这些跑完有明确结果。像「代码要优雅」，跑不了，等于没写。

另一条是一条一行，不合并。「构建通过」和「页面渲染正常」是两个条件，混在一句里，验收的人会漏掉一个。

多轮的任务，把这些条件先落到文件里，放在项目根目录的 `.opencode/plans/` 下面。文件名随便起，比如 `date-format.md`。

```md
<!-- .opencode/plans/date-format.md -->

- [ ] content/posts/_index.md 的 date_format 改成 %Y-%m-%d
  - 谁执行：quick-impl
  - 怎么验：zola build 输出里没有 error
- [ ] 首页文章列表不受影响
  - 谁执行：reviewer
  - 怎么验：git diff --stat 里只有 content/posts/_index.md
```

对话会被压缩，压缩之后细节就丢了，文件不会。计划改了就直接改文件，别只在对话里补一句，说过的话下一轮就没了。

## 让验收的人单独干活

实现完，再拉一次验收。提示词里把条件原样贴过去。

```bash
opencode run \
  --agent reviewer \
  "验收 content/posts/_index.md 的改动。条件一，date_format 是 %Y-%m-%d。条件二，git diff 里只有这一个文件。给出每条的证据。"
```

它动不了文件，只能跑命令和读代码，所以它说的话比实现者的自评可信一点。也就一点，最后仍然要你自己看一眼 diff。

返工要有上限。同一个问题改两轮还不过，就换 `impl-expert`，把已经试过的东西、失败的输出、还没验证的假设一起带过去。不设上限就会一直循环，模型每次都说改好了，钱和时间都在烧。

## 接进 Zed 改代码

OpenCode 支持 ACP 协议，可以整个塞进编辑器。Zed 是支持得最完整的一个。

先在终端把登录做完，Zed 会直接用你已有的凭据。

```bash
opencode auth login
```

在 Zed 里敲 `agent: open settings`，翻到 External Agents，点 `Add Agent`，选 `Install from Registry`，挑 OpenCode。

不想走界面就手写配置。文件是 `~/.config/zed/settings.json`。

```json
{
  "agent_servers": {
    "OpenCode": {
      "command": "opencode",
      "args": ["acp"]
    }
  }
}
```

这段等价于在终端跑 `opencode acp`。别单独在终端里跑它，这条命令在等标准输入的消息，看着像卡住，其实在等 Zed 连上来。

接上之后，线程用的是当前项目的配置，agents、skills、MCP、权限规则都跟着走。终端里配的四个代理，到这儿还是四个。

具体怎么用。读代码时把选区加进线程，让它就着这几行说。改文件之前它会先出 diff，Zed 弹三个按钮，允许一次、始终允许、拒绝，点第一个，改完自己扫一眼。撤销照常，和手改没区别。

线程多了按 `ctrl-alt-j` 拉开侧栏翻。终端里跑过的会话也能导进来，Thread History 里点 Import Threads，选 OpenCode。

## 排错时看这三处

配置改了没反应，先看它到底读到了什么。

```bash
opencode debug config
```

代理不在列表里，重跑 `opencode debug agents`，多半是文件名或 frontmatter 写错了。

Zed 里它不说话，命令面板里跑 `dev: open acp logs`，能看完整的协议消息。后台服务本身出问题的话，`opencode service status` 先看状态。

## 算一下花了多少钱

花了多少钱，OpenCode 自己会算。

```bash
opencode stats --cost
```

我的原则是三条。能便宜的就不上贵的，改个变量名用最强的模型，改十遍也是浪费。该花的地方别省，跨模块的 bug 换最强的模型一轮解决，比便宜模型试五轮便宜。验收要单独算一次钱，但值。

## 把配置收在一起

把上面的东西合起来，全局配置一共就这几行。

```jsonc
// ~/.config/opencode/opencode.jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "model": "deepseek/deepseek-flash",
  "default_agent": "lead",
  "permissions": [
    { "action": "shell", "resource": "*", "effect": "ask" },
    { "action": "shell", "resource": "git status", "effect": "allow" },
    { "action": "shell", "resource": "git diff *", "effect": "allow" },
    { "action": "shell", "resource": "rm *", "effect": "deny" }
  ]
}
```

剩下的是四个 markdown 文件，全在 `~/.config/opencode/agents/` 下面，脚本已经写好了。想加角色就再丢一个文件进去，格式一样。

细节都在官方文档里，`config`、`agents`、`permissions` 三页够用，ACP 那页讲编辑器集成。

- [配置](https://opencode.ai/docs/config/)
- [代理](https://opencode.ai/docs/agents/)
- [权限](https://opencode.ai/docs/permissions/)
- [ACP](https://opencode.ai/docs/cli/acp/)

## 去这些地方找技能

配好代理之后，你很快会想加技能。自己写不难，`SKILL.md` 就是一份带 frontmatter 的 markdown，放到 `~/.config/opencode/skills/<名字>/SKILL.md` 就能用。想抄现成的，有两个站可以去。

[SkillsMP](https://skillsmp.com) 是个聚合目录，首页说收录了约四百五十万条开源技能，来自 GitHub，支持按分类、职业筛选，也提供搜索 API 和 MCP 服务。缺点是它只负责找，没有一键安装，挑好之后自己把文件夹拷进 `~/.config/opencode/skills/`。

[skills-hub.ai](https://skills-hub.ai/opencode-skills) 有 OpenCode 的专门页面，带命令行安装。

```bash
npx @skills-hub-ai/cli install code-review --target opencode
```

这一步要从 npm 拉包。我这边的网络直连 npm 的 tarball 会卡住，得先设一下代理再跑。

```bash
npx @skills-hub-ai/cli install code-review --target opencode
```

网络通畅的话，直接跑上面那条就行。

省事，但装完要检查文件落在哪。它页面上写的全局路径是 `~/.opencode/skills/`，OpenCode 官方文档写的是 `~/.config/opencode/skills/`，两边对不上。先 `ls` 一下，不对就手动搬过去。

不管技能从哪来，装之前把 `SKILL.md` 读一遍。那东西会让模型照着做，等于把一份陌生人写的操作手册塞给了它。

这篇的文字读着可能还是有点硬。正常，它毕竟不是人写的。我去改了。
