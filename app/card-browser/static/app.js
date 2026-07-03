const state = {
  lang: "EN",
  set: "",
  faction: "",
  cardType: "",
  subtype: "",
  rarity: "",
  search: "",
  page: 1,
  totalPages: 1,
  activeTab: "browse",
  currentOrder: null,
  currentOrderName: "",
  orders: [],
  workflowMessage: "",
  workflowBusy: "",
};

let updatingQuantity = false;

const grid = document.getElementById("card-grid");
const pageInfo = document.getElementById("page-info");
const prevBtn = document.getElementById("prev-btn");
const nextBtn = document.getElementById("next-btn");
const langFilter = document.getElementById("lang-filter");
const setFilter = document.getElementById("set-filter");
const factionFilter = document.getElementById("faction-filter");
const typeFilter = document.getElementById("type-filter");
const subtypeFilter = document.getElementById("subtype-filter");
const rarityFilter = document.getElementById("rarity-filter");
const searchInput = document.getElementById("search-input");
const filtersBar = document.getElementById("filters-bar");
const pagination = document.querySelector(".pagination");
const orderSelect = document.getElementById("order-select");
const newOrderBtn = document.getElementById("new-order-btn");
const addAllBtn = document.getElementById("add-all-btn");
const deleteOrderBtn = document.getElementById("delete-order-btn");
const orderCountSpan = document.getElementById("order-count");
const tabButtons = document.querySelectorAll(".tab-bar .tab");

const orderCountObserver = new MutationObserver(() => {
  const opt = orderSelect.querySelector(`option[value="${state.currentOrderName}"]`);
  if (opt) {
    const total = orderCountSpan.textContent;
    opt.textContent = `${state.currentOrderName} (${total} cards)`;
  }
});
orderCountObserver.observe(orderCountSpan, { childList: true, characterData: true, subtree: true });

function updateOrderActionButtons() {
  const hasSelectedOrder = Boolean(orderSelect.value || state.currentOrderName);
  addAllBtn.disabled = !hasSelectedOrder;
  deleteOrderBtn.disabled = !hasSelectedOrder;
  orderSelect.classList.toggle("no-order", !hasSelectedOrder);
}

function setWorkflowMessage(message) {
  state.workflowMessage = message;
  const status = document.getElementById("workflow-status");
  if (status) status.textContent = message;
}

function setWorkflowBusy(action) {
  state.workflowBusy = action;
  renderOrderView();
}

async function postJson(url) {
  const res = await fetch(url, { method: "POST" });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || "Action failed.");
  }
  return data;
}

async function loadFilters() {
  const res = await fetch("/api/filters");
  const data = await res.json();

  data.sets.sort((a, b) => a.name.localeCompare(b.name));
  for (const s of data.sets) {
    const opt = document.createElement("option");
    opt.value = s.reference;
    opt.textContent = s.name;
    setFilter.appendChild(opt);
  }

  data.factions.sort((a, b) => a.name.localeCompare(b.name));
  for (const f of data.factions) {
    const opt = document.createElement("option");
    opt.value = f.reference;
    opt.textContent = f.name;
    factionFilter.appendChild(opt);
  }

  data.cardType.sort((a, b) => a.name.localeCompare(b.name));
  for (const t of data.cardType) {
    const opt = document.createElement("option");
    opt.value = t.reference;
    opt.textContent = t.name;
    typeFilter.appendChild(opt);
  }

  data.cardSubTypes.sort((a, b) => a.name.localeCompare(b.name));
  for (const s of data.cardSubTypes) {
    const opt = document.createElement("option");
    opt.value = s.reference;
    opt.textContent = s.name;
    subtypeFilter.appendChild(opt);
  }

  data.rarity.sort((a, b) => a.name.localeCompare(b.name));
  for (const r of data.rarity) {
    const opt = document.createElement("option");
    opt.value = r.reference;
    opt.textContent = r.name;
    rarityFilter.appendChild(opt);
  }
}

async function loadCards() {
  grid.innerHTML = '<div class="loading">Loading...</div>';

  const params = new URLSearchParams({
    lang: state.lang,
    set: state.set,
    faction: state.faction,
    card_type: state.cardType,
    subtype: state.subtype,
    rarity: state.rarity,
    search: state.search,
    page: state.page,
  });

  const res = await fetch("/api/cards?" + params);
  const data = await res.json();

  state.totalPages = data.total_pages;
  pageInfo.textContent = `Page ${data.page} of ${data.total_pages} (${data.total} cards)`;
  prevBtn.disabled = data.page <= 1;
  nextBtn.disabled = data.page >= data.total_pages;

  grid.innerHTML = "";
  for (const card of data.cards) {
    grid.appendChild(renderCard(card, false));
  }

  if (data.cards.length === 0) {
    grid.innerHTML = '<div class="loading">No cards found</div>';
  }
}

function renderCard(card, inOrderView) {
  const tile = document.createElement("div");
  tile.className = "card-tile" + (inOrderView ? " order-view" : "");
  tile.dataset.reference = card.reference;
  tile.style.borderTopColor = card.faction_color;

  const imgContainer = document.createElement("div");
  imgContainer.className = "image-container";
  const img = document.createElement("img");
  img.src = card.image_url;
  img.alt = card.name;
  img.loading = "lazy";
  imgContainer.appendChild(img);

  if (state.currentOrderName) {
    renderCardControls(imgContainer, card);
  }

  const info = document.createElement("div");
  info.className = "card-info";
  info.innerHTML = `
    <div class="card-name" title="${card.name}">${card.name}</div>
    <div class="card-meta">${card.card_type} &middot; ${card.rarity}</div>
  `;

  tile.appendChild(imgContainer);
  tile.appendChild(info);
  return tile;
}

function renderCardControls(imgContainer, card) {
  const existing = imgContainer.querySelector(".qty-badge");
  if (existing) existing.remove();
  const existingControls = imgContainer.querySelector(".card-controls");
  if (existingControls) existingControls.remove();

  const qty = getCardQuantity(card.reference);

  if (qty > 0) {
    const badge = document.createElement("div");
    badge.className = "qty-badge";
    badge.textContent = qty;
    imgContainer.appendChild(badge);
  }

  const controls = document.createElement("div");
  controls.className = "card-controls";

  const minusBtn = document.createElement("button");
  minusBtn.textContent = "−";
  minusBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    updateCardQuantity(card, getCardQuantity(card.reference) - 1);
  });

  const qtyDisplay = document.createElement("span");
  qtyDisplay.className = "qty-display";
  qtyDisplay.textContent = qty;

  const plusBtn = document.createElement("button");
  plusBtn.textContent = "+";
  plusBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    updateCardQuantity(card, getCardQuantity(card.reference) + 1);
  });

  controls.appendChild(minusBtn);
  controls.appendChild(qtyDisplay);
  controls.appendChild(plusBtn);
  imgContainer.appendChild(controls);
}

function patchCardTile(reference) {
  const tiles = grid.querySelectorAll(`.card-tile[data-reference="${reference}"]`);
  const qty = getCardQuantity(reference);

  for (const tile of tiles) {
    const inOrderView = tile.classList.contains("order-view");

    if (inOrderView && qty <= 0) {
      tile.remove();
      updateOrderSummary();
      return;
    }

    const card = state.currentOrder?.cards[reference] || { reference };
    const imgContainer = tile.querySelector(".image-container");
    renderCardControls(imgContainer, card);
  }
}

function updateOrderSummary() {
  const summary = grid.querySelector(".order-summary");
  if (!state.currentOrder) return;

  const entries = Object.values(state.currentOrder.cards);
  if (entries.length === 0) {
    grid.innerHTML =
      '<div class="loading">No cards in this order. Switch to Browse to add cards.</div>';
    return;
  }

  if (summary) {
    const totalQty = entries.reduce((sum, c) => sum + c.quantity, 0);
    summary.textContent = `${entries.length} unique cards, ${totalQty} total copies`;
  }
}

function getCardQuantity(reference) {
  if (!state.currentOrder || !state.currentOrder.cards) return 0;
  const entry = state.currentOrder.cards[reference];
  return entry ? entry.quantity : 0;
}

function updateOrderBadge() {
  if (!state.currentOrder || !state.currentOrder.cards) {
    orderCountSpan.textContent = "0";
    return;
  }
  const total = Object.values(state.currentOrder.cards).reduce(
    (sum, c) => sum + (c.quantity || 0),
    0
  );
  orderCountSpan.textContent = total;
}

async function loadOrders() {
  const res = await fetch("/api/orders");
  state.orders = await res.json();

  while (orderSelect.options.length > 1) {
    orderSelect.remove(1);
  }
  for (const o of state.orders) {
    const opt = document.createElement("option");
    opt.value = o.name;
    opt.textContent = `${o.name} (${o.total_quantity} cards)`;
    orderSelect.appendChild(opt);
  }

  if (state.currentOrderName) {
    orderSelect.value = state.currentOrderName;
    if (orderSelect.value !== state.currentOrderName) {
      state.currentOrderName = "";
      state.currentOrder = null;
      updateOrderActionButtons();
    }
  }
}

async function loadOrder(name) {
  if (!name) {
    state.currentOrderName = "";
    state.currentOrder = null;
    orderSelect.value = "";
    updateOrderActionButtons();
    updateOrderBadge();
    refreshCurrentView();
    return;
  }
  state.currentOrderName = name;
  orderSelect.value = name;
  updateOrderActionButtons();

  const res = await fetch(`/api/orders/${encodeURIComponent(name)}`);
  if (!res.ok) {
    state.currentOrderName = "";
    state.currentOrder = null;
    orderSelect.value = "";
    updateOrderActionButtons();
    updateOrderBadge();
    refreshCurrentView();
    return;
  }
  state.currentOrder = await res.json();
  updateOrderActionButtons();
  updateOrderBadge();
  refreshCurrentView();
}

async function createOrder(name) {
  const res = await fetch("/api/orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (res.status === 409) {
    alert("An order with this name already exists.");
    return;
  }
  if (!res.ok) {
    alert("Failed to create order.");
    return;
  }
  const order = await res.json();
  await loadOrders();
  orderSelect.value = order.name;
  await loadOrder(order.name);
}

async function deleteOrder(name) {
  if (!confirm(`Delete order "${name}"?`)) return;
  await fetch(`/api/orders/${encodeURIComponent(name)}`, { method: "DELETE" });
  state.currentOrderName = "";
  state.currentOrder = null;
  orderSelect.value = "";
  updateOrderActionButtons();
  updateOrderBadge();
  await loadOrders();
  refreshCurrentView();
}

async function updateCardQuantity(card, newQuantity) {
  if (!state.currentOrderName || updatingQuantity) return;
  updatingQuantity = true;
  try {
    const cardData = { ...card };
    delete cardData.quantity;
    delete cardData.reference;
    cardData.lang = state.lang;

    const res = await fetch(
      `/api/orders/${encodeURIComponent(state.currentOrderName)}/cards/${encodeURIComponent(card.reference)}`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ quantity: Math.max(0, newQuantity), card: cardData }),
      }
    );
    if (res.ok) {
      state.currentOrder = await res.json();
      updateOrderBadge();
      patchCardTile(card.reference);
    }
  } finally {
    updatingQuantity = false;
  }
}

async function addAllFilteredCards() {
  if (!state.currentOrderName || addAllBtn.disabled) return;

  const originalText = addAllBtn.textContent;
  let restoreTextLater = false;
  addAllBtn.disabled = true;
  addAllBtn.textContent = "Adding...";

  try {
    const res = await fetch(
      `/api/orders/${encodeURIComponent(state.currentOrderName)}/add-filtered-cards`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          lang: state.lang,
          set: state.set,
          faction: state.faction,
          card_type: state.cardType,
          subtype: state.subtype,
          rarity: state.rarity,
          search: state.search,
        }),
      }
    );

    if (!res.ok) {
      alert("Failed to add filtered cards.");
      return;
    }

    const data = await res.json();
    state.currentOrder = data.order;
    updateOrderBadge();
    refreshCurrentView();
    addAllBtn.textContent = `Added ${data.added}`;
    restoreTextLater = true;
    setTimeout(() => {
      addAllBtn.textContent = originalText;
      addAllBtn.disabled = !state.currentOrderName;
    }, 1200);
  } finally {
    if (!restoreTextLater) {
      addAllBtn.disabled = !state.currentOrderName;
      addAllBtn.textContent = originalText;
    }
  }
}

function switchTab(tab) {
  state.activeTab = tab;
  tabButtons.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  });
  if (tab === "browse") {
    filtersBar.style.display = "";
    pagination.style.display = "";
    loadCards();
  } else {
    filtersBar.style.display = "none";
    pagination.style.display = "none";
    renderOrderView();
  }
}

function refreshCurrentView() {
  if (state.activeTab === "browse") {
    loadCards();
  } else {
    renderOrderView();
  }
}

function renderOrderView() {
  grid.innerHTML = "";

  if (!state.currentOrderName) {
    state.workflowMessage = "";
    grid.innerHTML =
      '<div class="loading">Select or create an order to get started.</div>';
    return;
  }

  const cards = state.currentOrder ? state.currentOrder.cards : {};
  const entries = Object.values(cards).sort((a, b) =>
    a.name.localeCompare(b.name)
  );

  if (entries.length === 0) {
    grid.appendChild(renderOrderWorkflow(0, 0));
    const empty = document.createElement("div");
    empty.className = "loading";
    empty.textContent = "No cards in this order. Switch to Browse to add cards.";
    grid.appendChild(empty);
    return;
  }

  const totalQty = entries.reduce((sum, c) => sum + c.quantity, 0);
  grid.appendChild(renderOrderWorkflow(entries.length, totalQty));

  for (const card of entries) {
    grid.appendChild(renderCard(card, true));
  }
}

function renderOrderWorkflow(uniqueCards, totalQty) {
  const panel = document.createElement("div");
  panel.className = "order-workflow";

  const summary = document.createElement("div");
  summary.className = "order-summary";
  summary.textContent = `${uniqueCards} unique cards, ${totalQty} total copies`;

  const actions = document.createElement("div");
  actions.className = "workflow-actions";

  const prepareBtn = document.createElement("button");
  prepareBtn.textContent = state.workflowBusy === "prepare" ? "Preparing..." : "Prepare MPC Files";
  prepareBtn.disabled = totalQty === 0 || Boolean(state.workflowBusy);
  prepareBtn.addEventListener("click", prepareMpcFiles);

  const openBtn = document.createElement("button");
  openBtn.textContent = state.workflowBusy === "open" ? "Opening..." : "Open Output Folder";
  openBtn.disabled = Boolean(state.workflowBusy);
  openBtn.addEventListener("click", openOutputFolder);

  const runBtn = document.createElement("button");
  runBtn.textContent = state.workflowBusy === "run" ? "Starting..." : "Run MPC Autofill";
  runBtn.disabled = Boolean(state.workflowBusy);
  runBtn.addEventListener("click", runMpcAutofill);

  const status = document.createElement("div");
  status.id = "workflow-status";
  status.className = "workflow-status";
  status.textContent = state.workflowMessage;

  actions.appendChild(prepareBtn);
  actions.appendChild(openBtn);
  actions.appendChild(runBtn);
  panel.appendChild(summary);
  panel.appendChild(renderRiftboundImport());
  panel.appendChild(actions);
  panel.appendChild(status);

  return panel;
}

function renderRiftboundImport() {
  const section = document.createElement("div");
  section.className = "riftbound-import";

  const label = document.createElement("label");
  label.className = "riftbound-import-label";
  label.textContent =
    "Import Riftbound deck (Piltover Archive URL or a '3 OGN-045' list):";

  const textarea = document.createElement("textarea");
  textarea.className = "riftbound-import-input";
  textarea.rows = 3;
  textarea.placeholder =
    "https://piltoverarchive.com/decks/view/...\nor\n3 OGN-045\n1 OGN-280 rotate";

  const button = document.createElement("button");
  button.textContent =
    state.workflowBusy === "import" ? "Importing..." : "Import Decklist";
  button.disabled = Boolean(state.workflowBusy);
  button.addEventListener("click", () => importRiftbound(textarea, button));

  section.appendChild(label);
  section.appendChild(textarea);
  section.appendChild(button);
  return section;
}

async function importRiftbound(textarea, button) {
  if (!state.currentOrderName || state.workflowBusy) return;
  const source = textarea.value.trim();
  if (!source) {
    setWorkflowMessage("Paste a Piltover Archive deck URL or a decklist first.");
    return;
  }
  state.workflowBusy = "import";
  button.disabled = true;
  button.textContent = "Importing...";
  setWorkflowMessage("");
  try {
    const res = await fetch(
      `/api/orders/${encodeURIComponent(state.currentOrderName)}/import-riftbound`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source }),
      }
    );
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Import failed.");
    state.currentOrder = data.order;
    state.workflowBusy = "";
    updateOrderBadge();
    let message = `Imported ${data.added} Riftbound card${data.added === 1 ? "" : "s"}.`;
    if (data.failed && data.failed.length) {
      message += ` ${data.failed.length} failed to download: ${data.failed.join(", ")}.`;
    }
    state.workflowMessage = message;
    renderOrderView();
  } catch (e) {
    state.workflowBusy = "";
    button.disabled = false;
    button.textContent = "Import Decklist";
    setWorkflowMessage(e.message);
  }
}

async function prepareMpcFiles() {
  if (!state.currentOrderName || state.workflowBusy) return;
  setWorkflowMessage("");
  setWorkflowBusy("prepare");
  try {
    const data = await postJson(
      `/api/orders/${encodeURIComponent(state.currentOrderName)}/prepare-mpc-files`
    );
    const csvLabel = Array.isArray(data.csv) ? data.csv.join(", ") : data.csv;
    const xmlList = Array.isArray(data.xml) ? data.xml : [data.xml];
    const xmlLabel = xmlList.join(", ");
    const splitNote = data.split
      ? ` Order exceeds MPC's 612-card max, so it was split into ${xmlList.length} projects; select all of them when running MPC Autofill.`
      : "";
    setWorkflowMessage(`Prepared ${csvLabel} and ${xmlLabel}.${splitNote}`);
  } catch (e) {
    setWorkflowMessage(e.message);
  } finally {
    setWorkflowBusy("");
  }
}

async function openOutputFolder() {
  if (state.workflowBusy) return;
  setWorkflowMessage("");
  setWorkflowBusy("open");
  try {
    const data = await postJson("/api/open-output-folder");
    setWorkflowMessage(`Opened ${data.output_folder}`);
  } catch (e) {
    setWorkflowMessage(e.message);
  } finally {
    setWorkflowBusy("");
  }
}

async function runMpcAutofill() {
  if (!state.currentOrderName || state.workflowBusy) return;
  setWorkflowMessage("");
  setWorkflowBusy("run");
  try {
    const data = await postJson(
      `/api/orders/${encodeURIComponent(state.currentOrderName)}/run-mpc-autofill`
    );
    setWorkflowMessage(data.message || "MPC Autofill started.");
  } catch (e) {
    setWorkflowMessage(e.message);
  } finally {
    setWorkflowBusy("");
  }
}

function showNewOrderInput() {
  newOrderBtn.style.display = "none";
  const container = document.createElement("div");
  container.className = "new-order-input";

  const input = document.createElement("input");
  input.type = "text";
  input.placeholder = "Order name...";

  const confirmBtn = document.createElement("button");
  confirmBtn.textContent = "Create";

  const cancelBtn = document.createElement("button");
  cancelBtn.textContent = "Cancel";

  const cleanup = () => {
    container.remove();
    newOrderBtn.style.display = "";
  };

  confirmBtn.addEventListener("click", async () => {
    const name = input.value.trim();
    if (!name) return;
    cleanup();
    await createOrder(name);
  });

  input.addEventListener("keydown", async (e) => {
    if (e.key === "Enter") {
      const name = input.value.trim();
      if (!name) return;
      cleanup();
      await createOrder(name);
    } else if (e.key === "Escape") {
      cleanup();
    }
  });

  cancelBtn.addEventListener("click", cleanup);

  container.appendChild(input);
  container.appendChild(confirmBtn);
  container.appendChild(cancelBtn);
  newOrderBtn.parentNode.appendChild(container);
  input.focus();
}

let debounceTimer;

langFilter.addEventListener("change", () => {
  state.lang = langFilter.value;
  state.page = 1;
  loadCards();
});

setFilter.addEventListener("change", () => {
  state.set = setFilter.value;
  state.page = 1;
  loadCards();
});

factionFilter.addEventListener("change", () => {
  state.faction = factionFilter.value;
  state.page = 1;
  loadCards();
});

typeFilter.addEventListener("change", () => {
  state.cardType = typeFilter.value;
  state.page = 1;
  loadCards();
});

subtypeFilter.addEventListener("change", () => {
  state.subtype = subtypeFilter.value;
  state.page = 1;
  loadCards();
});

rarityFilter.addEventListener("change", () => {
  state.rarity = rarityFilter.value;
  state.page = 1;
  loadCards();
});

searchInput.addEventListener("input", () => {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => {
    state.search = searchInput.value;
    state.page = 1;
    loadCards();
  }, 300);
});

prevBtn.addEventListener("click", () => {
  if (state.page > 1) {
    state.page--;
    loadCards();
  }
});

nextBtn.addEventListener("click", () => {
  if (state.page < state.totalPages) {
    state.page++;
    loadCards();
  }
});

orderSelect.addEventListener("change", () => {
  state.currentOrderName = orderSelect.value;
  updateOrderActionButtons();
  loadOrder(orderSelect.value);
});

newOrderBtn.addEventListener("click", showNewOrderInput);

addAllBtn.addEventListener("click", addAllFilteredCards);

deleteOrderBtn.addEventListener("click", () => {
  if (state.currentOrderName) {
    deleteOrder(state.currentOrderName);
  }
});

tabButtons.forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

loadFilters();
loadOrders();
loadCards();
