#!/usr/bin/env python3
"""把 Artalk 导出的 .artrans 转成 Ecoku 的 SQLite 数据。

两种用法：

    # 生成 SQL，手工检查后再倒入
    ./artalk-to-ecoku.py backup.artrans --site blog --sql ecoku-import.sql

    # 直接写进 Ecoku 的库（先停容器，先备份）
    ./artalk-to-ecoku.py backup.artrans --site blog --db /path/to/data/ecoku.db

Ecoku 只显示纯文本，不渲染 HTML 和 Markdown，也不显示图片。这里会把
HTML 标签去掉、<br> 转换行、链接转成「文字 (地址)」、图片转成「图片：地址」。
"""

import argparse
import html
import json
import re
import sqlite3
import sys
from datetime import datetime

TS_IN = "%Y-%m-%d %H:%M:%S %z"
# modernc/sqlite 能解析的第一个布局
TS_OUT = "%Y-%m-%d %H:%M:%S.000000000%z"


def to_text(raw: str) -> str:
    s = (raw or "").replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|li)\s*>", "\n", s)
    s = re.sub(
        r'(?is)<a[^>]*href="([^"]*)"[^>]*>(.*?)</a>',
        lambda m: f"{(m.group(2) or '').strip()} ({m.group(1)})".strip(),
        s,
    )
    s = re.sub(r'(?i)<img[^>]*src="([^"]+)"[^>]*>', lambda m: f"图片：{m.group(1)}", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"!\[([^\]]*)\]\(\s*([^)\s]+)[^)]*\)", lambda m: f"图片：{m.group(2)}", s)
    s = re.sub(r"\[([^\]]+)\]\(\s*([^)\s]+)[^)]*\)", lambda m: f"{m.group(1)} ({m.group(2)})", s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def parse_ts(s: str) -> str:
    dt = datetime.strptime(s.strip(), TS_IN)
    off = dt.strftime("%z")
    return dt.strftime("%Y-%m-%d %H:%M:%S.000000000") + off[:3] + ":" + off[3:]


def q(v):
    if v is None:
        return "NULL"
    if isinstance(v, int):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def build(rows, site, skip_pending, include_deleted):
    by_id = {str(r["id"]): r for r in rows}
    kept = []
    for r in rows:
        if skip_pending and r.get("is_pending") == "true":
            continue
        kept.append(r)
    def parents(r, seen=()):
        rid = str(r.get("rid") or "0")
        if rid in ("0", ""):
            return 0
        p = by_id.get(rid)
        if p is None or p.get("is_pending") == "true" and skip_pending or rid in seen:
            return 0
        return 1 + parents(p, seen + (r["id"],))

    kept.sort(key=lambda r: (parents(r), parse_ts(r["created_at"]), int(r["id"])))

    out, skipped = [], []
    depth = {}
    for r in kept:
        content = to_text(r.get("content", ""))
        nick = (r.get("nick") or "").strip()[:80]
        if not content or not nick:
            skipped.append((r["id"], "nick 或正文为空"))
            continue
        rid = str(r.get("rid") or "0")
        parent = None
        if rid not in ("0", ""):
            if rid not in {k for k, _ in depth.items()}:
                skipped.append((r["id"], f"父评论 {rid} 未导入"))
                continue
            parent = int(rid)
            depth[r["id"]] = depth[rid] + 1
        else:
            depth[r["id"]] = 0
        if depth[r["id"]] > 16:
            skipped.append((r["id"], "超过 16 层"))
            continue

        url = (r.get("link") or "").strip()
        if url and not re.match(r"^https?://", url):
            url = ""
        email = (r.get("email") or "").strip()[:254] or None
        title = (r.get("page_title") or "").strip()
        if " | " in title:
            title = title.split(" | ")[0].strip()
        out.append(
            dict(
                id=int(r["id"]),
                site_id=site,
                mark=(r["page_key"] or "/")[:512],
                page_title=title[:200],
                parent_id=parent,
                username=nick,
                email=email,
                url=url[:2048] or None,
                content=content[:10000],
                is_blogger=1 if (r.get("badge_name") or "").strip() else 0,
                deleted_at=None,
                created_at=parse_ts(r["created_at"]),
                updated_at=parse_ts(r["updated_at"] or r["created_at"]),
            )
        )
    return out, skipped


COLS = [
    "id", "site_id", "mark", "page_title", "parent_id", "username",
    "email", "url", "content", "is_blogger", "deleted_at",
    "created_at", "updated_at",
]


def to_sql(items, site):
    lines = ["BEGIN;"]
    if site == "__SITE__":
        pass
    for it in items:
        vals = ", ".join(q(it[c]) for c in COLS)
        lines.append(f"INSERT INTO comments ({', '.join(COLS)}) VALUES ({vals});")
    lines.append("COMMIT;")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("artrans")
    ap.add_argument("--site", required=True, help="Ecoku 后台里站点 ID")
    ap.add_argument("--sql")
    ap.add_argument("--db")
    ap.add_argument("--keep-pending", action="store_true")
    a = ap.parse_args()

    rows = json.load(open(a.artrans, encoding="utf-8"))
    items, skipped = build(rows, a.site, not a.keep_pending, False)

    print(f"读到 {len(rows)} 条，导入 {len(items)} 条，跳过 {len(skipped)} 条", file=sys.stderr)
    for cid, why in skipped:
        print(f"  跳过 {cid}: {why}", file=sys.stderr)
    pages = {}
    for it in items:
        pages[it["mark"]] = pages.get(it["mark"], 0) + 1
    for k, v in sorted(pages.items(), key=lambda x: -x[1]):
        print(f"  {v:4d}  {k}", file=sys.stderr)

    if a.sql:
        open(a.sql, "w", encoding="utf-8").write(to_sql(items, a.site))
        print(f"SQL 写入 {a.sql}", file=sys.stderr)
    if a.db:
        con = sqlite3.connect(a.db)
        con.execute("PRAGMA foreign_keys=ON")
        exists = con.execute(
            "select count(*) from sqlite_master where type='table' and name='comments'"
        ).fetchone()[0]
        if not exists:
            sys.exit("目标库里没有 comments 表，先启动一次 Ecoku 让它建表")
        has_site = con.execute("select count(*) from sites where id=?", (a.site,)).fetchone()[0]
        if not has_site:
            sys.exit(f"站点 {a.site} 不存在，先在后台创建")
        to_sql(items, a.site)
        with con:
            for it in items:
                vals = ", ".join(q(it[c]) for c in COLS)
                con.execute(f"INSERT INTO comments ({', '.join(COLS)}) VALUES ({vals})")
        print(f"已写入 {len(items)} 条到 {a.db}", file=sys.stderr)


if __name__ == "__main__":
    main()
