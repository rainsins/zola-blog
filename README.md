<div align="center">

  # Rainsin's Blog

  https://blog.rainsin.cn

  ![Devices Mockup](banner.webp)

</div>

写技术折腾、哲学、读书笔记和生活随笔。除了文章，这里也拿来做前端试验，改主题、试排版、塞点小交互，所以代码里有些地方不太规整，直接 Fork 不一定能跑出一样的效果。

## 技术栈

- [Zola](https://www.getzola.org/) 0.22.1，Rust 写的静态站点生成器，配置在 `zola.toml`
- 主题 [serene](https://github.com/rainsins/serene)，以 git submodule 方式引入，自己维护
- Markdown 写作，支持短代码、代码高亮、公式、Mermaid
- 部署到 Cloudflare Pages，另有一条 FTP 备份线路

## 本地跑起来

第一次克隆记得把主题一起拉下来。

```bash
git clone --recurse-submodules git@github.com:rainsins/zola-blog.git && \
cd zola-blog && \
zola serve
```

已经克隆过但忘了子模块，补一条就行。

```bash
git submodule update --init --recursive
```

没装 zola 的话，Arch 上 `paru --sync zola`，或者从 release 页下二进制。开发服务器默认开在 http://127.0.0.1:1111，改文件自动重载。

只想生成不预览，`zola build`，产物在 `public/`。

## 写文章

文章放在 `content/posts/`，文件名就是 URL 的 slug。frontmatter 用 TOML，`+++` 包起来。

```toml
+++
title = "标题"
date = 2026-12-09
updated = 2026-12-09
description = "一句话摘要，列表页和搜索结果里会显示"
[taxonomies]
tags = ["标签一", "标签二"]
[extra]
lang = "zh"
toc = true
comment = true
+++

正文从这里开始。
```

`date` 决定排序，`description` 建议写，不然列表页只有标题。`[extra]` 里那些开关控制目录、评论、中英文间距、古籍排版之类，照抄一篇旧文章改最省事。

草稿放 `draft/` 目录，那不在 `content/` 下面，构建时不会被带上。

## 目录结构

```text
content/          文章、关于页、收藏、友链
templates/        覆盖主题用的模板，同名文件优先于主题内的
themes/serene/    主题，submodule
static/           图片、css、js 等原样拷贝的资源
sass/             需要编译的样式
draft/            草稿，不参与构建
build.sh          Cloudflare Pages 用的构建脚本
wrangler.toml     部署配置
```

模板改动的优先级是 `templates/` 高于主题，所以想改一个页面就在 `templates/` 里放同名文件，别直接动 submodule。

## 部署

仓库里有两套部署配置，别混淆。

Cloudflare Pages 那边跑 `build.sh`，它会下载 zola 0.22.1、初始化子模块、执行构建，然后由 `wrangler.toml` 指定发布 `public/`。

GitHub Actions 里还有一条 `.github/workflows/deploy.yml`，用 FTP 把 `public/` 同步到老薛主机。

改部署相关的配置之前，先确认线上实际走的是哪一条。

## 几个坑

主题是 submodule。改了主题要在 `themes/serene/` 里单独提交、推到那个仓库，主仓库只会更新一个指针。只提交主仓库，别人拉下来看到的还是旧主题。

`zola.toml` 和 `config.toml` 内容完全一样，但 Zola 只读 `zola.toml`，`config.toml` 是旧文件名，仅在前者不存在时兜底。改配置只改 `zola.toml`，另一个建议删掉，免得下次改错文件还纳闷为什么不生效。

`build.sh` 会把 zola 的二进制下载到仓库根目录，那是构建产物，别提交。

## 许可

Apache-2.0，见 `LICENSE`。
