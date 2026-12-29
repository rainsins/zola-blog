(function () {
  "use strict";

  const STATE_KEY = "mp-state";
  const RESUME_KEY = "mp-resume";

  function readState() {
    try {
      const value = JSON.parse(localStorage.getItem(STATE_KEY));
      return value && typeof value === "object" ? value : {};
    } catch (e) {
      return {};
    }
  }

  function writeState(patch) {
    try {
      localStorage.setItem(STATE_KEY, JSON.stringify(Object.assign(readState(), patch)));
    } catch (e) { /* 隐私模式或配额已满：放弃记忆，不影响播放 */ }
  }

  function setResume(on) {
    try {
      if (on) sessionStorage.setItem(RESUME_KEY, "1");
      else sessionStorage.removeItem(RESUME_KEY);
    } catch (e) { /* 同上 */ }
  }

  function takeResume() {
    try {
      const on = sessionStorage.getItem(RESUME_KEY) === "1";
      sessionStorage.removeItem(RESUME_KEY);
      return on;
    } catch (e) {
      return false;
    }
  }

  const positive = (n) => (Number.isFinite(n) && n > 0 ? n : 0);

  function formatTime(seconds) {
    const s = Math.floor(positive(seconds));
    const h = Math.floor(s / 3600);
    const m = Math.floor(s / 60) % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return h ? `${h}:${pad(m)}:${pad(s % 60)}` : `${m}:${pad(s % 60)}`;
  }

  function resolveUrl(path) {
    try {
      return new URL(path, location.origin + "/").href;
    } catch (e) {
      return "";
    }
  }

  function readTracks(root) {
    return Array.from(root.querySelectorAll(".mp-list > li"))
      .map(({ dataset }) => ({
        title: dataset.title || "未知曲目",
        artist: dataset.artist || "",
        src: dataset.src ? resolveUrl(dataset.src) : "",
        cover: dataset.cover ? resolveUrl(dataset.cover) : "",
      }))
      .filter((t) => t.src);
  }

  const players = [];
  let current = null; // 最近出声的播放器，系统媒体键归它管

  /* 同一时间只有一个播放器出声：页内直接通知，跨标签页用广播 */
  const tabId = Math.random().toString(36).slice(2);
  let channel = null;
  try {
    channel = new BroadcastChannel("mp-player");
    channel.onmessage = (e) => {
      if (e.data && e.data.playing !== tabId) players.forEach((p) => p.yield(true));
    };
  } catch (e) { /* 不支持时只保证页内互斥 */ }

  function claim(player) {
    current = player;
    players.forEach((p) => { if (p !== player) p.yield(false); });
    if (channel) channel.postMessage({ playing: tabId });
  }

  function createPlayer(root) {
    const tracks = readTracks(root);
    if (!tracks.length) return;
    // 全站播放器记忆进度并循环；文章内播放器不记忆，播完即停
    const floating = root.classList.contains("mp-float");

    const $ = (name) => root.querySelector(".mp-" + name);
    const panel = $("panel");
    const toggle = $("toggle");
    const playBtn = $("play");
    const seek = $("seek");
    const volume = $("volume");
    const list = $("list");
    const listToggle = $("list-toggle");
    const cover = $("cover");
    const status = $("status");

    const audio = new Audio();
    audio.preload = "none";

    let index = 0;
    let wantPlay = false;
    let request = 0; // 每次切歌或播放递增，用来丢弃过期的 play() 结果
    let position = 0; // 元数据加载前的目标进度
    let knownDuration = 0;
    let dragging = false;
    let owner = false; // 本标签页是否有权写入播放进度
    let leaving = false;
    let lastSave = 0;
    let statusTimer = 0;
    let failureStart = null;
    let fetching = null; // 正在整曲下载时的 AbortController
    let blobUrl = "";
    const failed = new Set();

    const isLoaded = () => audio.readyState >= 1;
    const currentTime = () => (isLoaded() && !fetching ? audio.currentTime : position);
    const duration = () => (isLoaded() ? positive(audio.duration) : knownDuration);

    function say(text, sticky) {
      clearTimeout(statusTimer);
      status.textContent = text;
      if (text && !sticky) statusTimer = setTimeout(() => { status.textContent = ""; }, 5000);
    }

    function saveProgress() {
      if (!floating || !owner || leaving) return;
      lastSave = Date.now();
      writeState({ src: tracks[index].src, time: currentTime(), duration: duration() });
    }

    function renderTime(preview) {
      const total = duration();
      const now = preview === undefined ? currentTime() : preview;
      seek.disabled = !total;
      seek.max = String(Math.floor(total));
      if (preview === undefined) seek.value = String(Math.floor(now));
      seek.style.setProperty("--mp-fill", (total ? Math.min(100, (now / total) * 100) : 0) + "%");
      seek.setAttribute("aria-valuetext", `${formatTime(now)}，共 ${total ? formatTime(total) : "未知"}`);
      $("now").textContent = formatTime(now);
      $("total").textContent = total ? formatTime(total) : "-:--";
    }

    function renderPlaying() {
      const playing = fetching ? wantPlay : !audio.paused && !audio.ended && !audio.error;
      root.classList.toggle("mp-playing", playing);
      playBtn.setAttribute("aria-label", playing ? "暂停" : "播放");
      if (current === player && "mediaSession" in navigator) {
        navigator.mediaSession.playbackState = playing ? "playing" : "paused";
      }
    }

    function renderTrack() {
      const track = tracks[index];
      $("title").textContent = track.title;
      $("title").title = track.title;
      $("artist").textContent = track.artist;
      cover.hidden = !track.cover;
      if (track.cover) cover.src = track.cover;
      else cover.removeAttribute("src");
      list.querySelectorAll(".mp-item").forEach((item, i) => {
        if (i === index) item.setAttribute("aria-current", "true");
        else item.removeAttribute("aria-current");
      });
    }

    function updateMediaSession() {
      if (!("mediaSession" in navigator) || typeof MediaMetadata === "undefined") return;
      const multiple = tracks.length > 1;
      const actions = {
        play: () => { if (!wantPlay) togglePlay(); },
        pause,
        previoustrack: multiple ? () => skip(-1) : null,
        nexttrack: multiple ? () => skip(1) : null,
        seekto: (d) => seekTo(d.seekTime),
      };
      Object.keys(actions).forEach((name) => {
        try {
          navigator.mediaSession.setActionHandler(name, actions[name]);
        } catch (e) { /* 浏览器不支持该动作 */ }
      });
      const track = tracks[index];
      try {
        navigator.mediaSession.metadata = new MediaMetadata({
          title: track.title,
          artist: track.artist,
          artwork: track.cover ? [{ src: track.cover }] : [],
        });
      } catch (e) { /* 元数据只是增强 */ }
    }

    function dropBlob() {
      if (fetching) fetching.abort();
      fetching = null;
      if (blobUrl) URL.revokeObjectURL(blobUrl);
      blobUrl = "";
    }

    function canSeek(time) {
      const ranges = audio.seekable;
      for (let i = 0; i < ranges.length; i++) {
        if (time >= ranges.start(i) && time <= ranges.end(i)) return true;
      }
      return false;
    }

    function jump(time) {
      position = time;
      if (fetching) return; // 下载完成后会跳到最新的 position
      if (blobUrl || canSeek(time)) audio.currentTime = time;
      else fetchWhole();
    }

    // 服务器不支持 Range（如 zola serve）时，直接跳转会回到开头，改为整曲下载后再跳
    async function fetchWhole() {
      const resumeAt = audio.currentTime;
      const task = new AbortController();
      knownDuration = duration();
      fetching = task;
      audio.pause();
      say("缓冲中…", true);
      renderPlaying();
      try {
        const res = await fetch(tracks[index].src, { signal: task.signal });
        if (!res.ok) throw new Error("HTTP " + res.status);
        const blob = await res.blob();
        if (fetching !== task) return;
        fetching = null;
        blobUrl = URL.createObjectURL(blob);
        audio.src = blobUrl;
        audio.preload = "auto";
        say("");
      } catch (e) {
        if (fetching !== task) return;
        fetching = null;
        position = resumeAt;
        say("这首歌暂时无法拖动进度");
      }
      renderTime();
      if (wantPlay) play();
      else renderPlaying();
    }

    function load(i, time, total) {
      request++;
      dropBlob();
      audio.preload = "none";
      index = i;
      position = positive(time);
      knownDuration = positive(total);
      dragging = false;
      audio.src = tracks[i].src;
      renderTrack();
      renderTime();
      renderPlaying();
    }

    function play() {
      const id = ++request;
      wantPlay = true;
      owner = true;
      if (fetching) {
        renderPlaying();
        return;
      }
      const result = audio.play();
      if (!result) return;
      result.catch((err) => {
        if (id !== request) return;
        // 加载失败由 error 事件处理；这里只处理浏览器拦截等情况
        if (err.name === "NotAllowedError") {
          wantPlay = false;
          renderPlaying();
        }
      });
    }

    function pause() {
      wantPlay = false;
      request++;
      audio.pause();
      renderPlaying();
    }

    function togglePlay() {
      if (wantPlay) {
        pause();
        return;
      }
      failed.clear();
      failureStart = null;
      say("");
      if (audio.error) load(index, position, knownDuration);
      play();
    }

    function findTrack(step) {
      for (let n = 1; n <= tracks.length; n++) {
        const i = (index + step * n + tracks.length * n) % tracks.length;
        if (!failed.has(i)) return i;
      }
      return -1;
    }

    function skip(step) {
      failureStart = null;
      let target = findTrack(step);
      if (target < 0) {
        failed.clear();
        target = (index + step + tracks.length) % tracks.length;
      }
      const resume = wantPlay;
      owner = true;
      load(target);
      if (resume) play();
      saveProgress();
    }

    function choose(i) {
      failed.delete(i);
      failureStart = null;
      say("");
      load(i);
      play();
      saveProgress();
    }

    function seekTo(time) {
      const total = duration();
      if (!total) return;
      const target = Math.min(Math.max(0, time), total);
      owner = true;
      if (isLoaded()) jump(target);
      else position = target;
      renderTime();
      saveProgress();
    }

    function setOpen(open, persist) {
      panel.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "收起音乐播放器" : "展开音乐播放器");
      if (persist) writeState({ open });
    }

    function setVolume(value) {
      const v = Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0.8;
      audio.volume = v;
      if (!volume) return;
      volume.value = String(Math.round(v * 100));
      volume.style.setProperty("--mp-fill", Math.round(v * 100) + "%");
    }

    function onError() {
      if (!audio.error || leaving || fetching) return;
      const name = tracks[index].title;
      if (!failureStart) failureStart = { index, time: position, duration: knownDuration };
      failed.add(index);
      if (!wantPlay) {
        say(`《${name}》加载失败`);
        renderPlaying();
        return;
      }
      const target = findTrack(1);
      if (target >= 0) {
        say(`《${name}》加载失败，已跳过`);
        load(target);
        play();
        return;
      }
      const start = failureStart;
      failureStart = null;
      wantPlay = false;
      load(start.index, start.time, start.duration);
      say(tracks.length > 1 ? "歌曲都无法加载，请稍后重试" : "歌曲无法加载，请稍后重试", true);
    }

    function restore() {
      const state = readState();
      const saved = tracks.findIndex((t) => t.src === state.src);
      setVolume(state.volume);
      if (saved >= 0) load(saved, state.time, state.duration);
      else load(0);
      if (takeResume() && saved >= 0) play();
    }

    const player = {
      yield(otherTab) {
        if (otherTab) owner = false;
        if (wantPlay) pause();
      },
      setVolume,
    };

    /* audio 事件 */
    audio.addEventListener("loadedmetadata", () => {
      if (position) {
        const total = positive(audio.duration);
        if (total && position >= total - 1) position = 0;
        else jump(position);
      }
      renderTime();
    });
    audio.addEventListener("durationchange", () => renderTime());
    audio.addEventListener("timeupdate", () => {
      if (!isLoaded() || fetching) return;
      if (!audio.seeking) {
        position = audio.currentTime;
        knownDuration = duration();
      }
      if (!dragging) renderTime();
      if (Date.now() - lastSave > 1000) saveProgress();
    });
    audio.addEventListener("play", renderPlaying);
    audio.addEventListener("playing", () => {
      failed.delete(index);
      failureStart = null;
      if (status.textContent === "缓冲中…") say("");
      claim(player);
      updateMediaSession();
      renderPlaying();
    });
    audio.addEventListener("waiting", () => {
      if (wantPlay && !status.textContent) say("缓冲中…", true);
    });
    audio.addEventListener("pause", () => {
      // 系统或耳机触发的暂停；切歌和播完也会触发 pause，不能当作用户意图
      if (!fetching && !audio.ended && !audio.error && isLoaded() && audio.paused) wantPlay = false;
      renderPlaying();
      saveProgress();
    });
    audio.addEventListener("ended", () => {
      const target = findTrack(1);
      if (target < 0) return;
      const finished = !floating && target <= index;
      if (finished) wantPlay = false;
      load(target);
      if (!finished) play();
    });
    audio.addEventListener("error", onError);

    /* 控件 */
    playBtn.addEventListener("click", togglePlay);
    $("prev").addEventListener("click", () => skip(-1));
    $("next").addEventListener("click", () => skip(1));
    seek.addEventListener("input", () => {
      dragging = true;
      renderTime(Number(seek.value));
    });
    seek.addEventListener("change", () => {
      dragging = false;
      seekTo(Number(seek.value));
    });
    cover.addEventListener("error", () => { cover.hidden = true; });

    if (floating) {
      toggle.addEventListener("click", () => setOpen(panel.hidden, true));
      volume.addEventListener("input", () => {
        const value = Number(volume.value) / 100;
        players.forEach((p) => p.setVolume(value));
        writeState({ volume: value });
      });
      listToggle.addEventListener("click", () => {
        list.hidden = !list.hidden;
        listToggle.setAttribute("aria-expanded", String(!list.hidden));
      });
      root.addEventListener("keydown", (e) => {
        if (e.key !== "Escape" || panel.hidden) return;
        e.stopPropagation();
        setOpen(false, true);
        toggle.focus();
      });
    }

    list.textContent = "";
    tracks.forEach((track, i) => {
      const li = document.createElement("li");
      const item = document.createElement("button");
      item.type = "button";
      item.className = "mp-item";
      item.textContent = track.artist ? `${track.title} · ${track.artist}` : track.title;
      item.title = item.textContent;
      item.addEventListener("click", () => choose(i));
      li.append(item);
      list.append(li);
    });

    /* 换页与往返缓存 */
    window.addEventListener("pagehide", () => {
      if (floating) {
        saveProgress();
        setResume(wantPlay);
      }
      leaving = true;
      audio.pause();
    });
    window.addEventListener("pageshow", (e) => {
      if (!e.persisted) return;
      leaving = false;
      wantPlay = false;
      owner = false;
      if (floating) restore();
    });

    players.push(player);
    if (floating) {
      restore();
      // 窄屏展开会盖住正文，换页后保持收起
      setOpen(readState().open === true && window.matchMedia("(min-width: 1400px)").matches, false);
      root.hidden = false;
    } else {
      root.classList.toggle("mp-single", tracks.length === 1);
      setVolume(readState().volume);
      load(0);
    }
  }

  function start() {
    document.querySelectorAll(".mp-root").forEach((root) => {
      try {
        createPlayer(root);
      } catch (e) {
        console.error("Music player:", e);
      }
    });
  }

  // 标点排版脚本会在 DOMContentLoaded 时重写 .prose 的 HTML，必须等它跑完再绑定事件；
  // 预渲染页面在真正打开前不读写状态
  document.addEventListener("DOMContentLoaded", () => {
    if (document.prerendering) document.addEventListener("prerenderingchange", start, { once: true });
    else start();
  });
})();
