const state = {
  catalog: null,
  activeCatId: "claude-pro",
  activePreset: "claude-pro-kyc",
  search: "",
  onlyVerified: true,
  onlyLowRisk: false,
  onlyEscrow: false,
  onlyFullMonth: false,
  excludeFamily: false,
  sortBy: "safe-price",
};

const PRESETS = {
  "claude-pro-kyc": {
    catId: "claude-pro",
    search: "",
    onlyVerified: true,
    onlyLowRisk: false,
    onlyEscrow: false,
    onlyFullMonth: false,
    excludeFamily: false,
    sortBy: "safe-price",
  },
  "claude-team": {
    catId: "claude-team",
    search: "",
    onlyVerified: true,
    onlyLowRisk: false,
    onlyEscrow: false,
    onlyFullMonth: false,
    excludeFamily: false,
    sortBy: "safe-price",
  },
  "skydive-pro": {
    catId: "gpt-pro-100",
    search: "",
    onlyVerified: false,
    onlyLowRisk: true,
    onlyEscrow: true,
    onlyFullMonth: true,
    excludeFamily: true,
    sortBy: "safe-price",
  },
  "ultra-value": {
    catId: "gemini-ultra-20x",
    search: "",
    onlyVerified: false,
    onlyLowRisk: true,
    onlyEscrow: true,
    onlyFullMonth: true,
    excludeFamily: false,
    sortBy: "price-asc",
  },
  "ultra-solo": {
    catId: "gemini-ultra-20x",
    search: "",
    onlyVerified: false,
    onlyLowRisk: true,
    onlyEscrow: true,
    onlyFullMonth: true,
    excludeFamily: true,
    sortBy: "price-asc",
  },
  "team-5x": {
    catId: "gpt-team-5x",
    search: "",
    onlyVerified: false,
    onlyLowRisk: true,
    onlyEscrow: true,
    onlyFullMonth: false,
    excludeFamily: false,
    sortBy: "safe-price",
  },
  "free-sms": {
    catId: "gpt-free",
    search: "gmail",
    onlyVerified: false,
    onlyLowRisk: true,
    onlyEscrow: true,
    onlyFullMonth: false,
    excludeFamily: false,
    sortBy: "price-asc",
  },
};

const ESCROW_SET = new Set(["16688", "链动小铺", "云猫寄售"]);

function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatPrice(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "-";
  const num = Number(val);
  return Number.isInteger(num) ? `¥${num}` : `¥${num.toFixed(2)}`;
}

function effectivePrice(item) {
  return item.checkoutPrice !== undefined && item.checkoutPrice !== null
    ? Number(item.checkoutPrice)
    : Number(item.price);
}

function formatSyncTime(iso) {
  if (!iso) return "未知";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function getActiveCategory() {
  if (!state.catalog) return null;
  return state.catalog.categories.find((c) => c.id === state.activeCatId) || state.catalog.categories[0];
}

function syncFilterInputs() {
  document.getElementById("searchInput").value = state.search;
  document.getElementById("filterVerified").checked = state.onlyVerified;
  document.getElementById("filterLowRisk").checked = state.onlyLowRisk;
  document.getElementById("filterEscrow").checked = state.onlyEscrow;
  document.getElementById("filterFullMonth").checked = state.onlyFullMonth;
  document.getElementById("filterNoFamily").checked = state.excludeFamily;
  document.getElementById("sortSelect").value = state.sortBy;

  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.preset === state.activePreset);
  });
}

function renderTabs() {
  const container = document.getElementById("categoryTabs");
  container.innerHTML = state.catalog.categories
    .map((cat) => {
      const active = cat.id === state.activeCatId ? "active" : "";
      return `<button type="button" role="tab" aria-selected="${cat.id === state.activeCatId}" class="cat-tab ${active}" data-cat="${escapeHtml(cat.id)}">${escapeHtml(cat.label)} (${cat.totalInStock})</button>`;
    })
    .join("");

  container.querySelectorAll(".cat-tab").forEach((btn) => {
    if (btn.dataset.cat === state.activeCatId && state.activePreset) {
      btn.scrollIntoView({ block: "nearest", inline: "center" });
    }
    btn.addEventListener("click", () => {
      state.activeCatId = btn.dataset.cat;
      state.activePreset = null;
      const targetCat = getActiveCategory();
      state.onlyVerified = Boolean(targetCat && targetCat.auditedCount > 0);
      syncFilterInputs();
      renderAll();
    });
  });
}

function renderSummary(cat) {
  const strip = document.getElementById("summaryStrip");
  const isTeam = cat.id === "claude-team";
  const cells = [
    {
      k: isTeam
        ? "6.25x 含封号/母号兜底起"
        : cat.id.startsWith("claude")
          ? "低风险/实测优选起"
          : "低风险最低价 (30天/平台)",
      v: isTeam ? "¥1,200 (¥0保)" : formatPrice(cat.lowestLowRiskPrice),
      cls: isTeam ? "" : "accent",
    },
    {
      k: "全部现货最低实付",
      v: formatPrice(cat.lowestPrice),
      cls: "",
    },
    {
      k: "当前分类中位价",
      v: formatPrice(cat.medianPrice),
      cls: "",
    },
    {
      k: "官网价格参考",
      v: cat.officialRef || "-",
      cls: "",
    },
  ];

  strip.innerHTML = cells
    .map(
      (c) => `<div class="summary-cell"><span class="summary-k">${escapeHtml(c.k)}</span><span class="summary-v ${c.cls}">${escapeHtml(c.v)}</span></div>`
    )
    .join("");
}

function renderGuide(cat) {
  const box = document.getElementById("auditedGuide");
  if (!cat.guide) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }

  const cardsHtml = (cat.guide.cards || [])
    .map((card) => {
      const linksHtml = (card.links || [])
        .map(
          (lk) =>
            `<a class="guide-link" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(lk.label)}</a>`
        )
        .join("");
      return `
        <article class="guide-card">
          <div>
            <span class="guide-badge">${escapeHtml(card.badge)}</span>
            <h3>${escapeHtml(card.heading)}</h3>
            <p>${escapeHtml(card.body)}</p>
          </div>
          ${linksHtml ? `<div class="guide-links">${linksHtml}</div>` : ""}
        </article>
      `;
    })
    .join("");

  const csBtns = (cat.guide.csQuestions || [])
    .map(
      (q, i) =>
        `<button type="button" class="btn-copy-cs" data-cs-idx="${i}">${escapeHtml(q.label)} · 复制提问</button>`
    )
    .join("");

  const hmd = state.catalog.hmdSummary;
  const hmdHtml = hmd
    ? `<p class="hmd-audit-note"><strong>hmd.ngo 黑名单核查范围：</strong>${escapeHtml(hmd.shopsDirectory)} ${escapeHtml(hmd.checkVerified)} ${escapeHtml(hmd.checkPending)}</p>`
    : "";

  box.innerHTML = `
    <div class="guide-head">
      <h2>${escapeHtml(cat.guide.title)}</h2>
      <span class="control-label">实测条目 ${cat.auditedCount || 0} 条 · 下方取消「仅看逐页实测」可看全部报价</span>
    </div>
    <div class="guide-grid">${cardsHtml}</div>
    <div class="guide-footer">
      ${csBtns ? `<div class="cs-bar"><span class="cs-label">下单前核验话术：</span>${csBtns}</div>` : ""}
      ${hmdHtml}
    </div>
  `;
  box.hidden = false;

  box.querySelectorAll(".btn-copy-cs").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const idx = Number(btn.dataset.csIdx);
      const q = cat.guide.csQuestions[idx];
      if (!q) return;
      const orig = btn.textContent;
      try {
        await navigator.clipboard.writeText(q.text);
        btn.textContent = "已复制提问内容";
      } catch {
        window.prompt("复制以下发给客服：", q.text);
      }
      setTimeout(() => {
        btn.textContent = orig;
      }, 1800);
    });
  });
}

function getFilteredItems(cat) {
  const q = state.search.trim().toLowerCase();
  const list = cat.items.filter((item) => {
    if (state.onlyVerified && !item.audited) return false;
    if (state.onlyLowRisk && item.riskTier !== "low") return false;
    if (state.onlyEscrow && !ESCROW_SET.has(item.platform)) return false;
    if (state.onlyFullMonth && (item.warrantyDays === null || item.warrantyDays < 28)) return false;
    if (state.excludeFamily && item.isFamily) return false;
    if (q) {
      const hay = `${item.title} ${item.shopName} ${item.platform} ${item.delivery} ${item.kycBadge || ""} ${item.deposit || ""} ${item.warrantyLabel || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const sorted = [...list];
  if (state.sortBy === "safe-price") {
    const tierWeight = { low: 0, medium: 1, high: 2 };
    sorted.sort((a, b) => {
      const w = tierWeight[a.riskTier] - tierWeight[b.riskTier];
      if (w !== 0) return w;
      const aAud = a.audited ? 0 : 1;
      const bAud = b.audited ? 0 : 1;
      if (aAud !== bAud) return aAud - bAud;
      return effectivePrice(a) - effectivePrice(b);
    });
  } else if (state.sortBy === "price-asc") {
    sorted.sort((a, b) => effectivePrice(a) - effectivePrice(b) || b.riskScore - a.riskScore);
  } else if (state.sortBy === "risk-desc") {
    sorted.sort((a, b) => b.riskScore - a.riskScore || effectivePrice(a) - effectivePrice(b));
  }
  return sorted;
}

function renderWarrantyText(item) {
  if (item.warrantyLabel) return item.warrantyLabel;
  if (item.warrantyDays === 0) {
    if (item.title.includes("到账")) return "仅保到账";
    if (item.title.includes("首登")) return "仅保首登";
    return "无月保";
  }
  if (item.warrantyDays !== null && item.warrantyDays >= 28) {
    return `${item.warrantyDays} 天质保`;
  }
  if (item.warrantyDays !== null) {
    return `${item.warrantyDays} 天`;
  }
  return "未明示";
}

function renderTable(cat) {
  const rows = getFilteredItems(cat);
  const auditedTxt = cat.auditedCount ? ` / 实测 ${cat.auditedCount} 条` : "";
  document.getElementById("resultCount").textContent = `筛选结果：${rows.length} / ${cat.totalInStock} 条现货（低风险 ${cat.lowRiskCount} 条${auditedTxt}）`;
  document.getElementById("categoryNote").textContent = cat.note || "";

  const tbody = document.getElementById("tableBody");
  if (rows.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-state">当前筛选条件下暂无匹配商品，可取消「仅看逐页实测」或「仅看低风险」再试。</td></tr>`;
    return;
  }

  tbody.innerHTML = rows
    .map((item) => {
      const posHtml = item.positives.length
        ? `<span class="reason-pos">${escapeHtml(item.positives.join(" · "))}</span>`
        : "";
      const warnHtml = item.warnings.length
        ? `<span class="reason-warn">${escapeHtml(item.warnings.join(" · "))}</span>`
        : "";
      const reasonLine = [warnHtml, posHtml].filter(Boolean).join(" / ");
      const metaParts = [item.platform];
      if (item.deposit && !item.shopMeta.some((m) => m.includes("保证金"))) {
        metaParts.push(`保证金 ${item.deposit}`);
      }
      metaParts.push(...(item.shopMeta || []).slice(0, 3));
      if (item.hmdStatus) {
        metaParts.push(`hmd: ${item.hmdStatus}`);
      }
      const metaSub = metaParts.filter(Boolean).join(" · ");
      const partnerMark = item.isPartner ? "（合作展示）" : "";

      const eff = effectivePrice(item);
      const feeNote = item.feeNote
        ? `<span class="fee-sub">${escapeHtml(item.feeNote)}</span>`
        : eff !== item.price
          ? `<span class="fee-sub">标价 ${escapeHtml(formatPrice(item.price))}</span>`
          : "";

      const kycBadge = item.kycBadge
        ? `<span class="badge-mini kyc">${escapeHtml(item.kycBadge)}</span>`
        : "";
      const auditBadge = item.audited ? `<span class="badge-mini">逐页实测</span>` : "";

      return `
        <tr>
          <td>
            <div class="status-stack">
              <span class="status-cell status-${escapeHtml(item.riskTier)}">${escapeHtml(item.riskLabel)}</span>
              ${kycBadge}
              ${auditBadge}
            </div>
          </td>
          <td>
            <span class="shop-name">${escapeHtml(item.shopName)}${escapeHtml(partnerMark)}</span>
            <span class="shop-sub">${escapeHtml(metaSub)}</span>
          </td>
          <td>
            <span class="item-title">${escapeHtml(item.title)}</span>
            <div class="item-reasons">${reasonLine || "暂无额外条款说明"}</div>
          </td>
          <td>${escapeHtml(item.delivery || "-")}</td>
          <td>${escapeHtml(renderWarrantyText(item))}</td>
          <td>
            <span class="price-val">${escapeHtml(formatPrice(eff))}</span>
            ${feeNote}
            <span class="time-val">${escapeHtml(item.updatedRel || "")}</span>
          </td>
          <td class="actions-col">
            <a class="btn-buy" href="${escapeHtml(item.buyUrl)}" target="_blank" rel="noopener noreferrer">直达购买</a>
            <a class="btn-trace" href="${escapeHtml(item.hmdTraceUrl)}" target="_blank" rel="noopener noreferrer">查黑</a>
          </td>
        </tr>
      `;
    })
    .join("");
}

function renderAll() {
  const cat = getActiveCategory();
  if (!cat) return;
  renderTabs();
  renderSummary(cat);
  renderGuide(cat);
  renderTable(cat);
}

function bindEvents() {
  document.getElementById("searchInput").addEventListener("input", (e) => {
    state.search = e.target.value;
    state.activePreset = null;
    renderTable(getActiveCategory());
  });

  document.getElementById("filterVerified").addEventListener("change", (e) => {
    state.onlyVerified = e.target.checked;
    state.activePreset = null;
    renderTable(getActiveCategory());
  });

  document.getElementById("filterLowRisk").addEventListener("change", (e) => {
    state.onlyLowRisk = e.target.checked;
    state.activePreset = null;
    renderTable(getActiveCategory());
  });

  document.getElementById("filterEscrow").addEventListener("change", (e) => {
    state.onlyEscrow = e.target.checked;
    state.activePreset = null;
    renderTable(getActiveCategory());
  });

  document.getElementById("filterFullMonth").addEventListener("change", (e) => {
    state.onlyFullMonth = e.target.checked;
    state.activePreset = null;
    renderTable(getActiveCategory());
  });

  document.getElementById("filterNoFamily").addEventListener("change", (e) => {
    state.excludeFamily = e.target.checked;
    state.activePreset = null;
    renderTable(getActiveCategory());
  });

  document.getElementById("sortSelect").addEventListener("change", (e) => {
    state.sortBy = e.target.value;
    renderTable(getActiveCategory());
  });

  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.preset;
      const preset = PRESETS[key];
      if (!preset) return;
      state.activePreset = key;
      state.activeCatId = preset.catId;
      state.search = preset.search;
      state.onlyVerified = Boolean(preset.onlyVerified);
      state.onlyLowRisk = preset.onlyLowRisk;
      state.onlyEscrow = preset.onlyEscrow;
      state.onlyFullMonth = preset.onlyFullMonth;
      state.excludeFamily = preset.excludeFamily;
      state.sortBy = preset.sortBy;
      syncFilterInputs();
      renderAll();
    });
  });
}

async function init() {
  bindEvents();
  try {
    const resp = await fetch("./data/catalog.json", { cache: "no-cache" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    state.catalog = await resp.json();
    document.getElementById("syncTime").textContent = `最近同步：${formatSyncTime(state.catalog.generatedAt)}`;
    syncFilterInputs();
    renderAll();
  } catch (err) {
    document.getElementById("syncTime").textContent = "数据加载失败";
    document.getElementById("tableBody").innerHTML =
      `<tr><td colspan="7" class="empty-state">加载报价数据失败 (${escapeHtml(err.message)})，请刷新重试。</td></tr>`;
  }
}

init();
