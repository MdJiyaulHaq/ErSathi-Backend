/**
 * Confirm dialog for Unfold row/detail action chips.
 *
 * Any action link carrying `data-modal` opens a confirm dialog instead
 * of navigating immediately:
 *
 *   <a href="…" data-modal
 *      data-title="Approve"          — dialog heading (default "Confirm")
 *      data-message="…"              — body copy (default "Please confirm.")
 *      data-confirm="Approve"        — button label (default "Confirm")
 *      data-field="decision_note">   — optional: adds a required reason
 *                                     textarea and submits via POST
 *
 * Without `data-field` the confirm simply navigates to the link's href
 * (the action executes on GET, matching Unfold's action semantics).
 * With `data-field` a hidden form POSTs to the same URL — the reason
 * field name comes from the attribute value, so one script serves
 * every action (reject_comment for questions, decision_note for
 * applications, none for plain confirms).
 *
 * Progressive enhancement: without JS the links still navigate to
 * the action's GET page — nothing breaks.
 */
(function () {
  "use strict";

  function csrfToken() {
    const input = document.querySelector("[name=csrfmiddlewaretoken]");
    if (input) return input.value;
    const match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? match[1] : "";
  }

  const CHIP =
    "px-4 py-2 rounded-default text-sm font-semibold " +
    "min-w-[80px] text-center inline-flex justify-center";

  function build() {
    const overlay = document.createElement("div");
    overlay.id = "action-modal";
    overlay.style.cssText =
      "position:fixed;inset:0;z-index:1000;display:none;" +
      "align-items:center;justify-content:center;" +
      "background:rgba(15,15,20,.45);backdrop-filter:blur(2px);";

    overlay.innerHTML =
      '<div class="bg-white border border-base-200 rounded-default shadow-xl ' +
      'p-6 w-[26rem] max-w-[92vw] dark:bg-base-800 dark:border-base-700">' +
      '  <h2 id="action-modal-title" class="text-base font-semibold ' +
      'text-font-important-light dark:text-font-important-dark"></h2>' +
      '  <p id="action-modal-message" class="mt-1 text-[13px] ' +
      'text-ink-secondary dark:text-font-default-dark"></p>' +
      '  <textarea id="action-modal-note" rows="4" ' +
      'class="mt-3 w-full rounded-default border border-base-300 px-3 py-2 ' +
      'text-sm bg-white dark:bg-base-900 dark:border-base-700 ' +
      'dark:text-font-default-dark hidden" ' +
      'placeholder="Reason…"></textarea>' +
      '  <div class="mt-4 flex justify-end gap-2">' +
      '    <button type="button" id="action-modal-cancel" ' +
      'class="' + CHIP + ' text-ink-secondary hover:bg-base-100 ' +
      'dark:text-font-default-dark dark:hover:bg-base-700">Cancel</button>' +
      '    <button type="button" id="action-modal-confirm" ' +
      'class="' + CHIP + ' text-white bg-primary-600 ' +
      'hover:bg-primary-700 disabled:opacity-40">Confirm</button>' +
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
    if (!document.querySelector("a[data-modal]")) return;

    const overlay = build();
    const title = overlay.querySelector("#action-modal-title");
    const message = overlay.querySelector("#action-modal-message");
    const note = overlay.querySelector("#action-modal-note");
    const confirm = overlay.querySelector("#action-modal-confirm");
    const cancel = overlay.querySelector("#action-modal-cancel");
    let target = null; // { url, field|null }

    function open(link) {
      target = {
        url: link.getAttribute("href"),
        field: link.dataset.field || null,
      };
      title.textContent = link.dataset.title || "Confirm";
      message.textContent = link.dataset.message || "Please confirm.";
      confirm.textContent = link.dataset.confirm || "Confirm";

      if (target.field) {
        note.classList.remove("hidden");
        note.value = "";
        confirm.disabled = true;
      } else {
        note.classList.add("hidden");
        confirm.disabled = false;
      }

      overlay.style.display = "flex";
      if (target.field) note.focus();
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

      // Reason actions POST a hidden form; plain confirms just navigate.
      if (!target.field) {
        window.location.href = target.url;
        return;
      }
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

    // Delegated — Alpine teleports row dropdowns into <body>.
    document.addEventListener("click", function (e) {
      const link = e.target.closest("a[data-modal]");
      if (!link) return;
      e.preventDefault();
      open(link);
    });
  });
})();
