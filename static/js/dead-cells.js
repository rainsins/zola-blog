(function () {
  "use strict";

  function initAchievements() {
    var root = document.querySelector(".dc-game");
    if (!root) return;

    var buttons = root.querySelectorAll("[data-dc-filter]");
    var items = root.querySelectorAll(".dc-ach");
    if (!buttons.length || !items.length) return;

    function apply(state) {
      items.forEach(function (item) {
        item.hidden = state !== "all" && item.getAttribute("data-dc-state") !== state;
      });
    }

    buttons.forEach(function (button) {
      button.addEventListener("click", function () {
        var state = button.getAttribute("data-dc-filter");
        buttons.forEach(function (other) {
          var active = other === button;
          other.classList.toggle("is-active", active);
          other.setAttribute("aria-pressed", String(active));
        });
        apply(state);
      });
    });
  }

  function initGameTabs() {
    var tabs = Array.prototype.slice.call(document.querySelectorAll(".games-tab"));
    if (!tabs.length) return;

    function select(tab, focus) {
      tabs.forEach(function (other) {
        var active = other === tab;
        other.classList.toggle("is-active", active);
        other.setAttribute("aria-selected", String(active));
        other.tabIndex = active ? 0 : -1;
        var panel = document.getElementById(other.getAttribute("aria-controls"));
        if (panel) panel.hidden = !active;
      });
      if (focus) tab.focus();
    }

    tabs.forEach(function (tab, index) {
      tab.addEventListener("click", function () {
        select(tab, false);
      });
      tab.addEventListener("keydown", function (event) {
        var next = null;
        if (event.key === "ArrowRight" || event.key === "ArrowDown") {
          next = tabs[(index + 1) % tabs.length];
        } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
          next = tabs[(index - 1 + tabs.length) % tabs.length];
        } else if (event.key === "Home") {
          next = tabs[0];
        } else if (event.key === "End") {
          next = tabs[tabs.length - 1];
        }
        if (next) {
          event.preventDefault();
          select(next, true);
        }
      });
    });
  }

  initAchievements();
  initGameTabs();
})();
