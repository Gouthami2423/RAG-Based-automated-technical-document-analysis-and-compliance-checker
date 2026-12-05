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

const DOCUMIND_THEMES = [
  {
    id: 'warm-ivory',
    name: 'Warm Ivory',
    description: 'Warm paper & toasted sand (Default)',
    bg: '#F7F3EE',
    card: '#FFFFFF',
    accent: '#9C7E63',
    button: '#8C6D53',
  },
  {
    id: 'sage-garden',
    name: 'Sage Garden',
    description: 'Calm botanical & muted olive',
    bg: '#EFF2EB',
    card: '#FAFCF8',
    accent: '#6B846B',
    button: '#5E775E',
  },
  {
    id: 'dusty-rose',
    name: 'Dusty Rose',
    description: 'Soft blush & muted mauve',
    bg: '#F5ECEB',
    card: '#FDF9F8',
    accent: '#B4787D',
    button: '#A2676C',
  },
  {
    id: 'lavender-mist',
    name: 'Lavender Mist',
    description: 'Gentle lilac & quiet editorial neutral',
    bg: '#F1EDF6',
    card: '#FAF9FC',
    accent: '#8473A3',
    button: '#726191',
  },
  {
    id: 'classic-light',
    name: 'Classic Light',
    description: 'Minimalist linen & slate charcoal',
    bg: '#F5F5F3',
    card: '#FFFFFF',
    accent: '#6B746E',
    button: '#555E58',
  },
];

const THEME_STORAGE_KEY = 'documind_theme';

function getSavedTheme() {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved && DOCUMIND_THEMES.some((t) => t.id === saved)) {
      return saved;
    }
  } catch (e) {
    // Fallback safely if storage is unavailable
  }
  return 'warm-ivory';
}

function applyTheme(themeId) {
  const valid = DOCUMIND_THEMES.some((t) => t.id === themeId) ? themeId : 'warm-ivory';
  document.documentElement.setAttribute('data-theme', valid);

  document.querySelectorAll('.theme-option-card').forEach((card) => {
    const isActive = card.getAttribute('data-theme-option') === valid;
    card.classList.toggle('active', isActive);
    const pill = card.querySelector('.theme-active-badge');
    if (pill) {
      pill.textContent = isActive ? 'Active' : 'Select';
    }
  });
  return valid;
}

function setTheme(themeId) {
  const applied = applyTheme(themeId);
  try {
    localStorage.setItem(THEME_STORAGE_KEY, applied);
  } catch (e) {
    // Ignore storage write errors
  }
  const meta = DOCUMIND_THEMES.find((t) => t.id === applied);
  if (meta) {
    showToast(`Theme updated to ${meta.name}`, 'success');
  }
}

function renderSettingsPage() {
  const container = document.getElementById('page-settings');
  if (!container) return;

  const activeTheme = getSavedTheme();

  const themeCardsHtml = DOCUMIND_THEMES.map((theme) => {
    const isActive = theme.id === activeTheme;
    return `
      <button
        type="button"
        class="theme-option-card ${isActive ? 'active' : ''}"
        data-theme-option="${theme.id}"
        onclick="setTheme('${theme.id}')"
        aria-pressed="${isActive}"
      >
        <div class="theme-preview-swatch" style="background:${theme.bg};">
          <div class="theme-preview-card" style="background:${theme.card};">
            <span class="theme-preview-dot" style="background:${theme.accent};"></span>
            <span class="theme-preview-dot" style="background:${theme.button};"></span>
            <span style="height:6px; flex:1; border-radius:4px; background:${theme.bg};"></span>
          </div>
          <span style="width:20px; height:100%; border-radius:5px; background:${theme.button}; opacity:0.9;"></span>
        </div>
        <div class="theme-option-name">
          <span>${escapeHtml(theme.name)}</span>
          <span class="theme-active-badge" style="font-size:0.68rem; font-weight:600; color:var(--accent-color); background:var(--accent-soft); padding:2px 7px; border-radius:999px;">
            ${isActive ? 'Active' : 'Select'}
          </span>
        </div>
        <div class="theme-option-meta">${escapeHtml(theme.description)}</div>
      </button>
    `;
  }).join('');

  container.innerHTML = `
    <div class="workspace-page">
      <div class="workspace-header">
        <div>
          <h2 style="font-size:1.15rem; font-weight:700; color:var(--text-primary);">Workspace Settings</h2>
          <p style="font-size:0.82rem; color:var(--color-text-muted); margin-top:2px;">
            Customize workspace appearance, technical document extraction pipelines, storage directories, and retrieval parameters.
          </p>
        </div>
      </div>

      <div class="activity-card" style="padding:18px;">
        <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; margin-bottom:14px;">
          <div>
            <h4 style="color:var(--text-primary); font-size:0.92rem; font-weight:700;">Appearance</h4>
            <p style="font-size:0.8rem; color:var(--color-text-muted); margin-top:2px;">
              Choose a soft colour palette for your workspace. Changes apply immediately and are saved automatically.
            </p>
          </div>
        </div>
        <div class="theme-cards-grid" id="settings-theme-grid">
          ${themeCardsHtml}
        </div>
      </div>

      <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap:16px;">
        <div class="activity-card" style="padding:18px;">
          <h4 style="color:var(--text-primary); font-size:0.9rem; margin-bottom:12px;">Storage Configuration</h4>
          <div style="font-size:0.8rem; color:var(--color-text-muted); display:flex; flex-direction:column; gap:8px;">
            <div><strong>Upload Directory:</strong> uploads/</div>
            <div><strong>Extraction JSON:</strong> extracted_data/</div>
            <div><strong>Chat Storage:</strong> chats_data/</div>
            <div><strong>Max Upload Size:</strong> 50 MB</div>
          </div>
        </div>

        <div class="activity-card" style="padding:18px;">
          <h4 style="color:var(--text-primary); font-size:0.9rem; margin-bottom:12px;">Information Retrieval</h4>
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
  applyTheme(getSavedTheme());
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
window.setTheme = setTheme;
window.applyTheme = applyTheme;
