/**
 * library.js — DocuMind Document Library
 * Enterprise repository with Table & Grid layouts, search, sorting & filtering in Navy Blue.
 */

let libDocs = [];
let libView = 'table'; // 'table' | 'grid'
let libSearch = '';
let libFilter = 'all';
let libSort = 'date-desc';

async function renderLibrary() {
  const container = document.getElementById('page-document-library');
  if (!container) return;

  container.innerHTML = `
    <div class="workspace-page">
      
      <!-- Header -->
      <div class="workspace-header">
        <div>
          <h2 style="font-size:1.15rem; font-weight:700; color:var(--text-primary);">Document Library</h2>
          <p style="font-size:0.82rem; color:var(--color-text-muted); margin-top:2px;">
            Central repository of all processed research papers and technical specifications.
          </p>
        </div>
        <div style="display:flex; gap:8px;">
          <button class="btn btn-secondary btn-sm" onclick="renderLibrary()">
            <i data-lucide="refresh-cw" style="width:13px;height:13px;"></i>
            Refresh
          </button>
          <button class="btn btn-primary btn-sm" onclick="openUploadModal()">
            <i data-lucide="plus" style="width:13px;height:13px;"></i>
            Add Document
          </button>
        </div>
      </div>

      <!-- Toolbar -->
      <div class="toolbar-navy">
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap;">
          <div style="position:relative;">
            <i data-lucide="search" style="position:absolute; left:10px; top:50%; transform:translateY(-50%); width:14px; height:14px; color:var(--color-text-dim);"></i>
            <input 
              type="text" 
              class="search-input-navy" 
              placeholder="Search library..." 
              id="lib-search-input"
              oninput="handleLibSearch(event)"
            />
          </div>

          <select class="select-navy" id="lib-type-select" onchange="handleLibTypeFilter(event)">
            <option value="all">All Categories</option>
            <option value="research_paper">Research Papers</option>
            <option value="technical_document">Technical Documents</option>
          </select>

          <select class="select-navy" id="lib-sort-select" onchange="handleLibSort(event)">
            <option value="date-desc">Newest First</option>
            <option value="date-asc">Oldest First</option>
            <option value="name-asc">Name (A-Z)</option>
            <option value="pages-desc">Most Pages</option>
          </select>
        </div>

        <!-- View Mode Toggle -->
        <div style="display:flex; gap:4px; background:var(--color-panel); padding:3px; border-radius:var(--radius-md); border:1px solid var(--color-border);">
          <button class="btn btn-secondary btn-sm" style="padding:4px 8px; ${libView === 'table' ? 'background:var(--color-primary-light); color:var(--color-highlight);' : ''}" onclick="setLibView('table')" title="Table View">
            <i data-lucide="list" style="width:14px;height:14px;"></i>
          </button>
          <button class="btn btn-secondary btn-sm" style="padding:4px 8px; ${libView === 'grid' ? 'background:var(--color-primary-light); color:var(--color-highlight);' : ''}" onclick="setLibView('grid')" title="Grid View">
            <i data-lucide="grid" style="width:14px;height:14px;"></i>
          </button>
        </div>
      </div>

      <!-- Container -->
      <div id="lib-content-area" style="flex:1;">
        <div style="padding:24px; text-align:center; color:var(--color-text-dim); font-size:0.8rem;">
          Loading library catalog...
        </div>
      </div>

    </div>
  `;

  if (window.lucide) lucide.createIcons();
  await loadLibraryCatalog();
}

async function loadLibraryCatalog() {
  const container = document.getElementById('lib-content-area');
  if (!container) return;

  try {
    libDocs = await api.getDocuments();
    renderLibraryRows();
  } catch (err) {
    container.innerHTML = `<div style="padding:20px; color:var(--color-danger); text-align:center;">Failed to load library documents</div>`;
  }
}

function renderLibraryRows() {
  const container = document.getElementById('lib-content-area');
  if (!container) return;

  let filtered = libDocs.filter(d => {
    if (libFilter !== 'all' && d.document_type !== libFilter) return false;
    if (libSearch && !d.original_filename.toLowerCase().includes(libSearch)) return false;
    return true;
  });

  filtered.sort((a, b) => {
    switch (libSort) {
      case 'date-asc': return new Date(a.upload_time) - new Date(b.upload_time);
      case 'date-desc': return new Date(b.upload_time) - new Date(a.upload_time);
      case 'name-asc': return a.original_filename.localeCompare(b.original_filename);
      case 'pages-desc': return b.total_pages - a.total_pages;
      default: return 0;
    }
  });

  if (filtered.length === 0) {
    container.innerHTML = `
      <div style="padding:48px; text-align:center; color:var(--color-text-dim);">
        <i data-lucide="folder-search" style="width:36px;height:36px; margin-bottom:8px; display:inline-block;"></i>
        <div>No matching documents in library.</div>
      </div>
    `;
    if (window.lucide) lucide.createIcons();
    return;
  }

  if (libView === 'table') {
    let rows = '';
    for (const d of filtered) {
      const ext = (d.original_filename.split('.').pop() || 'pdf').toLowerCase();
      let fmtBadgeClass = 'fmt-badge-pdf';
      let fmtLabel = 'PDF';
      if (ext === 'docx') { fmtBadgeClass = 'fmt-badge-docx'; fmtLabel = 'DOCX'; }
      else if (ext === 'txt') { fmtBadgeClass = 'fmt-badge-txt'; fmtLabel = 'TXT'; }
      else if (ext === 'html' || ext === 'htm') { fmtBadgeClass = 'fmt-badge-html'; fmtLabel = 'HTML'; }

      const isCompleted = d.status === 'Completed' || d.status === 'Indexed' || d.status === 'processed';
      const isFailed = (d.status || '').includes('Failed');
      const statusBadge = isCompleted ? `
        <span class="badge-status badge-status-completed" style="font-size:0.7rem; padding:2px 7px;">
          <i data-lucide="check" style="width:11px;height:11px;"></i>
          Indexed
        </span>
      ` : isFailed ? `
        <span class="badge-status" style="font-size:0.7rem; padding:2px 7px; background:var(--color-danger-light); color:var(--color-danger); border:1px solid rgba(185, 74, 72, 0.3);">
          <i data-lucide="alert-triangle" style="width:11px;height:11px;"></i>
          Failed
        </span>
      ` : `
        <span class="badge-status badge-status-pending" style="font-size:0.7rem; padding:2px 7px;">
          <i data-lucide="clock" style="width:11px;height:11px;"></i>
          Pending
        </span>
      `;

      rows += `
        <tr style="border-bottom:1px solid var(--color-border-subtle); transition:background var(--transition);" onmouseover="this.style.background='var(--color-panel-elevated)'" onmouseout="this.style.background='transparent'">
          <td style="padding:10px 14px;">
            <div style="display:flex; align-items:center; gap:10px;">
              <span class="fmt-badge ${fmtBadgeClass}">${fmtLabel}</span>
              <div>
                <div style="font-weight:600; color:var(--color-text); cursor:pointer;" onclick="navigateTo('viewer', '${d.id}')">${escapeHtml(d.original_filename)}</div>
                <div style="font-size:0.7rem; color:var(--color-text-dim); font-family:monospace;">ID: ${d.id.substring(0, 8)}...</div>
              </div>
            </div>
          </td>
          <td style="padding:10px 14px;"><span class="badge-navy blue">${d.document_type === 'research_paper' ? 'Research' : 'Technical'}</span></td>
          <td style="padding:10px 14px;">${statusBadge}</td>
          <td style="padding:10px 14px; font-size:0.8rem; color:var(--color-text-muted);">${d.total_pages} p</td>
          <td style="padding:10px 14px; font-size:0.8rem; color:var(--color-text-muted);">${formatNumber(d.total_words)} w</td>
          <td style="padding:10px 14px; font-size:0.8rem; color:var(--color-text-muted);">${formatFileSize(d.file_size_bytes)}</td>
          <td style="padding:10px 14px; font-size:0.75rem; color:var(--color-text-dim);">${formatDate(d.upload_time)}</td>
          <td style="padding:10px 14px; text-align:right;">
            <div style="display:inline-flex; align-items:center; justify-content:flex-end; gap:6px;">
              <button class="btn btn-secondary btn-sm" onclick="openDocInWorkspace('${d.id}')" title="Analyze & Chat in Workspace" style="padding:4px 8px;">
                <i data-lucide="message-square" style="width:13px;height:13px;"></i>
              </button>
              <button class="btn btn-primary btn-sm" onclick="navigateTo('viewer', '${d.id}')" style="padding:4px 10px;">
                Open
              </button>
              <button class="btn btn-danger-action btn-sm" onclick="promptDeleteDocument('${d.id}')" title="Delete Document" style="padding:4px 10px;">
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="display:inline-block; vertical-align:middle;">
                  <polyline points="3 6 5 6 21 6"></polyline>
                  <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                  <line x1="10" y1="11" x2="10" y2="17"></line>
                  <line x1="14" y1="11" x2="14" y2="17"></line>
                </svg>
                <span>Delete</span>
              </button>
            </div>
          </td>
        </tr>
      `;
    }

    container.innerHTML = `
      <div style="background:var(--color-panel); border:1px solid var(--color-border); border-radius:var(--radius-lg); overflow:hidden;">
        <table style="width:100%; border-collapse:collapse; text-align:left;">
          <thead>
            <tr style="background:var(--color-panel-elevated); border-bottom:1px solid var(--color-border); font-size:0.74rem; text-transform:uppercase; letter-spacing:0.06em; color:var(--color-text-dim);">
              <th style="padding:10px 14px;">Document</th>
              <th style="padding:10px 14px;">Type</th>
              <th style="padding:10px 14px;">Status</th>
              <th style="padding:10px 14px;">Pages</th>
              <th style="padding:10px 14px;">Words</th>
              <th style="padding:10px 14px;">Size</th>
              <th style="padding:10px 14px;">Uploaded</th>
              <th style="padding:10px 14px; text-align:right;">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${rows}
          </tbody>
        </table>
      </div>
    `;
  } else {
    // Grid View
    let html = '<div class="doc-cards-grid">';
    for (const doc of filtered) {
      const ext = (doc.original_filename.split('.').pop() || 'pdf').toLowerCase();
      let fmtBadgeClass = 'fmt-badge-pdf';
      let fmtLabel = 'PDF';
      if (ext === 'docx') { fmtBadgeClass = 'fmt-badge-docx'; fmtLabel = 'DOCX'; }
      else if (ext === 'txt') { fmtBadgeClass = 'fmt-badge-txt'; fmtLabel = 'TXT'; }
      else if (ext === 'html' || ext === 'htm') { fmtBadgeClass = 'fmt-badge-html'; fmtLabel = 'HTML'; }

      html += `
        <div class="doc-card-navy" onclick="navigateTo('viewer', '${doc.id}')">
          <div class="doc-card-header">
            <span class="fmt-badge ${fmtBadgeClass}">${fmtLabel}</span>
            <span class="badge-navy blue">${doc.document_type === 'research_paper' ? 'Research' : 'Technical'}</span>
          </div>
          <div class="doc-card-title">${escapeHtml(doc.original_filename)}</div>
          <div class="doc-card-stats">
            <span>${doc.total_pages}p</span>
            <span>${formatNumber(doc.total_words)}w</span>
            <span>${formatFileSize(doc.file_size_bytes)}</span>
          </div>
          <div class="doc-card-footer" onclick="event.stopPropagation()">
            <span>${formatDate(doc.upload_time)}</span>
            <div style="display:flex; align-items:center; gap:6px;">
              <button class="btn btn-secondary btn-sm" onclick="openDocInWorkspace('${doc.id}')" title="Analyze & Chat" style="padding:2px 8px;">
                <i data-lucide="message-square" style="width:12px;height:12px;"></i>
              </button>
              <button class="btn btn-primary btn-sm" onclick="navigateTo('viewer', '${doc.id}')" style="padding:2px 8px;">Open</button>
              <button class="btn btn-danger-action btn-sm" onclick="promptDeleteDocument('${doc.id}')" title="Delete Document" style="padding:2px 8px; font-size:0.74rem;">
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
    container.innerHTML = html;
  }

  if (window.lucide) lucide.createIcons();
}

function openDocInWorkspace(docId) {
  if (window.selectDocumentForAnalysis) {
    window.selectDocumentForAnalysis(docId);
  }
  navigateTo('dashboard');
}

function startNewChat(docId) {
  openDocInWorkspace(docId);
}

let pendingDeleteDocId = null;
let isDeletingDocument = false;

function promptDeleteDocument(docId, docName = null) {
  if (isDeletingDocument) return;
  if (!docId) {
    console.error('[Delete] Missing document ID in promptDeleteDocument');
    showToast('Cannot delete document: missing document ID.', 'error');
    return;
  }
  pendingDeleteDocId = docId;
  const doc =
    libDocs.find(d => d.id === docId) ||
    (window.currentWorkspaceDocs && window.currentWorkspaceDocs.find(d => d.id === docId)) ||
    (window.allDocsList && window.allDocsList.find(d => d.id === docId));
  const filename = doc ? doc.original_filename : (docName || docId);
  console.info(`[Delete] Prompted delete for docId=${docId}, filename="${filename}"`);

  const modal = document.getElementById('delete-doc-modal');
  const filenameEl = document.getElementById('delete-doc-filename');
  const confirmBtn = document.getElementById('btn-confirm-delete');
  const confirmText = document.getElementById('btn-confirm-delete-text');
  const cancelBtn = document.getElementById('btn-cancel-delete');

  if (filenameEl) filenameEl.textContent = `"${filename}"`;
  if (confirmBtn) confirmBtn.disabled = false;
  if (cancelBtn) cancelBtn.disabled = false;
  if (confirmText) confirmText.textContent = 'Delete Document';

  if (modal) {
    modal.style.display = 'flex';
    if (window.lucide) lucide.createIcons();
  } else {
    // Fallback confirmation dialog
    if (confirm(`Are you sure you want to permanently delete "${filename}"?\n\nThis will remove the uploaded PDF, extracted text, and associated index data.`)) {
      confirmExecuteDelete();
    }
  }
}

function closeDeleteDocModal() {
  if (isDeletingDocument) return;
  const modal = document.getElementById('delete-doc-modal');
  if (modal) modal.style.display = 'none';
  pendingDeleteDocId = null;
}

function handleDeleteModalBgClick(e) {
  if (e.target.id === 'delete-doc-modal' && !isDeletingDocument) {
    closeDeleteDocModal();
  }
}

async function confirmExecuteDelete() {
  if (isDeletingDocument || !pendingDeleteDocId) return;
  isDeletingDocument = true;
  const docId = pendingDeleteDocId;
  const doc =
    libDocs.find(d => d.id === docId) ||
    (window.currentWorkspaceDocs && window.currentWorkspaceDocs.find(d => d.id === docId)) ||
    (window.allDocsList && window.allDocsList.find(d => d.id === docId));
  const filename = doc ? doc.original_filename : docId;

  const confirmBtn = document.getElementById('btn-confirm-delete');
  const confirmText = document.getElementById('btn-confirm-delete-text');
  const cancelBtn = document.getElementById('btn-cancel-delete');

  if (confirmBtn) confirmBtn.disabled = true;
  if (cancelBtn) cancelBtn.disabled = true;
  if (confirmText) confirmText.textContent = 'Deleting...';

  try {
    console.info(`[Delete] Sending DELETE ${API_BASE}/documents/${docId}`);
    const res = await api.deleteDocument(docId);
    console.info('[Delete] Backend response:', res);
    if (!res || !res.success) {
      throw new Error((res && res.message) || 'Backend failed to confirm document deletion.');
    }
    isDeletingDocument = false;
    closeDeleteDocModal();
    showToast(res.message || `Document "${filename}" deleted successfully.`, 'success');

    // Refresh library catalog if rendered
    if (document.getElementById('lib-content-area')) {
      await loadLibraryCatalog();
    }

    // Refresh Dashboard workspace list, count, and chatbot doc selector
    if (window.onDashboardDocumentDeleted) {
      await window.onDashboardDocumentDeleted(docId);
    } else if (window.loadWorkspaceDocuments) {
      await window.loadWorkspaceDocuments();
    }

    // Refresh Dashboard statistics & recent lists if loaded
    if (window.fetchDashboardStats) {
      window.fetchDashboardStats();
    }
    if (window.fetchDashboardRecentDocs) {
      window.fetchDashboardRecentDocs();
    }

    // Refresh Research Papers list if loaded
    if (window.loadPapersList) {
      window.loadPapersList();
    }
  } catch (err) {
    showToast(err.message || 'Failed to delete document', 'error');
  } finally {
    isDeletingDocument = false;
    if (confirmBtn) confirmBtn.disabled = false;
    if (cancelBtn) cancelBtn.disabled = false;
    if (confirmText) confirmText.textContent = 'Delete Document';
  }
}

function handleLibSearch(e) {
  libSearch = e.target.value.toLowerCase().trim();
  renderLibraryRows();
}

function handleLibTypeFilter(e) {
  libFilter = e.target.value;
  renderLibraryRows();
}

function handleLibSort(e) {
  libSort = e.target.value;
  renderLibraryRows();
}

function setLibView(mode) {
  libView = mode;
  renderLibrary();
}

window.renderLibrary = renderLibrary;
window.loadLibraryCatalog = loadLibraryCatalog;
window.promptDeleteDocument = promptDeleteDocument;
window.closeDeleteDocModal = closeDeleteDocModal;
window.handleDeleteModalBgClick = handleDeleteModalBgClick;
window.confirmExecuteDelete = confirmExecuteDelete;
window.handleLibSearch = handleLibSearch;
window.handleLibTypeFilter = handleLibTypeFilter;
window.handleLibSort = handleLibSort;
window.setLibView = setLibView;
