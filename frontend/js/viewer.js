/**
 * viewer.js — DocuMind PDF Document Viewer
 * 3-Panel Navy Blue Workspace with page list, actual extracted text, and live metadata.
 */

let activeViewerDoc = null;
let activeViewerPage = 1;

async function renderViewer(target = null) {
  const container = document.getElementById('page-viewer');
  if (!container) return;

  const documentId = (target && typeof target === 'object') ? target.id : target;
  const requestedPage = (target && typeof target === 'object' && target.page) ? Number(target.page) : 1;

  if (!documentId) {
    container.innerHTML = `
      <div style="height:100%; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:12px; color:var(--color-text-dim);">
        <i data-lucide="file-question" style="width:48px;height:48px; color:var(--color-text-dim);"></i>
        <div style="font-size:1rem; font-weight:600; color:var(--color-text);">No Document Selected</div>
        <p style="font-size:0.82rem;">Select a document from the library or research papers to view extracted page contents.</p>
        <button class="btn btn-secondary btn-sm" onclick="navigateTo('document-library')">Browse Library</button>
      </div>
    `;
    if (window.lucide) lucide.createIcons();
    return;
  }

  container.innerHTML = `
    <div style="height:100%; display:flex; flex-direction:column; overflow:hidden;">
      
      <!-- Top Sub-Nav -->
      <div style="padding:10px 20px; background:var(--color-panel); border-bottom:1px solid var(--color-border); display:flex; align-items:center; justify-content:space-between; flex-shrink:0;">
        <div style="display:flex; align-items:center; gap:10px; min-width:0;">
          <button class="btn btn-secondary btn-sm" onclick="navigateTo('document-library')" style="padding:3px 8px;">
            <i data-lucide="arrow-left" style="width:13px;height:13px;"></i>
          </button>
          <span style="font-weight:600; color:var(--text-primary); font-size:0.88rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;" id="viewer-header-filename">
            Loading document...
          </span>
        </div>
        <div style="display:flex; align-items:center; gap:8px;">
          <button class="btn btn-primary btn-sm" id="btn-viewer-chat-start" onclick="startNewChat('${documentId}')">
            <i data-lucide="message-square" style="width:13px;height:13px;"></i>
            Ask Questions
          </button>
        </div>
      </div>

      <!-- 3-Panel Workspace Grid -->
      <div class="viewer-workspace" id="viewer-3panel-grid">
        <div style="grid-column:1/-1; display:flex; align-items:center; justify-content:center; color:var(--color-text-dim);">
          Loading extracted text...
        </div>
      </div>

    </div>
  `;

  if (window.lucide) lucide.createIcons();
  await loadViewerContent(documentId, requestedPage);
}

async function loadViewerContent(docId, initialPage = 1) {
  const grid = document.getElementById('viewer-3panel-grid');
  const titleEl = document.getElementById('viewer-header-filename');

  try {
    activeViewerDoc = await api.getDocument(docId);
    const maxP = activeViewerDoc.total_pages || 1;
    activeViewerPage = (initialPage >= 1 && initialPage <= maxP) ? initialPage : 1;

    if (titleEl) titleEl.textContent = activeViewerDoc.original_filename;
    renderViewerWorkspaceLayout();

  } catch (err) {
    if (grid) {
      grid.innerHTML = `<div style="grid-column:1/-1; padding:20px; color:var(--color-danger); text-align:center;">Failed to load document: ${escapeHtml(err.message)}</div>`;
    }
  }
}

function renderViewerWorkspaceLayout() {
  const grid = document.getElementById('viewer-3panel-grid');
  if (!grid || !activeViewerDoc) return;

  const doc = activeViewerDoc;
  const page = doc.pages.find(p => p.page_number === activeViewerPage) || doc.pages[0];

  // 1. Left Panel (Page list selector)
  let pageListHtml = '';
  for (let i = 1; i <= doc.total_pages; i++) {
    const isAct = i === activeViewerPage;
    pageListHtml += `
      <div 
        style="display:flex; align-items:center; gap:10px; padding:7px 10px; border-radius:var(--radius-sm); cursor:pointer; font-size:0.8rem; margin-bottom:2px; ${isAct ? 'background:var(--color-primary-light); color:var(--color-highlight); font-weight:600;' : 'color:var(--color-text-muted);'}" 
        onclick="selectViewerPageNumber(${i})"
      >
        <span style="width:20px; height:20px; border-radius:4px; background:${isAct ? 'var(--color-primary)' : 'var(--bg-secondary)'}; color:${isAct ? 'var(--button-text)' : 'var(--text-primary)'}; display:flex; align-items:center; justify-content:center; font-size:0.7rem;">${i}</span>
        <span>Page ${i}</span>
      </div>
    `;
  }

  // 2. Assemble 3-Panel
  grid.innerHTML = `
    <!-- LEFT PANEL: Index -->
    <div class="viewer-panel">
      <div style="padding:10px 14px; border-bottom:1px solid var(--color-border); font-size:0.78rem; font-weight:600; color:var(--color-text-dim); text-transform:uppercase; letter-spacing:0.06em;">
        Pages (${doc.total_pages})
      </div>
      <div style="flex:1; overflow-y:auto; padding:6px 8px;">
        ${pageListHtml}
      </div>
    </div>

    <!-- CENTER PANEL: Extracted Page Text -->
    <div class="viewer-panel" style="display:flex; flex-direction:column;">
      <div style="padding:10px 16px; border-bottom:1px solid var(--color-border); display:flex; align-items:center; justify-content:space-between; background:var(--color-panel-elevated); flex-shrink:0;">
        <div style="font-size:0.82rem; font-weight:600; color:var(--color-text);">
          Page ${activeViewerPage} of ${doc.total_pages}
        </div>
        <div style="display:flex; gap:6px;">
          <button class="btn btn-secondary btn-sm" onclick="viewerPrevPage()" ${activeViewerPage <= 1 ? 'disabled' : ''} style="padding:3px 8px;">
            <i data-lucide="chevron-left" style="width:13px;height:13px;"></i> Prev
          </button>
          <button class="btn btn-secondary btn-sm" onclick="viewerNextPage()" ${activeViewerPage >= doc.total_pages ? 'disabled' : ''} style="padding:3px 8px;">
            Next <i data-lucide="chevron-right" style="width:13px;height:13px;"></i>
          </button>
        </div>
      </div>

      <div class="viewer-center-viewport">
        ${page && !page.has_text ? `
          <div style="padding:10px 14px; background:var(--color-warning-light); border:1px solid rgba(176, 111, 27, 0.25); border-radius:var(--radius-md); margin-bottom:14px; font-size:0.78rem; color:var(--color-warning); display:flex; align-items:center; gap:8px;">
            <i data-lucide="alert-triangle" style="width:16px;height:16px; flex-shrink:0;"></i>
            <span>This page contains little or no extractable text layer (possible scanned image). OCR pipeline required.</span>
          </div>
        ` : ''}

        <div class="viewer-text-paper">
${escapeHtml(page ? page.text : 'No text content available.')}
        </div>
      </div>
    </div>

    <!-- RIGHT PANEL: Metadata Metrics -->
    <div class="viewer-panel" style="padding:14px;">
      <div style="font-size:0.78rem; font-weight:600; color:var(--color-text-dim); text-transform:uppercase; letter-spacing:0.06em; margin-bottom:12px;">
        Document Properties
      </div>

      <div style="display:flex; flex-direction:column; gap:10px; font-size:0.8rem;">
        <div>
          <div style="font-size:0.72rem; color:var(--color-text-dim);">DOCUMENT TYPE</div>
          <div style="font-weight:600; color:var(--color-highlight); margin-top:1px;">
            ${doc.document_type === 'research_paper' ? 'Research Paper' : 'Technical Document'}
          </div>
        </div>

        <div>
          <div style="font-size:0.72rem; color:var(--color-text-dim);">TOTAL EXTRACTED WORDS</div>
          <div style="font-weight:600; color:var(--text-primary); margin-top:1px;">${formatNumber(doc.total_words)}</div>
        </div>

        <div>
          <div style="font-size:0.72rem; color:var(--color-text-dim);">TOTAL CHARACTERS</div>
          <div style="font-weight:600; color:var(--text-primary); margin-top:1px;">${formatNumber(doc.total_chars)}</div>
        </div>

        <div>
          <div style="font-size:0.72rem; color:var(--color-text-dim);">FILE SIZE</div>
          <div style="font-weight:600; color:var(--text-primary); margin-top:1px;">${formatFileSize(doc.file_size_bytes)}</div>
        </div>

        <div style="padding-top:10px; border-top:1px solid var(--color-border-subtle);">
          <div style="font-size:0.72rem; color:var(--color-text-dim);">PAGE ${activeViewerPage} WORD COUNT</div>
          <div style="font-weight:600; color:var(--color-highlight); margin-top:1px;">
            ${page ? formatNumber(page.word_count) : 0} words
          </div>
        </div>
      </div>
    </div>
  `;

  if (window.lucide) lucide.createIcons();
}

function selectViewerPageNumber(pageNum) {
  if (pageNum < 1 || pageNum > activeViewerDoc.total_pages) return;
  activeViewerPage = pageNum;
  renderViewerWorkspaceLayout();
}

function viewerPrevPage() {
  if (activeViewerPage > 1) selectViewerPageNumber(activeViewerPage - 1);
}

function viewerNextPage() {
  if (activeViewerPage < activeViewerDoc.total_pages) selectViewerPageNumber(activeViewerPage + 1);
}

window.renderViewer = renderViewer;
window.selectViewerPageNumber = selectViewerPageNumber;
window.viewerPrevPage = viewerPrevPage;
window.viewerNextPage = viewerNextPage;
