const $ = id => document.getElementById(id);

const state = {
  questions: [],
  activeVerdict: null,
};

async function init() {
  try {
    state.questions = await QEApi.fetchQuestions();
    renderQuestionList();
  } catch (err) {
    showError("Could not load questions. Is the API running?");
  }
}

function renderQuestionList() {
  const container = $("question-list");
  container.innerHTML = "";

  // Keep the headline count honest: the hero says "Thirteen", the questions
  // this engine answers itself; if that number changes, show the numeral instead.
  const answered = state.questions.filter((q) => !q.is_stub);
  const linkedOut = state.questions.filter((q) => q.is_stub);
  const countEl = $("question-count");
  if (countEl && answered.length !== 13) {
    countEl.textContent = String(answered.length);
  }

  // Stubs sit below the count, under their own label, as outbound cards to the
  // full tools that answer them.
  [...answered, ...linkedOut]
    .forEach((q) => {
      if (q === linkedOut[0]) {
        const label = document.createElement("h2");
        label.className = "linked-out-label";
        label.textContent = "Answered by their own tools";
        container.appendChild(label);
      }
      const card = document.createElement("div");
      card.className = "question-card" + (q.is_stub ? " is-stub" : "");
      if (q.is_stub) {
        card.innerHTML = `
          <span class="question-text">${q.question}</span>
          <span class="question-meta">${q.source_piece}</span>
          <a class="card-pdf-link" href="${q.go_deeper_link}" target="_blank" rel="noopener" title="Open the full tool">Full tool →</a>
        `;
      } else {
        // No link while the pre-rendered PDF is withheld (config/pdfs.yaml).
        const pdfLink = q.pdf_available === false ? "" :
          `<a class="card-pdf-link" href="/api/pdf/${q.id}" download title="Download one-pager (PDF)">PDF</a>`;
        card.innerHTML = `
          <span class="question-text">${q.question}</span>
          <span class="question-meta">${q.source_piece}</span>
          ${pdfLink}
        `;
        card.addEventListener("click", (e) => {
          if (e.target.closest(".card-pdf-link")) return;  // let PDF download through
          loadVerdict(q.id);
        });
      }
      container.appendChild(card);
    });
}

async function loadVerdict(questionId) {
  showVerdictPanel();
  $("verdict-question").textContent = "Loading…";
  $("verdict-text").textContent = "";
  $("key-numbers").innerHTML = "";
  $("chart-title").textContent = "";

  try {
    const verdict = await QEApi.fetchVerdict(questionId);
    renderVerdict(verdict);
  } catch (err) {
    // The API returns a plain-language `detail` for failures; fall back to a
    // friendly message rather than surfacing raw error text.
    const friendly = err.friendlyMessage || err.message ||
      "We couldn't compute this verdict right now. The data source may be unavailable.";
    const banner = document.createElement("div");
    banner.className = "error-banner";
    banner.textContent = friendly;
    $("verdict-text").innerHTML = "";
    $("verdict-text").appendChild(banner);
  }
}

function renderVerdict(v) {
  $("verdict-question").textContent  = v.question;
  $("verdict-scenario").textContent  = v.scenario === "distressed" ? "distressed scenario" : "baseline scenario";
  $("verdict-text").textContent      = v.verdict;
  $("rule-explanation").textContent  = v.rule_explanation;
  $("go-deeper-link").textContent    = `Go deeper: ${v.go_deeper_label} →`;
  $("go-deeper-link").href           = v.go_deeper_link;
  $("pdf-download-link").href        = `/api/pdf/${v.question_id}`;
  // Hide the download while this question's PDF is withheld (config/pdfs.yaml).
  const meta = state.questions.find(q => q.id === v.question_id);
  $("pdf-download-link").style.display = meta && meta.pdf_available === false ? "none" : "";
  $("chart-title").textContent       = v.chart?.title || "";

  const knContainer = $("key-numbers");
  knContainer.innerHTML = "";
  v.key_numbers.forEach(kn => {
    const el = document.createElement("div");
    el.className = "key-number";
    // Dagger = derived from the database, not canon (engine/provenance.py).
    const mark = kn.db_derived
      ? `<sup class="kn-mark" title="Derived from the database, not canon">\u2020</sup>` : "";
    el.innerHTML = `<span class="kn-value">${kn.value}${mark}</span><div class="kn-label">${kn.label}</div>`;
    knContainer.appendChild(el);
  });
  $("kn-legend").textContent = v.db_derived_legend || "";

  if (v.chart) {
    const svgEl = $("verdict-chart");
    // Give the DOM a tick to size the svg before measuring
    requestAnimationFrame(() => QECharts.renderChart(svgEl, v.chart));
  }
}

function showVerdictPanel() {
  $("question-list").parentElement.hidden = false;
  $("question-list").hidden = true;
  $("verdict-panel").hidden = false;
  $("verdict-panel").removeAttribute("hidden");
  window.scrollTo(0, 0);
}

function showQuestionList() {
  $("question-list").hidden = false;
  $("verdict-panel").hidden = true;
}

function showError(msg) {
  const container = $("question-list");
  container.innerHTML = `<div class="error-banner">${msg}</div>`;
}

$("back-btn").addEventListener("click", showQuestionList);

document.addEventListener("DOMContentLoaded", init);
