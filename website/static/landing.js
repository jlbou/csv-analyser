// Drop zone on the landing page. The form works without this script (choose a file and
// press Analyze); the script adds drag and drop, sends the form as soon as a file is
// picked, and shows the bridge's errors (it redirects back with ?upload_error=...).
(function () {
  "use strict";
  var MAX_BYTES = 30 * 1024 * 1024;
  var ALLOWED = /\.(csv|tsv|txt|gz)$/i;
  var MESSAGES = {
    size: "That file is larger than 30 MB. Compress it with gzip (.csv.gz) and try again.",
    type: "Only .csv, .tsv, .txt and .csv.gz files can be analyzed.",
    empty: "That file is empty.",
    busy: "Too many files are being opened right now. Try again in a minute.",
    rate: "Too many uploads from your connection. Try again in an hour, or open the analyzer directly.",
    missing: "No file arrived. Choose a file and try again."
  };

  var form = document.getElementById("drop");
  var input = document.getElementById("file");
  var title = document.getElementById("drop-title");
  var error = document.getElementById("drop-error");
  if (!form || !input) return;

  function showError(text) {
    error.textContent = text;
    error.hidden = false;
  }

  function send(file) {
    if (!file) return;
    if (!ALLOWED.test(file.name)) return showError(MESSAGES.type);
    if (file.size > MAX_BYTES) return showError(MESSAGES.size);
    if (file.size === 0) return showError(MESSAGES.empty);
    error.hidden = true;
    title.textContent = "Opening " + file.name + "…";
    form.classList.add("busy");
    form.submit();
  }

  input.addEventListener("change", function () { send(input.files[0]); });

  ["dragenter", "dragover"].forEach(function (name) {
    form.addEventListener(name, function (e) { e.preventDefault(); form.classList.add("over"); });
  });
  ["dragleave", "drop"].forEach(function (name) {
    form.addEventListener(name, function (e) { e.preventDefault(); form.classList.remove("over"); });
  });
  form.addEventListener("drop", function (e) {
    var files = e.dataTransfer && e.dataTransfer.files;
    if (!files || !files.length) return;
    input.files = files;
    send(files[0]);
  });

  // Back from the bridge with an error, or from the browser's back button after sending.
  var code = new URLSearchParams(location.search).get("upload_error");
  if (code) {
    showError(MESSAGES[code] || MESSAGES.missing);
    history.replaceState(null, "", location.pathname + location.hash);
  }
  window.addEventListener("pageshow", function () {
    form.classList.remove("busy");
    title.textContent = "Drop your CSV here";
  });
})();
