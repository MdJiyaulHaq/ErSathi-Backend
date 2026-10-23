/**
 * Reject-with-reason modal for Unfold row/detail actions.
 *
 * Any action link carrying `data-reject` opens this dialog instead of
 * navigating. Confirm submits a POST to the link's own URL — the
 * reason field name comes from `data-field` (e.g. `reject_comment`
 * for questions, `decision_note` for role applications), so one
 * script serves every reject action.
 *
 * Progressive enhancement: without JS the link still navigates to the
 * action's GET page (the standalone reason form) — nothing breaks.
 */
(function () {
  "use strict";

  function csrfToken() {
    const input = document.querySelector("[name=csrfmiddlewaretoken]");
    if (input) return input.value;
    const match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? match[1] : "";
  }

  function build() {
    const overlay = document.createElement("div");
    overlay.id = "reject-modal";
    overlay.style.cssText =
      "position:fixed;inset:0;z-index:1000;display:none;" +
      "align-items:center;justify-content:center;" +
      "background:rgba(15,15,20,.45);backdrop-filter:blur(2px);";

    overlay.innerHTML =
      '<div class="bg-white border border-base-200 rounded-default shadow-xl ' +
      'p-6 w-[26rem] max-w-[92vw] dark:bg-base-800 dark:border-base-700">' +
      '  <h2 class="text-base font-semibold text-font-important-light ' +
      'dark:text-font-important-dark" id="reject-modal-title">Reject</h2>' +
      '  <p class="mt-1 text-[13px] text-ink-secondary dark:text-font-default-dark">' +
      "    A reason is required — the recipient sees it in their notification." +
      "  </p>" +
      '  <textarea id="reject-modal-note" rows="4" ' +
      'class="mt-3 w-full rounded-default border border-base-300 px-3 py-2 ' +
      'text-sm bg-white dark:bg-base-900 dark:border-base-700 ' +
      'dark:text-font-default-dark" placeholder="Reason…"></textarea>' +
      '  <div class="mt-4 flex justify-end gap-2">' +
      '    <button type="button" id="reject-modal-cancel" ' +
      'class="px-4 py-2 rounded-default text-sm font-medium ' +
      'text-ink-secondary hover:bg-base-100 dark:text-font-default-dark ' +
      'dark:hover:bg-base-700">Cancel</button>' +
      '    <button type="button" id="reject-modal-confirm" disabled ' +
      'class="px-4 py-2 rounded-default text-sm font-semibold text-white ' +
      'bg-red-600 hover:bg-red-700 disabled:opacity-40">Reject</button>' +
      "  </div>" +
      "</div>";

    document.body.appendChild(overlay);
    return overlay;
  }

  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }

  ready(function () {
    const links = document.querySelectorAll("a[data-reject]");
    if (!links.length) return;

    const overlay = build();
    const note = overlay.querySelector("#reject-modal-note");
    const title = overlay.querySelector("#reject-modal-title");
    const confirm = overlay.querySelector("#reject-modal-confirm");
    const cancel = overlay.querySelector("#reject-modal-cancel");
    let target = null; // { url, field }

    function open(link) {
      target = {
        url: link.getAttribute("href"),
        field: link.dataset.field || "reject_comment",
      };
      title.textContent = link.dataset.title || "Reject";
      confirm.textContent = link.dataset.confirm || "Reject";
      note.value = "";
      confirm.disabled = true;
      overlay.style.display = "flex";
      note.focus();
    }

    function close() {
      overlay.style.display = "none";
      target = null;
    }

    note.addEventListener("input", function () {
      confirm.disabled = !note.value.trim();
    });
    cancel.addEventListener("click", close);
    overlay.addEventListener("click", function (e) {
      if (e.target === overlay) close();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && target) close();
    });

    confirm.addEventListener("click", function () {
      if (!target) return;
      const form = document.createElement("form");
      form.method = "post";
      form.action = target.url;

      const token = document.createElement("input");
      token.type = "hidden";
      token.name = "csrfmiddlewaretoken";
      token.value = csrfToken();
      form.appendChild(token);

      const reason = document.createElement("input");
      reason.type = "hidden";
      reason.name = target.field;
      reason.value = note.value.trim();
      form.appendChild(reason);

      document.body.appendChild(form);
      form.submit();
    });

    // Intercept any reject action link — present or future (Alpine
    // teleports the row dropdown into <body>, so delegate on document).
    document.addEventListener("click", function (e) {
      const link = e.target.closest("a[data-reject]");
      if (!link) return;
      e.preventDefault();
      open(link);
    });
  });
})();
