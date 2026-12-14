// The analyzer's analysis page.
// - While the file is processed, ask the server for the page's content every second and
//   show it, so column names and types appear as soon as they are known.
// - Change a column's type from its list: the server converts that column again and sends
//   the page's content back, which replaces the old one without reloading the page.
// - Filter the column list as you type, opening the folded part when needed.
// - Show the statistics of the column chosen in the list (all of them without JavaScript).
(function () {
  "use strict";
  var root = document.getElementById("analysis");
  if (!root) return;
  var FINISHED = { done: true, error: true, expired: true };
  var INTERVAL = 1000;
  var refocus = null;  // a list that was disabled while its change was sent loses focus; give it back

  // ------------------------------------------------------------ replacing the content
  // What the visitor set up (open list, search, chosen statistics, focus) survives.
  function replaceBody(html, status) {
    var more = document.getElementById("columns-more");
    var search = document.getElementById("column-search");
    var stats = document.getElementById("stats-column");
    var focused = refocus || (document.activeElement && document.activeElement.name);
    refocus = null;
    var state = {
      moreOpen: more && more.open,
      query: search ? search.value : "",
      stats: stats ? stats.value : null
    };
    root.innerHTML = html;
    root.setAttribute("data-status", status);
    var label = root.querySelector("[data-rows-label]");
    var crumb = document.getElementById("crumb-meta");
    if (label && crumb) crumb.textContent = label.getAttribute("data-rows-label");
    more = document.getElementById("columns-more");
    if (more && state.moreOpen) more.open = true;
    search = document.getElementById("column-search");
    if (search && state.query) search.value = state.query;
    stats = document.getElementById("stats-column");
    if (stats && state.stats !== null && stats.querySelector('option[value="' + CSS.escape(state.stats) + '"]')) {
      stats.value = state.stats;
    }
    wire();
    if (focused) {
      var again = root.querySelector('[name="' + CSS.escape(focused) + '"]');
      if (again) again.focus();
    }
  }

  // ------------------------------------------------------------ column search
  function wireSearch() {
    var box = document.getElementById("column-search");
    if (!box) return;
    var more = document.getElementById("columns-more");
    var none = document.getElementById("column-none");
    function filter() {
      var query = box.value.trim().toLowerCase();
      var shown = 0;
      root.querySelectorAll(".sidebar li[data-name]").forEach(function (li) {
        var match = !query || li.getAttribute("data-name").indexOf(query) !== -1;
        li.hidden = !match;
        if (match) shown++;
      });
      if (more && query) more.open = true;
      if (none) none.hidden = shown > 0;
    }
    box.addEventListener("input", filter);
    if (box.value) filter();
  }

  // ------------------------------------------------------------ statistics
  function wireStats() {
    var choose = document.getElementById("stats-choose");
    var select = document.getElementById("stats-column");
    if (!choose || !select) return;
    choose.hidden = false;
    function show() {
      root.querySelectorAll("#stats-table tbody tr").forEach(function (tr) {
        tr.hidden = !!select.value && tr.getAttribute("data-column") !== select.value;
      });
    }
    select.addEventListener("change", show);
    show();
  }

  // ------------------------------------------------------------ column types
  function sendTypes(action, data, focusName) {
    refocus = focusName;
    root.querySelectorAll(".type-select").forEach(function (s) { s.disabled = true; });
    root.classList.add("updating");
    fetch(action, { method: "POST", body: data, headers: { "X-Requested-With": "fetch" } })
      .then(function (response) {
        if (!response.ok) throw response;
        return response.text().then(function (html) {
          replaceBody(html, response.headers.get("X-Analysis-Status") || "done");
        });
      })
      .catch(function () { window.location.reload(); })  // show the page as the server has it
      .then(function () { root.classList.remove("updating"); });
  }

  function wireTypes() {
    var form = document.getElementById("types-form");
    if (!form) return;
    root.querySelectorAll(".type-select").forEach(function (select) {
      select.addEventListener("change", function () {
        var data = new FormData();
        data.append(select.name, select.value);
        sendTypes(form.action, data, select.name);
      });
    });
    // "Undo" after a change that lost values: the same request, with the previous type.
    root.querySelectorAll("form.types-undo").forEach(function (undo) {
      undo.addEventListener("submit", function (event) {
        event.preventDefault();
        var field = undo.querySelector("input[type=hidden]");
        sendTypes(undo.action, new FormData(undo), field && field.name);
      });
    });
  }

  function wire() {
    wireSearch();
    wireStats();
    wireTypes();
  }

  // ------------------------------------------------------------ while processing
  function poll() {
    fetch(root.getAttribute("data-part"), { headers: { "Accept": "text/html" }, cache: "no-store" })
      .then(function (response) {
        var status = response.headers.get("X-Analysis-Status") || "error";
        return response.text().then(function (html) {
          replaceBody(html, status);
          if (!FINISHED[status]) setTimeout(poll, INTERVAL);
        });
      })
      .catch(function () { setTimeout(poll, INTERVAL * 3); });  // a hiccup: try again, more slowly
  }

  wire();
  if (!FINISHED[root.getAttribute("data-status")]) setTimeout(poll, INTERVAL);
})();
