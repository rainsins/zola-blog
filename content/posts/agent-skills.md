+++
title = "去哪找现成的 Agent 技能"
date = 2026-12-09
updated = 2026-12-09
description = "两个能找现成 SKILL.md 的站，各自怎么装，以及装之前该检查什么。"
[taxonomies]
tags = ["OpenCode", "AI", "技能", "SKILL.md"]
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

先说清楚，这篇是 AI 写的，写完过了一遍去 AI 味的检查。

代理配好之后，很快会想加技能。自己写不难，`SKILL.md` 就是一份带 frontmatter 的 markdown，放到 `~/.config/opencode/skills/<名字>/SKILL.md` 就能用，写法和 OpenCode 文档里一样。如果只是懒得从零写，有两个站可以抄。

## SkillsMP

[SkillsMP](https://skillsmp.com) 是个聚合目录，首页说收录了约四百五十万条开源技能，来自 GitHub，支持按分类、职业筛选，也提供搜索 API 和 MCP 服务。

它只负责找，没有一键安装。挑好之后把文件夹拷进 `~/.config/opencode/skills/`，注意别把整棵目录树搬过去，只留带 `SKILL.md` 的那一层。

适合的场景是你知道要什么，比如「code review」「PDF 处理」，搜完看一眼描述，能对上就下。

## skills-hub.ai

[skills-hub.ai](https://skills-hub.ai/opencode-skills) 有 OpenCode 的专门页面，带命令行安装。

```bash
npx @skills-hub-ai/cli install code-review --target opencode
```

这一步要从 npm 拉包。我这台机器直连 npm 的 tarball 会卡住，得先设一下代理。

```bash
export HTTPS_PROXY='http://127.0.0.1:7890' && \
  npx @skills-hub-ai/cli install code-review --target opencode
```

网络通畅的话，跑上面那条不带 `export` 的就行。

省事，但装完得检查文件落在哪。它页面写的全局路径是 `~/.opencode/skills/`，OpenCode 官方文档写的是 `~/.config/opencode/skills/`，两边对不上。先 `ls` 看一下，不对就手动搬过去。

## 装之前读一遍

不管是哪来的技能，装之前把 `SKILL.md` 打开读一遍。

这东西的作用是让模型照着做，等于把一份陌生人写的操作手册塞给它。里面如果写着「运行以下命令初始化环境」，那就是要把一段你没审过的 shell 交给它执行。

看三样就够了。它什么时候被触发，`description` 里写没写清楚边界。它让你跑什么命令，有没有 `curl | bash` 这种。它有没有引用外部资源，链接指向哪。

## 参考

- [OpenCode 的技能文档](https://opencode.ai/docs/skills/)，路径和 frontmatter 字段以这里为准
- 上一篇，[配好 OpenCode，让四个代理分工改代码](/posts/opencode/)，讲怎么把这套代理配起来

这篇的文字读着可能还是有点硬。正常，它毕竟不是人写的。我去改了。
