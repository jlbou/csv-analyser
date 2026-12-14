// The analyzer's analysis page.
// - While the file is processed, ask the server for the page's content every second and
//   show it, so column names and types appear as soon as they are known.
// - Filter the column list as you type, opening the folded part when needed.
// - Show the statistics of the column chosen in the list (all of them without JavaScript).
(function () {
  "use strict";
  var root = document.getElementById("analysis");
  if (!root) return;
  var FINISHED = { done: true, error: true, expired: true };
  var INTERVAL = 1000;

  function wireSearch() {
    var box = document.getElementById("column-search");
    if (!box) return;
    var more = document.getElementById("columns-more");
    var none = document.getElementById("column-none");
    box.addEventListener("input", function () {
      var query = box.value.trim().toLowerCase();
      var shown = 0;
      root.querySelectorAll(".sidebar li[data-name]").forEach(function (li) {
        var match = !query || li.getAttribute("data-name").indexOf(query) !== -1;
        li.hidden = !match;
        if (match) shown++;
      });
      if (more && query) more.open = true;
      if (none) none.hidden = shown > 0;
    });
  }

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

  function poll() {
    fetch(root.getAttribute("data-part"), { headers: { "Accept": "text/html" }, cache: "no-store" })
      .then(function (response) {
        var status = response.headers.get("X-Analysis-Status") || "error";
        return response.text().then(function (html) { return { status: status, html: html }; });
      })
      .then(function (part) {
        var openMore = document.getElementById("columns-more");
        var keepOpen = openMore && openMore.open;
        root.innerHTML = part.html;
        root.setAttribute("data-status", part.status);
        var label = root.querySelector("[data-rows-label]");
        var crumb = document.getElementById("crumb-meta");
        if (label && crumb) crumb.textContent = label.getAttribute("data-rows-label");
        var newMore = document.getElementById("columns-more");
        if (newMore && keepOpen) newMore.open = true;
        wireSearch();
        wireStats();
        if (!FINISHED[part.status]) setTimeout(poll, INTERVAL);
      })
      .catch(function () { setTimeout(poll, INTERVAL * 3); });  // a hiccup: try again, more slowly
  }

  wireSearch();
  wireStats();
  if (!FINISHED[root.getAttribute("data-status")]) setTimeout(poll, INTERVAL);
})();
