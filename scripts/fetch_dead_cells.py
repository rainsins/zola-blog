#!/usr/bin/env python3
"""从本机 Steam 缓存生成《死亡细胞》游玩数据、成就与图标。

用法：
    python3 scripts/fetch_dead_cells.py

数据来源（只读本机文件，不访问网络）：
    ~/.local/share/Steam/userdata/<账号>/querycache/achievements/ 下的
    schema_v2 / user_achievements / globalpercentages 缓存，
    ~/.local/share/Steam/userdata/<账号>/config/localconfig.vdf 里的游玩时长，
    以及 appcache/achievementscache/588650/ 里的成就图标。

Steam 客户端需要登录过该账号并同步过游戏成就；若缓存缺失，先打开 Steam 查看一次成就页面。
生成：
    data/dead-cells.json
    static/game/dead-cells/icons/<api_name>.jpg
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

APP_ID = "588650"
TZ = ZoneInfo("Asia/Shanghai")
ROOT = Path(__file__).resolve().parent.parent


def read_cache(path: Path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def find_steam_dir(explicit: str | None) -> Path:
    if explicit:
        candidates = [Path(explicit).expanduser()]
    else:
        candidates = [
            Path.home() / ".local/share/Steam",
            Path.home() / ".steam/steam",
            Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        ]
    for path in candidates:
        if (path / "userdata").is_dir():
            return path
    sys.exit("找不到 Steam 目录，请用 --steam-dir 指定")


def find_account(steam_dir: Path, explicit: str | None) -> Path:
    if explicit:
        account = steam_dir / "userdata" / explicit
        if not (account / "config/localconfig.vdf").is_file():
            sys.exit(f"找不到账号目录：{account}")
        return account

    best = None
    best_unlocked = -1
    for account in sorted((steam_dir / "userdata").iterdir()):
        if not account.is_dir() or not account.name.isdigit():
            continue
        query_dir = account / "querycache/achievements"
        users = list(query_dir.glob(f"achievements_{APP_ID}_user_achievements_*.cachedmsg"))
        if not users or not (account / "config/localconfig.vdf").is_file():
            continue
        try:
            unlocked = len(read_cache(users[0])["data"]["achievements"])
        except Exception:
            continue
        if unlocked > best_unlocked:
            best, best_unlocked = account, unlocked
    if not best:
        sys.exit("没有找到包含《死亡细胞》成就缓存的 Steam 账号")
    return best


def app_block(vdf_text: str, app_id: str) -> str:
    """从 localconfig.vdf 里找出 apps 下指定 appid 的花括号块。"""
    for match in re.finditer(rf'"{re.escape(app_id)}"\s*\n\s*\{{', vdf_text):
        start = match.end() - 1
        depth = 0
        for i in range(start, len(vdf_text)):
            if vdf_text[i] == "{":
                depth += 1
            elif vdf_text[i] == "}":
                depth -= 1
                if depth == 0:
                    block = vdf_text[start : i + 1]
                    if '"Playtime"' in block:
                        return block
                    break
    return ""


def read_playtime(vdf_path: Path) -> tuple[int, int | None]:
    text = vdf_path.read_text(encoding="utf-8", errors="replace")
    block = app_block(text, APP_ID)
    minutes = re.search(r'"Playtime"\s+"(\d+)"', block)
    last = re.search(r'"LastPlayed"\s+"(\d+)"', block)
    if not minutes:
        sys.exit(f"localconfig.vdf 里没有 {APP_ID} 的 Playtime")
    return int(minutes.group(1)), int(last.group(1)) if last else None


def choose(query_dir: Path, pattern: str) -> Path:
    files = sorted(query_dir.glob(pattern))
    if not files:
        sys.exit(f"缺少 Steam 缓存：{pattern}")
    return files[-1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steam-dir", help="Steam 根目录，默认自动探测")
    parser.add_argument("--account", help="Steam userdata 下的数字账号目录，默认选成就最多的那个")
    args = parser.parse_args()

    steam_dir = find_steam_dir(args.steam_dir)
    account = find_account(steam_dir, args.account)
    query_dir = account / "querycache/achievements"
    icon_cache = steam_dir / "appcache/achievementscache" / APP_ID

    schema = read_cache(choose(query_dir, f"achievements_{APP_ID}_schema_v2-*.cachedmsg"))["data"]
    user = read_cache(choose(query_dir, f"achievements_{APP_ID}_user_achievements_*.cachedmsg"))
    global_pct = read_cache(choose(query_dir, f"achievements_{APP_ID}_globalpercentages-*.cachedmsg"))["data"]["percentages"]
    playtime_minutes, last_played = read_playtime(account / "config/localconfig.vdf")
    if last_played is None:
        last_played = int(user.get("rtime", 0))

    data_time = int(user["rtime"])
    updated_at = datetime.fromtimestamp(data_time, TZ)
    last_played_at = datetime.fromtimestamp(last_played, TZ) if last_played else None

    unlocked_map = {
        int(item["internal_key"]): int(item["unlock_time"])
        for item in user["data"]["achievements"].values()
        if item.get("unlocked")
    }

    icons_dir = ROOT / "static/game/dead-cells/icons"
    if icons_dir.exists():
        shutil.rmtree(icons_dir)
    icons_dir.mkdir(parents=True, exist_ok=True)

    achievements = []
    for group in schema["groups"]:
        for item in group["achievements"]:
            key = int(item["internal_key"])
            unlocked = key in unlocked_map
            icon_name = item["icon_achieved"] if unlocked else item["icon_unachieved"]
            cached_icon = icon_cache / hashlib.sha1(icon_name.encode()).hexdigest()
            if not cached_icon.is_file():
                sys.exit(f"缺少成就图标缓存：{item['api_name']}（{cached_icon.name}），请在 Steam 中打开一次该游戏成就页")
            dest_name = item["api_name"].lower() + ".jpg"
            shutil.copyfile(cached_icon, icons_dir / dest_name)

            pct = float(global_pct[str(key)])
            unlock_time = unlocked_map.get(key)
            achievements.append(
                {
                    "api_name": item["api_name"],
                    "name": item["name"],
                    "description": item["description"],
                    "hidden": bool(item["hidden"]),
                    "unlocked": unlocked,
                    "unlock_time": unlock_time,
                    "unlock_date": datetime.fromtimestamp(unlock_time, TZ).strftime("%Y-%m-%d") if unlock_time else None,
                    "global_percent": round(pct, 1),
                    "percent_text": f"{pct:.1f}%",
                    "icon": f"game/dead-cells/icons/{dest_name}",
                }
            )

    achievements.sort(
        key=lambda a: (
            not a["unlocked"],
            -(a["unlock_time"] or 0),
            a["global_percent"],
            a["name"],
        )
    )
    unlocked_list = [a for a in achievements if a["unlocked"]]
    total = len(achievements)
    unlocked_count = len(unlocked_list)

    data = {
        "game": "Dead Cells",
        "appid": int(APP_ID),
        "store_url": f"https://store.steampowered.com/app/{APP_ID}/",
        "profile_url": f"https://steamcommunity.com/profiles/{int(account.name) + 76561197960265728}/stats/{APP_ID}/",
        "playtime_minutes": playtime_minutes,
        "playtime_hours": round(playtime_minutes / 60, 1),
        "playtime_text": f"{playtime_minutes / 60:.1f}",
        "last_played_date": last_played_at.strftime("%Y-%m-%d") if last_played_at else "",
        "updated_at": updated_at.strftime("%Y年%-m月%-d日"),
        "unlocked": unlocked_count,
        "total": total,
        "percent": round(unlocked_count / total * 100, 1) if total else 0,
        "percent_text": f"{unlocked_count / total * 100:.1f}%" if total else "0.0%",
        "recent": sorted(unlocked_list, key=lambda a: -(a["unlock_time"] or 0))[:5],
        "rarest_unlocked": min(unlocked_list, key=lambda a: a["global_percent"]) if unlocked_list else None,
        "achievements": achievements,
    }

    out = ROOT / "data/dead-cells.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"写入 {out.relative_to(ROOT)}：{unlocked_count}/{total} 成就，"
        f"{data['playtime_hours']} 小时，{len(list(icons_dir.glob('*.jpg')))} 个图标"
    )


if __name__ == "__main__":
    main()
