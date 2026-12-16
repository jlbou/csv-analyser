// Copy buttons next to the share and delete links (web/templates/share_done.html).
// Without this script (or without clipboard access) the links can still be selected and copied.
(function () {
  "use strict";
  var texts = document.getElementById("copy-texts");
  var status = document.querySelector(".copy-status");

  function say(message) {
    if (status) status.textContent = message;
  }

  function selectText(element) {
    var range = document.createRange();
    range.selectNodeContents(element);
    var selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
  }

  document.querySelectorAll(".copy-button").forEach(function (button) {
    var target = document.getElementById(button.dataset.copy);
    if (!target) return;
    button.hidden = false;
    var label = button.textContent;
    button.addEventListener("click", function () {
      var done = function () {
        button.textContent = texts.dataset.copied;
        button.classList.add("copied");
        say(texts.dataset.copied);
        setTimeout(function () {
          button.textContent = label;
          button.classList.remove("copied");
        }, 2000);
      };
      var failed = function () {
        selectText(target);  // at least ready for Ctrl+C
        say(texts.dataset.failed);
      };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(target.textContent.trim()).then(done, failed);
      } else {
        failed();
      }
    });
  });
})();
