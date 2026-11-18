/**
 * dashboard.js — DocuMind Compact One-Screen Dashboard
 * ============================================================
 * Designed to fit within a single desktop viewport:
 *   - Welcome banner with direct primary actions
 *   - 3-step workflow roadmap (01 Upload, 02 Explore, 03 Query)
 *   - 3 Live Backend Statistics (Papers, Total Docs, Pages Extracted)
 *   - Dual Activities: Recent Documents & Recent Conversations
 * ============================================================
 */

async function renderDashboard() {
  const container = document.getElementById('page-dashboard');
  if (!container) return;

  container.innerHTML = `
    <div class="dashboard-screen">
      
      <!-- 1. Centered Welcome Section -->
      <div class="dash-welcome-card">
        <h2 class="dash-welcome-title">Welcome to DOCUMIND</h2>
        <p class="dash-welcome-sub">
          Your workspace to organise research, explore technical documents and discover knowledge.
        </p>
      </div>

      <!-- 2. Three-Step Visual Workflow -->
      <div class="dash-workflow-grid">
        <div class="workflow-card">
          <span class="workflow-num">01</span>
          <div>
            <div class="workflow-title">Upload your PDF</div>
            <div class="workflow-sub">Fast automated extraction via PyMuPDF</div>
          </div>
        </div>
        <div class="workflow-card">
          <span class="workflow-num">02</span>
          <div>
            <div class="workflow-title">Explore extracted content</div>
            <div class="workflow-sub">Page-accurate viewer with metrics</div>
          </div>
        </div>
        <div class="workflow-card">
          <span class="workflow-num">03</span>
          <div>
            <div class="workflow-title">Ask questions & find evidence</div>
            <div class="workflow-sub">Ranked passage citations & chat history</div>
          </div>
        </div>
      </div>

      <!-- 3. Statistics Row (3 Backend Metrics) -->
      <div class="dash-stats-row">
        <div class="stat-card-compact">
          <div>
            <div class="stat-compact-value" id="dash-stat-research-papers">--</div>
            <div class="stat-compact-label">Research Papers</div>
          </div>
          <div class="stat-compact-icon">
            <i data-lucide="file-text" style="width:18px;height:18px;"></i>
          </div>
        </div>

        <div class="stat-card-compact">
          <div>
            <div class="stat-compact-value" id="dash-stat-total-docs">--</div>
            <div class="stat-compact-label">Total Documents</div>
          </div>
          <div class="stat-compact-icon">
            <i data-lucide="folder" style="width:18px;height:18px;"></i>
          </div>
        </div>

        <div class="stat-card-compact">
          <div>
            <div class="stat-compact-value" id="dash-stat-pages">--</div>
            <div class="stat-compact-label">Pages Extracted</div>
          </div>
          <div class="stat-compact-icon">
            <i data-lucide="layers" style="width:18px;height:18px;"></i>
          </div>
        </div>
      </div>

      <!-- 4. Split Activity Grid (Recent Documents & Recent Chats) -->
      <div class="dash-activities-grid">
        
        <!-- Left: Recent Documents -->
        <div class="activity-card">
          <div class="activity-card-header">
            <div style="display:flex; align-items:center; gap:8px;">
              <i data-lucide="clock" style="width:15px;height:15px; color:var(--color-highlight);"></i>
              <span>Recent Documents</span>
            </div>
            <button class="btn btn-secondary btn-sm" onclick="navigateTo('document-library')" style="padding:2px 8px; font-size:0.7rem;">
              View All
            </button>
          </div>
          <div class="activity-card-body" id="dash-recent-docs-list">
            <div style="padding:14px; text-align:center; color:var(--color-text-dim); font-size:0.75rem;">
              Loading documents...
            </div>
          </div>
        </div>

        <!-- Right: Recent Conversations -->
        <div class="activity-card">
          <div class="activity-card-header">
            <div style="display:flex; align-items:center; gap:8px;">
              <i data-lucide="message-square" style="width:15px;height:15px; color:var(--color-highlight);"></i>
              <span>Recent Conversations</span>
            </div>
            <button class="btn btn-secondary btn-sm" onclick="startNewChat()" style="padding:2px 8px; font-size:0.7rem;">
              New Chat
            </button>
          </div>
          <div class="activity-card-body" id="dash-recent-chats-list">
            <div style="padding:14px; text-align:center; color:var(--color-text-dim); font-size:0.75rem;">
              Loading conversations...
            </div>
          </div>
        </div>

      </div>

    </div>
  `;

  if (window.lucide) lucide.createIcons();

  // Load real backend data concurrently
  await Promise.all([
    fetchDashboardStats(),
    fetchDashboardRecentDocs(),
    fetchDashboardRecentChats()
  ]);
}

async function fetchDashboardStats() {
  try {
    const stats = await api.getDashboardStats();
    const papersEl = document.getElementById('dash-stat-research-papers');
    const totalEl = document.getElementById('dash-stat-total-docs');
    const pagesEl = document.getElementById('dash-stat-pages');

    if (papersEl) papersEl.textContent = formatNumber(stats.research_papers || 0);
    if (totalEl) totalEl.textContent = formatNumber(stats.total_documents || 0);
    if (pagesEl) pagesEl.textContent = formatNumber(stats.total_pages_extracted || 0);
  } catch (err) {
    console.error('[Dashboard] Error loading stats:', err);
  }
}

async function fetchDashboardRecentDocs() {
  const container = document.getElementById('dash-recent-docs-list');
  if (!container) return;

  try {
    const docs = await api.getDocuments();
    if (!docs || docs.length === 0) {
      container.innerHTML = `
        <div style="padding:20px; text-align:center; color:var(--color-text-dim); font-size:0.78rem;">
          No documents uploaded yet. Click "Upload Paper" to begin.
        </div>
      `;
      return;
    }

    let html = '';
    for (const d of docs.slice(0, 5)) {
      html += `
        <div class="compact-list-item">
          <div style="display:flex; align-items:center; gap:8px; min-width:0; flex:1;">
            <i data-lucide="file" style="width:14px;height:14px; color:#EF4444; flex-shrink:0;"></i>
            <span style="font-weight:500; color:var(--color-text); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; cursor:pointer;" onclick="navigateTo('viewer', '${d.id}')">
              ${escapeHtml(d.original_filename)}
            </span>
          </div>
          <div style="display:flex; align-items:center; gap:10px; flex-shrink:0;">
            <span style="font-size:0.72rem; color:var(--color-text-dim);">${d.total_pages}p · ${formatFileSize(d.file_size_bytes)}</span>
            <button class="btn btn-secondary btn-sm" onclick="startNewChat('${d.id}')" title="Chat with this document" style="padding:2px 7px;">
              <i data-lucide="message-square" style="width:12px;height:12px;"></i>
            </button>
            <button class="btn btn-secondary btn-sm" onclick="navigateTo('viewer', '${d.id}')" title="Open document viewer" style="padding:2px 7px;">
              <i data-lucide="eye" style="width:12px;height:12px;"></i>
            </button>
          </div>
        </div>
      `;
    }
    container.innerHTML = html;
    if (window.lucide) lucide.createIcons();
  } catch (err) {
    container.innerHTML = `<div style="padding:14px; color:var(--color-danger); font-size:0.75rem;">Error loading documents</div>`;
  }
}

async function fetchDashboardRecentChats() {
  const container = document.getElementById('dash-recent-chats-list');
  if (!container) return;

  try {
    const chats = await api.getChats();
    if (!chats || chats.length === 0) {
      container.innerHTML = `
        <div style="padding:20px; text-align:center; color:var(--color-text-dim); font-size:0.78rem;">
          No conversations yet. Click "New Chat" to ask questions.
        </div>
      `;
      return;
    }

    let html = '';
    for (const c of chats.slice(0, 5)) {
      html += `
        <div class="compact-list-item">
          <div style="display:flex; align-items:center; gap:8px; min-width:0; flex:1;">
            <i data-lucide="message-circle" style="width:14px;height:14px; color:var(--color-highlight); flex-shrink:0;"></i>
            <span style="font-weight:500; color:var(--color-text); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; cursor:pointer;" onclick="selectConversation('${c.id}')">
              ${escapeHtml(c.title)}
            </span>
          </div>
          <span style="font-size:0.72rem; color:var(--color-text-dim); flex-shrink:0;">${c.message_count} msgs</span>
        </div>
      `;
    }
    container.innerHTML = html;
    if (window.lucide) lucide.createIcons();
  } catch (err) {
    container.innerHTML = `<div style="padding:14px; color:var(--color-danger); font-size:0.75rem;">Error loading conversations</div>`;
  }
}

window.renderDashboard = renderDashboard;
window.fetchDashboardStats = fetchDashboardStats;
window.fetchDashboardRecentDocs = fetchDashboardRecentDocs;
