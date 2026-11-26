const API_BASE = "http://127.0.0.1:8000/api/v1";

let currentConversationId = null;
let currentSummaryDocId = null;
let currentUploadAbortController = null;
let currentUploadingJobId = null;
let uploadPollInterval = null;

// Tab Switching
document.querySelectorAll(".nav-item").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    const target = btn.dataset.tab;
    document.getElementById(target).classList.add("active");
  });
});

// System Health Polling
async function checkSystemHealth() {
  const dot = document.getElementById("status-dot");
  const text = document.getElementById("status-text");
  const dbSpan = document.getElementById("health-db");
  const llmSpan = document.getElementById("health-llm");

  try {
    const res = await fetch(`${API_BASE}/health`);
    if (!res.ok) throw new Error("Health check failed");
    const data = await res.json();
    dot.className = `status-dot ${data.status}`;
    text.textContent = data.status === "healthy" ? "Backend Online" : "System Degraded";
    dbSpan.textContent = data.database;
    llmSpan.textContent = data.llm_runtime;
  } catch (err) {
    dot.className = "status-dot degraded";
    text.textContent = "Offline / Error";
    dbSpan.textContent = "unreachable";
    llmSpan.textContent = "unreachable";
  }
}

// Documents Management
async function loadDocuments() {
  const tbody = document.getElementById("documents-table-body");
  const scopeSelect = document.getElementById("chat-doc-scope");

  try {
    const res = await fetch(`${API_BASE}/documents`);
    const docs = await res.json();

    if (docs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" class="empty-state">No documents uploaded yet. Upload a PDF to begin.</td></tr>`;
      scopeSelect.innerHTML = `<option value="">All Uploaded Documents</option>`;
      return;
    }

    tbody.innerHTML = "";
    scopeSelect.innerHTML = `<option value="">All Uploaded Documents</option>`;

    docs.forEach(doc => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${doc.name}</strong></td>
        <td>${doc.page_count}</td>
        <td>${new Date(doc.uploaded_at).toLocaleString()}</td>
        <td><span class="status-tag ${doc.status}">${doc.status}</span></td>
        <td class="actions-cell">
          <button class="btn btn-secondary btn-sm" onclick="openSummaryModal('${doc.id}', '${doc.name}')">Summary</button>
          <a class="btn btn-secondary btn-sm" href="${API_BASE}/documents/${doc.id}/file" target="_blank">View</a>
          <button class="btn btn-danger btn-sm" onclick="deleteDocument('${doc.id}')">Delete</button>
        </td>
      `;
      tbody.appendChild(tr);

      const opt = document.createElement("option");
      opt.value = doc.id;
      opt.textContent = doc.name;
      scopeSelect.appendChild(opt);
    });
  } catch (err) {
    console.error("Failed to load documents", err);
  }
}

// Cancel Current Upload
async function cancelCurrentUpload() {
  const banner = document.getElementById("upload-banner");
  const cancelBtn = document.getElementById("cancel-upload-btn");
  const jobTitle = document.getElementById("job-title");
  const jobText = document.getElementById("job-status-text");
  const bar = document.getElementById("job-bar");

  cancelBtn.disabled = true;
  cancelBtn.textContent = "Cancelling...";
  jobTitle.textContent = "Cancelling...";
  jobText.textContent = "Aborting upload and indexing...";

  // 1. If in browser-to-server transfer phase, abort the fetch request
  if (currentUploadAbortController) {
    try {
      currentUploadAbortController.abort();
    } catch (err) {
      console.warn("Abort fetch error:", err);
    }
    currentUploadAbortController = null;
  }

  // 2. If in background indexing phase, request backend cancellation
  if (currentUploadingJobId) {
    const jobId = currentUploadingJobId;
    currentUploadingJobId = null;

    if (uploadPollInterval) {
      clearInterval(uploadPollInterval);
      uploadPollInterval = null;
    }

    try {
      await fetch(`${API_BASE}/jobs/${jobId}/cancel`, { method: "POST" });
    } catch (err) {
      console.error("Failed to cancel job on backend:", err);
    }
  }

  if (uploadPollInterval) {
    clearInterval(uploadPollInterval);
    uploadPollInterval = null;
  }

  jobTitle.textContent = "Upload Cancelled";
  jobText.textContent = "Document upload and indexing was cancelled.";
  bar.style.width = "0%";

  setTimeout(() => {
    banner.classList.add("hidden");
    cancelBtn.disabled = false;
    cancelBtn.textContent = "✕ Cancel";
    loadDocuments();
  }, 1200);
}

// Upload PDF
document.getElementById("file-input").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;

  const formData = new FormData();
  formData.append("file", file);

  const banner = document.getElementById("upload-banner");
  const bar = document.getElementById("job-bar");
  const jobText = document.getElementById("job-status-text");
  const jobTitle = document.getElementById("job-title");
  const cancelBtn = document.getElementById("cancel-upload-btn");

  // Reset tracking state
  currentUploadAbortController = new AbortController();
  currentUploadingJobId = null;
  if (uploadPollInterval) {
    clearInterval(uploadPollInterval);
    uploadPollInterval = null;
  }

  cancelBtn.disabled = false;
  cancelBtn.textContent = "✕ Cancel";
  banner.classList.remove("hidden");
  jobTitle.textContent = `Uploading ${file.name}...`;
  bar.style.width = "10%";
  jobText.textContent = "Transferring file...";

  try {
    const res = await fetch(`${API_BASE}/documents`, {
      method: "POST",
      body: formData,
      signal: currentUploadAbortController.signal
    });

    currentUploadAbortController = null;

    if (!res.ok) {
      const err = await res.json();
      alert(`Upload failed: ${err.detail?.error?.message || "Unknown error"}`);
      banner.classList.add("hidden");
      return;
    }

    const { doc_id, job_id } = await res.json();
    currentUploadingJobId = job_id;
    pollJob(job_id, file.name);
  } catch (err) {
    if (err.name === "AbortError") {
      // Aborted via cancelCurrentUpload()
      return;
    }
    alert("Network error during upload.");
    banner.classList.add("hidden");
  } finally {
    e.target.value = "";
  }
});

// Cancel Upload Button Listener
document.getElementById("cancel-upload-btn").addEventListener("click", cancelCurrentUpload);

// Poll Job
async function pollJob(jobId, filename) {
  const banner = document.getElementById("upload-banner");
  const bar = document.getElementById("job-bar");
  const jobText = document.getElementById("job-status-text");
  const jobTitle = document.getElementById("job-title");
  const cancelBtn = document.getElementById("cancel-upload-btn");

  if (uploadPollInterval) {
    clearInterval(uploadPollInterval);
  }

  currentUploadingJobId = jobId;
  cancelBtn.disabled = false;
  cancelBtn.textContent = "✕ Cancel";

  uploadPollInterval = setInterval(async () => {
    // If user cancelled, stop polling
    if (currentUploadingJobId !== jobId) {
      clearInterval(uploadPollInterval);
      uploadPollInterval = null;
      return;
    }

    try {
      const res = await fetch(`${API_BASE}/jobs/${jobId}`);
      if (!res.ok) return;
      const job = await res.json();

      if (currentUploadingJobId !== jobId) return;

      jobTitle.textContent = `Processing ${filename}`;
      bar.style.width = `${Math.round(job.progress * 100)}%`;
      jobText.textContent = `Stage: ${job.stage || "processing"} (${Math.round(job.progress * 100)}%)`;

      if (job.state === "completed") {
        clearInterval(uploadPollInterval);
        uploadPollInterval = null;
        currentUploadingJobId = null;
        setTimeout(() => banner.classList.add("hidden"), 1200);
        loadDocuments();
      } else if (job.state === "cancelled") {
        clearInterval(uploadPollInterval);
        uploadPollInterval = null;
        currentUploadingJobId = null;
        jobTitle.textContent = "Upload Cancelled";
        jobText.textContent = "Indexing was cancelled.";
        bar.style.width = "0%";
        setTimeout(() => {
          banner.classList.add("hidden");
          cancelBtn.disabled = false;
          cancelBtn.textContent = "✕ Cancel";
          loadDocuments();
        }, 1200);
      } else if (job.state === "failed") {
        clearInterval(uploadPollInterval);
        uploadPollInterval = null;
        currentUploadingJobId = null;
        alert(`Indexing failed: ${job.error || "Unknown error"}`);
        banner.classList.add("hidden");
        loadDocuments();
      }
    } catch (err) {
      console.error("Job poll error", err);
    }
  }, 1000);
}

// Delete Document
async function deleteDocument(docId) {
  if (!confirm("Are you sure you want to delete this document and all its derived chunks and vectors?")) {
    return;
  }
  try {
    const res = await fetch(`${API_BASE}/documents/${docId}`, { method: "DELETE" });
    if (res.ok) {
      loadDocuments();
    } else {
      alert("Failed to delete document.");
    }
  } catch (err) {
    alert("Network error.");
  }
}

// Summary Modal
async function openSummaryModal(docId, docName) {
  currentSummaryDocId = docId;
  const modal = document.getElementById("summary-modal");
  const title = document.getElementById("summary-modal-title");
  const content = document.getElementById("summary-content");
  title.textContent = `Summary: ${docName}`;
  content.scrollTop = 0;
  modal.classList.remove("hidden");
  fetchSummary();
}

async function fetchSummary() {
  if (!currentSummaryDocId) return;
  const mode = document.getElementById("summary-mode-select").value;
  const content = document.getElementById("summary-content");
  content.innerHTML = `<div class="loading-placeholder">Generating ${mode} summary with local LLM...</div>`;
  content.scrollTop = 0;

  try {
    const res = await fetch(`${API_BASE}/documents/${currentSummaryDocId}/summary`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode })
    });
    const data = await res.json();
    if (res.ok) {
      content.innerHTML = renderMarkdown(data.summary);
      if (data.disclaimer) {
        document.getElementById("summary-disclaimer").textContent = `⚠️ ${data.disclaimer}`;
      }
    } else {
      content.innerHTML = `<div class="empty-state" style="color:var(--danger)">Error: ${escapeHtml(data.detail?.error?.message || "Failed to generate summary")}</div>`;
    }
  } catch (err) {
    content.innerHTML = `<div class="empty-state" style="color:var(--danger)">Network error connecting to local backend.</div>`;
  }
}

document.getElementById("close-summary-btn").addEventListener("click", () => {
  document.getElementById("summary-modal").classList.add("hidden");
});

document.getElementById("summary-modal").addEventListener("click", (e) => {
  if (e.target.id === "summary-modal") {
    document.getElementById("summary-modal").classList.add("hidden");
  }
});

document.getElementById("regen-summary-btn").addEventListener("click", fetchSummary);
document.getElementById("summary-mode-select").addEventListener("change", fetchSummary);

// Q&A Chat
async function ensureConversation() {
  if (!currentConversationId) {
    const docScope = document.getElementById("chat-doc-scope").value;
    const docIds = docScope ? [docScope] : null;

    const res = await fetch(`${API_BASE}/conversations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "Document Chat", doc_ids: docIds })
    });
    const data = await res.json();
    currentConversationId = data.id;
  }
  return currentConversationId;
}

document.getElementById("new-chat-btn").addEventListener("click", () => {
  currentConversationId = null;
  const container = document.getElementById("messages-container");
  container.innerHTML = `
    <div class="assistant-message welcome-message">
      <div class="message-bubble">
        Started a fresh conversation session. Ask any questions about your documents!
      </div>
    </div>
  `;
});

document.getElementById("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("chat-input");
  const question = input.value.trim();
  if (!question) return;

  const convId = await ensureConversation();
  const container = document.getElementById("messages-container");

  // Render User Message
  const userDiv = document.createElement("div");
  userDiv.className = "user-message";
  userDiv.innerHTML = `<div class="message-bubble">${escapeHtml(question)}</div>`;
  container.appendChild(userDiv);

  input.value = "";
  container.scrollTop = container.scrollHeight;

  // Placeholder for Assistant Stream
  const assistantDiv = document.createElement("div");
  assistantDiv.className = "assistant-message";
  const bubbleDiv = document.createElement("div");
  bubbleDiv.className = "message-bubble";
  bubbleDiv.textContent = "";
  assistantDiv.appendChild(bubbleDiv);

  const citationsDiv = document.createElement("div");
  citationsDiv.className = "citation-cards";
  assistantDiv.appendChild(citationsDiv);

  container.appendChild(assistantDiv);
  container.scrollTop = container.scrollHeight;

  const docScope = document.getElementById("chat-doc-scope").value;
  const docIds = docScope ? [docScope] : null;

  try {
    const response = await fetch(`${API_BASE}/conversations/${convId}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, doc_ids: docIds })
    });

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines.pop(); // keep remainder

      for (const block of lines) {
        if (!block.startsWith("data: ")) continue;
        const jsonStr = block.replace(/^data: /, "").trim();
        try {
          const payload = JSON.parse(jsonStr);
          if (payload.type === "token") {
            bubbleDiv.textContent += payload.content;
            container.scrollTop = container.scrollHeight;
          } else if (payload.type === "citations") {
            renderCitations(citationsDiv, payload.sources);
          }
        } catch (err) {
          console.error("SSE parse error", err);
        }
      }
    }
    // Format markdown once streaming completes
    if (bubbleDiv.textContent) {
      bubbleDiv.innerHTML = renderMarkdown(bubbleDiv.textContent);
    }
  } catch (err) {
    bubbleDiv.textContent = "Error: Could not connect to local backend inference.";
  }
});

function renderCitations(container, sources) {
  if (!sources || sources.length === 0) return;
  sources.forEach(src => {
    const pill = document.createElement("span");
    pill.className = "citation-pill";
    pill.title = src.snippet;
    pill.textContent = `📄 ${src.doc_name} (p. ${src.page})`;
    pill.addEventListener("click", () => {
      alert(`[Citation Details]\nDocument: ${src.doc_name}\nPage: ${src.page}\nScore: ${src.score}\n\nSnippet:\n${src.snippet}`);
    });
    container.appendChild(pill);
  });
}

// Semantic & Hybrid Search
document.getElementById("search-submit-btn").addEventListener("click", performSearch);
document.getElementById("search-query-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") performSearch();
});

async function performSearch() {
  const query = document.getElementById("search-query-input").value.trim();
  if (!query) return;

  const mode = document.getElementById("search-mode-select").value;
  const topK = parseInt(document.getElementById("search-top-k").value, 10) || 5;
  const container = document.getElementById("search-results-container");

  container.innerHTML = `<div class="empty-state">Searching across chunks with mode '${mode}'...</div>`;

  try {
    const res = await fetch(`${API_BASE}/search`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, top_k: topK, mode })
    });
    const data = await res.json();

    if (!data.results || data.results.length === 0) {
      container.innerHTML = `<div class="empty-state">No matching passages found.</div>`;
      return;
    }

    container.innerHTML = "";
    data.results.forEach(hit => {
      const card = document.createElement("div");
      card.className = "search-hit-card";
      card.innerHTML = `
        <div class="hit-header">
          <span>📄 ${escapeHtml(hit.doc_name)} (Page ${hit.page})</span>
          <span>Score: ${hit.score}</span>
        </div>
        <div class="hit-snippet">${escapeHtml(hit.snippet)}</div>
      `;
      container.appendChild(card);
    });
  } catch (err) {
    container.innerHTML = `<div class="empty-state">Search request failed. Backend may be offline.</div>`;
  }
}

function renderMarkdown(text) {
  if (!text) return "";

  // 1. Escape HTML
  let escaped = escapeHtml(text);

  // 2. Bold: **text** or __text__
  escaped = escaped.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
  escaped = escaped.replace(/__(.*?)__/g, "<strong>$1</strong>");

  // 3. Italic: *text* or _text_
  escaped = escaped.replace(/(?<!\*)\*(?!\*)([^\*\n]+)\*(?!\*)/g, "<em>$1</em>");

  // 4. Inline code: `code`
  escaped = escaped.replace(/`([^`\n]+)`/g, "<code>$1</code>");

  // 5. Headers: ### Header
  escaped = escaped.replace(/^### (.*$)/gim, "<h4>$1</h4>");
  escaped = escaped.replace(/^## (.*$)/gim, "<h3>$1</h3>");
  escaped = escaped.replace(/^# (.*$)/gim, "<h2>$1</h2>");

  // 6. Lists and paragraphs
  const lines = escaped.split("\n");
  let inList = false;
  const result = [];

  for (let line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith("- ") || trimmed.startsWith("* ") || trimmed.startsWith("• ")) {
      if (!inList) {
        result.push('<ul class="markdown-list">');
        inList = true;
      }
      const itemContent = trimmed.replace(/^[-*•]\s+/, "");
      result.push(`<li>${itemContent}</li>`);
    } else {
      if (inList) {
        result.push("</ul>");
        inList = false;
      }
      if (trimmed.length > 0) {
        result.push(`<p>${line}</p>`);
      }
    }
  }

  if (inList) {
    result.push("</ul>");
  }

  return result.join("\n");
}

function escapeHtml(str) {
  return str.replace(/[&<>'"]/g, 
    tag => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[tag] || tag)
  );
}

// Initialize on Load
window.addEventListener("DOMContentLoaded", () => {
  checkSystemHealth();
  loadDocuments();
  setInterval(checkSystemHealth, 10000);
});
