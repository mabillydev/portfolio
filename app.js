/* =====================================================================
   app.js 
   ===================================================================== */

const $ = (sel, el = document) => el.querySelector(sel);

// Escapa texto vindo do data.js para não quebrar o HTML
const esc = (s = "") =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const state = { tab: TABS[0].id, filter: "Todos" };

/* ---------- ABAS ---------- */
function renderTabs() {
  $("#tabs").innerHTML = TABS.map(
    (t) => `
    <button class="tab ${t.id === state.tab ? "active" : ""}" role="tab" data-tab="${t.id}">
      <strong>${t.icon} ${esc(t.label)}</strong>
      <small>${esc(t.sub)}</small>
    </button>`
  ).join("");
}

/* ---------- FILTROS (categorias geradas automaticamente) ---------- */
function renderFilters() {
  const cats = [...new Set(ITEMS.filter((i) => i.type === state.tab).map((i) => i.category))];
  const all = ["Todos", ...cats];
  $("#filters").innerHTML = all
    .map((c) => `<button class="chip ${c === state.filter ? "active" : ""}" data-filter="${esc(c)}">${esc(c)}</button>`)
    .join("");
}

/* ---------- CARDS ---------- */
function renderGrid() {
  const list = ITEMS.filter(
    (i) => i.type === state.tab && (state.filter === "Todos" || i.category === state.filter)
  );
  $("#grid").innerHTML = list
    .map(
      (i) => `
    <article class="card" data-id="${esc(i.id)}" tabindex="0">
      <div class="card-media">
        <img src="${esc(i.image)}" alt="${esc(i.title)}" loading="lazy" />
        <span class="card-badge">${esc(i.badge)}</span>
        <div class="card-cta">
          <strong>${i.type === "dashboard" ? "Abrir Dashboard" : "Ver Case"}</strong>
          <span>Clique para visualizar</span>
        </div>
      </div>
      <div class="card-body">
        <span class="card-cat">${esc(i.category)}</span>
        <h3>${esc(i.title)}</h3>
        <p>${esc(i.description)}</p>
        <div class="tags">${i.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div>
      </div>
    </article>`
    )
    .join("");
}

/* ---------- MODAL ---------- */
const modal = $("#modal");

function openItem(id) {
  const item = ITEMS.find((i) => i.id === id);
  if (!item) return;

  $("#modal-title").textContent = item.title;
  const openBtn = $("#modal-open");

  if (item.type === "dashboard") {
    $("#modal-kicker").textContent = "Power BI · Dashboard";
    openBtn.hidden = false;
    openBtn.href = item.embedUrl;

    const legend = (item.legend || [])
      .map((l) => `<li><b>${esc(l.label)}:</b> <span>${esc(l.text)}</span></li>`)
      .join("");

    $("#modal-body").innerHTML = `
      <div class="embed">
        <div class="embed-loading" id="embed-loading">Carregando dashboard...</div>
        <iframe id="embed-frame" title="${esc(item.title)}" allowfullscreen="true"></iframe>
      </div>
      <div class="caption">
        <p>${esc(item.caption || "")}</p>
        ${legend ? `<ul class="legend">${legend}</ul>` : ""}
      </div>`;

    const frame = $("#embed-frame");
    frame.addEventListener("load", () => ($("#embed-loading").style.display = "none"));
    frame.src = item.embedUrl; // só define o src ao abrir 
  } else {
    $("#modal-kicker").textContent = item.category;
    openBtn.hidden = true;

    $("#modal-body").innerHTML = `
      <div class="case">
        ${item.summary ? `<p class="case-lead">${esc(item.summary).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")}</p>` : ""}
        <h4>Contexto &amp; Desafio</h4>
        <p>${esc(item.context)}</p>

        <h4>Arquitetura &amp; Fluxo de Dados</h4>
        <pre class="flow">${esc(item.flow)}</pre>

        <h4>Minha Atuação</h4>
        <ul>${item.role.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>

        <h4>Stack</h4>
        <div class="tags">${item.stack.map((s) => `<span class="tag">${esc(s)}</span>`).join("")}</div>

        ${
          item.code
            ? `<h4>${esc(item.codeTitle || "Código")}</h4><pre class="code"><code>${esc(item.code)}</code></pre>`
            : ""
        }

        <h4>Resultado</h4>
        <p class="result">${esc(item.result)}</p>
      </div>`;
  }

  modal.hidden = false;
  document.body.style.overflow = "hidden";
}

function closeModal() {
  modal.hidden = true;
  document.body.style.overflow = "";
  $("#modal-body").innerHTML = ""; // remove o iframe e para o carregamento
}

/* ---------- EVENTOS ---------- */
document.addEventListener("click", (e) => {
  const tab = e.target.closest("[data-tab]");
  if (tab) {
    state.tab = tab.dataset.tab;
    state.filter = "Todos";
    return refresh();
  }
  const chip = e.target.closest("[data-filter]");
  if (chip) {
    state.filter = chip.dataset.filter;
    renderFilters();
    return renderGrid();
  }
  const card = e.target.closest(".card");
  if (card) return openItem(card.dataset.id);
  if (e.target.closest("[data-close]")) closeModal();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !modal.hidden) closeModal();
  if (e.key === "Enter" && e.target.classList.contains("card")) openItem(e.target.dataset.id);
});

function refresh() {
  renderTabs();
  renderFilters();
  renderGrid();
}

$("#year").textContent = new Date().getFullYear();
refresh();
