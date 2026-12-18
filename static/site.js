(() => {
  "use strict";

  // 1. Hex decrypt headline animation
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  document.querySelectorAll("[data-decrypt]").forEach((el) => {
    if (reduced) return;
    const text = el.textContent;
    const chars = "0123456789abcdef#$%&*<>/_";
    let progress = 0;
    el.setAttribute("aria-label", text);
    el.classList.add("locked");
    const timer = setInterval(() => {
      progress += 0.42;
      el.textContent = [...text]
        .map((ch, idx) =>
          idx < progress || ch === " " ? ch : chars[(Math.random() * chars.length) | 0]
        )
        .join("");
      if (progress >= text.length) {
        el.textContent = text;
        clearInterval(timer);
        el.classList.remove("locked");
      }
    }, 30);
  });

  // 2. Dismissible flash messages (animated M3 snackbar exit)
  document.querySelectorAll("[data-dismiss]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const flash = btn.closest("[data-flash]");
      if (!flash) return;
      if (reduced) {
        flash.remove();
        return;
      }
      flash.classList.add("is-leaving");
      flash.addEventListener("animationend", () => flash.remove(), { once: true });
    });
  });

  // 2b. M3 Scroll-Aware Top App Bar & Linear Reading Progress Indicator
  const header = document.querySelector(".site-header");
  const progressBar = document.querySelector("[data-read-progress]");
  const updateScrollUI = () => {
    const y = window.scrollY || 0;
    if (header) header.classList.toggle("is-scrolled", y > 8);
    if (progressBar) {
      const scrollable = document.documentElement.scrollHeight - window.innerHeight;
      progressBar.value = scrollable > 0 ? Math.min(100, Math.max(0, (y / scrollable) * 100)) : 0;
    }
  };
  window.addEventListener("scroll", updateScrollUI, { passive: true });
  updateScrollUI();

  // 2c. M3 Ripple Effect (100% CSP-safe, zero inline styles)
  if (!reduced) {
    const rippleSelector =
      "button, .btn, .post-card, .tab-btn, .filter-pill, .segmented-btn, .nav-links a, .nav-brand, .post-nav a, .md-fab";
    document.addEventListener("pointerdown", (e) => {
      const target = e.target.closest(rippleSelector);
      if (!target || target.disabled) return;
      const old = target.querySelector(".md-ripple");
      if (old) old.remove();
      const wave = document.createElement("span");
      wave.className = "md-ripple";
      wave.setAttribute("aria-hidden", "true");
      target.appendChild(wave);
      wave.addEventListener("animationend", () => wave.remove(), { once: true });
    });
  }

  // 3. Confirmation prompts on ALL destructive forms
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (!confirm(form.dataset.confirm)) {
        e.preventDefault();
      }
    });
  });

  // 4. Copy-to-clipboard buttons (hashes & image embed snippets)
  document.querySelectorAll("[data-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const value = btn.dataset.copy || "";
      const original = btn.textContent;
      try {
        await navigator.clipboard.writeText(value);
        btn.textContent = "Copied";
      } catch {
        const tmp = document.createElement("textarea");
        tmp.value = value;
        tmp.setAttribute("readonly", "");
        document.body.appendChild(tmp);
        tmp.select();
        document.execCommand("copy");
        tmp.remove();
        btn.textContent = "Copied";
      }
      setTimeout(() => {
        btn.textContent = original;
      }, 1400);
    });
  });

  // 5. Admin dashboard tabs with hash persistence
  const tabBar = document.querySelector("[data-tabs]");
  if (tabBar) {
    const buttons = [...tabBar.querySelectorAll("[data-tab-target]")];
    const panels = [...document.querySelectorAll("[data-tab-panel]")];

    const activate = (name, updateHash) => {
      const target = buttons.some((b) => b.dataset.tabTarget === name) ? name : buttons[0].dataset.tabTarget;
      buttons.forEach((b) => {
        const active = b.dataset.tabTarget === target;
        b.classList.toggle("is-active", active);
        b.setAttribute("aria-selected", active ? "true" : "false");
      });
      panels.forEach((p) => {
        p.classList.toggle("hidden", p.dataset.tabPanel !== target);
      });
      if (updateHash && history.replaceState) {
        history.replaceState(null, "", "#" + target);
      }
    };

    buttons.forEach((b) => {
      b.addEventListener("click", () => activate(b.dataset.tabTarget, true));
    });

    const initial = (location.hash || "").replace("#", "");
    activate(initial || "posts", false);
  }

  // 6. Admin post filter & search
  const postList = document.querySelector("[data-post-list]");
  if (postList) {
    const rows = [...postList.querySelectorAll(".admin-row")];
    const filterBtns = [...document.querySelectorAll("[data-filter]")];
    const searchInput = document.querySelector("[data-post-search]");
    const noResults = document.querySelector("[data-no-results]");
    let currentFilter = "all";

    const applyFilters = () => {
      const q = (searchInput?.value || "").trim().toLowerCase();
      let visible = 0;
      rows.forEach((row) => {
        const statusOk = currentFilter === "all" || row.dataset.status === currentFilter;
        const queryOk = !q || (row.dataset.search || "").includes(q);
        const show = statusOk && queryOk;
        row.classList.toggle("hidden", !show);
        if (show) visible += 1;
      });
      if (noResults) noResults.classList.toggle("hidden", visible > 0);
    };

    filterBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        currentFilter = btn.dataset.filter;
        filterBtns.forEach((b) => b.classList.toggle("is-active", b === btn));
        applyFilters();
      });
    });

    searchInput?.addEventListener("input", applyFilters);
  }

  // 7. Live theme preview in Admin Settings
  document.querySelectorAll("[data-theme-preview]").forEach((radio) => {
    radio.addEventListener("change", () => {
      if (radio.checked) {
        document.documentElement.setAttribute("data-theme", radio.value);
      }
    });
  });

  // 8. Dropzone visual highlight & single-file label (used on fonts + md + images)
  document.querySelectorAll("[data-dropzone]").forEach((zone) => {
    const input = zone.querySelector('input[type="file"]');
    const label = zone.querySelector("[data-file-label]");

    ["dragenter", "dragover"].forEach((ev) => {
      zone.addEventListener(ev, () => zone.classList.add("is-dragover"));
    });
    ["dragleave", "drop"].forEach((ev) => {
      zone.addEventListener(ev, () => zone.classList.remove("is-dragover"));
    });

    if (input && label) {
      input.addEventListener("change", () => {
        if (input.files && input.files.length > 0) {
          label.textContent = input.files[0].name;
        } else {
          label.textContent = "No file selected";
        }
      });
    }
  });

  // 9. Post editor: mutually exclusive Write / Paste vs Upload .md
  const editorForm = document.querySelector("[data-editor-form]");
  if (editorForm) {
    const modeInput = editorForm.querySelector("[data-mode-input]");
    const modeBtns = [...editorForm.querySelectorAll("[data-mode-btn]")];
    const modePanels = [...editorForm.querySelectorAll("[data-mode-panel]")];
    const textarea = editorForm.querySelector("[data-md-textarea]");
    const mdFile = editorForm.querySelector("[data-md-file]");
    const mdSelected = editorForm.querySelector("[data-md-selected]");
    const mdFilename = editorForm.querySelector("[data-md-filename]");
    const mdClear = editorForm.querySelector("[data-md-clear]");
    const wordCount = editorForm.querySelector("[data-word-count]");
    const imgInput = editorForm.querySelector("[data-img-input]");
    const imgPreview = editorForm.querySelector("[data-img-preview]");

    const formatSize = (bytes) => {
      if (bytes < 1024) return `${bytes} B`;
      return `${(bytes / 1024).toFixed(1)} KB`;
    };

    const updateWordCount = () => {
      if (!wordCount) return;
      if (modeInput?.value === "upload") {
        if (mdFile?.files?.length) {
          wordCount.textContent = `File ready · ${formatSize(mdFile.files[0].size)}`;
        } else {
          wordCount.textContent = "Upload mode active";
        }
        return;
      }
      const text = (textarea?.value || "").trim();
      const words = text ? text.split(/\s+/).length : 0;
      const mins = Math.max(1, Math.round(words / 220));
      wordCount.textContent = `${words} word${words === 1 ? "" : "s"} · ${mins} min read`;
    };

    const setMode = (mode) => {
      if (modeInput) modeInput.value = mode;
      modeBtns.forEach((btn) => {
        btn.classList.toggle("is-active", btn.dataset.modeBtn === mode);
      });
      modePanels.forEach((panel) => {
        panel.classList.toggle("hidden", panel.dataset.modePanel !== mode);
      });
      if (mode === "upload") {
        if (textarea) textarea.disabled = true;
        if (mdFile) mdFile.disabled = false;
      } else {
        if (textarea) textarea.disabled = false;
        if (mdFile) {
          mdFile.value = "";
          mdFile.disabled = true;
        }
        if (mdSelected) mdSelected.classList.add("hidden");
      }
      updateWordCount();
    };

    modeBtns.forEach((btn) => {
      btn.addEventListener("click", () => setMode(btn.dataset.modeBtn));
    });

    mdFile?.addEventListener("change", () => {
      if (mdFile.files && mdFile.files.length > 0) {
        const file = mdFile.files[0];
        if (mdFilename) mdFilename.textContent = `${file.name} (${formatSize(file.size)})`;
        mdSelected?.classList.remove("hidden");
      } else {
        mdSelected?.classList.add("hidden");
      }
      updateWordCount();
    });

    mdClear?.addEventListener("click", () => {
      if (mdFile) mdFile.value = "";
      mdSelected?.classList.add("hidden");
      updateWordCount();
    });

    textarea?.addEventListener("input", updateWordCount);

    imgInput?.addEventListener("change", () => {
      if (!imgPreview) return;
      imgPreview.innerHTML = "";
      const files = [...(imgInput.files || [])];
      if (!files.length) {
        imgPreview.classList.add("hidden");
        return;
      }
      files.forEach((file) => {
        const chip = document.createElement("span");
        chip.className = "file-chip";
        chip.textContent = `${file.name} (${formatSize(file.size)})`;
        imgPreview.appendChild(chip);
      });
      imgPreview.classList.remove("hidden");
    });

    // Initialize current mode & counts cleanly
    setMode(modeInput?.value || "write");
  }
})();
