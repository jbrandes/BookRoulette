// Book Roulette: loading feedback, in-page downloads, and reader settings.
(function () {
  "use strict";

  var loader = document.getElementById("loader");
  var loaderTitle = document.getElementById("loader-title");
  var loaderHint = document.getElementById("loader-hint");
  var toast = document.getElementById("toast");
  var timers = [];

  var MESSAGES = {
    read: ["Spinning the wheel…", "Pulling a book off the shelf…", "Dusting off the cover…", "Turning to page one…"],
    txt: ["Spinning the wheel…", "Pulling a book off the shelf…", "Packing up your .txt…"],
    epub: ["Spinning the wheel…", "Pulling a book off the shelf…", "Binding your EPUB…"]
  };
  var HINTS = [
    [0, "Picking from 70,000+ public-domain books."],
    [6000, "Project Gutenberg can take a few seconds. Hang tight."],
    [15000, "Big books take longer to arrive. Almost there…"],
    [30000, "This one is taking a while. You can keep waiting or try again."]
  ];

  function clearTimers() { timers.forEach(clearTimeout); timers = []; }

  function showLoader(kind) {
    if (!loader) return;
    clearTimers();
    var msgs = MESSAGES[kind] || MESSAGES.read;
    loaderTitle.textContent = msgs[0];
    msgs.slice(1).forEach(function (m, i) {
      timers.push(setTimeout(function () { loaderTitle.textContent = m; }, 1800 * (i + 1)));
    });
    HINTS.forEach(function (h) {
      timers.push(setTimeout(function () { loaderHint.textContent = h[1]; }, h[0]));
    });
    loader.classList.add("is-active");
    loader.setAttribute("aria-hidden", "false");
  }

  function hideLoader() {
    if (!loader) return;
    clearTimers();
    loader.classList.remove("is-active");
    loader.setAttribute("aria-hidden", "true");
  }

  function showToast(text) {
    if (!toast) return;
    toast.textContent = text;
    toast.classList.add("is-visible");
    setTimeout(function () { toast.classList.remove("is-visible"); }, 4000);
  }

  function filenameFrom(resp, fallback) {
    var cd = resp.headers.get("Content-Disposition") || "";
    var m = /filename="?([^";]+)"?/i.exec(cd);
    return m ? m[1] : fallback;
  }

  function saveBlob(blob, name) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
  }

  // Forms marked data-loading show the overlay. Download forms are sent with
  // fetch so the overlay can close once the file arrives; without JS they
  // still work as ordinary form posts.
  document.querySelectorAll("form[data-loading]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      var kind = form.getAttribute("data-loading");
      showLoader(kind);
      if (kind === "read" || !window.fetch) return; // normal navigation

      e.preventDefault();
      fetch(form.action, { method: "POST" })
        .then(function (resp) {
          if (!resp.ok) throw new Error("HTTP " + resp.status);
          var name = filenameFrom(resp, "book." + kind);
          return resp.blob().then(function (b) { return [b, name]; });
        })
        .then(function (r) {
          saveBlob(r[0], r[1]);
          hideLoader();
          showToast("Downloaded " + r[1]);
        })
        .catch(function () {
          hideLoader();
          showToast("Couldn't reach Project Gutenberg. Please try again.");
        });
    });
  });

  // Coming back with the Back button should never leave the overlay up.
  window.addEventListener("pageshow", hideLoader);

  // ---------- Reader ----------
  var reader = document.querySelector(".reader");
  if (!reader) return;

  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };

  // Theme
  var THEMES = ["sepia", "light", "dark"];
  var theme = store.get("br-theme") || "sepia";
  document.documentElement.setAttribute("data-theme", theme);
  var themeBtn = document.getElementById("theme-btn");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      theme = THEMES[(THEMES.indexOf(theme) + 1) % THEMES.length];
      document.documentElement.setAttribute("data-theme", theme);
      store.set("br-theme", theme);
      themeBtn.setAttribute("aria-label", "Theme: " + theme);
      themeBtn.title = "Theme: " + theme;
    });
  }

  // Text size
  var size = parseInt(store.get("br-size"), 10) || 19;
  function applySize() { reader.style.setProperty("--r-size", size + "px"); store.set("br-size", size); }
  applySize();
  var smaller = document.getElementById("size-down");
  var bigger = document.getElementById("size-up");
  if (smaller) smaller.addEventListener("click", function () { size = Math.max(14, size - 1); applySize(); });
  if (bigger) bigger.addEventListener("click", function () { size = Math.min(28, size + 1); applySize(); });

  // .txt of the book on screen, built from the page itself (no extra fetch).
  var txtBtn = document.getElementById("txt-btn");
  var text = document.getElementById("book-text");
  if (txtBtn && text) {
    txtBtn.addEventListener("click", function () {
      var base = (txtBtn.getAttribute("data-title") || "book").replace(/[^A-Za-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60) || "book";
      var name = base + ".txt";
      saveBlob(new Blob([text.textContent], { type: "text/plain;charset=utf-8" }), name);
      showToast("Downloaded " + name);
    });
  }

  // Reading progress + show the title in the bar once the heading scrolls away.
  var bar = document.getElementById("progress");
  var head = document.querySelector(".book-head");
  var barTitle = document.querySelector(".topbar-title");
  var ticking = false;
  function onScroll() {
    var doc = document.documentElement;
    var max = doc.scrollHeight - doc.clientHeight;
    if (bar) bar.style.width = (max > 0 ? (doc.scrollTop / max) * 100 : 0) + "%";
    if (head && barTitle) barTitle.classList.toggle("is-visible", head.getBoundingClientRect().bottom < 60);
    ticking = false;
  }
  window.addEventListener("scroll", function () {
    if (!ticking) { ticking = true; requestAnimationFrame(onScroll); }
  }, { passive: true });
  onScroll();
})();
