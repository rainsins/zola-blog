+++
title = "Games"
description = "Steam 游戏库与正在玩的游戏"
template = "prose.html"

[extra]
lang = "zh"
title = "Games"
subtitle = "正在玩 · 游戏库"
toc = false
comment = false
reaction = false
+++

<div class="games-tabs" role="tablist" aria-label="游戏">
  <button type="button" class="games-tab is-active" role="tab" id="games-tab-playing" aria-controls="games-panel-playing" aria-selected="true">正在玩</button>
  <button type="button" class="games-tab" role="tab" id="games-tab-library" aria-controls="games-panel-library" aria-selected="false" tabindex="-1">游戏库</button>
</div>
<div class="games-panel" role="tabpanel" id="games-panel-playing" aria-labelledby="games-tab-playing">
{{ steam_game(file="dead-cells.json") }}
</div>
<div class="games-panel" role="tabpanel" id="games-panel-library" aria-labelledby="games-tab-library" hidden>
{{ game_library() }}
</div>
