const currency = new Intl.NumberFormat("pl-PL", { style: "currency", currency: "PLN", maximumFractionDigits: 0 });

let state = null;
let currentDealId = null;

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json();
  if (!response.ok || data.ok === false) {
    throw new Error(data.error || "Operacja nie powiodla sie");
  }
  return data;
}

function formData(form) {
  return Object.fromEntries(new FormData(form).entries());
}

function optionList(items, placeholder, label) {
  return [`<option value="">${placeholder}</option>`, ...items.map((item) => `<option value="${item.id}">${escapeHtml(label(item))}</option>`)].join("");
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function matchesSearch(deal) {
  const query = $("#search").value.trim().toLowerCase();
  if (!query) return true;
  return [deal.title, deal.company_name, deal.contact_name, deal.owner, deal.source]
    .filter(Boolean)
    .some((value) => value.toLowerCase().includes(query));
}

async function loadState() {
  state = await api("/api/state");
  renderAll();
}

function renderAll() {
  renderStats();
  renderSelects();
  renderKanban();
  renderCompanies();
  renderContacts();
  renderTasks();
  renderActivity();
}

function renderStats() {
  $("#statPipeline").textContent = currency.format(state.stats.pipeline_value);
  $("#statWeighted").textContent = currency.format(state.stats.weighted_value);
  $("#statOpenDeals").textContent = state.stats.open_deals;
  $("#statOverdue").textContent = state.stats.overdue_tasks;
}

function renderSelects() {
  const stageOptions = state.stages.map((stage) => `<option value="${stage.id}">${escapeHtml(stage.name)}</option>`).join("");
  $("#dealStage").innerHTML = stageOptions;
  $("#editStage").innerHTML = stageOptions;
  $("#dealCompany").innerHTML = optionList(state.companies, "Bez firmy", (item) => item.name);
  $("#contactCompany").innerHTML = optionList(state.companies, "Bez firmy", (item) => item.name);
  $("#dealContact").innerHTML = optionList(state.contacts, "Bez kontaktu", (item) => `${item.first_name} ${item.last_name}`);
  $("#taskContact").innerHTML = optionList(state.contacts, "Bez kontaktu", (item) => `${item.first_name} ${item.last_name}`);
  $("#taskDeal").innerHTML = optionList(state.deals, "Bez dealu", (item) => item.title);
}

function renderKanban() {
  const kanban = $("#kanban");
  kanban.innerHTML = state.stages.map((stage) => {
    const deals = state.deals.filter((deal) => deal.stage_id === stage.id && matchesSearch(deal));
    const total = deals.reduce((sum, deal) => sum + Number(deal.value || 0), 0);
    return `
      <section class="lane" data-stage-id="${stage.id}">
        <header class="lane-header">
          <span class="lane-title"><span class="dot" style="background:${stage.color}"></span>${escapeHtml(stage.name)}</span>
          <span class="lane-total">${deals.length} / ${currency.format(total)}</span>
        </header>
        <div class="lane-body" data-stage-id="${stage.id}">
          ${deals.map(renderDealCard).join("")}
        </div>
      </section>
    `;
  }).join("");

  $$(".deal-card").forEach((card) => {
    card.addEventListener("dragstart", (event) => {
      event.dataTransfer.setData("text/plain", card.dataset.id);
    });
    card.addEventListener("click", () => openDeal(card.dataset.id));
  });

  $$(".lane-body").forEach((lane) => {
    lane.addEventListener("dragover", (event) => {
      event.preventDefault();
      lane.classList.add("drag-over");
    });
    lane.addEventListener("dragleave", () => lane.classList.remove("drag-over"));
    lane.addEventListener("drop", async (event) => {
      event.preventDefault();
      lane.classList.remove("drag-over");
      const id = event.dataTransfer.getData("text/plain");
      const sortOrder = lane.querySelectorAll(".deal-card").length + 1;
      await api(`/api/deals/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ stage_id: lane.dataset.stageId, sort_order: sortOrder }),
      });
      await loadState();
    });
  });
}

function renderDealCard(deal) {
  return `
    <article class="deal-card" draggable="true" data-id="${deal.id}">
      <h3>${escapeHtml(deal.title)}</h3>
      <div class="deal-meta">
        <span>${escapeHtml(deal.company_name || "Brak firmy")}</span>
        <span>${escapeHtml(deal.contact_name || "Brak kontaktu")} · ${escapeHtml(deal.owner || "Handlowiec")}</span>
        <span>${escapeHtml(deal.expected_close || "Bez terminu")} · ${deal.open_tasks} zadan</span>
      </div>
      <div class="deal-footer">
        <span class="amount">${currency.format(deal.value || 0)}</span>
        <span class="pill">${deal.probability || 0}%</span>
      </div>
    </article>
  `;
}

function renderCompanies() {
  $("#companyRows").innerHTML = state.companies.map((company) => `
    <tr>
      <td><strong>${escapeHtml(company.name)}</strong><div class="muted">${escapeHtml(company.nip || "")}</div></td>
      <td>${escapeHtml(company.email || "")}<div class="muted">${escapeHtml(company.phone || "")}</div></td>
      <td>${escapeHtml(company.city || "")}</td>
      <td class="row-actions"><button class="ghost" data-delete-company="${company.id}">Usun</button></td>
    </tr>
  `).join("");
  $$("[data-delete-company]").forEach((button) => button.addEventListener("click", () => remove(`/api/companies/${button.dataset.deleteCompany}`)));
}

function renderContacts() {
  $("#contactRows").innerHTML = state.contacts.map((contact) => `
    <tr>
      <td><strong>${escapeHtml(contact.first_name)} ${escapeHtml(contact.last_name)}</strong><div class="muted">${escapeHtml(contact.position || "")}</div></td>
      <td>${escapeHtml(contact.company_name || "")}</td>
      <td>${escapeHtml(contact.phone || "")}<div class="muted">${escapeHtml(contact.email || "")}</div></td>
      <td class="row-actions"><button class="ghost" data-delete-contact="${contact.id}">Usun</button></td>
    </tr>
  `).join("");
  $$("[data-delete-contact]").forEach((button) => button.addEventListener("click", () => remove(`/api/contacts/${button.dataset.deleteContact}`)));
}

function renderTasks() {
  $("#taskList").innerHTML = state.tasks.map((task) => `
    <article class="task-item">
      <div class="task-top">
        <strong>${escapeHtml(task.title)}</strong>
        <button class="ghost" data-toggle-task="${task.id}">${task.status === "done" ? "Otworz" : "Zakoncz"}</button>
      </div>
      <div class="muted">${escapeHtml(task.deal_title || "Bez dealu")} · ${escapeHtml(task.contact_name || "Bez kontaktu")} · ${escapeHtml(task.due_date || "Bez terminu")} · ${escapeHtml(task.priority)}</div>
    </article>
  `).join("");
  $$("[data-toggle-task]").forEach((button) => {
    button.addEventListener("click", async () => {
      const task = state.tasks.find((item) => item.id === button.dataset.toggleTask);
      await api(`/api/tasks/${task.id}`, { method: "PATCH", body: JSON.stringify({ status: task.status === "done" ? "open" : "done" }) });
      await loadState();
    });
  });
}

function renderActivity() {
  $("#activityList").innerHTML = state.activities.map((activity) => `
    <article class="activity-item">
      <strong>${escapeHtml(activity.action)}</strong>
      <span class="muted">${escapeHtml(activity.details || "")}</span>
      <span class="muted">${escapeHtml(activity.created_at)}</span>
    </article>
  `).join("");
}

function openDeal(id) {
  const deal = state.deals.find((item) => item.id === id);
  currentDealId = id;
  $("#dialogTitle").textContent = deal.title;
  $("#editStage").value = deal.stage_id;
  $("#editValue").value = deal.value || 0;
  $("#editProbability").value = deal.probability || 0;
  $("#editExpectedClose").value = deal.expected_close || "";
  $("#editDescription").value = deal.description || "";
  $("#noteBody").value = "";
  $("#dealDialog").showModal();
}

async function remove(path) {
  if (!confirm("Usunac rekord?")) return;
  await api(path, { method: "DELETE" });
  await loadState();
}

function bindForms() {
  $("#dealForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    await api("/api/deals", { method: "POST", body: JSON.stringify(formData(form)) });
    form.reset();
    await loadState();
  });
  $("#companyForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    await api("/api/companies", { method: "POST", body: JSON.stringify(formData(form)) });
    form.reset();
    await loadState();
  });
  $("#contactForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    await api("/api/contacts", { method: "POST", body: JSON.stringify(formData(form)) });
    form.reset();
    await loadState();
  });
  $("#taskForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    await api("/api/tasks", { method: "POST", body: JSON.stringify(formData(form)) });
    form.reset();
    await loadState();
  });
  $("#saveDealBtn").addEventListener("click", async () => {
    await api(`/api/deals/${currentDealId}`, {
      method: "PATCH",
      body: JSON.stringify({
        stage_id: $("#editStage").value,
        value: $("#editValue").value,
        probability: $("#editProbability").value,
        expected_close: $("#editExpectedClose").value,
        description: $("#editDescription").value,
      }),
    });
    $("#dealDialog").close();
    await loadState();
  });
  $("#addNoteBtn").addEventListener("click", async () => {
    if (!$("#noteBody").value.trim()) return;
    await api("/api/notes", { method: "POST", body: JSON.stringify({ deal_id: currentDealId, body: $("#noteBody").value }) });
    $("#noteBody").value = "";
    await loadState();
  });
  $("#deleteDealBtn").addEventListener("click", async () => {
    await remove(`/api/deals/${currentDealId}`);
    $("#dealDialog").close();
  });
  $("#refreshBtn").addEventListener("click", loadState);
  $("#search").addEventListener("input", renderKanban);
}

function bindTabs() {
  $$(".nav-item").forEach((button) => {
    button.addEventListener("click", () => {
      $$(".nav-item").forEach((item) => item.classList.toggle("active", item === button));
      $$(".tab-panel").forEach((panel) => panel.classList.toggle("active", panel.id === button.dataset.tab));
    });
  });
}

bindTabs();
bindForms();
loadState().catch((error) => alert(error.message));
