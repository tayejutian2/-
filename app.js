(() => {
  const DATA_URL = "data/news.json";
  const KNOWN_TAGS = new Set(["試合結果", "移籍", "怪我", "監督会見", "その他"]);

  const DETAIL_CONFIG = [
    {
      key: "tactics_or_numbers",
      label: "戦術・数字",
      className: "",
      iconPath:
        '<path d="M4 19h16M7 15v-4m5 4V7m5 8v-6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    },
    {
      key: "quotes",
      label: "コメント",
      className: "detail-item--quote",
      iconPath:
        '<path d="M21 12a8 8 0 0 1-8 8H5l2.3-3.5A8 8 0 1 1 21 12Z" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    },
    {
      key: "outlook",
      label: "今後の見通し",
      className: "",
      iconPath:
        '<path d="M5 12h14m-5-5 5 5-5 5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
    },
  ];

  const newsListEl = document.getElementById("news-list");
  const lastUpdatedEl = document.getElementById("last-updated");
  const listStatusEl = document.getElementById("list-status");
  const filterChipsEl = document.getElementById("filter-chips");

  let allArticles = [];
  let activeTag = "ALL";

  function sanitizeUrl(url) {
    if (typeof url !== "string") return "";
    const trimmed = url.trim();
    if (trimmed.startsWith("https://") || trimmed.startsWith("http://")) {
      return trimmed;
    }
    return "";
  }

  function normalizeTag(tag) {
    return KNOWN_TAGS.has(tag) ? tag : "その他";
  }

  function createSvg(innerMarkup, className = "") {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("aria-hidden", "true");
    if (className) svg.setAttribute("class", className);
    svg.innerHTML = innerMarkup;
    return svg;
  }

  function renderStateBox(title, message) {
    newsListEl.innerHTML = "";
    const box = document.createElement("div");
    box.className = "state-box";

    const h2 = document.createElement("h2");
    h2.textContent = title;
    const p = document.createElement("p");
    p.textContent = message;

    box.append(h2, p);
    newsListEl.appendChild(box);
  }

  function buildCard(article, index) {
    const card = document.createElement("article");
    card.className = "news-card";

    const panelId = `article-details-${index}`;
    const tagText = normalizeTag(article.tag);

    // Top clickable summary trigger
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "card-trigger";
    trigger.setAttribute("aria-expanded", "false");
    trigger.setAttribute("aria-controls", panelId);

    // Meta row: tag + published date
    const meta = document.createElement("div");
    meta.className = "card-meta";

    const tagBadge = document.createElement("span");
    tagBadge.className = "tag-badge";
    tagBadge.dataset.tag = tagText;
    tagBadge.textContent = tagText;

    const published = document.createElement("time");
    published.className = "card-date";
    published.textContent = article.published || "";

    meta.append(tagBadge, published);

    // Title
    const title = document.createElement("h2");
    title.className = "card-title";
    title.textContent = article.title_ja || "(タイトルなし)";

    // 3-line summary
    const summaryList = document.createElement("ul");
    summaryList.className = "summary-list";
    const lines = Array.isArray(article.summary_3lines) ? article.summary_3lines : [];
    lines.forEach((line) => {
      if (typeof line === "string" && line.trim()) {
        const li = document.createElement("li");
        li.textContent = line.trim();
        summaryList.appendChild(li);
      }
    });

    // Expand hint
    const hint = document.createElement("div");
    hint.className = "card-toggle-hint";
    const hintText = document.createElement("span");
    hintText.textContent = "詳細を見る";
    const chevron = createSvg(
      '<path d="M6 9l6 6 6-6" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
      "chevron-icon"
    );
    hint.append(hintText, chevron);

    trigger.append(meta, title, summaryList, hint);

    // Accordion details panel
    const accordion = document.createElement("div");
    accordion.className = "card-accordion";
    accordion.id = panelId;

    const accordionInner = document.createElement("div");
    accordionInner.className = "card-accordion-inner";

    const detailsContainer = document.createElement("div");
    detailsContainer.className = "card-details";

    const details = article.details && typeof article.details === "object" ? article.details : {};
    const detailBlocks = document.createElement("div");
    detailBlocks.className = "detail-blocks";

    let detailCount = 0;
    DETAIL_CONFIG.forEach(({ key, label, className, iconPath }) => {
      const value = details[key];
      if (typeof value !== "string" || !value.trim()) return;

      detailCount += 1;
      const item = document.createElement("div");
      item.className = `detail-item ${className}`.trim();

      const heading = document.createElement("h3");
      heading.className = "detail-heading";
      heading.append(createSvg(iconPath), document.createTextNode(label));

      const text = document.createElement("p");
      text.className = "detail-text";
      text.textContent = value.trim();

      item.append(heading, text);
      detailBlocks.appendChild(item);
    });

    if (detailCount > 0) {
      detailsContainer.appendChild(detailBlocks);
    } else {
      const note = document.createElement("p");
      note.className = "detail-empty-note";
      note.textContent = "補足詳細は元記事よりご確認ください。";
      detailsContainer.appendChild(note);
    }

    const safeUrl = sanitizeUrl(article.url);
    if (safeUrl) {
      const linkBtn = document.createElement("a");
      linkBtn.className = "source-link-btn";
      linkBtn.href = safeUrl;
      linkBtn.target = "_blank";
      linkBtn.rel = "noopener noreferrer";
      linkBtn.append(
        document.createTextNode("Sky Sportsで元記事を読む"),
        createSvg(
          '<path d="M14 5h5v5M19 5l-9 9M17 13v5a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1h5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        )
      );
      detailsContainer.appendChild(linkBtn);
    }

    accordionInner.appendChild(detailsContainer);
    accordion.appendChild(accordionInner);

    trigger.addEventListener("click", () => {
      const isOpen = card.classList.toggle("is-open");
      trigger.setAttribute("aria-expanded", String(isOpen));
      hintText.textContent = isOpen ? "詳細を閉じる" : "詳細を見る";
    });

    card.append(trigger, accordion);
    return card;
  }

  function renderArticles() {
    const filtered =
      activeTag === "ALL"
        ? allArticles
        : allArticles.filter((item) => normalizeTag(item.tag) === activeTag);

    if (activeTag === "ALL") {
      listStatusEl.textContent = `最新 ${filtered.length} 件を表示中（タップで詳細を展開）`;
    } else {
      listStatusEl.textContent = `「${activeTag}」 ${filtered.length} 件を表示中`;
    }

    if (filtered.length === 0) {
      renderStateBox(
        "該当する記事がありません",
        activeTag === "ALL"
          ? "ニュースデータがまだありません。次回の自動更新をお待ちください。"
          : `現在「${activeTag}」に該当する最新記事はありません。`
      );
      return;
    }

    newsListEl.innerHTML = "";
    const fragment = document.createDocumentFragment();
    filtered.forEach((article, idx) => {
      fragment.appendChild(buildCard(article, idx));
    });
    newsListEl.appendChild(fragment);
  }

  function setupFilters() {
    if (!filterChipsEl) return;
    filterChipsEl.addEventListener("click", (event) => {
      const button = event.target.closest(".filter-chip");
      if (!button) return;

      activeTag = button.dataset.tag || "ALL";
      filterChipsEl.querySelectorAll(".filter-chip").forEach((chip) => {
        const selected = chip === button;
        chip.classList.toggle("is-active", selected);
        chip.setAttribute("aria-selected", String(selected));
      });
      renderArticles();
    });
  }

  async function init() {
    setupFilters();

    try {
      const response = await fetch(`${DATA_URL}?v=${Date.now()}`, {
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      const data = await response.json();
      lastUpdatedEl.textContent = data.updated_at ? `${data.updated_at} (JST)` : "更新日時不明";
      allArticles = Array.isArray(data.articles) ? data.articles : [];
      renderArticles();
    } catch (error) {
      console.error("Failed to load news:", error);
      lastUpdatedEl.textContent = "読み込みエラー";
      listStatusEl.textContent = "";
      renderStateBox(
        "ニュースの読み込みに失敗しました",
        "通信状態をご確認のうえ、ページを再読み込みしてください。"
      );
    }
  }

  init();
})();
