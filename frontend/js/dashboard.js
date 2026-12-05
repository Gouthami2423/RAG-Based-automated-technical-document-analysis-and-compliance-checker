/**
 * dashboard.js — DocuMind Main Workspace & RAG Analysis
 * ============================================================
 * Dual-Pane Architecture:
 *   - LEFT PANE: Multi-format document upload (PDF, DOCX, TXT, HTML),
 *     staged files table with 'Uploaded - Pending Analysis' / 'Completed',
 *     prominent 'Start Analysis' pipeline trigger (chunking, 384-dim embeddings,
 *     ChromaDB indexing), and deep technical inspection & compliance results.
 *   - RIGHT PANE: Dedicated, persistent RAG Chatbot with exact page
 *     citations [Doc: ..., Page X], grounded answers, and strict fallback.
 * ============================================================
 */

let currentWorkspaceDocs = [];
let activeAnalysisDocId = null;
let activeAnalysisTab = 'summary'; // Strictly 4 tabs: 'summary' | 'structure' | 'missing' | 'recommendations'
let structurePage = 1;
const STRUCTURE_PAGE_SIZE = 20;
let cachedAnalysisReports = {}; // docId -> { analysis, compliance, metrics }
let activeRightChatDocId = '';
let activeChatConversationId = null;
let chatMessagesList = [];

// Separate On-Demand Compliance Checker State (never runs automatically)
let compliancePanelOpen = false;
let complianceMethod = 'manual'; // 'manual' (Method A default) | 'upload' (Method B)
let complianceFormState = {
  targetDocId: '',
  manualLabel: '',
  manualText: '',
  manualRows: [], // [{ id, description }]
  manualRowsInitialized: false,
  methodBDocId: '',
  extractedRows: [], // [{ id, name, description, source_page, selected }]
  extractedMeta: null, // { total_extracted, returned_count, clarity_message, needs_manual_review, standard_name }
  extracting: false,
  running: false,
  lastReport: null,
};

async function renderDashboard() {
  const container = document.getElementById('page-dashboard');
  if (!container) return;

  container.innerHTML = `
    <div class="workspace-split-container">
      
      <!-- =========================================================
           LEFT PANE: DOCUMENT UPLOAD, STAGING & DEEP ANALYSIS
           ========================================================= -->
      <div class="workspace-left-pane" id="workspace-left-pane">
        
        <!-- Header -->
        <div>
          <h2 style="font-size:1.3rem; font-weight:800; color:var(--text-primary); display:flex; align-items:center; gap:10px;">
            <i data-lucide="shield-check" style="width:22px;height:22px; color:var(--color-electric);"></i>
            Document Analysis & Compliance Checker
          </h2>
          <p style="font-size:0.83rem; color:var(--color-text-muted); margin-top:4px;">
            Automated RAG-based analysis, standards compliance verification, and vector knowledge indexing.
          </p>
        </div>

        <!-- 1. Drag & Drop Multi-Format Upload Zone -->
        <div class="dropzone-navy" id="workspace-dropzone" onclick="triggerFileInput()">
          <input 
            type="file" 
            id="workspace-file-input" 
            accept=".pdf,.docx,.txt,.html,.htm" 
            onchange="handleWorkspaceFileSelected(event)" 
            style="position:absolute; inset:0; opacity:0; cursor:pointer;" 
          />
          <div style="display:flex; flex-direction:column; align-items:center; gap:7px;">
            <div style="width:40px; height:40px; border-radius:var(--radius-md); background:var(--accent-soft); color:var(--accent-color); display:flex; align-items:center; justify-content:center;">
              <i data-lucide="upload-cloud" style="width:20px;height:20px;"></i>
            </div>
            <div style="font-size:0.95rem; font-weight:700; color:var(--text-primary);">
              Upload Technical Documents
            </div>
            <div style="font-size:0.8rem; color:var(--color-text-muted);">
              Drag and drop technical files here, or click to browse
            </div>
            <div style="font-size:0.75rem; color:var(--color-text-dim); margin-top:2px;">
              Supported formats: PDF, DOCX, TXT and HTML | Maximum file size: 50 MB
            </div>
          </div>
        </div>

        <!-- 2. Staged Documents Table & Status -->
        <div style="display:flex; flex-direction:column; gap:12px;">
          <div style="display:flex; align-items:center; justify-content:space-between;">
            <div style="display:flex; align-items:center; gap:8px;">
              <i data-lucide="layers" style="width:16px;height:16px; color:var(--color-highlight);"></i>
              <span style="font-size:0.92rem; font-weight:700; color:var(--text-primary);">Uploaded Documents</span>
              <span id="staged-count-pill" style="font-size:0.72rem; padding:2px 8px; border-radius:var(--radius-full); background:var(--color-panel-card); color:var(--color-text-muted); border:1px solid var(--color-border);">0</span>
            </div>

            <!-- Start Analysis & Separate On-Demand Compliance Button -->
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
              <button class="btn btn-secondary btn-sm" id="btn-open-compliance-checker" onclick="openOnDemandCompliancePanel()" style="padding:7px 12px; font-size:0.8rem;">
                <i data-lucide="shield-check" style="width:14px;height:14px;"></i>
                <span>Compliance Checker</span>
              </button>
              <button class="btn-start-analysis" id="btn-master-start-analysis" onclick="triggerStartAnalysis()">
                <i data-lucide="zap" style="width:15px;height:15px;"></i>
                <span>Start Analysis</span>
              </button>
            </div>
          </div>

          <!-- Analysis Progress Banner (Hidden by default) -->
          <div id="analysis-progress-banner" style="display:none; background:var(--bg-card); border:1px solid var(--accent-color); border-radius:var(--radius-md); padding:14px 18px; box-shadow:var(--shadow-sm);">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
              <div style="display:flex; align-items:center; gap:10px;">
                <div class="spin-loader" style="width:16px;height:16px; border:2px solid var(--color-electric); border-top-color:transparent; border-radius:50%; animation:spin 0.8s linear infinite;"></div>
                <span style="font-size:0.86rem; font-weight:700; color:var(--color-electric);" id="progress-stage-text">Processing document...</span>
              </div>
              <span style="font-size:0.75rem; color:var(--color-text-dim);" id="progress-percent-text">20%</span>
            </div>
            <div style="width:100%; height:6px; background:var(--bg-secondary); border-radius:3px; overflow:hidden;">
              <div id="analysis-progress-bar-inner" style="width:20%; height:100%; background:var(--accent-color); transition:width 0.4s ease;"></div>
            </div>
          </div>

          <!-- Documents List Container -->
          <div id="staged-documents-list" style="display:flex; flex-direction:column; gap:10px;">
            <div style="padding:20px; text-align:center; color:var(--color-text-dim); font-size:0.82rem;">
              Loading documents...
            </div>
          </div>
        </div>

        <!-- 3. Separate On-Demand Compliance Checker Panel (Only opens on explicit click) -->
        <div id="compliance-checker-panel" style="display:none; margin-top:8px;"></div>

        <!-- 4. Deep Analysis Results Container (4 Tabs: Summary & Indexing, Structure, Missing Info, Recommendations) -->
        <div id="deep-analysis-results-area" style="display:none; margin-top:8px;">
          <!-- Rendered dynamically by renderAnalysisResults() -->
        </div>

      </div><!-- /.workspace-left-pane -->

      <!-- =========================================================
           RIGHT PANE: DEDICATED PERSISTENT RAG CHATBOT
           ========================================================= -->
      <div class="workspace-right-pane" id="workspace-right-pane">
        
        <!-- Chatbot Header -->
        <div class="chatbot-header">
          <div style="display:flex; align-items:center; justify-content:space-between;">
            <div style="display:flex; align-items:center; gap:9px;">
              <div style="width:30px; height:30px; border-radius:var(--radius-md); background:var(--button-background); color:var(--button-text); display:flex; align-items:center; justify-content:center; box-shadow:var(--shadow-sm);">
                <i data-lucide="bot" style="width:17px;height:17px;"></i>
              </div>
              <div>
                <div style="font-size:0.88rem; font-weight:700; color:var(--text-primary);">DocuMind Assistant</div>
                <div style="display:flex; align-items:center; gap:5px; font-size:0.7rem; color:var(--color-success);">
                  <span style="width:6px; height:6px; border-radius:50%; background:var(--color-success); display:inline-block; box-shadow:0 0 6px var(--color-success);"></span>
                  ChromaDB RAG Active
                </div>
              </div>
            </div>

            <!-- New Session / Clear Button -->
            <button class="btn btn-secondary btn-sm" onclick="initDedicatedChat()" title="Start fresh conversation" style="padding:4px 8px; font-size:0.7rem;">
              <i data-lucide="rotate-ccw" style="width:13px;height:13px;"></i>
              Reset
            </button>
          </div>

          <!-- Scope Selector: Filter to specific document or all -->
          <div style="display:flex; align-items:center; gap:8px;">
            <i data-lucide="filter" style="width:13px;height:13px; color:var(--color-text-dim);"></i>
            <select class="select-navy" id="right-chat-doc-selector" onchange="handleRightChatDocChange(event)" style="flex:1; font-size:0.75rem; padding:5px 8px;">
              <option value="">Search Across All Documents</option>
            </select>
          </div>
        </div>

        <!-- Chat Messages Area -->
        <div class="chatbot-messages-area" id="right-chatbot-messages">
          <!-- Initial Welcome Message -->
          <div class="chat-bubble-assistant">
            <div style="display:flex; align-items:center; gap:6px; color:var(--color-electric); font-weight:600; font-size:0.78rem;">
              <i data-lucide="sparkles" style="width:14px;height:14px;"></i>
              Document Q&A & Standard Retrieval (No LLM Connected)
            </div>
            <div>
              Ask questions about uploaded documents, inspect what a standard says, or request an on-demand compliance check against a provided checklist.
            </div>
            <div style="font-size:0.76rem; color:var(--color-text-muted);">
              Responses display retrieved passages directly with filename, page number, section, and relevance score—never fabricated answers.
            </div>

            <!-- Quick suggested chips -->
            <div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:4px;">
              <button class="quick-chip" onclick="askQuickPrompt('Summarize the methodology and main findings of the document.')">
                📌 Retrieve key findings
              </button>
              <button class="quick-chip" onclick="askQuickPrompt('What does NIST SP 800-53 say about account management AC-2?')">
                📘 Ask what a standard says
              </button>
              <button class="quick-chip" onclick="openOnDemandCompliancePanel()">
                ⚖️ On-Demand Compliance Checker
              </button>
              <button class="quick-chip" onclick="askQuickPrompt('Detail the system architecture and structural components.')">
                🏗️ Architecture passages
              </button>
            </div>
          </div>
        </div>

        <!-- Chat Composer Area -->
        <div class="chatbot-composer">
          <div style="display:flex; gap:8px; align-items:flex-end;">
            <textarea 
              id="right-chat-input"
              class="chat-composer-textarea" 
              placeholder="Ask a technical question about your documents..." 
              rows="2"
              onkeydown="handleRightChatKeydown(event)"
              style="resize:none; padding:10px 12px; font-size:0.83rem;"
            ></textarea>
            <button class="btn btn-primary" id="btn-right-chat-send" onclick="submitRightChatMessage()" style="height:42px; width:44px; padding:0; display:flex; align-items:center; justify-content:center; flex-shrink:0;">
              <i data-lucide="send" style="width:16px;height:16px;"></i>
            </button>
          </div>
          <div style="font-size:0.7rem; color:var(--color-text-dim); text-align:center;">
            Answers are strictly cited with <code>[Doc: ..., Page X]</code>. Press Enter to send.
          </div>
        </div>

      </div><!-- /.workspace-right-pane -->

    </div><!-- /.workspace-split-container -->
  `;

  if (window.lucide) lucide.createIcons();

  // Load documents
  await loadWorkspaceDocuments();
}

/**
 * Trigger file selection dialog
 */
function triggerFileInput() {
  const input = document.getElementById('workspace-file-input');
  if (input) input.click();
}

/**
 * Handle file upload selection
 */
async function handleWorkspaceFileSelected(event) {
  const file = event.target.files && event.target.files[0];
  if (!file) return;

  const validExts = ['.pdf', '.docx', '.txt', '.html', '.htm'];
  const ext = '.' + file.name.split('.').pop().toLowerCase();
  if (!validExts.includes(ext)) {
    showToast(`Unsupported format. Allowed: ${validExts.join(', ')}`, 'error');
    event.target.value = '';
    return;
  }

  const formData = new FormData();
  formData.append('file', file);
  formData.append('document_type', 'research_paper');

  showToast(`Uploading '${file.name}'...`, 'info');

  try {
    const res = await api.uploadDocument(formData);
    showToast(`'${file.name}' uploaded successfully with status: Uploaded - Pending Analysis`, 'success');
    event.target.value = '';
    
    // Refresh document list and auto-select
    await loadWorkspaceDocuments();
    if (res && res.document && res.document.id) {
      activeAnalysisDocId = res.document.id;
    }
  } catch (err) {
    showToast(`Upload failed: ${err.message}`, 'error');
    event.target.value = '';
  }
}

/**
 * Fetch and render all uploaded documents in the staged list
 */
async function loadWorkspaceDocuments() {
  const container = document.getElementById('staged-documents-list');
  const countPill = document.getElementById('staged-count-pill');
  const chatDocSelect = document.getElementById('right-chat-doc-selector');

  try {
    currentWorkspaceDocs = await api.getDocuments();
    window.currentWorkspaceDocs = currentWorkspaceDocs;

    if (countPill) {
      countPill.textContent = currentWorkspaceDocs.length;
    }

    // Populate Right Chatbot doc selector
    if (chatDocSelect) {
      let opts = '<option value="">Search Across All Documents</option>';
      for (const d of currentWorkspaceDocs) {
        opts += `<option value="${d.id}" ${d.id === activeRightChatDocId ? 'selected' : ''}>${escapeHtml(d.original_filename)}</option>`;
      }
      chatDocSelect.innerHTML = opts;
    }

    if (!container) return;

    if (!currentWorkspaceDocs || currentWorkspaceDocs.length === 0) {
      container.innerHTML = `
        <div style="background:var(--color-panel-card); border:1px dashed var(--color-border); border-radius:var(--radius-lg); padding:26px; text-align:center; color:var(--color-text-muted);">
          <i data-lucide="file-plus" style="width:28px;height:28px; color:var(--color-highlight); margin-bottom:8px;"></i>
          <div style="font-weight:600; color:var(--text-primary); margin-bottom:4px;">No documents uploaded yet</div>
          <div style="font-size:0.78rem;">Drag and drop a PDF, Word (.docx), Text (.txt), or HTML file above to begin.</div>
        </div>
      `;
      if (window.lucide) lucide.createIcons();
      return;
    }

    // Default active doc if none selected
    if (!activeAnalysisDocId && currentWorkspaceDocs.length > 0) {
      activeAnalysisDocId = currentWorkspaceDocs[0].id;
    }

    let html = '';
    for (const doc of currentWorkspaceDocs) {
      const ext = (doc.original_filename.split('.').pop() || 'pdf').toLowerCase();
      let fmtBadgeClass = 'fmt-badge-pdf';
      let fmtLabel = 'PDF';
      if (ext === 'docx') { fmtBadgeClass = 'fmt-badge-docx'; fmtLabel = 'DOCX'; }
      else if (ext === 'txt') { fmtBadgeClass = 'fmt-badge-txt'; fmtLabel = 'TXT'; }
      else if (ext === 'html' || ext === 'htm') { fmtBadgeClass = 'fmt-badge-html'; fmtLabel = 'HTML'; }

      const docStatus = doc.status || 'Uploaded';
      let statusBadge = '';
      if (docStatus === 'Indexed' || docStatus === 'Completed' || docStatus === 'processed') {
        statusBadge = `
          <span class="badge-status badge-status-completed" style="background:var(--color-success-light); color:var(--color-success); border:1px solid rgba(47, 125, 87, 0.3);">
            <i data-lucide="database" style="width:12px;height:12px;"></i>
            Indexed
          </span>
        `;
      } else if (docStatus.includes('Failed')) {
        statusBadge = `
          <span class="badge-status" style="background:var(--color-danger-light); color:var(--color-danger); border:1px solid rgba(185, 74, 72, 0.3);">
            <i data-lucide="alert-triangle" style="width:12px;height:12px;"></i>
            Indexing Failed
          </span>
        `;
      } else if (docStatus === 'Extracted') {
        statusBadge = `
          <span class="badge-status" style="background:var(--accent-soft); color:var(--accent-color); border:1px solid var(--border-color);">
            <i data-lucide="file-text" style="width:12px;height:12px;"></i>
            Extracted
          </span>
        `;
      } else {
        statusBadge = `
          <span class="badge-status badge-status-pending" style="background:var(--color-warning-light); color:var(--color-warning); border:1px solid rgba(176, 111, 27, 0.3);">
            <i data-lucide="clock" style="width:12px;height:12px;"></i>
            Uploaded
          </span>
        `;
      }

      const isSelected = doc.id === activeAnalysisDocId;

      html += `
        <div class="doc-row-card ${isSelected ? 'active-selected' : ''}" id="doc-card-${doc.id}">
          
          <div style="display:flex; align-items:center; gap:12px; min-width:0; flex:1;">
            <span class="fmt-badge ${fmtBadgeClass}">${fmtLabel}</span>
            <div style="min-width:0; flex:1;">
              <div style="font-weight:600; color:var(--text-primary); font-size:0.88rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; cursor:pointer;" onclick="selectDocumentForAnalysis('${doc.id}')">
                ${escapeHtml(doc.original_filename)}
              </div>
              <div style="font-size:0.74rem; color:var(--color-text-dim); display:flex; align-items:center; gap:8px; margin-top:2px;">
                <span>${doc.total_pages} page(s) / section(s)</span>
                <span>•</span>
                <span>${formatFileSize(doc.file_size_bytes)}</span>
                <span>•</span>
                <span>${formatDate(doc.upload_time)}</span>
              </div>
            </div>
          </div>

          <div style="display:flex; align-items:center; gap:10px; flex-shrink:0;">
            ${statusBadge}

            <!-- Actions: Report, View -->
            <div style="display:flex; align-items:center; gap:6px;">
              <button class="btn btn-secondary btn-sm" onclick="selectDocumentForAnalysis('${doc.id}')" title="Inspect Analysis & Compliance Report" style="padding:4px 9px; font-size:0.75rem; display:inline-flex; align-items:center; gap:5px;">
                <i data-lucide="file-text" style="width:13px;height:13px;"></i>
                <span>Report</span>
              </button>

              <button class="btn btn-secondary btn-sm" onclick="navigateTo('viewer', '${doc.id}')" title="Open Document in Reader" style="padding:4px 9px; font-size:0.75rem; display:inline-flex; align-items:center; gap:5px;">
                <i data-lucide="eye" style="width:13px;height:13px;"></i>
                <span>View</span>
              </button>
            </div>
          </div>

        </div>
      `;
    }

    container.innerHTML = html;
    if (window.lucide) lucide.createIcons();

    // If an active doc is already completed, display its analysis report
    if (activeAnalysisDocId) {
      const activeDoc = currentWorkspaceDocs.find(d => d.id === activeAnalysisDocId);
      if (activeDoc && (activeDoc.status === 'Completed' || activeDoc.status === 'Indexed' || activeDoc.status === 'processed')) {
        await loadAndRenderDocumentAnalysis(activeAnalysisDocId);
      }
    }
  } catch (err) {
    if (container) {
      container.innerHTML = `<div style="padding:14px; color:var(--color-danger); font-size:0.8rem;">Error loading documents: ${err.message}</div>`;
    }
  }
}

/**
 * Select a document to inspect in the deep analysis panel
 */
async function selectDocumentForAnalysis(docId) {
  activeAnalysisDocId = docId;
  structurePage = 1;
  // Update selection UI highlight
  document.querySelectorAll('.doc-row-card').forEach(el => el.classList.remove('active-selected'));
  const card = document.getElementById(`doc-card-${docId}`);
  if (card) card.classList.add('active-selected');

  await loadAndRenderDocumentAnalysis(docId);
}

/**
 * Trigger analysis for all documents or all pending documents
 */
function formatProgressMessage(progress, filename = '') {
  if (!progress) return 'Preparing document for processing...';
  const stage = (progress.stage || '').toLowerCase();
  const labelPrefix = filename ? `${filename}: ` : '';
  if (stage.startsWith('chunking')) {
    return `${labelPrefix}Reading ${progress.extracted_pages || 0} of ${progress.total_pages || 0} pages and identifying document sections...`;
  }
  if (stage.startsWith('cleaning')) {
    return `${labelPrefix}Preparing searchable vector index (${progress.chunks_created || 0} sections ready)...`;
  }
  if (stage.startsWith('embedding')) {
    return `${labelPrefix}Building searchable document index (${progress.embeddings_generated || 0} of ${progress.chunks_created || 0} sections processed)...`;
  }
  if (stage.startsWith('completed')) {
    return `${labelPrefix}Indexing complete (${progress.vectors_stored || 0} searchable sections saved). Running technical analysis...`;
  }
  return `${labelPrefix}Processing document content...`;
}

/**
 * Trigger analysis for all documents or all pending documents
 */
async function triggerStartAnalysis() {
  if (!currentWorkspaceDocs || currentWorkspaceDocs.length === 0) {
    showToast('Please upload a document before running analysis.', 'error');
    return;
  }

  const btn = document.getElementById('btn-master-start-analysis');
  const progressBanner = document.getElementById('analysis-progress-banner');
  const stageText = document.getElementById('progress-stage-text');
  const percentText = document.getElementById('progress-percent-text');
  const barInner = document.getElementById('analysis-progress-bar-inner');

  if (btn) btn.disabled = true;
  if (progressBanner) progressBanner.style.display = 'block';
  if (stageText) stageText.textContent = `Starting document indexing & technical analysis for ${currentWorkspaceDocs.length} document(s)...`;
  if (percentText) percentText.textContent = '10%';
  if (barInner) barInner.style.width = '10%';

  const pollId = currentWorkspaceDocs[0] ? currentWorkspaceDocs[0].id : null;
  let pollTimer = null;
  if (pollId) {
    pollTimer = setInterval(async () => {
      try {
        const st = await api.getDocumentStatus(pollId);
        const p = st && st.progress ? st.progress : null;
        if (p) {
          if (stageText) stageText.textContent = formatProgressMessage(p, st.filename);
          if (percentText) percentText.textContent = `${p.percent || 15}%`;
          if (barInner) barInner.style.width = `${p.percent || 15}%`;
        }
      } catch (e) {
        // Ignore transient poll errors while indexing completes
      }
    }, 700);
  }

  try {
    const res = await api.startBatchAnalysis();
    cachedAnalysisReports = {};

    const totalChunksIndexed = (res.results || []).reduce((acc, item) => acc + (item.indexed_chunks || 0), 0);
    if (stageText) stageText.textContent = `Finished analyzing ${res.processed_count || 0} document(s). ${totalChunksIndexed} searchable sections stored.`;
    if (percentText) percentText.textContent = '100%';
    if (barInner) barInner.style.width = '100%';

    showToast(`Technical analysis complete (${totalChunksIndexed} indexed sections).`, 'success');

    await loadWorkspaceDocuments();

    if (currentWorkspaceDocs.length > 0) {
      activeAnalysisDocId = currentWorkspaceDocs[0].id;
      await loadAndRenderDocumentAnalysis(activeAnalysisDocId);
    }
  } catch (err) {
    showToast(`Analysis error: ${err.message}`, 'error');
  } finally {
    if (pollTimer) clearInterval(pollTimer);
    if (btn) btn.disabled = false;
    setTimeout(() => {
      if (progressBanner) progressBanner.style.display = 'none';
    }, 1500);
  }
}

/**
 * Trigger analysis for a single document
 */
async function triggerSingleDocAnalysis(docId) {
  const progressBanner = document.getElementById('analysis-progress-banner');
  const stageText = document.getElementById('progress-stage-text');
  const percentText = document.getElementById('progress-percent-text');
  const barInner = document.getElementById('analysis-progress-bar-inner');

  if (progressBanner) progressBanner.style.display = 'block';
  if (stageText) stageText.textContent = 'Reading extracted pages and indexing document sections...';
  if (percentText) percentText.textContent = '15%';
  if (barInner) barInner.style.width = '15%';

  const pollTimer = setInterval(async () => {
    try {
      const st = await api.getDocumentStatus(docId);
      const p = st && st.progress ? st.progress : null;
      if (p) {
        if (stageText) stageText.textContent = formatProgressMessage(p, st.filename);
        if (percentText) percentText.textContent = `${p.percent || 20}%`;
        if (barInner) barInner.style.width = `${p.percent || 20}%`;
      }
    } catch (e) {
      // Ignore transient poll errors
    }
  }, 700);

  try {
    const res = await api.startAnalysis(docId);
    delete cachedAnalysisReports[docId];
    const m = res.metrics || {};
    if (stageText) {
      stageText.textContent = `Finished — ${m.extracted_pages ?? 0} of ${m.total_pages ?? 0} pages indexed (${m.vectors_stored ?? res.indexed_chunks ?? 0} searchable sections).`;
    }
    if (percentText) percentText.textContent = '100%';
    if (barInner) barInner.style.width = '100%';
    showToast(`'${res.filename}' analyzed and indexed (${res.indexed_chunks || 0} sections stored).`, 'success');

    activeAnalysisDocId = docId;
    await loadWorkspaceDocuments();
    await loadAndRenderDocumentAnalysis(docId);
  } catch (err) {
    showToast(`Failed to analyze document: ${err.message}`, 'error');
  } finally {
    clearInterval(pollTimer);
    setTimeout(() => {
      if (progressBanner) progressBanner.style.display = 'none';
    }, 1500);
  }
}

/**
 * Fetch full analysis & compliance report and render the comprehensive results view
 */
async function loadAndRenderDocumentAnalysis(docId) {
  const container = document.getElementById('deep-analysis-results-area');
  if (!container) return;

  container.style.display = 'block';
  container.innerHTML = `
    <div style="padding:24px; text-align:center; color:var(--color-text-dim); background:var(--color-panel); border:1px solid var(--color-border); border-radius:var(--radius-xl);">
      <div class="spin-loader" style="width:20px;height:20px; border:2px solid var(--color-electric); border-top-color:transparent; border-radius:50%; animation:spin 0.8s linear infinite; margin:0 auto 10px;"></div>
      Loading comprehensive technical analysis & compliance report...
    </div>
  `;

  try {
    let reportData = cachedAnalysisReports[docId];
    if (!reportData) {
      reportData = await api.getFullAnalysis(docId);
      cachedAnalysisReports[docId] = reportData;
    }

    renderAnalysisResults(reportData);
  } catch (err) {
    container.innerHTML = `
      <div style="padding:20px; background:var(--color-panel); border:1px solid var(--color-danger); border-radius:var(--radius-lg); color:var(--color-danger); font-size:0.84rem;">
        Failed to load analysis: ${err.message}. Please click 'Analyze' to generate reports.
      </div>
    `;
  }
}

/**
 * Render the rich analysis tabs: Summary, Document Structure, Technical Findings,
 * Missing Info, Inconsistencies, Unsupported Claims, Recommendations, and On-Demand Compliance Checker.
 */
function renderAnalysisResults(data) {
  const container = document.getElementById('deep-analysis-results-area');
  if (!container) return;

  const analysis = data.analysis || {};
  const metrics = data.metrics || {};
  const docTitle = data.filename || 'Document';
  if (!complianceFormState.targetDocId) {
    complianceFormState.targetDocId = data.document_id || activeAnalysisDocId || '';
  }

  const validTabs = ['summary', 'structure', 'missing', 'recommendations'];
  if (!validTabs.includes(activeAnalysisTab)) {
    activeAnalysisTab = 'summary';
  }

  const detectedSections = analysis.detected_sections || [];
  const sectionsTotal = analysis.detected_sections_total ?? metrics.structural_sections_total ?? detectedSections.length;
  const sectionsDisplayed = analysis.detected_sections_displayed ?? metrics.structural_sections_displayed ?? detectedSections.length;
  const missingItems = analysis.missing_info_items || [];
  const missingGapCount = missingItems.length > 0
    ? missingItems.filter(m => m.status === 'POTENTIALLY MISSING').length
    : (analysis.missing_sections || []).length;
  const recItems = analysis.recommendation_items || [];

  const totalPages = metrics.total_pages ?? analysis.total_pages ?? 0;
  const extractedPages = metrics.extracted_pages ?? totalPages;
  const vectorsStored = metrics.vectors_stored ?? 0;
  const docCategory = analysis.inferred_document_category || 'Technical Document';

  container.innerHTML = `
    <div class="analysis-results-card">
      
      <!-- Top Overview Banner -->
      <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--color-border); padding-bottom:16px;">
        <div style="flex:1; min-width:240px;">
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <span class="badge-status badge-status-completed">
              <i data-lucide="check-circle" style="width:12px;height:12px;"></i>
              ${escapeHtml(docCategory)}
            </span>
            <span style="font-size:0.78rem; color:var(--color-text-dim);">${formatNumber(vectorsStored)} ChromaDB Vector(s) • ${formatNumber(extractedPages)}/${formatNumber(totalPages)} Pages Extracted</span>
          </div>
          <h3 style="font-size:1.15rem; font-weight:800; color:var(--text-primary); margin-top:6px;">
            ${escapeHtml(docTitle)}
          </h3>
          <div style="font-size:0.8rem; color:var(--color-text-muted); margin-top:3px;">
            ${escapeHtml(analysis.executive_summary || 'Document analysis completed.')}
          </div>
        </div>
      </div>

      <!-- Strictly Four Analysis Tabs (Compliance Checker is separate outside these tabs) -->
      <div class="analysis-tabs-bar" style="display:flex; gap:6px; overflow-x:auto; padding-bottom:4px; border-bottom:1px solid var(--color-border-subtle);">
        <button class="analysis-tab-btn ${activeAnalysisTab === 'summary' ? 'active' : ''}" data-analysis-tab="summary" onclick="switchAnalysisTab('summary')">
          <i data-lucide="file-text" style="width:14px;height:14px; margin-right:4px;"></i>
          Summary & Indexing
        </button>
        <button class="analysis-tab-btn ${activeAnalysisTab === 'structure' ? 'active' : ''}" data-analysis-tab="structure" onclick="switchAnalysisTab('structure')">
          <i data-lucide="list-tree" style="width:14px;height:14px; margin-right:4px;"></i>
          Structure (${sectionsTotal > sectionsDisplayed ? `${formatNumber(sectionsDisplayed)}/${formatNumber(sectionsTotal)}` : formatNumber(sectionsTotal)})
        </button>
        <button class="analysis-tab-btn ${activeAnalysisTab === 'missing' ? 'active' : ''}" data-analysis-tab="missing" onclick="switchAnalysisTab('missing')">
          <i data-lucide="alert-circle" style="width:14px;height:14px; margin-right:4px;"></i>
          Missing Info (${missingGapCount})
        </button>
        <button class="analysis-tab-btn ${activeAnalysisTab === 'recommendations' ? 'active' : ''}" data-analysis-tab="recommendations" onclick="switchAnalysisTab('recommendations')">
          <i data-lucide="check-square" style="width:14px;height:14px; margin-right:4px;"></i>
          Recommendations (${recItems.length})
        </button>
      </div>

      <!-- Tab Content Area -->
      <div id="analysis-tab-content" style="padding-top:4px;">
        ${getAnalysisTabHtml(activeAnalysisTab, data)}
      </div>

    </div>
  `;

  if (compliancePanelOpen) {
    renderComplianceCheckerPanel();
  }
  if (window.lucide) lucide.createIcons();
}

function setStructurePage(nextPage) {
  structurePage = Math.max(1, nextPage);
  const reportData = cachedAnalysisReports[activeAnalysisDocId];
  if (reportData) renderAnalysisResults(reportData);
}

/**
 * Separate On-Demand Compliance Checker Controller (Method A + Method B)
 */
function openOnDemandCompliancePanel(docId = null) {
  if (docId) {
    complianceFormState.targetDocId = docId;
  } else if (!complianceFormState.targetDocId) {
    complianceFormState.targetDocId = activeAnalysisDocId || (currentWorkspaceDocs[0] ? currentWorkspaceDocs[0].id : '');
  }
  if (complianceFormState.methodBDocId === complianceFormState.targetDocId) {
    complianceFormState.methodBDocId = '';
  }

  compliancePanelOpen = true;
  renderComplianceCheckerPanel();
  const panel = document.getElementById('compliance-checker-panel');
  if (panel) panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function closeComplianceCheckerPanel() {
  compliancePanelOpen = false;
  const panel = document.getElementById('compliance-checker-panel');
  if (panel) panel.style.display = 'none';
}

function setComplianceMethod(method) {
  complianceMethod = method === 'upload' ? 'upload' : 'manual';
  renderComplianceCheckerPanel();
}

function onComplianceTargetChange(targetId) {
  complianceFormState.targetDocId = targetId;
  if (complianceFormState.methodBDocId === targetId) {
    complianceFormState.methodBDocId = '';
    complianceFormState.extractedRows = [];
    complianceFormState.extractedMeta = null;
  }
  renderComplianceCheckerPanel();
}

function parseManualLinesClient(rawText) {
  const lines = String(rawText || '').split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  const idRe = /^((?:REQ|FR|NFR|SEC|POL|STD|CHK|AC|AU|CM|IA|SC|SI|CLAUSE|SECTION|R)[-_ ]?\d+(?:[.\-]\d+)*)\s*[:.\-\)]+\s*(.+)$/i;
  const bulletRe = /^(?:\d+(?:\.\d+)*[.\):]?|[-•\*])\s+(.+)$/;
  return lines.map((line, idx) => {
    let rid = `REQ-${String(idx + 1).padStart(2, '0')}`;
    let body = line;
    const mId = line.match(idRe);
    if (mId) {
      rid = mId[1].trim().toUpperCase();
      body = mId[2].trim();
    } else {
      const mBul = line.match(bulletRe);
      if (mBul && mBul[1].trim().length >= 2) {
        body = mBul[1].trim();
      }
    }
    return { id: rid, description: body };
  });
}

function stageManualRequirementsFromText() {
  const ta = document.getElementById('comp-manual-textarea');
  const raw = ta ? ta.value : complianceFormState.manualText;
  complianceFormState.manualText = raw;
  const rows = parseManualLinesClient(raw);
  if (rows.length === 0) {
    showToast('Enter at least one requirement before loading the review list.', 'info');
    return;
  }
  complianceFormState.manualRows = rows;
  complianceFormState.manualRowsInitialized = true;
  renderComplianceCheckerPanel();
}

function addManualRequirementRow() {
  if (!complianceFormState.manualRowsInitialized && complianceFormState.manualText.trim()) {
    complianceFormState.manualRows = parseManualLinesClient(complianceFormState.manualText);
  }
  complianceFormState.manualRowsInitialized = true;
  const nextNum = complianceFormState.manualRows.length + 1;
  complianceFormState.manualRows.push({
    id: `REQ-${String(nextNum).padStart(2, '0')}`,
    description: '',
  });
  renderComplianceCheckerPanel();
}

function updateManualRequirementRow(index, field, value) {
  if (!complianceFormState.manualRows[index]) return;
  complianceFormState.manualRows[index][field] = value;
}

function removeManualRequirementRow(index) {
  complianceFormState.manualRows.splice(index, 1);
  if (complianceFormState.manualRows.length === 0) {
    complianceFormState.manualRowsInitialized = false;
  }
  renderComplianceCheckerPanel();
}

function clearManualRequirements() {
  complianceFormState.manualText = '';
  complianceFormState.manualRows = [];
  complianceFormState.manualRowsInitialized = false;
  renderComplianceCheckerPanel();
}

async function handleMethodBFileUpload(event) {
  const file = event.target.files && event.target.files[0];
  if (!file) return;
  const formData = new FormData();
  formData.append('file', file);
  formData.append('document_type', 'technical_document');
  showToast(`Uploading reference standard '${file.name}'...`, 'info');
  try {
    const up = await api.uploadDocument(formData);
    const stdId = up && up.document ? up.document.id : null;
    if (stdId) {
      await api.startAnalysis(stdId);
      complianceFormState.methodBDocId = stdId;
      complianceFormState.extractedRows = [];
      complianceFormState.extractedMeta = null;
      await loadWorkspaceDocuments();
      showToast(`Reference standard '${file.name}' ready. Extracting clauses for review...`, 'success');
      await extractMethodBRequirements();
    }
  } catch (err) {
    showToast(`Failed to upload standard: ${err.message}`, 'error');
  } finally {
    event.target.value = '';
  }
}

async function extractMethodBRequirements() {
  const stdSel = document.getElementById('comp-method-b-doc-select');
  const stdId = (stdSel ? stdSel.value : complianceFormState.methodBDocId) || '';
  if (!stdId) {
    showToast('Select or upload a reference standard/checklist document first.', 'info');
    return;
  }
  if (stdId === complianceFormState.targetDocId) {
    showToast('Reference standard and target document cannot be the same file.', 'error');
    return;
  }
  complianceFormState.methodBDocId = stdId;
  complianceFormState.extracting = true;
  renderComplianceCheckerPanel();
  try {
    const res = await api.extractRequirements({
      standard_document_id: stdId,
      max_requirements: 50,
    });
    complianceFormState.extracting = false;
    complianceFormState.extractedMeta = {
      standard_name: res.standard_name,
      total_extracted: res.total_extracted,
      returned_count: res.returned_count,
      clarity_message: res.clarity_message,
      needs_manual_review: res.needs_manual_review,
    };
    complianceFormState.extractedRows = (res.requirements || []).map((r, i) => ({
      id: r.id || `REQ-${String(i + 1).padStart(2, '0')}`,
      name: r.name || '',
      description: r.description || '',
      source_page: r.source_page || null,
      selected: i < 25,
    }));
    renderComplianceCheckerPanel();
    if (res.needs_manual_review) {
      showToast('No clear requirement clauses extracted. Review source or enter requirements manually in Method A.', 'info');
    } else {
      showToast(`Extracted ${res.returned_count} of ${res.total_extracted} clauses for review.`, 'success');
    }
  } catch (err) {
    complianceFormState.extracting = false;
    renderComplianceCheckerPanel();
    showToast(`Extraction error: ${err.message}`, 'error');
  }
}

function toggleExtractedRow(index, checked) {
  if (complianceFormState.extractedRows[index]) {
    complianceFormState.extractedRows[index].selected = Boolean(checked);
    const badge = document.getElementById('comp-method-b-selected-count');
    if (badge) {
      const selCount = complianceFormState.extractedRows.filter(r => r.selected).length;
      badge.textContent = `${selCount} selected`;
    }
  }
}

function toggleAllExtractedRows(selectAll) {
  complianceFormState.extractedRows.forEach((r, idx) => {
    r.selected = selectAll ? idx < 25 : false;
  });
  renderComplianceCheckerPanel();
}

function updateExtractedRow(index, field, value) {
  if (complianceFormState.extractedRows[index]) {
    complianceFormState.extractedRows[index][field] = value;
  }
}

async function submitMethodACompliance() {
  const targetSel = document.getElementById('comp-target-doc-select');
  const labelEl = document.getElementById('comp-manual-label-input');
  const ta = document.getElementById('comp-manual-textarea');

  const targetId = targetSel ? targetSel.value : complianceFormState.targetDocId;
  const stdLabel = labelEl ? labelEl.value.trim() : complianceFormState.manualLabel;
  if (ta) complianceFormState.manualText = ta.value;

  if (!targetId) {
    showToast('Select a Target Document to evaluate.', 'error');
    return;
  }

  let rowsToEval = [];
  if (complianceFormState.manualRowsInitialized && complianceFormState.manualRows.length > 0) {
    rowsToEval = complianceFormState.manualRows
      .filter(r => r.description && r.description.trim())
      .map((r, i) => ({
        id: (r.id && r.id.trim()) ? r.id.trim() : `REQ-${String(i + 1).padStart(2, '0')}`,
        description: r.description.trim(),
      }));
  } else if (complianceFormState.manualText && complianceFormState.manualText.trim()) {
    rowsToEval = parseManualLinesClient(complianceFormState.manualText);
  }

  if (rowsToEval.length === 0) {
    showToast('Enter at least one compliance requirement before running assessment.', 'error');
    return;
  }

  complianceFormState.targetDocId = targetId;
  complianceFormState.manualLabel = stdLabel;
  complianceFormState.running = true;
  renderComplianceCheckerPanel();

  try {
    const report = await api.assessCompliance({
      target_document_id: targetId,
      standard_document_id: null,
      standard_name: stdLabel || 'Manual Requirements Checklist',
      checklist_text: null,
      custom_requirements: rowsToEval,
    });
    complianceFormState.running = false;
    complianceFormState.lastReport = report;
    if (cachedAnalysisReports[targetId]) {
      cachedAnalysisReports[targetId].compliance = report;
    }
    renderComplianceCheckerPanel();
    showToast(`Assessed ${report.requirements_evaluated_count} manual requirement(s).`, 'success');
  } catch (err) {
    complianceFormState.running = false;
    renderComplianceCheckerPanel();
    showToast(`Compliance assessment failed: ${err.message}`, 'error');
  }
}

async function submitMethodBCompliance() {
  const targetSel = document.getElementById('comp-target-doc-select');
  const targetId = targetSel ? targetSel.value : complianceFormState.targetDocId;
  const refDocId = complianceFormState.methodBDocId;

  if (!targetId) {
    showToast('Select a Target Document to evaluate.', 'error');
    return;
  }
  if (!refDocId) {
    showToast('Select or upload a Reference Standard first.', 'error');
    return;
  }
  if (targetId === refDocId) {
    showToast('Target Document and Reference Standard cannot be the same file.', 'error');
    return;
  }

  const chosen = complianceFormState.extractedRows
    .filter(r => r.selected && r.description && r.description.trim())
    .map((r, i) => ({
      id: (r.id && r.id.trim()) ? r.id.trim() : `REQ-${String(i + 1).padStart(2, '0')}`,
      name: r.name || r.description.trim().slice(0, 72),
      description: r.description.trim(),
      source_page: r.source_page || null,
    }));

  if (chosen.length === 0) {
    showToast('Select at least one extracted requirement to assess.', 'error');
    return;
  }

  complianceFormState.targetDocId = targetId;
  complianceFormState.running = true;
  renderComplianceCheckerPanel();

  try {
    const refDoc = currentWorkspaceDocs.find(d => d.id === refDocId);
    const report = await api.assessCompliance({
      target_document_id: targetId,
      standard_document_id: refDocId,
      standard_name: refDoc ? refDoc.original_filename : null,
      checklist_text: null,
      custom_requirements: chosen,
    });
    complianceFormState.running = false;
    complianceFormState.lastReport = report;
    if (cachedAnalysisReports[targetId]) {
      cachedAnalysisReports[targetId].compliance = report;
    }
    renderComplianceCheckerPanel();
    showToast(`Assessed ${report.requirements_evaluated_count} requirement(s) from standard.`, 'success');
  } catch (err) {
    complianceFormState.running = false;
    renderComplianceCheckerPanel();
    showToast(`Compliance assessment failed: ${err.message}`, 'error');
  }
}

function renderComplianceCheckerPanel() {
  const panel = document.getElementById('compliance-checker-panel');
  if (!panel) return;
  if (!compliancePanelOpen) {
    panel.style.display = 'none';
    return;
  }
  panel.style.display = 'block';

  const targetDocId = complianceFormState.targetDocId || activeAnalysisDocId || (currentWorkspaceDocs[0] ? currentWorkspaceDocs[0].id : '');
  complianceFormState.targetDocId = targetDocId;
  const targetOptions = currentWorkspaceDocs.map(d =>
    `<option value="${d.id}" ${d.id === targetDocId ? 'selected' : ''}>${escapeHtml(d.original_filename)}</option>`
  ).join('');

  const refOptions = currentWorkspaceDocs
    .filter(d => d.id !== targetDocId)
    .map(d => `<option value="${d.id}" ${d.id === complianceFormState.methodBDocId ? 'selected' : ''}>${escapeHtml(d.original_filename)}</option>`)
    .join('');

  let methodHtml = '';
  if (complianceMethod === 'manual') {
    const rowsHtml = complianceFormState.manualRowsInitialized && complianceFormState.manualRows.length > 0
      ? `
        <div style="background:var(--bg-card); border:1px solid var(--border-color); border-radius:var(--radius-md); padding:10px; display:flex; flex-direction:column; gap:8px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
            <span style="font-size:0.76rem; font-weight:700; color:var(--text-primary);">Editable Requirements (${complianceFormState.manualRows.length})</span>
            <div style="display:flex; gap:6px;">
              <button type="button" class="btn btn-secondary btn-sm" onclick="addManualRequirementRow()" style="padding:3px 9px; font-size:0.73rem;">+ Add Requirement</button>
              <button type="button" class="btn btn-secondary btn-sm" onclick="clearManualRequirements()" style="padding:3px 9px; font-size:0.73rem;">Clear</button>
            </div>
          </div>
          ${complianceFormState.manualRows.map((row, idx) => `
            <div style="display:flex; gap:8px; align-items:center;">
              <input type="text" value="${escapeHtml(row.id)}" onchange="updateManualRequirementRow(${idx}, 'id', this.value)" style="width:90px; padding:6px 8px; font-size:0.76rem; font-weight:600; background:var(--bg-elevated); border:1px solid var(--border-color); border-radius:var(--radius-sm); color:var(--text-primary);" placeholder="REQ-01" />
              <input type="text" value="${escapeHtml(row.description)}" onchange="updateManualRequirementRow(${idx}, 'description', this.value)" style="flex:1; padding:6px 10px; font-size:0.78rem; background:var(--bg-elevated); border:1px solid var(--border-color); border-radius:var(--radius-sm); color:var(--text-primary);" placeholder="Enter requirement statement..." />
              <button type="button" class="btn btn-secondary btn-sm" onclick="removeManualRequirementRow(${idx})" title="Remove row" style="padding:4px 8px; font-size:0.74rem;">×</button>
            </div>
          `).join('')}
        </div>
      `
      : '';

    methodHtml = `
      <div style="display:flex; flex-direction:column; gap:10px;">
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:10px;">
          <div>
            <label style="display:block; font-size:0.72rem; font-weight:600; color:var(--color-text-muted); margin-bottom:4px;">Target Document (Being Evaluated)</label>
            <select id="comp-target-doc-select" class="select-navy" style="width:100%; font-size:0.8rem;" onchange="onComplianceTargetChange(this.value)">
              ${targetOptions}
            </select>
          </div>
          <div>
            <label style="display:block; font-size:0.72rem; font-weight:600; color:var(--color-text-muted); margin-bottom:4px;">Checklist Label (Optional)</label>
            <input id="comp-manual-label-input" type="text" class="search-input-navy" style="width:100%; padding:8px 12px;" placeholder="e.g. SRS Security & Performance Rules" value="${escapeHtml(complianceFormState.manualLabel)}" oninput="complianceFormState.manualLabel=this.value;" />
          </div>
        </div>

        <div>
          <label style="display:block; font-size:0.72rem; font-weight:600; color:var(--color-text-muted); margin-bottom:4px;">
            Enter or Paste Requirements (one per line; IDs auto-assigned REQ-01, REQ-02... if omitted)
          </label>
          <textarea id="comp-manual-textarea" rows="5" class="chat-composer-textarea" style="width:100%; background:var(--bg-card); border:1px solid var(--border-color); border-radius:var(--radius-md); padding:10px 12px; font-size:0.8rem;" placeholder="REQ-01: The system must support role-based access control.&#10;REQ-02: Sensitive data must be encrypted at rest and in transit.&#10;REQ-03: System response time must be below 200 ms." oninput="complianceFormState.manualText=this.value;">${escapeHtml(complianceFormState.manualText)}</textarea>
        </div>

        ${rowsHtml}

        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
          <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
            <button type="button" class="btn btn-secondary btn-sm" id="btn-stage-manual-reqs" onclick="stageManualRequirementsFromText()">Review &amp; Edit Rows</button>
            <button type="button" class="btn btn-secondary btn-sm" id="btn-add-manual-req" onclick="addManualRequirementRow()">+ Add Requirement</button>
            <span style="font-size:0.73rem; color:var(--color-text-muted);">Up to 25 requirements evaluated per run.</span>
          </div>
          <button type="button" class="btn btn-primary btn-sm" id="btn-assess-method-a" onclick="submitMethodACompliance()" ${complianceFormState.running ? 'disabled' : ''}>
            <i data-lucide="play" style="width:13px;height:13px;"></i>
            <span>${complianceFormState.running ? 'Assessing...' : 'Assess Compliance'}</span>
          </button>
        </div>
      </div>
    `;
  } else {
    const extMeta = complianceFormState.extractedMeta;
    const selCount = complianceFormState.extractedRows.filter(r => r.selected).length;
    const reviewHtml = complianceFormState.extractedRows.length > 0
      ? `
        <div style="background:var(--bg-card); border:1px solid var(--border-color); border-radius:var(--radius-md); padding:10px; display:flex; flex-direction:column; gap:8px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
            <div style="font-size:0.76rem; font-weight:700; color:var(--text-primary);">
              Review Extracted Requirements (${complianceFormState.extractedRows.length} shown of ${extMeta ? extMeta.total_extracted : complianceFormState.extractedRows.length} extracted)
              <span id="comp-method-b-selected-count" style="margin-left:8px; color:var(--accent-color);">${selCount} selected</span>
            </div>
            <div style="display:flex; gap:6px;">
              <button type="button" class="btn btn-secondary btn-sm" onclick="toggleAllExtractedRows(true)" style="padding:3px 9px; font-size:0.73rem;">Select First 25</button>
              <button type="button" class="btn btn-secondary btn-sm" onclick="toggleAllExtractedRows(false)" style="padding:3px 9px; font-size:0.73rem;">Deselect All</button>
            </div>
          </div>
          ${extMeta && extMeta.clarity_message ? `
            <div style="font-size:0.74rem; color:var(--color-warning); background:var(--color-warning-light); padding:7px 10px; border-radius:4px;">
              ${escapeHtml(extMeta.clarity_message)}
            </div>
          ` : ''}
          <div style="max-height:240px; overflow-y:auto; display:flex; flex-direction:column; gap:6px; padding-right:4px;">
            ${complianceFormState.extractedRows.map((row, idx) => `
              <div style="display:flex; gap:8px; align-items:center; padding:5px 6px; background:var(--bg-elevated); border-radius:4px; border:1px solid var(--border-color);">
                <input type="checkbox" ${row.selected ? 'checked' : ''} onchange="toggleExtractedRow(${idx}, this.checked)" />
                <input type="text" value="${escapeHtml(row.id)}" onchange="updateExtractedRow(${idx}, 'id', this.value)" style="width:82px; padding:4px 6px; font-size:0.73rem; font-weight:700; background:var(--bg-card); border:1px solid var(--border-color); border-radius:4px; color:var(--text-primary);" />
                <input type="text" value="${escapeHtml(row.description)}" onchange="updateExtractedRow(${idx}, 'description', this.value)" style="flex:1; padding:4px 8px; font-size:0.75rem; background:var(--bg-card); border:1px solid var(--border-color); border-radius:4px; color:var(--text-primary);" />
                ${row.source_page ? `<span style="font-size:0.69rem; color:var(--color-text-dim); white-space:nowrap;">Std p.${row.source_page}</span>` : ''}
              </div>
            `).join('')}
          </div>
          <div style="display:flex; justify-content:flex-end;">
            <button type="button" class="btn btn-primary btn-sm" id="btn-assess-method-b" onclick="submitMethodBCompliance()" ${complianceFormState.running ? 'disabled' : ''}>
              <i data-lucide="play" style="width:13px;height:13px;"></i>
              <span>${complianceFormState.running ? 'Assessing Selected...' : 'Assess Selected Requirements'}</span>
            </button>
          </div>
        </div>
      `
      : (extMeta && extMeta.needs_manual_review ? `
        <div style="padding:10px 12px; background:var(--color-warning-light); border:1px solid rgba(176, 111, 27, 0.3); border-radius:var(--radius-md); color:var(--color-warning); font-size:0.78rem;">
          ${escapeHtml(extMeta.clarity_message || 'No verifiable requirements extracted. Try Method A to enter requirements manually.')}
        </div>
      ` : '');

    methodHtml = `
      <div style="display:flex; flex-direction:column; gap:10px;">
        <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:10px;">
          <div>
            <label style="display:block; font-size:0.72rem; font-weight:600; color:var(--color-text-muted); margin-bottom:4px;">Target Document (Being Evaluated)</label>
            <select id="comp-target-doc-select" class="select-navy" style="width:100%; font-size:0.8rem;" onchange="onComplianceTargetChange(this.value)">
              ${targetOptions}
            </select>
          </div>
          <div>
            <label style="display:block; font-size:0.72rem; font-weight:600; color:var(--color-text-muted); margin-bottom:4px;">Reference Standard / Checklist Document (Separate from Target)</label>
            <select id="comp-method-b-doc-select" class="select-navy" style="width:100%; font-size:0.8rem;" onchange="complianceFormState.methodBDocId=this.value; complianceFormState.extractedRows=[]; complianceFormState.extractedMeta=null; renderComplianceCheckerPanel();">
              <option value="">-- Select uploaded reference document --</option>
              ${refOptions}
            </select>
          </div>
        </div>

        <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px; background:var(--bg-card); border:1px dashed var(--border-color); border-radius:var(--radius-md); padding:10px 14px;">
          <div style="display:flex; flex-direction:column; gap:2px;">
            <label for="comp-method-b-file-input" style="font-size:0.78rem; font-weight:700; color:var(--text-primary); cursor:pointer;">
              Upload Reference Standard or Checklist (PDF, DOCX, TXT)
            </label>
            <span style="font-size:0.72rem; color:var(--color-text-muted);">Uploaded reference files remain separate from the Target Document.</span>
          </div>
          <div style="display:flex; align-items:center; gap:8px;">
            <input id="comp-method-b-file-input" type="file" accept=".pdf,.docx,.txt,.html,.htm" onchange="handleMethodBFileUpload(event)" style="font-size:0.75rem; max-width:230px;" />
            <button type="button" class="btn btn-secondary btn-sm" id="btn-extract-method-b" onclick="extractMethodBRequirements()" ${complianceFormState.extracting ? 'disabled' : ''}>
              ${complianceFormState.extracting ? 'Extracting...' : 'Extract Requirements'}
            </button>
          </div>
        </div>

        ${reviewHtml}
      </div>
    `;
  }

  const report = complianceFormState.lastReport;
  let resultsHtml = '';
  if (report && report.needs_standard_clarification) {
    resultsHtml = `
      <div style="padding:12px 14px; background:var(--color-warning-light); border:1px solid rgba(176, 111, 27, 0.3); border-radius:var(--radius-md); color:var(--color-warning); font-size:0.8rem;">
        <strong>Clarification Required:</strong> ${escapeHtml(report.clarification_message)}
      </div>
    `;
  } else if (report && (report.items || []).length > 0) {
    const reqExtracted = report.requirements_extracted_total ?? report.items.length;
    const reqEvaluated = report.requirements_evaluated_count ?? report.items.length;
    const notEvaluated = Math.max(0, reqExtracted - reqEvaluated);
    const wasTruncated = Boolean(report.requirements_truncated) || notEvaluated > 0;

    resultsHtml = `
      <div style="display:flex; flex-direction:column; gap:12px; margin-top:4px; border-top:1px solid var(--border-color); padding-top:14px;">
        <div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center; font-size:0.74rem;">
          <span style="padding:3px 9px; border-radius:var(--radius-full); background:var(--color-success-light); color:var(--color-success); font-weight:700;">COMPLIANT: ${report.compliant_count || 0}</span>
          <span style="padding:3px 9px; border-radius:var(--radius-full); background:var(--color-warning-light); color:var(--color-warning); font-weight:700;">PARTIALLY COMPLIANT: ${report.partially_compliant_count || 0}</span>
          <span style="padding:3px 9px; border-radius:var(--radius-full); background:var(--color-danger-light); color:var(--color-danger); font-weight:700;">NON-COMPLIANT: ${report.non_compliant_count || 0}</span>
          <span style="padding:3px 9px; border-radius:var(--radius-full); background:var(--accent-soft); color:var(--accent-color); font-weight:700;">INCONCLUSIVE: ${report.inconclusive_count || 0}</span>
          <span style="padding:3px 9px; border-radius:var(--radius-full); background:var(--bg-card); border:1px solid var(--border-color); color:var(--color-text-muted); font-weight:700;">NOT APPLICABLE: ${report.not_applicable_count || 0}</span>
        </div>

        <div style="display:flex; flex-wrap:wrap; gap:8px; align-items:center; font-size:0.74rem;">
          <span style="padding:2px 8px; border-radius:var(--radius-full); background:var(--bg-card); border:1px solid var(--border-color);">Extracted: <strong>${reqExtracted}</strong></span>
          <span style="padding:2px 8px; border-radius:var(--radius-full); background:var(--accent-soft); border:1px solid var(--border-color);">Evaluated: <strong>${reqEvaluated}</strong></span>
          ${wasTruncated ? `<span style="padding:2px 8px; border-radius:var(--radius-full); background:var(--color-warning-light); color:var(--color-warning); font-weight:600;">Not Evaluated: ${notEvaluated}</span>` : ''}
          ${report.compliance_rate_percent !== null && report.compliance_rate_percent !== undefined ? `<span style="padding:2px 8px; border-radius:var(--radius-full); background:var(--bg-card); border:1px solid var(--border-color);">Match Rate: <strong>${report.compliance_rate_percent}%</strong></span>` : ''}
        </div>

        <div style="background:var(--bg-card); border:1px solid var(--border-color); border-radius:var(--radius-md); padding:10px 14px; font-size:0.78rem; color:var(--text-primary); line-height:1.5;">
          ${escapeHtml(report.summary)}
        </div>

        ${report.items.map(item => {
          const stUpper = (item.status || '').toUpperCase();
          let statusColor = 'var(--color-danger)';
          let statusBg = 'var(--color-danger-light)';
          if (stUpper === 'COMPLIANT') {
            statusColor = 'var(--color-success)';
            statusBg = 'var(--color-success-light)';
          } else if (stUpper === 'PARTIALLY COMPLIANT') {
            statusColor = 'var(--color-warning)';
            statusBg = 'var(--color-warning-light)';
          } else if (stUpper === 'INCONCLUSIVE' || stUpper === 'NOT APPLICABLE') {
            statusColor = 'var(--accent-color)';
            statusBg = 'var(--accent-soft)';
          }
          const missingList = item.missing_information || [];
          const targetLabel = item.target_document_title || report.document_title || 'Target Document';
          return `
            <div class="compliance-item-card">
              <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:10px;">
                <div>
                  <span style="font-size:0.75rem; font-weight:700; color:var(--color-electric);">${escapeHtml(item.id)}</span>
                  <span style="margin-left:8px; font-size:0.71rem; padding:1px 6px; border-radius:4px; background:var(--bg-elevated); border:1px solid var(--border-color); color:var(--color-text-muted);">Confidence: ${escapeHtml(item.confidence || 'MEDIUM')}</span>
                  <div style="font-size:0.84rem; font-weight:600; color:var(--text-primary); margin-top:4px;">${escapeHtml(item.requirement_description)}</div>
                </div>
                <span style="padding:3px 10px; border-radius:var(--radius-full); font-size:0.73rem; font-weight:700; background:${statusBg}; color:${statusColor}; white-space:nowrap;">
                  ${escapeHtml(item.status)}
                </span>
              </div>
              <div style="font-size:0.73rem; color:var(--color-text-dim);">
                Target File: <strong>${escapeHtml(targetLabel)}</strong> • Page: <strong>${item.page_number ? `Page ${item.page_number}` : 'N/A'}</strong>
              </div>
              ${item.evidence_text ? `
                <div class="chat-citation-box">
                  <strong>Supporting Passage (${escapeHtml(targetLabel)}, Page ${item.page_number || 1}):</strong> "${escapeHtml(item.evidence_text)}"
                </div>
              ` : `
                <div style="font-size:0.76rem; color:${statusColor}; background:${statusBg}; padding:8px 12px; border-radius:4px;">
                  <strong>Evidence:</strong> ${stUpper === 'NOT APPLICABLE' ? 'Out of scope / conditional trigger absent in' : stUpper === 'INCONCLUSIVE' ? 'Insufficient decisive evidence in' : 'No qualifying evidence found in'} <em>${escapeHtml(targetLabel)}</em>.
                </div>
              `}
              ${missingList.length > 0 ? `
                <div style="font-size:0.75rem; color:var(--color-warning); background:var(--color-warning-light); padding:6px 10px; border-radius:4px;">
                  <strong>Missing Information:</strong> ${escapeHtml(missingList.join('; '))}
                </div>
              ` : ''}
              <div style="font-size:0.78rem; color:var(--color-text); line-height:1.45;">
                <strong>Explanation:</strong> ${escapeHtml(item.explanation)}
              </div>
              <div style="font-size:0.76rem; color:var(--accent-color); background:var(--accent-soft); padding:8px 12px; border-radius:4px;">
                <strong>Corrective Action:</strong> ${escapeHtml(item.recommendation)}
              </div>
            </div>
          `;
        }).join('')}
      </div>
    `;
  }

  panel.innerHTML = `
    <div style="background:var(--bg-elevated); border:1px solid var(--border-color); border-radius:var(--radius-lg); padding:16px 18px; display:flex; flex-direction:column; gap:14px;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; border-bottom:1px solid var(--border-color); padding-bottom:10px;">
        <div>
          <h4 style="font-size:0.95rem; font-weight:800; color:var(--text-primary); display:flex; align-items:center; gap:7px;">
            <i data-lucide="shield-check" style="width:16px;height:16px; color:var(--accent-color);"></i>
            On-Demand Compliance Checker
          </h4>
          <p style="font-size:0.75rem; color:var(--color-text-muted); margin-top:2px;">
            Independent assessment against explicit requirements (no automatic checks run on upload).
          </p>
        </div>
        <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap;">
          <button type="button" class="analysis-tab-btn ${complianceMethod === 'manual' ? 'active' : ''}" id="btn-method-a" onclick="setComplianceMethod('manual')" style="padding:5px 11px; font-size:0.75rem;">Method A: Enter Requirements</button>
          <button type="button" class="analysis-tab-btn ${complianceMethod === 'upload' ? 'active' : ''}" id="btn-method-b" onclick="setComplianceMethod('upload')" style="padding:5px 11px; font-size:0.75rem;">Method B: Upload Standard</button>
          <button type="button" class="btn btn-secondary btn-sm" onclick="closeComplianceCheckerPanel()" style="padding:4px 9px; font-size:0.74rem;">Close</button>
        </div>
      </div>

      ${methodHtml}
      ${resultsHtml}
    </div>
  `;
  if (window.lucide) lucide.createIcons();
}

function switchAnalysisTab(tabName) {
  activeAnalysisTab = tabName;
  const reportData = cachedAnalysisReports[activeAnalysisDocId];
  if (reportData) renderAnalysisResults(reportData);
}

/**
 * Render HTML content for strictly one of the 4 workspace analysis tabs:
 * Summary & Indexing | Structure | Missing Info | Recommendations
 */
function getAnalysisTabHtml(tab, data) {
  const analysis = data.analysis || {};
  const metrics = data.metrics || {};
  const docId = data.document_id || analysis.document_id || activeAnalysisDocId;
  const docTitle = data.filename || analysis.document_title || 'Document';
  const docStatus = data.status || 'Uploaded';
  const docProfile = analysis.inferred_document_category || 'Technical Document';
  const docStorageType = data.document_type === 'research_paper' ? 'Research Paper' : 'Technical Document';

  const totalPages = metrics.total_pages ?? analysis.total_pages ?? 0;
  const extractedPages = metrics.extracted_pages ?? 0;
  const failedPages = metrics.failed_pages ?? 0;
  const chunksCreated = metrics.chunks_created ?? 0;
  const embeddingsGenerated = metrics.embeddings_generated ?? 0;
  const vectorsStored = metrics.vectors_stored ?? 0;

  const detectedSections = analysis.detected_sections || [];
  const sectionsTotal = analysis.detected_sections_total ?? metrics.structural_sections_total ?? detectedSections.length;
  const sectionsDisplayed = analysis.detected_sections_displayed ?? metrics.structural_sections_displayed ?? detectedSections.length;

  const missingItems = analysis.missing_info_items || [];
  const recItems = analysis.recommendation_items || [];

  switch (tab) {
    case 'summary':
      return `
        <div style="display:flex; flex-direction:column; gap:14px;">
          <div style="background:var(--color-panel-card); border:1px solid var(--color-border); border-radius:var(--radius-md); padding:16px;">
            <div style="font-size:0.74rem; color:var(--color-text-dim); margin-bottom:4px;">
              <strong>Filename:</strong> ${escapeHtml(docTitle)} • <strong>Detected Profile:</strong> ${escapeHtml(docProfile)} (${escapeHtml(docStorageType)})
            </div>
            <h4 style="font-size:0.92rem; color:var(--text-primary); margin-bottom:6px;">Summary &amp; Indexing Overview</h4>
            <p style="font-size:0.84rem; color:var(--color-text); line-height:1.6;">
              ${escapeHtml(analysis.executive_summary || 'Document processed and indexed into ChromaDB.')}
            </p>
          </div>

          <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:12px;">
            <div style="background:var(--color-panel-card); padding:12px 14px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Total PDF Pages</div>
              <div style="font-size:1.15rem; font-weight:700; color:var(--text-primary);">${formatNumber(totalPages)}</div>
            </div>
            <div style="background:var(--color-panel-card); padding:12px 14px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Extracted Pages</div>
              <div style="font-size:1.15rem; font-weight:700; color:var(--color-success);">${formatNumber(extractedPages)}</div>
            </div>
            <div style="background:var(--color-panel-card); padding:12px 14px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Failed / Skipped Pages</div>
              <div style="font-size:1.15rem; font-weight:700; color:${failedPages > 0 ? 'var(--color-warning)' : 'var(--color-success)'};">${formatNumber(failedPages)}</div>
            </div>
            <div style="background:var(--color-panel-card); padding:12px 14px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Structural Sections</div>
              <div style="font-size:1.15rem; font-weight:700; color:var(--text-primary);">${formatNumber(sectionsTotal)}</div>
              ${sectionsTotal > sectionsDisplayed ? `<div style="font-size:0.69rem; color:var(--color-text-muted); margin-top:2px;">${formatNumber(sectionsDisplayed)} displayed in Structure</div>` : ''}
            </div>
            <div style="background:var(--color-panel-card); padding:12px 14px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Text Chunks</div>
              <div style="font-size:1.15rem; font-weight:700; color:var(--color-electric);">${formatNumber(chunksCreated)}</div>
            </div>
            <div style="background:var(--color-panel-card); padding:12px 14px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Embeddings Generated</div>
              <div style="font-size:1.15rem; font-weight:700; color:var(--color-electric);">${formatNumber(embeddingsGenerated)}</div>
            </div>
            <div style="background:var(--color-panel-card); padding:12px 14px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Vectors in ChromaDB</div>
              <div style="font-size:1.15rem; font-weight:700; color:var(--color-success);">${formatNumber(vectorsStored)}</div>
            </div>
            <div style="background:var(--color-panel-card); padding:12px 14px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Indexing / Analysis Status</div>
              <div style="font-size:0.86rem; font-weight:700; color:${vectorsStored > 0 ? 'var(--color-success)' : 'var(--color-warning)'}; margin-top:4px;">
                ${vectorsStored > 0 ? 'Indexed' : escapeHtml(docStatus)} • Analyzed
              </div>
            </div>
          </div>
        </div>
      `;

    case 'structure': {
      if (detectedSections.length === 0) {
        return `<div style="padding:20px; text-align:center; color:var(--color-text-muted); background:var(--color-panel-card); border-radius:var(--radius-md); border:1px solid var(--border-color);">No structural section headings were extracted yet. Click <strong>Start Analysis</strong> to index and map document sections.</div>`;
      }
      const totalPagesUI = Math.max(1, Math.ceil(detectedSections.length / STRUCTURE_PAGE_SIZE));
      if (structurePage > totalPagesUI) structurePage = totalPagesUI;
      const startIdx = (structurePage - 1) * STRUCTURE_PAGE_SIZE;
      const endIdx = Math.min(startIdx + STRUCTURE_PAGE_SIZE, detectedSections.length);
      const visibleSlice = detectedSections.slice(startIdx, endIdx);

      return `
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; background:var(--bg-elevated); border:1px solid var(--border-color); border-radius:var(--radius-md); padding:8px 12px; font-size:0.75rem; color:var(--color-text-muted);">
            <span>
              Showing <strong>${startIdx + 1}–${endIdx}</strong> of <strong>${formatNumber(sectionsDisplayed)}</strong> displayed entries
              ${sectionsTotal > sectionsDisplayed ? ` (Total detected across document: <strong>${formatNumber(sectionsTotal)}</strong>)` : ''}
            </span>
            <div style="display:flex; align-items:center; gap:6px;">
              <button type="button" class="btn btn-secondary btn-sm" onclick="setStructurePage(${structurePage - 1})" ${structurePage <= 1 ? 'disabled' : ''} style="padding:2px 8px; font-size:0.72rem;">Prev</button>
              <span>Page ${structurePage} of ${totalPagesUI}</span>
              <button type="button" class="btn btn-secondary btn-sm" onclick="setStructurePage(${structurePage + 1})" ${structurePage >= totalPagesUI ? 'disabled' : ''} style="padding:2px 8px; font-size:0.72rem;">Next</button>
            </div>
          </div>

          ${visibleSlice.map((sec, i) => {
            const isSub = (sec.level || 1) === 2;
            const isCtrl = /^[A-Z]{2,4}-\d+/.test(sec.section_heading || '');
            const kindLabel = sec.is_inferred
              ? 'Inferred Grouping'
              : isCtrl
                ? 'Control Identifier'
                : (isSub ? 'Subheading' : 'Main Heading');
            const preview = sec.sample_text ? sec.sample_text.slice(0, 150) + (sec.sample_text.length >= 150 ? '...' : '') : '';
            return `
              <div style="background:var(--color-panel-card); border:1px solid var(--color-border); border-radius:var(--radius-md); padding:10px 14px; display:flex; justify-content:space-between; align-items:flex-start; gap:10px; flex-wrap:wrap; ${isSub ? 'margin-left:18px; border-left:3px solid var(--accent-color);' : ''}">
                <div style="min-width:0; flex:1;">
                  <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                    <span style="font-size:0.84rem; font-weight:700; color:var(--text-primary);">${startIdx + i + 1}. ${escapeHtml(sec.section_heading)}</span>
                    <span style="font-size:0.68rem; padding:1px 7px; border-radius:var(--radius-full); background:${sec.is_inferred ? 'var(--bg-elevated)' : 'var(--accent-soft)'}; color:${sec.is_inferred ? 'var(--color-text-muted)' : 'var(--accent-color)'}; border:1px solid var(--border-color);">${kindLabel}</span>
                  </div>
                  ${preview ? `<div style="font-size:0.75rem; color:var(--color-text-muted); margin-top:4px; line-height:1.4;">${escapeHtml(preview)}</div>` : ''}
                </div>
                <div style="display:flex; align-items:center; gap:6px; flex-shrink:0;">
                  <span class="badge-navy blue">Page ${sec.start_page}${sec.end_page > sec.start_page ? `–${sec.end_page}` : ''}</span>
                  <button type="button" class="btn btn-secondary btn-sm" onclick="navigateTo('viewer', { id: '${docId}', page: ${sec.start_page} })" style="padding:3px 8px; font-size:0.71rem;">View</button>
                </div>
              </div>
            `;
          }).join('')}
        </div>
      `;
    }

    case 'missing': {
      if (missingItems.length === 0) {
        return `<div style="padding:20px; text-align:center; color:var(--color-text-muted); background:var(--color-panel-card); border-radius:var(--radius-md); border:1px solid var(--border-color);">No missing-information evaluation items were generated yet. Click <strong>Start Analysis</strong> to evaluate document coverage.</div>`;
      }
      const counts = {
        missing: missingItems.filter(m => m.status === 'POTENTIALLY MISSING').length,
        present: missingItems.filter(m => m.status === 'PRESENT').length,
        inconclusive: missingItems.filter(m => m.status === 'INCONCLUSIVE').length,
        na: missingItems.filter(m => m.status === 'NOT APPLICABLE').length,
      };
      return `
        <div style="display:flex; flex-direction:column; gap:10px;">
          <div style="background:var(--bg-elevated); border:1px solid var(--border-color); border-radius:var(--radius-md); padding:10px 14px; font-size:0.76rem; color:var(--text-primary); display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px;">
            <span>Evaluated using document profile: <strong>${escapeHtml(docProfile)}</strong></span>
            <span>
              <strong>${counts.present}</strong> Present •
              <strong>${counts.missing}</strong> Potentially Missing •
              <strong>${counts.inconclusive}</strong> Inconclusive •
              <strong>${counts.na}</strong> Not Applicable
            </span>
          </div>
          ${missingItems.map(item => {
            const st = (item.status || '').toUpperCase();
            let cColor = 'var(--color-warning)';
            let cBg = 'var(--color-warning-light)';
            if (st === 'PRESENT') { cColor = 'var(--color-success)'; cBg = 'var(--color-success-light)'; }
            else if (st === 'INCONCLUSIVE' || st === 'NOT APPLICABLE') { cColor = 'var(--accent-color)'; cBg = 'var(--accent-soft)'; }
            return `
              <div style="background:var(--color-panel-card); border:1px solid var(--color-border); border-left:4px solid ${cColor}; padding:12px 16px; border-radius:var(--radius-sm); display:flex; flex-direction:column; gap:6px;">
                <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                  <strong style="color:var(--text-primary); font-size:0.88rem;">${escapeHtml(item.area)}</strong>
                  <div style="display:flex; gap:6px; align-items:center;">
                    <span style="font-size:0.69rem; padding:2px 7px; border-radius:4px; background:var(--bg-elevated); border:1px solid var(--border-color); color:var(--color-text-muted);">Confidence: ${escapeHtml(item.confidence)}</span>
                    <span style="padding:2px 9px; border-radius:var(--radius-full); font-size:0.71rem; font-weight:700; background:${cBg}; color:${cColor};">${escapeHtml(item.status)}</span>
                  </div>
                </div>
                <div style="font-size:0.78rem; color:var(--color-text); line-height:1.45;"><strong>Explanation:</strong> ${escapeHtml(item.explanation)}</div>
                <div style="font-size:0.76rem; color:var(--color-text-muted);"><strong>Why It Matters:</strong> ${escapeHtml(item.why_it_matters)}</div>
                <div class="chat-citation-box" style="font-size:0.75rem;">
                  <strong>Evidence / Scope Examined:</strong> ${escapeHtml(item.supporting_evidence)}
                </div>
                ${st !== 'PRESENT' ? `<div style="font-size:0.75rem; color:${cColor};"><strong>Suggested Action:</strong> ${escapeHtml(item.suggested_action)}</div>` : ''}
              </div>
            `;
          }).join('')}
        </div>
      `;
    }

    case 'recommendations': {
      if (recItems.length === 0) {
        return `<div style="padding:20px; text-align:center; color:var(--color-text-muted); background:var(--color-panel-card); border-radius:var(--radius-md); border:1px solid var(--border-color);">No evidence-based recommendations identified from the current analysis.</div>`;
      }
      return `
        <div style="display:flex; flex-direction:column; gap:10px;">
          ${recItems.map((r, idx) => {
            const pr = (r.priority || 'MEDIUM').toUpperCase();
            const prColor = pr === 'HIGH' ? 'var(--color-danger)' : (pr === 'LOW' ? 'var(--accent-color)' : 'var(--color-warning)');
            const prBg = pr === 'HIGH' ? 'var(--color-danger-light)' : (pr === 'LOW' ? 'var(--accent-soft)' : 'var(--color-warning-light)');
            return `
              <div style="background:var(--color-panel-card); border:1px solid var(--color-border); border-left:4px solid ${prColor}; border-radius:var(--radius-md); padding:12px 15px; display:flex; flex-direction:column; gap:6px; font-size:0.8rem;">
                <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px; flex-wrap:wrap;">
                  <strong style="color:var(--text-primary); font-size:0.88rem;">${idx + 1}. ${escapeHtml(r.title)}</strong>
                  <div style="display:flex; gap:6px; align-items:center;">
                    <span style="padding:2px 7px; border-radius:4px; font-size:0.69rem; background:var(--bg-elevated); border:1px solid var(--border-color); color:var(--color-text-muted);">${escapeHtml(r.category)}</span>
                    <span style="padding:2px 8px; border-radius:var(--radius-full); font-size:0.69rem; font-weight:700; background:${prBg}; color:${prColor};">${escapeHtml(pr)} • ${escapeHtml(r.confidence)} Confidence</span>
                  </div>
                </div>
                <div style="font-size:0.74rem; color:var(--color-text-dim);">
                  <strong>Source Reference:</strong> ${escapeHtml(r.source_reference)}${r.page_number ? ` • Page ${r.page_number}` : ''}
                </div>
                <div style="color:var(--color-text); line-height:1.45;"><strong>Explanation:</strong> ${escapeHtml(r.explanation)}</div>
                <div style="color:var(--color-text-muted);"><strong>Reason:</strong> ${escapeHtml(r.reason)}</div>
                <div style="background:var(--accent-soft); color:var(--accent-color); padding:7px 10px; border-radius:4px;">
                  <strong>Corrective Action:</strong> ${escapeHtml(r.corrective_action)}
                </div>
              </div>
            `;
          }).join('')}
        </div>
      `;
    }

    default:
      return `<div style="padding:20px; color:var(--color-text-dim);">Select a tab above.</div>`;
  }
}

function formatChatMarkdown(raw) {
  if (!raw) return '';
  let html = escapeHtml(raw);
  html = html.replace(/### (.*?)(?:\n|$)/g, '<div style="font-size:0.92rem; font-weight:700; color:var(--text-primary); margin:8px 0 4px 0; border-bottom:1px solid var(--border-color); padding-bottom:3px;">$1</div>');
  html = html.replace(/\*\*(.*?)\*\*/g, '<strong style="color:var(--text-primary);">$1</strong>');
  html = html.replace(/`([^`]+)`/g, '<code style="background:var(--bg-secondary); padding:1px 4px; border-radius:3px; color:var(--accent-color); font-size:0.85em;">$1</code>');
  html = html.replace(/^&gt;\s*(.*)$/gm, '<blockquote style="margin:4px 0; padding-left:10px; border-left:3px solid var(--color-electric); color:var(--color-text-dim); font-style:italic;">$1</blockquote>');
  html = html.replace(/^[•\*]\s*(.*)$/gm, '<div style="margin-left:10px; display:flex; gap:6px; margin-bottom:4px;"><span>•</span><div>$1</div></div>');
  html = html.replace(/---/g, '<hr style="border:none; border-top:1px solid var(--border-color); margin:10px 0;">');
  html = html.replace(/\n\n/g, '<div style="height:6px;"></div>');
  return html;
}

/**
 * Handle document change in right chatbot filter dropdown
 */
function handleRightChatDocChange(event) {
  activeRightChatDocId = event.target.value;
}

/**
 * Quick prompt clicked in right chatbot
 */
function askQuickPrompt(text) {
  const input = document.getElementById('right-chat-input');
  if (input) {
    input.value = text;
    submitRightChatMessage();
  }
}

/**
 * Handle enter key in right chatbot composer
 */
function handleRightChatKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault();
    submitRightChatMessage();
  }
}

/**
 * Send user question to backend RAG and render assistant response with citations
 */
async function submitRightChatMessage() {
  const input = document.getElementById('right-chat-input');
  const messagesArea = document.getElementById('right-chatbot-messages');
  const sendBtn = document.getElementById('btn-right-chat-send');

  if (!input) return;
  const query = input.value.trim();
  if (!query) return;

  // Append user bubble immediately
  const userBubble = document.createElement('div');
  userBubble.className = 'chat-bubble-user';
  userBubble.textContent = query;
  messagesArea.appendChild(userBubble);
  input.value = '';

  // Scroll to bottom
  messagesArea.scrollTop = messagesArea.scrollHeight;

  // Assistant typing placeholder
  const typingBubble = document.createElement('div');
  typingBubble.className = 'chat-bubble-assistant';
  typingBubble.id = 'right-chat-typing-bubble';
  typingBubble.innerHTML = `
    <div style="display:flex; align-items:center; gap:8px; color:var(--color-electric); font-size:0.78rem;">
      <div class="spin-loader" style="width:14px;height:14px; border:2px solid var(--color-electric); border-top-color:transparent; border-radius:50%; animation:spin 0.8s linear infinite;"></div>
      Searching ChromaDB vector store & extracting page citations...
    </div>
  `;
  messagesArea.appendChild(typingBubble);
  messagesArea.scrollTop = messagesArea.scrollHeight;

  if (sendBtn) sendBtn.disabled = true;

  try {
    const chatSel = document.getElementById('right-chat-doc-selector');
    const selectedChatDocId = chatSel ? chatSel.value : (activeRightChatDocId || '');
    const res = await api.askChat(query, selectedChatDocId, activeChatConversationId);
    activeChatConversationId = res.conversation_id;

    typingBubble.remove();

    const assistantMsg = res.assistant_message;
    const evidenceList = assistantMsg.evidence || [];

    const assistantBubble = document.createElement('div');
    assistantBubble.className = 'chat-bubble-assistant';

    let passagesInspectionHtml = '';
    if (evidenceList.length > 0) {
      passagesInspectionHtml = `
        <details class="retrieved-passages-panel" style="margin-top:12px; background:var(--bg-elevated); border:1px solid var(--border-color); border-radius:var(--radius-md); padding:8px 12px; font-size:0.78rem;">
          <summary style="cursor:pointer; font-weight:700; color:var(--accent-color); display:flex; align-items:center; gap:6px; user-select:none;">
            <i data-lucide="layers" style="width:14px;height:14px;"></i>
            <span>Retrieved Passages Inspection Panel (${evidenceList.length} retrieved passage${evidenceList.length === 1 ? '' : 's'})</span>
          </summary>
          <div style="margin-top:10px; display:flex; flex-direction:column; gap:8px;">
            ${evidenceList.map((ev, i) => `
              <div style="background:var(--bg-card); border:1px solid var(--border-color); border-left:3px solid var(--accent-color); border-radius:var(--radius-sm); padding:10px 12px;">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:5px; flex-wrap:wrap; gap:4px;">
                  <span style="font-weight:700; color:var(--text-primary); font-size:0.8rem;">[Passage ${i+1}] ${escapeHtml(ev.document_title)}</span>
                  <span style="background:var(--accent-soft); color:var(--accent-color); padding:2px 7px; border-radius:4px; font-size:0.7rem; font-weight:700; font-family:monospace;">Relevance: ${(ev.score * 100).toFixed(1)}%</span>
                </div>
                <div style="font-size:0.71rem; color:var(--text-secondary); display:flex; gap:12px; margin-bottom:6px; font-family:monospace; flex-wrap:wrap;">
                  <span>Page: <strong style="color:var(--text-primary);">${ev.page_number}</strong></span>
                  <span>Section: <strong style="color:var(--text-primary);">${escapeHtml(ev.section_heading || 'General')}</strong></span>
                  <span>Type: <strong style="color:var(--text-primary);">${escapeHtml(ev.section_type || 'body')}</strong></span>
                  <span>Chunk ID: <strong style="color:var(--text-secondary);">${escapeHtml(ev.chunk_id || 'N/A')}</strong></span>
                </div>
                <div style="font-size:0.77rem; color:var(--text-primary); line-height:1.45; background:var(--bg-secondary); padding:8px 10px; border-radius:4px; font-style:italic;">
                  "${escapeHtml(ev.text_snippet)}"
                </div>
              </div>
            `).join('')}
          </div>
        </details>
      `;
    }

    assistantBubble.innerHTML = `
      <div style="font-size:0.83rem; line-height:1.55;">${formatChatMarkdown(assistantMsg.content)}</div>
      ${passagesInspectionHtml}
    `;

    messagesArea.appendChild(assistantBubble);
    if (window.lucide) lucide.createIcons();
    messagesArea.scrollTop = messagesArea.scrollHeight;

    // Refresh conversation list in sidebar
    if (window.loadSidebarChatHistory) {
      window.loadSidebarChatHistory();
    }
  } catch (err) {
    typingBubble.remove();
    const errorBubble = document.createElement('div');
    errorBubble.className = 'chat-bubble-assistant';
    errorBubble.innerHTML = `
      <div style="color:var(--color-danger); font-size:0.8rem;">
        <strong>Error:</strong> ${escapeHtml(err.message)}
      </div>
    `;
    messagesArea.appendChild(errorBubble);
  } finally {
    if (sendBtn) sendBtn.disabled = false;
  }
}

/**
 * Initialize / reset dedicated right chatbot
 */
function initDedicatedChat(docId = null) {
  activeChatConversationId = null;
  activeRightChatDocId = docId || '';

  const dropdown = document.getElementById('right-chat-doc-selector');
  if (dropdown) dropdown.value = activeRightChatDocId;

  const messagesArea = document.getElementById('right-chatbot-messages');
  if (messagesArea) {
    messagesArea.innerHTML = `
      <div class="chat-bubble-assistant">
        <div style="display:flex; align-items:center; gap:6px; color:var(--color-electric); font-weight:600; font-size:0.78rem;">
          <i data-lucide="sparkles" style="width:14px;height:14px;"></i>
          Fresh RAG Session Started
        </div>
        <div>
          Ask any question about your technical documents. Answers will be retrieved from ChromaDB with page citations.
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:4px;">
          <button class="quick-chip" onclick="askQuickPrompt('Summarize the document methodology and findings.')">📌 Summarize</button>
          <button class="quick-chip" onclick="askQuickPrompt('List all compliance issues.')">⚖️ Compliance</button>
          <button class="quick-chip" onclick="askQuickPrompt('Explain system architecture.')">🏗️ Architecture</button>
        </div>
      </div>
    `;
    if (window.lucide) lucide.createIcons();
  }
}

/**
 * Delete confirmation dialog handler (delegates to shared modal controller in library.js)
 */
function openDeleteDialog(id, name) {
  console.info(`[Delete] Workspace Delete button clicked for docId=${id}, name="${name}"`);
  if (window.promptDeleteDocument) {
    window.promptDeleteDocument(id, name);
  } else {
    console.error('[Delete] window.promptDeleteDocument is not loaded!');
  }
}

async function onDashboardDocumentDeleted(deletedId) {
  if (cachedAnalysisReports[deletedId]) {
    delete cachedAnalysisReports[deletedId];
  }
  if (activeAnalysisDocId === deletedId) {
    activeAnalysisDocId = null;
    const resArea = document.getElementById('deep-analysis-results-area');
    if (resArea) resArea.style.display = 'none';
  }
  if (complianceFormState.targetDocId === deletedId) {
    complianceFormState.targetDocId = '';
    complianceFormState.lastReport = null;
  }
  if (complianceFormState.methodBDocId === deletedId) {
    complianceFormState.methodBDocId = '';
    complianceFormState.extractedRows = [];
    complianceFormState.extractedMeta = null;
  }
  if (activeRightChatDocId === deletedId) {
    activeRightChatDocId = '';
    activeChatConversationId = null;
    const sel = document.getElementById('right-chat-doc-selector');
    if (sel) sel.value = '';
  }
  await loadWorkspaceDocuments();
  if (compliancePanelOpen) {
    renderComplianceCheckerPanel();
  }
}

// Global exports
window.renderDashboard = renderDashboard;
window.triggerFileInput = triggerFileInput;
window.handleWorkspaceFileSelected = handleWorkspaceFileSelected;
window.triggerStartAnalysis = triggerStartAnalysis;
window.triggerSingleDocAnalysis = triggerSingleDocAnalysis;
window.selectDocumentForAnalysis = selectDocumentForAnalysis;
window.switchAnalysisTab = switchAnalysisTab;
window.setStructurePage = setStructurePage;
window.handleRightChatDocChange = handleRightChatDocChange;
window.askQuickPrompt = askQuickPrompt;
window.handleRightChatKeydown = handleRightChatKeydown;
window.submitRightChatMessage = submitRightChatMessage;
window.initDedicatedChat = initDedicatedChat;
window.openDeleteDialog = openDeleteDialog;
window.onDashboardDocumentDeleted = onDashboardDocumentDeleted;
window.openOnDemandCompliancePanel = openOnDemandCompliancePanel;
window.closeComplianceCheckerPanel = closeComplianceCheckerPanel;
window.setComplianceMethod = setComplianceMethod;
window.onComplianceTargetChange = onComplianceTargetChange;
window.stageManualRequirementsFromText = stageManualRequirementsFromText;
window.addManualRequirementRow = addManualRequirementRow;
window.updateManualRequirementRow = updateManualRequirementRow;
window.removeManualRequirementRow = removeManualRequirementRow;
window.clearManualRequirements = clearManualRequirements;
window.handleMethodBFileUpload = handleMethodBFileUpload;
window.extractMethodBRequirements = extractMethodBRequirements;
window.toggleExtractedRow = toggleExtractedRow;
window.toggleAllExtractedRows = toggleAllExtractedRows;
window.updateExtractedRow = updateExtractedRow;
window.submitMethodACompliance = submitMethodACompliance;
window.submitMethodBCompliance = submitMethodBCompliance;
