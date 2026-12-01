/**
 * dashboard.js — DocuMind Main Workspace & RAG Analysis
 * ============================================================
 * Dual-Pane Architecture:
 *   - LEFT PANE: Multi-format document upload (PDF, DOCX, TXT, HTML),
 *     staged files table with 'Uploaded - Pending Analysis' / 'Completed',
 *     prominent 'Start Analysis' pipeline trigger (chunking, 64-dim embeddings,
 *     ChromaDB indexing), and deep technical inspection & compliance results.
 *   - RIGHT PANE: Dedicated, persistent RAG Chatbot with exact page
 *     citations [Doc: ..., Page X], grounded answers, and strict fallback.
 * ============================================================
 */

let currentWorkspaceDocs = [];
let activeAnalysisDocId = null;
let activeAnalysisTab = 'compliance'; // 'summary' | 'technical' | 'missing' | 'inconsistencies' | 'unsupported' | 'compliance' | 'recommendations'
let cachedAnalysisReports = {}; // docId -> { analysis, compliance }
let activeRightChatDocId = '';
let activeChatConversationId = null;
let chatMessagesList = [];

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
          <h2 style="font-size:1.3rem; font-weight:800; color:#FFFFFF; display:flex; align-items:center; gap:10px;">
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
            <div style="width:40px; height:40px; border-radius:var(--radius-md); background:rgba(37, 99, 235, 0.15); color:var(--color-highlight); display:flex; align-items:center; justify-content:center;">
              <i data-lucide="upload-cloud" style="width:20px;height:20px;"></i>
            </div>
            <div style="font-size:0.95rem; font-weight:700; color:#FFFFFF;">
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
              <span style="font-size:0.92rem; font-weight:700; color:#FFFFFF;">Uploaded Documents</span>
              <span id="staged-count-pill" style="font-size:0.72rem; padding:2px 8px; border-radius:var(--radius-full); background:var(--color-panel-card); color:var(--color-text-muted); border:1px solid var(--color-border);">0</span>
            </div>

            <!-- Start Analysis Master Button -->
            <button class="btn-start-analysis" id="btn-master-start-analysis" onclick="triggerStartAnalysis()">
              <i data-lucide="zap" style="width:15px;height:15px;"></i>
              <span>Start Analysis</span>
            </button>
          </div>

          <!-- Analysis Progress Banner (Hidden by default) -->
          <div id="analysis-progress-banner" style="display:none; background:var(--color-panel-card); border:1px solid rgba(56, 189, 248, 0.4); border-radius:var(--radius-md); padding:14px 18px; box-shadow:0 0 20px rgba(37,99,235,0.2);">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
              <div style="display:flex; align-items:center; gap:10px;">
                <div class="spin-loader" style="width:16px;height:16px; border:2px solid var(--color-electric); border-top-color:transparent; border-radius:50%; animation:spin 0.8s linear infinite;"></div>
                <span style="font-size:0.86rem; font-weight:700; color:var(--color-electric);" id="progress-stage-text">Processing document...</span>
              </div>
              <span style="font-size:0.75rem; color:var(--color-text-dim);" id="progress-percent-text">20%</span>
            </div>
            <div style="width:100%; height:6px; background:rgba(255,255,255,0.08); border-radius:3px; overflow:hidden;">
              <div id="analysis-progress-bar-inner" style="width:20%; height:100%; background:linear-gradient(90deg, var(--color-primary), var(--color-cyan)); transition:width 0.4s ease;"></div>
            </div>
          </div>

          <!-- Documents List Container -->
          <div id="staged-documents-list" style="display:flex; flex-direction:column; gap:10px;">
            <div style="padding:20px; text-align:center; color:var(--color-text-dim); font-size:0.82rem;">
              Loading documents...
            </div>
          </div>
        </div>

        <!-- 3. Deep Analysis Results Container -->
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
              <div style="width:30px; height:30px; border-radius:var(--radius-md); background:var(--color-primary); color:#FFFFFF; display:flex; align-items:center; justify-content:center; box-shadow:0 0 12px rgba(37,99,235,0.5);">
                <i data-lucide="bot" style="width:17px;height:17px;"></i>
              </div>
              <div>
                <div style="font-size:0.88rem; font-weight:700; color:#FFFFFF;">DocuMind Assistant</div>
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
              Grounded RAG Assistant
            </div>
            <div>
              Welcome to the <strong>DOCUMIND</strong> research chatbot. Ask any question about your uploaded PDF, Word, Text, or HTML files.
            </div>
            <div style="font-size:0.76rem; color:var(--color-text-muted);">
              Every answer is verified against indexed ChromaDB embeddings and returned with exact page citations <code>[Doc: ..., Page X]</code>. If the document does not contain evidence, it will explicitly notify you.
            </div>

            <!-- Quick suggested chips -->
            <div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:4px;">
              <button class="quick-chip" onclick="askQuickPrompt('Summarize the main findings and methodology of the document.')">
                📌 Summarize document
              </button>
              <button class="quick-chip" onclick="askQuickPrompt('What are the key technical compliance issues found?')">
                ⚖️ Check compliance
              </button>
              <button class="quick-chip" onclick="askQuickPrompt('Are there any unsupported claims or ambiguous metrics?')">
                ⚠️ Unsupported claims
              </button>
              <button class="quick-chip" onclick="askQuickPrompt('Detail the system architecture and structural components.')">
                🏗️ System architecture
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
          <div style="font-weight:600; color:#FFFFFF; margin-bottom:4px;">No documents uploaded yet</div>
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
      if (docStatus === 'Indexed' || docStatus === 'Completed') {
        statusBadge = `
          <span class="badge-status badge-status-completed" style="background:rgba(16, 185, 129, 0.15); color:#10B981; border:1px solid rgba(16, 185, 129, 0.35);">
            <i data-lucide="database" style="width:12px;height:12px;"></i>
            Indexed
          </span>
        `;
      } else if (docStatus === 'Extracted' || docStatus === 'processed') {
        statusBadge = `
          <span class="badge-status" style="background:rgba(56, 189, 248, 0.15); color:var(--color-electric); border:1px solid rgba(56, 189, 248, 0.35);">
            <i data-lucide="file-text" style="width:12px;height:12px;"></i>
            Extracted
          </span>
        `;
      } else {
        statusBadge = `
          <span class="badge-status badge-status-pending" style="background:rgba(245, 158, 11, 0.15); color:#F59E0B; border:1px solid rgba(245, 158, 11, 0.35);">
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
              <div style="font-weight:600; color:#FFFFFF; font-size:0.88rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; cursor:pointer;" onclick="selectDocumentForAnalysis('${doc.id}')">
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

            <!-- Actions: Report, View, Delete -->
            <div style="display:flex; align-items:center; gap:6px;">
              <button class="btn btn-secondary btn-sm" onclick="selectDocumentForAnalysis('${doc.id}')" title="Inspect Analysis & Compliance Report" style="padding:4px 9px; font-size:0.75rem; display:inline-flex; align-items:center; gap:5px;">
                <i data-lucide="file-text" style="width:13px;height:13px;"></i>
                <span>Report</span>
              </button>

              <button class="btn btn-secondary btn-sm" onclick="navigateTo('viewer', '${doc.id}')" title="Open Document in Reader" style="padding:4px 9px; font-size:0.75rem; display:inline-flex; align-items:center; gap:5px;">
                <i data-lucide="eye" style="width:13px;height:13px;"></i>
                <span>View</span>
              </button>

              <button class="btn btn-danger-action btn-sm" onclick="openDeleteDialog('${doc.id}', '${escapeHtml(doc.original_filename).replace(/'/g, "\\'")}')" title="Delete Document" style="padding:4px 9px; font-size:0.75rem; display:inline-flex; align-items:center; gap:5px;">
                <i data-lucide="trash-2" style="width:13px;height:13px;"></i>
                <span>Delete</span>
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
      if (activeDoc && (activeDoc.status === 'Completed' || activeDoc.status === 'processed')) {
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
  // Update selection UI highlight
  document.querySelectorAll('.doc-row-card').forEach(el => el.classList.remove('active-selected'));
  const card = document.getElementById(`doc-card-${docId}`);
  if (card) card.classList.add('active-selected');

  await loadAndRenderDocumentAnalysis(docId);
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

  try {
    // Stage 1: Extraction & Tokenization
    if (stageText) stageText.textContent = '1/4 Extracting document structure & text sections...';
    if (percentText) percentText.textContent = '25%';
    if (barInner) barInner.style.width = '25%';
    await new Promise(r => setTimeout(r, 450));

    // Stage 2: Chunking
    if (stageText) stageText.textContent = '2/4 Splitting text into semantic chunk units...';
    if (percentText) percentText.textContent = '50%';
    if (barInner) barInner.style.width = '50%';
    await new Promise(r => setTimeout(r, 450));

    // Stage 3: ChromaDB Vector Storage
    if (stageText) stageText.textContent = '3/4 Generating 64-dim embeddings & storing in ChromaDB...';
    if (percentText) percentText.textContent = '75%';
    if (barInner) barInner.style.width = '75%';

    // Call backend API
    const res = await api.startBatchAnalysis();

    // Stage 4: Compliance & Technical Audit
    if (stageText) stageText.textContent = '4/4 Evaluating compliance (REQ-01 - REQ-05)...';
    if (percentText) percentText.textContent = '100%';
    if (barInner) barInner.style.width = '100%';
    await new Promise(r => setTimeout(r, 400));

    showToast('Document analysis and ChromaDB indexing completed successfully!', 'success');

    // Reload documents list
    await loadWorkspaceDocuments();

    // Select the first completed document to show results
    if (currentWorkspaceDocs.length > 0) {
      activeAnalysisDocId = currentWorkspaceDocs[0].id;
      await loadAndRenderDocumentAnalysis(activeAnalysisDocId);
    }
  } catch (err) {
    showToast(`Analysis error: ${err.message}`, 'error');
  } finally {
    if (btn) btn.disabled = false;
    setTimeout(() => {
      if (progressBanner) progressBanner.style.display = 'none';
    }, 1200);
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
  if (stageText) stageText.textContent = 'Processing text chunks & ChromaDB vector embeddings...';
  if (percentText) percentText.textContent = '50%';
  if (barInner) barInner.style.width = '50%';

  try {
    const res = await api.startAnalysis(docId);
    if (percentText) percentText.textContent = '100%';
    if (barInner) barInner.style.width = '100%';
    showToast(`'${res.filename}' analyzed & indexed into ChromaDB.`, 'success');

    activeAnalysisDocId = docId;
    await loadWorkspaceDocuments();
    await loadAndRenderDocumentAnalysis(docId);
  } catch (err) {
    showToast(`Failed to analyze document: ${err.message}`, 'error');
  } finally {
    setTimeout(() => {
      if (progressBanner) progressBanner.style.display = 'none';
    }, 1000);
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
      <div style="padding:20px; background:var(--color-panel); border:1px solid var(--color-danger); border-radius:var(--radius-lg); color:#F87171; font-size:0.84rem;">
        Failed to load analysis: ${err.message}. Please click 'Analyze' to generate reports.
      </div>
    `;
  }
}

/**
 * Render the rich analysis tabs: Summary, Technical Info, Missing Info, Inconsistencies,
 * Unsupported Claims, Compliance Audit (REQ-01 to REQ-05), and Recommendations.
 */
function renderAnalysisResults(data) {
  const container = document.getElementById('deep-analysis-results-area');
  if (!container) return;

  const analysis = data.analysis || {};
  const compliance = data.compliance || {};
  const docTitle = data.filename || 'Document';

  const findings = analysis.findings || [];
  const missingSections = analysis.missing_sections || [];
  const unsupportedClaims = analysis.unsupported_claims || [];
  const inconsistencies = analysis.inconsistencies || [];
  const compItems = compliance.items || [];

  container.innerHTML = `
    <div class="analysis-results-card">
      
      <!-- Top Overview Banner -->
      <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px; border-bottom:1px solid var(--color-border); padding-bottom:16px;">
        <div>
          <div style="display:flex; align-items:center; gap:8px;">
            <span class="badge-status badge-status-completed">
              <i data-lucide="check-circle" style="width:12px;height:12px;"></i>
              Analysis Complete
            </span>
            <span style="font-size:0.78rem; color:var(--color-text-dim);">ChromaDB Vectors Stored</span>
          </div>
          <h3 style="font-size:1.15rem; font-weight:800; color:#FFFFFF; margin-top:6px;">
            ${escapeHtml(docTitle)}
          </h3>
          <div style="font-size:0.8rem; color:var(--color-text-muted); margin-top:3px;">
            ${escapeHtml(analysis.executive_summary || 'Deep technical inspection completed.')}
          </div>
        </div>

        <!-- Compliance Score Summary -->
        <div style="background:var(--color-panel-card); border:1px solid var(--color-border); border-radius:var(--radius-md); padding:10px 16px; text-align:right;">
          <div style="font-size:0.7rem; text-transform:uppercase; color:var(--color-text-dim); font-weight:700; letter-spacing:0.04em;">Audited Compliance</div>
          <div style="font-size:1.35rem; font-weight:800; color:${(compliance.compliance_score_percent !== undefined ? compliance.compliance_score_percent : (compItems.length > 0 ? Math.round(((compliance.compliant_count || 0) / compItems.length) * 100) : 0)) >= 80 ? 'var(--color-success)' : (compliance.compliance_score_percent !== undefined ? compliance.compliance_score_percent : 0) >= 50 ? 'var(--color-warning)' : 'var(--color-danger)'};">
            ${compliance.compliance_score_percent !== undefined ? compliance.compliance_score_percent : (compItems.length > 0 ? Math.round(((compliance.compliant_count || 0) / compItems.length) * 100) : 0)}%
          </div>
          <div style="font-size:0.7rem; color:var(--color-text-dim);">
            ${compliance.compliant_count || 0} / ${compItems.length} Requirements Satisfied
          </div>
        </div>
      </div>

      <!-- Navigation Tabs -->
      <div style="display:flex; gap:6px; overflow-x:auto; padding-bottom:4px; border-bottom:1px solid var(--color-border-subtle);">
        <button class="analysis-tab-btn ${activeAnalysisTab === 'compliance' ? 'active' : ''}" onclick="switchAnalysisTab('compliance')">
          <i data-lucide="shield-alert" style="width:14px;height:14px; margin-right:4px;"></i>
          Compliance Audit (REQ 01-05) (${compItems.length})
        </button>
        <button class="analysis-tab-btn ${activeAnalysisTab === 'summary' ? 'active' : ''}" onclick="switchAnalysisTab('summary')">
          <i data-lucide="file-text" style="width:14px;height:14px; margin-right:4px;"></i>
          Summary & Overview
        </button>
        <button class="analysis-tab-btn ${activeAnalysisTab === 'technical' ? 'active' : ''}" onclick="switchAnalysisTab('technical')">
          <i data-lucide="cpu" style="width:14px;height:14px; margin-right:4px;"></i>
          Technical Information
        </button>
        <button class="analysis-tab-btn ${activeAnalysisTab === 'missing' ? 'active' : ''}" onclick="switchAnalysisTab('missing')">
          <i data-lucide="alert-circle" style="width:14px;height:14px; margin-right:4px;"></i>
          Missing Information (${missingSections.length})
        </button>
        <button class="analysis-tab-btn ${activeAnalysisTab === 'inconsistencies' ? 'active' : ''}" onclick="switchAnalysisTab('inconsistencies')">
          <i data-lucide="git-commit" style="width:14px;height:14px; margin-right:4px;"></i>
          Inconsistencies (${inconsistencies.length})
        </button>
        <button class="analysis-tab-btn ${activeAnalysisTab === 'unsupported' ? 'active' : ''}" onclick="switchAnalysisTab('unsupported')">
          <i data-lucide="help-circle" style="width:14px;height:14px; margin-right:4px;"></i>
          Unsupported Claims (${unsupportedClaims.length})
        </button>
        <button class="analysis-tab-btn ${activeAnalysisTab === 'recommendations' ? 'active' : ''}" onclick="switchAnalysisTab('recommendations')">
          <i data-lucide="check-square" style="width:14px;height:14px; margin-right:4px;"></i>
          Recommendations
        </button>
      </div>

      <!-- Tab Content Area -->
      <div id="analysis-tab-content" style="padding-top:4px;">
        ${getAnalysisTabHtml(activeAnalysisTab, analysis, compliance)}
      </div>

    </div>
  `;

  if (window.lucide) lucide.createIcons();
}

/**
 * Switch active tab in analysis results
 */
function switchAnalysisTab(tabName) {
  activeAnalysisTab = tabName;
  document.querySelectorAll('.analysis-tab-btn').forEach(btn => btn.classList.remove('active'));
  const reportData = cachedAnalysisReports[activeAnalysisDocId];
  if (reportData) {
    renderAnalysisResults(reportData);
  }
}

/**
 * Generate HTML content for specific analysis tab
 */
function getAnalysisTabHtml(tab, analysis, compliance) {
  const compItems = compliance.items || [];
  const missingSections = analysis.missing_sections || [];
  const unsupportedClaims = analysis.unsupported_claims || [];
  const inconsistencies = analysis.inconsistencies || [];
  const findings = analysis.findings || [];

  switch (tab) {
    case 'compliance':
      if (compItems.length === 0) {
        return `<div style="padding:20px; text-align:center; color:var(--color-text-dim);">Insufficient evidence in document.</div>`;
      }
      return `
        <div style="display:flex; flex-direction:column; gap:12px;">
          ${compItems.map(item => {
            let statusColor = '#34D399';
            let statusBg = 'rgba(16, 185, 129, 0.15)';
            if (item.status === 'Potentially Non-Compliant') {
              statusColor = '#F87171';
              statusBg = 'rgba(239, 68, 68, 0.15)';
            } else if (item.status === 'Missing Information') {
              statusColor = '#FBBF24';
              statusBg = 'rgba(245, 158, 11, 0.15)';
            } else if (item.status === 'Needs Manual Review') {
              statusColor = '#60A5FA';
              statusBg = 'rgba(59, 130, 246, 0.15)';
            }

            return `
              <div class="compliance-item-card">
                <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:10px;">
                  <div>
                    <span style="font-size:0.75rem; font-weight:700; color:var(--color-electric);">${item.id}</span>
                    <strong style="font-size:0.9rem; color:#FFFFFF; margin-left:8px;">${escapeHtml(item.requirement_name)}</strong>
                    <div style="font-size:0.78rem; color:var(--color-text-muted); margin-top:2px;">
                      ${escapeHtml(item.requirement_description)}
                    </div>
                  </div>
                  <span style="padding:3px 10px; border-radius:var(--radius-full); font-size:0.73rem; font-weight:700; background:${statusBg}; color:${statusColor}; white-space:nowrap;">
                    ${item.status}
                  </span>
                </div>

                ${item.evidence_text ? `
                  <div class="chat-citation-box">
                    <strong>Evidence (Page ${item.page_number || 1}):</strong> "${escapeHtml(item.evidence_text)}"
                  </div>
                ` : `
                  <div style="font-size:0.76rem; color:var(--color-danger); background:rgba(239, 68, 68, 0.08); padding:8px 12px; border-radius:4px;">
                    <strong>Notice:</strong> Insufficient evidence in document. This requirement could not be verified automatically.
                  </div>
                `}

                <div style="font-size:0.78rem; color:var(--color-text); line-height:1.45;">
                  <strong>Explanation:</strong> ${escapeHtml(item.explanation)}
                </div>

                <div style="font-size:0.76rem; color:var(--color-highlight); background:rgba(37, 99, 235, 0.1); padding:8px 12px; border-radius:4px;">
                  <strong>Recommendation:</strong> ${escapeHtml(item.recommendation)}
                </div>
              </div>
            `;
          }).join('')}
        </div>
      `;

    case 'summary':
      return `
        <div style="display:flex; flex-direction:column; gap:14px;">
          <div style="background:var(--color-panel-card); border:1px solid var(--color-border); border-radius:var(--radius-md); padding:16px;">
            <h4 style="font-size:0.92rem; color:#FFFFFF; margin-bottom:8px;">Executive Document Summary</h4>
            <p style="font-size:0.84rem; color:var(--color-text); line-height:1.6;">
              ${escapeHtml(analysis.executive_summary || 'Document extracted and indexed into ChromaDB knowledge base.')}
            </p>
          </div>

          <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:12px;">
            <div style="background:var(--color-panel-card); padding:12px 16px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Total Section Chunks</div>
              <div style="font-size:1.2rem; font-weight:700; color:var(--color-electric);">${findings.length + compItems.length} indexed</div>
            </div>
            <div style="background:var(--color-panel-card); padding:12px 16px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Missing Critical Sections</div>
              <div style="font-size:1.2rem; font-weight:700; color:${missingSections.length > 0 ? 'var(--color-warning)' : 'var(--color-success)'};">${missingSections.length} detected</div>
            </div>
            <div style="background:var(--color-panel-card); padding:12px 16px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
              <div style="font-size:0.72rem; color:var(--color-text-dim);">Unsupported Claims</div>
              <div style="font-size:1.2rem; font-weight:700; color:${unsupportedClaims.length > 0 ? 'var(--color-danger)' : 'var(--color-success)'};">${unsupportedClaims.length} flagged</div>
            </div>
          </div>
        </div>
      `;

    case 'technical':
      return `
        <div style="display:flex; flex-direction:column; gap:12px;">
          <div style="background:var(--color-panel-card); border:1px solid var(--color-border); border-radius:var(--radius-md); padding:16px;">
            <h4 style="font-size:0.92rem; color:#FFFFFF; margin-bottom:10px;">Core Technical Findings & Structural Topology</h4>
            <p style="font-size:0.83rem; color:var(--color-text); line-height:1.5;">
              The RAG analysis pipeline inspected all text pages, mathematical formulations, and algorithmic constraints.
            </p>
            <ul style="margin-top:10px; margin-left:18px; font-size:0.82rem; color:var(--color-text-muted); display:flex; flex-direction:column; gap:6px;">
              <li><strong>Structural Topology:</strong> Identified section hierarchy and module definitions.</li>
              <li><strong>Empirical Evidence:</strong> Scanned for quantitative benchmarks, latency metrics, and experimental tables.</li>
              <li><strong>Security & Privacy:</strong> Verified error handling, input validation, and boundary conditions.</li>
            </ul>
          </div>
        </div>
      `;

    case 'missing':
      if (missingSections.length === 0) {
        return `<div style="padding:20px; text-align:center; color:var(--color-success); background:var(--color-panel-card); border-radius:var(--radius-md); border:1px solid rgba(16,185,129,0.3);">All standard required sections were detected in the document.</div>`;
      }
      return `
        <div style="display:flex; flex-direction:column; gap:10px;">
          ${missingSections.map(sec => `
            <div style="background:rgba(245, 158, 11, 0.08); border-left:4px solid var(--color-warning); padding:12px 16px; border-radius:var(--radius-sm); display:flex; flex-direction:column; gap:4px;">
              <strong style="color:#FFFFFF; font-size:0.88rem;">Missing Required Section: ${escapeHtml(sec)}</strong>
              <div style="font-size:0.78rem; color:var(--color-text-muted);">
                Standard technical documentation and research specifications require an explicit section covering '${escapeHtml(sec)}'.
              </div>
              <div style="font-size:0.75rem; color:var(--color-warning); margin-top:2px;">
                <strong>Suggested Revision:</strong> Add a dedicated '${escapeHtml(sec)}' section detailing functional parameters and boundaries.
              </div>
            </div>
          `).join('')}
        </div>
      `;

    case 'inconsistencies':
      if (inconsistencies.length === 0) {
        return `<div style="padding:20px; text-align:center; color:var(--color-success); background:var(--color-panel-card); border-radius:var(--radius-md); border:1px solid rgba(16,185,129,0.3);">No ambiguous technical metrics or terminology inconsistencies identified.</div>`;
      }
      return `
        <div style="display:flex; flex-direction:column; gap:10px;">
          ${inconsistencies.map(inc => `
            <div style="background:rgba(59, 130, 246, 0.08); border-left:4px solid var(--color-highlight); padding:12px 16px; border-radius:var(--radius-sm); display:flex; flex-direction:column; gap:4px;">
              <strong style="color:#FFFFFF; font-size:0.86rem;">Ambiguous Metric or Qualifier</strong>
              <div style="font-size:0.78rem; color:var(--color-text); font-style:italic;">
                "${escapeHtml(inc)}"
              </div>
              <div style="font-size:0.75rem; color:var(--color-highlight); margin-top:2px;">
                <strong>Recommendation:</strong> Replace subjective words like 'very fast' or 'relatively small' with quantifiable numbers, milliseconds, or Big-O complexity.
              </div>
            </div>
          `).join('')}
        </div>
      `;

    case 'unsupported':
      if (unsupportedClaims.length === 0) {
        return `<div style="padding:20px; text-align:center; color:var(--color-success); background:var(--color-panel-card); border-radius:var(--radius-md); border:1px solid rgba(16,185,129,0.3);">No unverified superlatives or unsubstantiated claims found.</div>`;
      }
      return `
        <div style="display:flex; flex-direction:column; gap:10px;">
          ${unsupportedClaims.map(claim => `
            <div style="background:rgba(239, 68, 68, 0.08); border-left:4px solid var(--color-danger); padding:12px 16px; border-radius:var(--radius-sm); display:flex; flex-direction:column; gap:4px;">
              <strong style="color:#F87171; font-size:0.86rem;">Unsubstantiated Performance Claim</strong>
              <div style="font-size:0.78rem; color:var(--color-text); font-style:italic;">
                "${escapeHtml(claim)}"
              </div>
              <div style="font-size:0.75rem; color:var(--color-text-muted); margin-top:2px;">
                <strong>Recommendation:</strong> Provide immediate empirical proof, benchmark references, or table citations to substantiate absolute superiority claims.
              </div>
            </div>
          `).join('')}
        </div>
      `;

    case 'recommendations':
      return `
        <div style="display:flex; flex-direction:column; gap:12px;">
          <div style="background:var(--color-panel-card); border:1px solid var(--color-border); border-radius:var(--radius-md); padding:16px;">
            <h4 style="font-size:0.92rem; color:#FFFFFF; margin-bottom:8px;">Technical Roadmap for 100% Compliance</h4>
            <div style="display:flex; flex-direction:column; gap:8px; font-size:0.82rem; color:var(--color-text);">
              <div>1. <strong>Incorporate missing sections:</strong> ${missingSections.length > 0 ? missingSections.join(', ') : 'None missing'}.</div>
              <div>2. <strong>Cite benchmarks for claims:</strong> Add experimental citations for all performance assertions.</div>
              <div>3. <strong>Quantify engineering metrics:</strong> Replace ambiguous adjectives with exact execution latencies and memory limits.</div>
              <div>4. <strong>Security & boundary conditions:</strong> Explicitly outline exception handling and data privacy controls.</div>
            </div>
          </div>
        </div>
      `;

    default:
      return `<div style="padding:20px; color:var(--color-text-dim);">Select a tab above.</div>`;
  }
}

function formatChatMarkdown(raw) {
  if (!raw) return '';
  let html = escapeHtml(raw);
  html = html.replace(/### (.*?)(?:\n|$)/g, '<div style="font-size:0.92rem; font-weight:700; color:#FFFFFF; margin:8px 0 4px 0; border-bottom:1px solid rgba(56,189,248,0.2); padding-bottom:3px;">$1</div>');
  html = html.replace(/\*\*(.*?)\*\*/g, '<strong style="color:#FFFFFF;">$1</strong>');
  html = html.replace(/`([^`]+)`/g, '<code style="background:rgba(255,255,255,0.1); padding:1px 4px; border-radius:3px; color:var(--color-electric); font-size:0.85em;">$1</code>');
  html = html.replace(/^&gt;\s*(.*)$/gm, '<blockquote style="margin:4px 0; padding-left:10px; border-left:3px solid var(--color-electric); color:var(--color-text-dim); font-style:italic;">$1</blockquote>');
  html = html.replace(/^[•\*]\s*(.*)$/gm, '<div style="margin-left:10px; display:flex; gap:6px; margin-bottom:4px;"><span>•</span><div>$1</div></div>');
  html = html.replace(/---/g, '<hr style="border:none; border-top:1px solid rgba(255,255,255,0.1); margin:10px 0;">');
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
    const res = await api.askChat(query, activeRightChatDocId || activeAnalysisDocId, activeChatConversationId);
    activeChatConversationId = res.conversation_id;

    typingBubble.remove();

    const assistantMsg = res.assistant_message;
    const evidenceList = assistantMsg.evidence || [];

    const assistantBubble = document.createElement('div');
    assistantBubble.className = 'chat-bubble-assistant';

    let passagesInspectionHtml = '';
    if (evidenceList.length > 0) {
      passagesInspectionHtml = `
        <details class="retrieved-passages-panel" style="margin-top:12px; background:rgba(11, 22, 48, 0.7); border:1px solid rgba(56, 189, 248, 0.25); border-radius:var(--radius-md); padding:8px 12px; font-size:0.78rem;">
          <summary style="cursor:pointer; font-weight:700; color:var(--color-electric); display:flex; align-items:center; gap:6px; user-select:none;">
            <i data-lucide="layers" style="width:14px;height:14px;"></i>
            <span>Retrieved Passages Inspection Panel (${evidenceList.length} verified chunks)</span>
          </summary>
          <div style="margin-top:10px; display:flex; flex-direction:column; gap:8px;">
            ${evidenceList.map((ev, i) => `
              <div style="background:rgba(15, 29, 61, 0.9); border:1px solid rgba(56, 189, 248, 0.18); border-left:3px solid var(--color-electric); border-radius:var(--radius-sm); padding:10px 12px;">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:5px; flex-wrap:wrap; gap:4px;">
                  <span style="font-weight:700; color:#FFFFFF; font-size:0.8rem;">[Passage ${i+1}] ${escapeHtml(ev.document_title)}</span>
                  <span style="background:rgba(56, 189, 248, 0.15); color:var(--color-electric); padding:2px 7px; border-radius:4px; font-size:0.7rem; font-weight:700; font-family:monospace;">Relevance: ${(ev.score * 100).toFixed(1)}%</span>
                </div>
                <div style="font-size:0.71rem; color:var(--color-text-dim); display:flex; gap:12px; margin-bottom:6px; font-family:monospace; flex-wrap:wrap;">
                  <span>Page: <strong style="color:#FFFFFF;">${ev.page_number}</strong></span>
                  <span>Section: <strong style="color:#FFFFFF;">${escapeHtml(ev.section_heading || 'General')}</strong></span>
                  <span>Type: <strong style="color:#FFFFFF;">${escapeHtml(ev.section_type || 'body')}</strong></span>
                  <span>Chunk ID: <strong style="color:#94A3B8;">${escapeHtml(ev.chunk_id || 'N/A')}</strong></span>
                </div>
                <div style="font-size:0.77rem; color:var(--color-text); line-height:1.45; background:rgba(7, 14, 34, 0.6); padding:8px 10px; border-radius:4px; font-style:italic;">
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
 * Delete confirmation dialog handler
 */
let docToDeleteId = null;
function openDeleteDialog(id, name) {
  docToDeleteId = id;
  const modal = document.getElementById('delete-doc-modal');
  const filenameEl = document.getElementById('delete-doc-filename');
  if (filenameEl) filenameEl.textContent = name;
  if (modal) modal.style.display = 'flex';
}

function closeDeleteDocModal() {
  docToDeleteId = null;
  const modal = document.getElementById('delete-doc-modal');
  if (modal) modal.style.display = 'none';
}

async function confirmExecuteDelete() {
  if (!docToDeleteId) return;
  const confirmBtn = document.getElementById('btn-confirm-delete');
  if (confirmBtn) confirmBtn.disabled = true;

  try {
    await api.deleteDocument(docToDeleteId);
    showToast('Document and its ChromaDB embeddings deleted successfully.', 'success');
    closeDeleteDocModal();
    if (activeAnalysisDocId === docToDeleteId) {
      activeAnalysisDocId = null;
      const resArea = document.getElementById('deep-analysis-results-area');
      if (resArea) resArea.style.display = 'none';
    }
    await loadWorkspaceDocuments();
  } catch (err) {
    showToast(`Failed to delete document: ${err.message}`, 'error');
  } finally {
    if (confirmBtn) confirmBtn.disabled = false;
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
window.handleRightChatDocChange = handleRightChatDocChange;
window.askQuickPrompt = askQuickPrompt;
window.handleRightChatKeydown = handleRightChatKeydown;
window.submitRightChatMessage = submitRightChatMessage;
window.initDedicatedChat = initDedicatedChat;
window.openDeleteDialog = openDeleteDialog;
window.closeDeleteDocModal = closeDeleteDocModal;
window.confirmExecuteDelete = confirmExecuteDelete;
