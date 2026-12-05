/**
 * documents.js — DocuMind Research Papers Workspace
 * Complete Navy Blue redesign with PDF Drag-and-Drop, Real Extraction, Search & Actions.
 */

let allDocsList = [];
let docCategoryFilter = 'all';
let docSearchTerm = '';
let activeUploadFile = null;

async function renderResearchPapers() {
  const container = document.getElementById('page-research-papers');
  if (!container) return;

  container.innerHTML = `
    <div class="workspace-page">
      
      <!-- Quick Upload Dropzone -->
      <div class="dropzone-navy" id="papers-quick-dropzone">
        <input type="file" id="papers-file-input" accept=".pdf,.docx,.txt,.html,.htm" onchange="handlePapersFileSelected(event)" style="position:absolute; inset:0; opacity:0; cursor:pointer;" />
        <div style="display:flex; flex-direction:column; align-items:center; gap:8px;">
          <div style="width:42px; height:42px; border-radius:var(--radius-md); background:var(--color-primary-light); color:var(--color-highlight); display:flex; align-items:center; justify-content:center;">
            <i data-lucide="file-up" style="width:22px;height:22px;"></i>
          </div>
          <div style="font-size:0.9rem; font-weight:600; color:var(--color-text);">Drag & drop a document here</div>
          <div style="font-size:0.75rem; color:var(--color-text-muted);">Supports PDF, Word (.docx), Text (.txt), and HTML (.html) up to 50MB</div>
        </div>
      </div>

      <!-- Toolbar: Search & Filter Tabs -->
      <div class="toolbar-navy">
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
          <div style="position:relative;">
            <i data-lucide="search" style="position:absolute; left:10px; top:50%; transform:translateY(-50%); width:14px; height:14px; color:var(--color-text-dim);"></i>
            <input 
              type="text" 
              class="search-input-navy" 
              placeholder="Search papers by filename..." 
              id="papers-search-input"
              oninput="handlePapersSearch(event)"
            />
          </div>
          <select class="select-navy" id="papers-type-filter" onchange="handlePapersFilter(event)">
            <option value="all">All Documents</option>
            <option value="research_paper">Research Papers</option>
            <option value="technical_document">Technical Documents</option>
          </select>
        </div>

        <div style="font-size:0.78rem; color:var(--color-text-dim);" id="papers-count-label">
          Loading records...
        </div>
      </div>

      <!-- Cards Grid -->
      <div id="papers-cards-viewport">
        <div style="padding:24px; text-align:center; color:var(--color-text-dim); font-size:0.8rem;">
          Loading documents from server...
        </div>
      </div>

    </div>

    <!-- Upload Modal -->
    <div class="modal-overlay" id="upload-modal" style="display:none;" onclick="handleModalBgClick(event)">
      <div class="modal-navy" onclick="event.stopPropagation()">
        <div style="padding:16px 20px; border-bottom:1px solid var(--color-border); display:flex; align-items:center; justify-content:space-between;">
          <h3 style="font-size:0.95rem; font-weight:700; color:var(--text-primary); display:flex; align-items:center; gap:8px;">
            <i data-lucide="upload-cloud" style="width:16px;height:16px; color:var(--color-highlight);"></i>
            Upload Document
          </h3>
          <button style="background:none; border:none; color:var(--color-text-dim); cursor:pointer;" onclick="closeUploadModal()">
            <i data-lucide="x" style="width:16px;height:16px;"></i>
          </button>
        </div>

        <div style="padding:20px; display:flex; flex-direction:column; gap:14px;">
          <div>
            <label style="display:block; font-size:0.78rem; font-weight:600; color:var(--color-text-muted); margin-bottom:6px;">Category</label>
            <select class="select-navy" style="width:100%;" id="upload-doc-category">
              <option value="research_paper">Research Paper (Academic / IEEE / ArXiv)</option>
              <option value="technical_document">Technical Document (Specification / Manual)</option>
            </select>
          </div>

          <div>
            <label style="display:block; font-size:0.78rem; font-weight:600; color:var(--color-text-muted); margin-bottom:6px;">Document File</label>
            <div class="dropzone-navy" style="padding:20px;" id="modal-dropzone">
              <input type="file" id="modal-file-input" accept=".pdf,.docx,.txt,.html,.htm" onchange="handleModalFileSelect(event)" style="position:absolute; inset:0; opacity:0; cursor:pointer;" />
              <div style="font-size:0.82rem; color:var(--color-text-muted);">Choose a PDF, DOCX, TXT, or HTML file (Max 50MB)</div>
            </div>
            
            <div id="modal-file-pill" style="display:none; margin-top:8px; padding:10px 14px; background:var(--color-panel-elevated); border:1px solid var(--color-border); border-radius:var(--radius-md); align-items:center; justify-content:space-between;">
              <div>
                <div id="modal-pill-name" style="font-size:0.82rem; font-weight:600; color:var(--color-text);">file.pdf</div>
                <div id="modal-pill-size" style="font-size:0.72rem; color:var(--color-text-dim);">2.1 MB</div>
              </div>
              <button class="btn btn-secondary btn-sm" onclick="clearModalFile()" style="padding:2px 8px;">Clear</button>
            </div>
          </div>

          <div id="upload-progress-box" style="display:none; font-size:0.78rem; color:var(--color-highlight);">
            <div style="display:flex; justify-content:space-between; margin-bottom:4px;">
              <span>Extracting text with PyMuPDF...</span>
              <span>Processing</span>
            </div>
            <div style="height:4px; background:var(--color-panel-elevated); border-radius:4px; overflow:hidden;">
              <div style="height:100%; width:100%; background:linear-gradient(90deg, var(--color-primary), var(--color-highlight)); animation: pulse 1s infinite;"></div>
            </div>
          </div>
        </div>

        <div style="padding:14px 20px; border-top:1px solid var(--color-border); display:flex; justify-content:flex-end; gap:8px;">
          <button class="btn btn-secondary btn-sm" onclick="closeUploadModal()" id="btn-cancel-modal">Cancel</button>
          <button class="btn btn-primary btn-sm" id="btn-submit-modal" onclick="submitModalUpload()" disabled>
            Upload & Extract
          </button>
        </div>
      </div>
    </div>
  `;

  if (window.lucide) lucide.createIcons();
  setupDropzone('papers-quick-dropzone', 'papers-file-input');
  setupDropzone('modal-dropzone', 'modal-file-input');

  await loadPapersList();
}

function setupDropzone(dropzoneId, inputId) {
  const dropzone = document.getElementById(dropzoneId);
  const input = document.getElementById(inputId);
  if (!dropzone || !input) return;

  ['dragenter', 'dragover'].forEach(name => {
    dropzone.addEventListener(name, (e) => {
      e.preventDefault();
      dropzone.classList.add('drag-over');
    });
  });

  ['dragleave', 'drop'].forEach(name => {
    dropzone.addEventListener(name, (e) => {
      e.preventDefault();
      dropzone.classList.remove('drag-over');
    });
  });

  dropzone.addEventListener('drop', (e) => {
    if (e.dataTransfer && e.dataTransfer.files.length > 0) {
      input.files = e.dataTransfer.files;
      const event = new Event('change', { bubbles: true });
      input.dispatchEvent(event);
    }
  });
}

function handlePapersFileSelected(e) {
  const file = e.target.files[0];
  if (!file) return;
  showUploadModal('research_paper');
  setModalFile(file);
}

function handleModalFileSelect(e) {
  const file = e.target.files[0];
  if (!file) return;
  setModalFile(file);
}

function setModalFile(file) {
  const validExts = ['.pdf', '.docx', '.txt', '.html', '.htm'];
  const ext = '.' + file.name.split('.').pop().toLowerCase();
  if (!validExts.includes(ext)) {
    showToast('Please select a supported file (.pdf, .docx, .txt, .html)', 'error');
    return;
  }
  if (file.size > 50 * 1024 * 1024) {
    showToast('File exceeds the 50MB size limit', 'error');
    return;
  }

  activeUploadFile = file;

  const dropzone = document.getElementById('modal-dropzone');
  const pill = document.getElementById('modal-file-pill');
  if (dropzone) dropzone.style.display = 'none';
  if (pill) pill.style.display = 'flex';

  document.getElementById('modal-pill-name').textContent = file.name;
  document.getElementById('modal-pill-size').textContent = formatFileSize(file.size);

  const submitBtn = document.getElementById('btn-submit-modal');
  if (submitBtn) submitBtn.disabled = false;
}

function clearModalFile() {
  activeUploadFile = null;
  const dropzone = document.getElementById('modal-dropzone');
  const pill = document.getElementById('modal-file-pill');
  if (dropzone) dropzone.style.display = 'block';
  if (pill) pill.style.display = 'none';

  const modalInput = document.getElementById('modal-file-input');
  if (modalInput) modalInput.value = '';

  const submitBtn = document.getElementById('btn-submit-modal');
  if (submitBtn) submitBtn.disabled = true;
}

function showUploadModal(defaultCategory = 'research_paper') {
  const modal = document.getElementById('upload-modal');
  if (!modal) return;
  const select = document.getElementById('upload-doc-category');
  if (select) select.value = defaultCategory;
  modal.style.display = 'flex';
  if (window.lucide) lucide.createIcons();
}

function closeUploadModal() {
  const modal = document.getElementById('upload-modal');
  if (!modal) return;
  modal.style.display = 'none';
  clearModalFile();

  const progress = document.getElementById('upload-progress-box');
  if (progress) progress.style.display = 'none';
}

function handleModalBgClick(e) {
  if (e.target.id === 'upload-modal') closeUploadModal();
}

async function submitModalUpload() {
  if (!activeUploadFile) return;

  const category = document.getElementById('upload-doc-category').value;
  const formData = new FormData();
  formData.append('file', activeUploadFile);
  formData.append('document_type', category);

  const submitBtn = document.getElementById('btn-submit-modal');
  const cancelBtn = document.getElementById('btn-cancel-modal');
  const progress = document.getElementById('upload-progress-box');

  submitBtn.disabled = true;
  cancelBtn.disabled = true;
  progress.style.display = 'block';

  try {
    const res = await api.uploadDocument(formData);
    showToast(`Processed ${res.document.original_filename} (${res.document.total_pages} pages)`, 'success');
    closeUploadModal();

    // Reload documents list
    await loadPapersList();

    // Refresh Dashboard stats
    if (window.fetchDashboardStats) window.fetchDashboardStats();

  } catch (err) {
    showToast(err.message || 'Upload failed', 'error');
  } finally {
    submitBtn.disabled = false;
    cancelBtn.disabled = false;
    progress.style.display = 'none';
  }
}

async function loadPapersList() {
  const viewport = document.getElementById('papers-cards-viewport');
  const countLabel = document.getElementById('papers-count-label');
  if (!viewport) return;

  try {
    allDocsList = await api.getDocuments();
    window.allDocsList = allDocsList;
    renderFilteredPapers();
  } catch (err) {
    viewport.innerHTML = `<div style="padding:20px; color:var(--color-danger); text-align:center;">Failed to load documents</div>`;
    if (countLabel) countLabel.textContent = 'Error';
  }
}

function renderFilteredPapers() {
  const viewport = document.getElementById('papers-cards-viewport');
  const countLabel = document.getElementById('papers-count-label');
  if (!viewport) return;

  const filtered = allDocsList.filter(d => {
    if (docCategoryFilter !== 'all' && d.document_type !== docCategoryFilter) return false;
    if (docSearchTerm && !d.original_filename.toLowerCase().includes(docSearchTerm)) return false;
    return true;
  });

  if (countLabel) {
    countLabel.textContent = `Showing ${filtered.length} of ${allDocsList.length} documents`;
  }

  if (filtered.length === 0) {
    viewport.innerHTML = `
      <div style="padding:48px; text-align:center; color:var(--color-text-dim);">
        <i data-lucide="file-question" style="width:36px;height:36px; margin-bottom:8px; display:inline-block;"></i>
        <div>No matching documents found.</div>
      </div>
    `;
    if (window.lucide) lucide.createIcons();
    return;
  }

  let html = '<div class="doc-cards-grid">';
  for (const doc of filtered) {
    html += `
      <div class="doc-card-navy" onclick="navigateTo('viewer', '${doc.id}')">
        <div class="doc-card-header">
          <div class="doc-card-badge">PDF</div>
          <span class="badge-navy blue">${doc.document_type === 'research_paper' ? 'Research' : 'Technical'}</span>
        </div>
        <div class="doc-card-title" title="${escapeHtml(doc.original_filename)}">
          ${escapeHtml(doc.original_filename)}
        </div>
        <div class="doc-card-stats">
          <span><i data-lucide="layers" style="width:12px;height:12px;"></i> ${doc.total_pages}p</span>
          <span><i data-lucide="align-left" style="width:12px;height:12px;"></i> ${formatNumber(doc.total_words)}w</span>
          <span><i data-lucide="hard-drive" style="width:12px;height:12px;"></i> ${formatFileSize(doc.file_size_bytes)}</span>
        </div>
        <div class="doc-card-footer" onclick="event.stopPropagation()">
          <span>${formatDate(doc.upload_time)}</span>
          <div style="display:flex; align-items:center; gap:6px;">
            <button class="btn btn-secondary btn-sm" onclick="startNewChat('${doc.id}')" title="Start Chat" style="padding:2px 7px;">
              <i data-lucide="message-square" style="width:12px;height:12px;"></i>
            </button>
            <button class="btn btn-primary btn-sm" onclick="navigateTo('viewer', '${doc.id}')" title="Open Viewer" style="padding:2px 7px;">
              Open
            </button>
            <button class="btn btn-danger-action btn-sm" onclick="promptDeleteDocument('${doc.id}')" title="Delete Document" style="padding:2px 7px; font-size:0.74rem;">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="display:inline-block; vertical-align:middle;">
                <polyline points="3 6 5 6 21 6"></polyline>
                <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                <line x1="10" y1="11" x2="10" y2="17"></line>
                <line x1="14" y1="11" x2="14" y2="17"></line>
              </svg>
              <span>Delete</span>
            </button>
          </div>
        </div>
      </div>
    `;
  }
  html += '</div>';

  viewport.innerHTML = html;
  if (window.lucide) lucide.createIcons();
}

function handlePapersSearch(e) {
  docSearchTerm = e.target.value.toLowerCase().trim();
  renderFilteredPapers();
}

function handlePapersFilter(e) {
  docCategoryFilter = e.target.value;
  renderFilteredPapers();
}

window.renderResearchPapers = renderResearchPapers;
window.showUploadModal = showUploadModal;
window.closeUploadModal = closeUploadModal;
window.handleModalBgClick = handleModalBgClick;
window.handlePapersFileSelected = handlePapersFileSelected;
window.handleModalFileSelect = handleModalFileSelect;
window.clearModalFile = clearModalFile;
window.submitModalUpload = submitModalUpload;
window.handlePapersSearch = handlePapersSearch;
window.handlePapersFilter = handlePapersFilter;
window.loadPapersList = loadPapersList;
