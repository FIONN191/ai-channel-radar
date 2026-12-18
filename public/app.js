const state = {
  catalog: null,
  activeCatId: "gemini-ultra-20x",
  activePreset: null,
  search: "",
  onlyLowRisk: false,
  onlyEscrow: false,
  onlyFullMonth: false,
  excludeFamily: false,
  sortBy: "safe-price",
};

const PRESETS = {
  "skydive-pro": {
    catId: "gpt-pro-100",
    search: "",
    onlyLowRisk: true,
    onlyEscrow: true,
    onlyFullMonth: true,
    excludeFamily: true,
    sortBy: "safe-price",
  },
  "ultra-value": {
    catId: "gemini-ultra-20x",
    search: "",
    onlyLowRisk: true,
    onlyEscrow: true,
    onlyFullMonth: true,
    excludeFamily: false,
    sortBy: "price-asc",
  },
  "ultra-solo": {
    catId: "gemini-ultra-20x",
    search: "",
    onlyLowRisk: true,
    onlyEscrow: true,
    onlyFullMonth: true,
    excludeFamily: true,
    sortBy: "price-asc",
  },
  "team-5x": {
    catId: "gpt-team-5x",
    search: "",
    onlyLowRisk: true,
    onlyEscrow: true,
    onlyFullMonth: false,
    excludeFamily: false,
    sortBy: "safe-price",
  },
  "free-sms": {
    catId: "gpt-free",
    search: "gmail",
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
      syncFilterInputs();
      renderAll();
    });
  });
}

function renderSummary(cat) {
  const strip = document.getElementById("summaryStrip");
  const cells = [
    {
      k: "低风险最低价 (30天/平台)",
      v: formatPrice(cat.lowestLowRiskPrice),
      cls: "accent",
    },
    {
      k: "全部现货最低价",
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

function getFilteredItems(cat) {
  const q = state.search.trim().toLowerCase();
  const list = cat.items.filter((item) => {
    if (state.onlyLowRisk && item.riskTier !== "low") return false;
    if (state.onlyEscrow && !ESCROW_SET.has(item.platform)) return false;
    if (state.onlyFullMonth && (item.warrantyDays === null || item.warrantyDays < 28)) return false;
    if (state.excludeFamily && item.isFamily) return false;
    if (q) {
      const hay = `${item.title} ${item.shopName} ${item.platform} ${item.delivery}`.toLowerCase();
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
      return a.price - b.price;
    });
  } else if (state.sortBy === "price-asc") {
    sorted.sort((a, b) => a.price - b.price || b.riskScore - a.riskScore);
  } else if (state.sortBy === "risk-desc") {
    sorted.sort((a, b) => b.riskScore - a.riskScore || a.price - b.price);
  }
  return sorted;
}

function renderWarrantyText(item) {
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
  document.getElementById("resultCount").textContent = `筛选结果：${rows.length} / ${cat.totalInStock} 条现货（其中低风险优选 ${cat.lowRiskCount} 条）`;
  document.getElementById("categoryNote").textContent = cat.note || "";

  const tbody = document.getElementById("tableBody");
  if (rows.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-state">当前筛选条件下暂无匹配商品，可取消「仅看低风险」或清空关键词再试。</td></tr>`;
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
      const metaSub = [item.platform, ...(item.shopMeta || []).slice(0, 2)].filter(Boolean).join(" · ");
      const partnerMark = item.isPartner ? "（合作展示）" : "";

      return `
        <tr>
          <td><span class="status-cell status-${escapeHtml(item.riskTier)}">${escapeHtml(item.riskLabel)}</span></td>
          <td>
            <span class="shop-name">${escapeHtml(item.shopName)}${escapeHtml(partnerMark)}</span>
            <span class="shop-sub">${escapeHtml(metaSub)}</span>
          </td>
          <td>
            <span class="item-title">${escapeHtml(item.title)}</span>
            <div class="item-reasons">${reasonLine || "暂无额外风险提示"}</div>
          </td>
          <td>${escapeHtml(item.delivery || "-")}</td>
          <td>${escapeHtml(renderWarrantyText(item))}</td>
          <td>
            <span class="price-val">${escapeHtml(formatPrice(item.price))}</span>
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
  renderTable(cat);
}

function bindEvents() {
  document.getElementById("searchInput").addEventListener("input", (e) => {
    state.search = e.target.value;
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
      `<tr><td colspan="7" class="empty-state">无法加载报价数据 (${escapeHtml(err.message)})，请刷新重试。</td></tr>`;
  }
}

init();
