#!/usr/bin/env python3
"""从本机 Steam 库生成游戏库列表数据与封面图。

用法：
    python3 scripts/fetch_steam_library.py

数据来源（只读本机文件，不访问网络，缺少封面时才尝试从 Steam CDN 下载）：
    ~/.local/share/Steam/steamapps/libraryfolders.vdf 里的所有库目录
    各库目录下 steamapps/appmanifest_*.acf 里的已安装游戏
    userdata/<账号>/config/localconfig.vdf 里的游玩时长和最近游玩时间
    appcache/librarycache/<appid>/ 里的 header 封面

生成：
    data/steam-games.json
    static/game/steam-library/<appid>.webp
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
ROOT = Path(__file__).resolve().parent.parent

# 不是游戏的 Steam 组件 / 原声带
EXCLUDE_NAME = re.compile(
    r"^(Steam Linux Runtime|Proton\b|Steamworks Common Redistributables|SteamVR\b)"
    r"|Soundtrack",
    re.I,
)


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
        if (path / "steamapps/libraryfolders.vdf").is_file():
            return path
    sys.exit("找不到 Steam 目录，请用 --steam-dir 指定")


def read_all_stats(steam_dir: Path, account: str | None) -> dict[int, dict]:
    """合并本机所有 Steam 账号的游玩时长；指定 --account 时只看该账号。"""
    if account:
        accounts = [steam_dir / "userdata" / account]
    else:
        accounts = [
            path for path in sorted((steam_dir / "userdata").iterdir())
            if path.is_dir() and path.name.isdigit() and (path / "config/localconfig.vdf").is_file()
        ]
    merged: dict[int, dict] = {}
    for user in accounts:
        cfg = user / "config/localconfig.vdf"
        if not cfg.is_file():
            continue
        for appid, stat in read_local_stats(cfg).items():
            item = merged.setdefault(appid, {"playtime": 0, "last_played": 0})
            item["playtime"] += stat["playtime"]
            item["last_played"] = max(item["last_played"], stat["last_played"])
    return merged


def vdf_app_blocks(text: str):
    """遍历 localconfig 里 Software/Valve/Steam/apps 下的应用块。"""
    start = text.find('"Software"')
    if start < 0:
        return
    sub = text[start:]
    for match in re.finditer(r'^\t{5}"(\d+)"\n\t{5}\{\n(.*?)^\t{5}\}', sub, re.M | re.S):
        yield int(match.group(1)), match.group(2)


def read_local_stats(vdf_path: Path) -> dict[int, dict]:
    text = vdf_path.read_text(encoding="utf-8", errors="replace")
    result: dict[int, dict] = {}
    for appid, block in vdf_app_blocks(text):
        play = re.search(r'"Playtime"\s+"(\d+)"', block)
        last = re.search(r'"LastPlayed"\s+"(\d+)"', block)
        if not play and not last:
            continue
        result[appid] = {
            "playtime": int(play.group(1)) if play else 0,
            "last_played": int(last.group(1)) if last else 0,
        }
    return result


def read_library_paths(steam_dir: Path) -> list[Path]:
    text = (steam_dir / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
    paths = []
    for match in re.finditer(r'"path"\s+"([^"]+)"', text):
        path = Path(match.group(1))
        if path.is_dir():
            paths.append(path)
    return paths or [steam_dir]


def read_manifest(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8", errors="replace")

    def field(name: str) -> str:
        match = re.search(rf'"{name}"\s+"([^"]*)"', text)
        return match.group(1) if match else ""

    appid = field("appid")
    name = field("name")
    if not appid.isdigit() or not name:
        return None
    return {
        "appid": int(appid),
        "name": name,
        "last_played": int(field("LastPlayed") or 0),
    }


def find_header_image(steam_dir: Path, appid: int) -> Path | None:
    folder = steam_dir / "appcache/librarycache" / str(appid)
    for name in ("header.jpg", "header_schinese.jpg"):
        candidate = folder / name
        if candidate.is_file():
            return candidate
    return None


def download_header(appid: int) -> Path:
    url = f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg"
    cache = ROOT / "static/game/steam-library" / f"{appid}.source.jpg"
    cache.parent.mkdir(parents=True, exist_ok=True)
    print(f"  下载封面：{url}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as response:
        cache.write_bytes(response.read())
    return cache


def format_playtime(minutes: int) -> str:
    if minutes <= 0:
        return "未记录时长"
    if minutes < 60:
        return f"{minutes} 分钟"
    return f"{minutes / 60:.1f} 小时"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steam-dir", help="Steam 根目录，默认自动探测")
    parser.add_argument("--account", help="只统计这个 Steam 账号（默认合并本机所有账号）")
    args = parser.parse_args()

    steam_dir = find_steam_dir(args.steam_dir)
    stats = read_all_stats(steam_dir, args.account)

    raw = []
    for library in read_library_paths(steam_dir):
        steamapps = library / "steamapps"
        if not steamapps.is_dir():
            continue
        for manifest in sorted(steamapps.glob("appmanifest_*.acf")):
            item = read_manifest(manifest)
            if not item or EXCLUDE_NAME.search(item["name"]):
                continue
            raw.append(item)

    images_dir = ROOT / "static/game/steam-library"
    if images_dir.exists():
        shutil.rmtree(images_dir)
    images_dir.mkdir(parents=True, exist_ok=True)

    games = []
    for item in raw:
        appid = item["appid"]
        stat = stats.get(appid, {})
        minutes = int(stat.get("playtime", 0))
        last_played = max(int(stat.get("last_played", 0)), item["last_played"])
        header = find_header_image(steam_dir, appid)
        temporary = None
        if not header:
            try:
                header = download_header(appid)
                temporary = header
            except Exception as exc:
                print(f"  跳过 {item['name']}：缺少封面且下载失败（{exc}）", file=sys.stderr)
                continue
        dest = images_dir / f"{appid}.webp"
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(header), "-vf", "scale=460:-2",
                "-c:v", "libwebp", "-quality", "80", str(dest),
            ],
            check=True,
        )
        if temporary and temporary.exists():
            temporary.unlink()
        # 清理下载产生的临时源图
        source = images_dir / f"{appid}.source.jpg"
        if source.exists():
            source.unlink()

        games.append(
            {
                "appid": appid,
                "name": item["name"],
                "playtime_minutes": minutes,
                "playtime_text": format_playtime(minutes),
                "last_played_date": datetime.fromtimestamp(last_played, TZ).strftime("%Y-%m-%d") if last_played else "",
                "image": f"game/steam-library/{appid}.webp",
            }
        )

    games.sort(key=lambda g: (-g["playtime_minutes"], g["name"].lower()))
    today = datetime.now(TZ).strftime("%Y年%-m月%-d日")
    data = {"updated_at": today, "count": len(games), "games": games}
    out = ROOT / "data/steam-games.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"写入 {out.relative_to(ROOT)}：{len(games)} 款游戏")


if __name__ == "__main__":
    main()
