/**
 * app.js — DocuMind Main Application Controller & SPA Router
 */

let currentPage = 'dashboard';

const PAGE_TITLES = {
  'dashboard':        'Workspace & Analysis',
  'document-library': 'Document Library',
  'viewer':           'Document Reader',
  'settings':         'Settings',
};

function navigateTo(page, data = null) {
  currentPage = page;

  // Hide all views
  document.querySelectorAll('.page-view').forEach(view => {
    view.classList.remove('active');
    view.style.display = 'none';
  });

  // Show target view
  const target = document.getElementById(`page-${page}`);
  if (target) {
    target.classList.add('active');
    target.style.display = 'flex';
  }

  // Update topbar title
  const titleEl = document.getElementById('page-title');
  if (titleEl) {
    titleEl.textContent = PAGE_TITLES[page] || 'DocuMind';
  }

  // Update sidebar active states
  document.querySelectorAll('.nav-item').forEach(item => {
    item.classList.toggle('active', item.dataset.page === page);
  });

  // Dispatch renderer based on page
  switch (page) {
    case 'dashboard':
      if (window.renderDashboard) window.renderDashboard();
      break;
    case 'chat':
      if (window.renderChat) window.renderChat(data);
      break;
    case 'research-papers':
      if (window.renderResearchPapers) window.renderResearchPapers();
      break;
    case 'document-library':
      if (window.renderLibrary) window.renderLibrary();
      break;
    case 'viewer':
      if (window.renderViewer) window.renderViewer(data);
      break;
    case 'settings':
      renderSettingsPage();
      break;
  }

  if (window.lucide) lucide.createIcons();
}

function renderSettingsPage() {
  const container = document.getElementById('page-settings');
  if (!container) return;

  container.innerHTML = `
    <div class="workspace-page">
      <div class="workspace-header">
        <div>
          <h2 style="font-size:1.15rem; font-weight:700; color:#FFFFFF;">Workspace Settings</h2>
          <p style="font-size:0.82rem; color:var(--color-text-muted); margin-top:2px;">
            Configure technical document extraction pipelines, storage directories, and retrieval parameters.
          </p>
        </div>
      </div>

      <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap:16px;">
        <div class="activity-card" style="padding:18px;">
          <h4 style="color:#FFFFFF; font-size:0.9rem; margin-bottom:12px;">Storage Configuration</h4>
          <div style="font-size:0.8rem; color:var(--color-text-muted); display:flex; flex-direction:column; gap:8px;">
            <div><strong>Upload Directory:</strong> uploads/</div>
            <div><strong>Extraction JSON:</strong> extracted_data/</div>
            <div><strong>Chat Storage:</strong> chats_data/</div>
            <div><strong>Max Upload Size:</strong> 50 MB</div>
          </div>
        </div>

        <div class="activity-card" style="padding:18px;">
          <h4 style="color:#FFFFFF; font-size:0.9rem; margin-bottom:12px;">Information Retrieval</h4>
          <div style="font-size:0.8rem; color:var(--color-text-muted); display:flex; flex-direction:column; gap:8px;">
            <div><strong>Algorithm:</strong> ChromaDB Semantic Vectors (all-MiniLM-L6-v2, 384-dim) + BM25 Fallback</div>
            <div><strong>Citation Mechanism:</strong> Page-accurate passage referencing</div>
            <div><strong>OCR Mode:</strong> Image-layer detection enabled</div>
          </div>
        </div>
      </div>
    </div>
  `;
  if (window.lucide) lucide.createIcons();
}

function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;

  const toast = document.createElement('div');
  toast.className = `toast-navy ${type}`;
  toast.innerHTML = `
    <div style="display:flex; align-items:center; gap:8px;">
      <i data-lucide="${type === 'success' ? 'check-circle' : type === 'error' ? 'alert-triangle' : 'info'}" style="width:16px;height:16px;"></i>
      <span>${escapeHtml(message)}</span>
    </div>
  `;
  container.appendChild(toast);
  if (window.lucide) lucide.createIcons();

  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(30px)';
    toast.style.transition = 'all 0.25s ease';
    setTimeout(() => toast.remove(), 250);
  }, 3500);
}

function formatFileSize(bytes) {
  if (!bytes || bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
}

function formatDate(isoString) {
  if (!isoString) return '--';
  const date = new Date(isoString);
  return date.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric'
  });
}

function formatNumber(num) {
  if (num === null || num === undefined) return '0';
  return Number(num).toLocaleString();
}

function escapeHtml(text) {
  if (!text) return '';
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

async function checkApiHealth() {
  const statusText = document.getElementById('api-status-text');
  const dot = document.querySelector('.status-dot');
  
  if (statusText) statusText.textContent = 'Connecting...';
  if (dot) {
    dot.className = 'status-dot yellow';
  }

  try {
    await api.health();
    if (statusText) statusText.textContent = 'Connected';
    if (dot) {
      dot.className = 'status-dot green';
    }
  } catch {
    if (statusText) statusText.textContent = 'Disconnected';
    if (dot) {
      dot.className = 'status-dot red';
    }
  }
}

function openUploadModal() {
  if (currentPage !== 'dashboard') {
    navigateTo('dashboard');
  }
  if (window.triggerFileInput) {
    window.triggerFileInput();
  }
}

function startNewChat(docId = null) {
  if (currentPage !== 'dashboard') {
    navigateTo('dashboard');
  }
  if (window.initDedicatedChat) {
    window.initDedicatedChat(docId);
  }
}

document.addEventListener('DOMContentLoaded', () => {
  if (window.lucide) lucide.createIcons();

  // Load chat history in sidebar
  if (window.loadSidebarChatHistory) {
    window.loadSidebarChatHistory();
  }

  // Navigate to initial page based on URL hash or default to dashboard
  const hash = (window.location.hash || '').replace('#', '').trim();
  if (hash && PAGE_TITLES[hash]) {
    navigateTo(hash);
  } else {
    navigateTo('dashboard');
  }

  // Check health
  checkApiHealth();
});

// Global exports
window.navigateTo = navigateTo;
window.showToast = showToast;
window.formatFileSize = formatFileSize;
window.formatDate = formatDate;
window.formatNumber = formatNumber;
window.escapeHtml = escapeHtml;
window.openUploadModal = openUploadModal;
window.startNewChat = startNewChat;
