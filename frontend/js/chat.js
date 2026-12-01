/**
 * chat.js — DocuMind ChatGPT-Style Document Research Assistant
 * ============================================================
 * Features:
 *   - Persistent chat sessions in chats_data/
 *   - Sidebar chat history with active selection, rename, delete
 *   - Real BM25 passage retrieval from extracted PDF text
 *   - Direct citations linking to exact document and page numbers
 *   - Auto-scroll, suggested prompts, document selector
 * ============================================================
 */

let activeConversationId = null;
let allConversations = [];
let allAvailableDocuments = [];
let selectedChatDocId = null;

async function renderChat(conversationId = null) {
  const container = document.getElementById('page-chat');
  if (!container) return;

  // Render Chat Workspace Skeleton
  container.innerHTML = `
    <div class="chat-workspace">
      
      <!-- Top Chat Context Bar -->
      <div class="chat-header-bar">
        <div style="display:flex; align-items:center; gap:12px;">
          <div class="chat-doc-selector">
            <i data-lucide="file-text" style="width:14px;height:14px; color:var(--color-highlight);"></i>
            <span>Document:</span>
            <select id="chat-doc-dropdown" onchange="handleChatDocChange(event)">
              <option value="">All Documents (Broad Retrieval)</option>
            </select>
          </div>
        </div>

        <div style="display:flex; align-items:center; gap:8px;">
          <button class="btn btn-secondary btn-sm" onclick="startNewChat()">
            <i data-lucide="plus" style="width:14px;height:14px;"></i>
            New Chat
          </button>
        </div>
      </div>

      <!-- Messages Viewport -->
      <div class="chat-messages-container" id="chat-messages-viewport">
        <!-- Rendered dynamically -->
      </div>

      <!-- Bottom Message Composer -->
      <div class="chat-composer-container">
        <div class="chat-composer-box">
          <textarea 
            class="chat-composer-textarea" 
            id="chat-input-textarea"
            placeholder="Ask a technical question about your research papers (e.g. 'What is multi-head attention?')..." 
            rows="1"
            onkeydown="handleChatKeydown(event)"
            oninput="autoResizeComposer(this)"
          ></textarea>
          <div class="chat-composer-actions">
            <button class="btn-composer-send" id="btn-chat-send" onclick="submitChatMessage()" title="Send message">
              <i data-lucide="arrow-up" style="width:16px;height:16px;"></i>
            </button>
          </div>
        </div>
        <div style="font-size:0.72rem; color:var(--color-text-dim); text-align:center; margin-top:6px;">
          Answers are verified against actual page passages extracted from your uploaded PDFs.
        </div>
      </div>

    </div>
  `;

  if (window.lucide) lucide.createIcons();

  // Populate document dropdown
  await populateChatDocSelector();

  // Load target conversation or show zero-state
  if (conversationId) {
    await loadConversationDetail(conversationId);
  } else if (activeConversationId) {
    await loadConversationDetail(activeConversationId);
  } else {
    showChatZeroState();
  }
}

async function populateChatDocSelector() {
  try {
    allAvailableDocuments = await api.getDocuments();
    const dropdown = document.getElementById('chat-doc-dropdown');
    if (!dropdown) return;

    let opts = '<option value="">All Documents (Broad Retrieval)</option>';
    for (const d of allAvailableDocuments) {
      opts += `<option value="${d.id}">${escapeHtml(d.original_filename)}</option>`;
    }
    dropdown.innerHTML = opts;

    if (selectedChatDocId) {
      dropdown.value = selectedChatDocId;
    }
  } catch (err) {
    console.error('[Chat] Failed to load documents for dropdown:', err);
  }
}

function handleChatDocChange(e) {
  selectedChatDocId = e.target.value || null;
}

function showChatZeroState() {
  const viewport = document.getElementById('chat-messages-viewport');
  if (!viewport) return;

  viewport.innerHTML = `
    <div class="chat-empty-state">
      <div class="chat-empty-icon">
        <i data-lucide="sparkles" style="width:28px;height:28px;"></i>
      </div>
      <h2 class="chat-empty-title">Where would you like to start?</h2>
      <p class="chat-empty-sub">
        Explore your research papers and find relevant technical evidence across pages.
      </p>

      <div class="chat-suggestions-grid">
        <div class="chat-suggestion-chip" onclick="useSuggestedQuery('What is the core architecture and attention mechanism?')">
          <i data-lucide="search" style="width:14px;height:14px; color:var(--color-highlight);"></i>
          <span>What is the core architecture and attention mechanism?</span>
        </div>
        <div class="chat-suggestion-chip" onclick="useSuggestedQuery('What datasets or experimental benchmarks are discussed?')">
          <i data-lucide="search" style="width:14px;height:14px; color:var(--color-highlight);"></i>
          <span>What datasets or experimental benchmarks are discussed?</span>
        </div>
        <div class="chat-suggestion-chip" onclick="useSuggestedQuery('Summarize the primary conclusions and performance gains')">
          <i data-lucide="search" style="width:14px;height:14px; color:var(--color-highlight);"></i>
          <span>Summarize the primary conclusions and performance gains</span>
        </div>
      </div>
    </div>
  `;
  if (window.lucide) lucide.createIcons();
}

function useSuggestedQuery(queryText) {
  const input = document.getElementById('chat-input-textarea');
  if (input) {
    input.value = queryText;
    submitChatMessage();
  }
}

async function loadConversationDetail(convId) {
  const viewport = document.getElementById('chat-messages-viewport');
  if (!viewport) return;

  try {
    activeConversationId = convId;
    const conv = await api.getChat(convId);

    if (conv.document_id) {
      selectedChatDocId = conv.document_id;
      const dropdown = document.getElementById('chat-doc-dropdown');
      if (dropdown) dropdown.value = selectedChatDocId;
    }

    if (!conv.messages || conv.messages.length === 0) {
      showChatZeroState();
      return;
    }

    let html = '';
    for (const msg of conv.messages) {
      html += renderMessageBubble(msg);
    }
    viewport.innerHTML = html;
    if (window.lucide) lucide.createIcons();

    // Scroll to bottom
    viewport.scrollTop = viewport.scrollHeight;

    // Refresh active state in sidebar
    highlightActiveConversation(convId);

  } catch (err) {
    console.error('[Chat] Failed to load conversation:', err);
    showToast('Failed to load conversation history', 'error');
    showChatZeroState();
  }
}

function renderMessageBubble(msg) {
  const isUser = msg.role === 'user';
  
  let evidenceHtml = '';
  if (!isUser && msg.evidence && msg.evidence.length > 0) {
    evidenceHtml = '<div style="margin-top:12px; display:flex; flex-direction:column; gap:8px;">';
    for (const ev of msg.evidence) {
      evidenceHtml += `
        <div class="evidence-box">
          <div class="evidence-header">
            <span>Retrieved Evidence</span>
            <span class="evidence-citation-pill" onclick="navigateTo('viewer', '${ev.document_id}')" title="Open source page in PDF reader">
              ${escapeHtml(ev.document_title)} · Page ${ev.page_number}
            </span>
          </div>
          <div class="evidence-snippet">
            "${escapeHtml(ev.text_snippet)}"
          </div>
        </div>
      `;
    }
    evidenceHtml += '</div>';
  }

  return `
    <div class="message-row">
      <div class="message-avatar ${msg.role}">
        ${isUser ? 'U' : '<i data-lucide="bot" style="width:16px;height:16px;"></i>'}
      </div>
      <div class="message-bubble ${isUser ? 'user-bubble' : ''}">
        <div style="font-size:0.75rem; color:var(--color-text-dim); margin-bottom:4px;">
          ${isUser ? 'You' : 'DocuMind Assistant'}
        </div>
        <div style="color:var(--color-text); font-size:0.9rem; line-height:1.6;">
          ${escapeHtml(msg.content).replace(/\n/g, '<br>')}
        </div>
        ${evidenceHtml}
      </div>
    </div>
  `;
}

async function submitChatMessage() {
  const input = document.getElementById('chat-input-textarea');
  const btn = document.getElementById('btn-chat-send');
  if (!input) return;

  const text = input.value.trim();
  if (!text) return;

  input.value = '';
  input.style.height = 'auto';
  if (btn) btn.disabled = true;

  const viewport = document.getElementById('chat-messages-viewport');

  // If on zero-state, clear it
  if (viewport.querySelector('.chat-empty-state')) {
    viewport.innerHTML = '';
  }

  // 1. If no active conversation, create one first
  if (!activeConversationId) {
    try {
      const newConv = await api.createChat(text.substring(0, 40), selectedChatDocId);
      activeConversationId = newConv.id;
    } catch (err) {
      showToast('Could not start new chat session', 'error');
      if (btn) btn.disabled = false;
      return;
    }
  }

  // 2. Append User Message Optimistically
  const tempUserMsg = {
    role: 'user',
    content: text,
    evidence: []
  };
  viewport.innerHTML += renderMessageBubble(tempUserMsg);
  viewport.scrollTop = viewport.scrollHeight;
  if (window.lucide) lucide.createIcons();

  // 3. Show Loading Indicator
  const loadingId = 'assistant-loading-' + Date.now();
  viewport.innerHTML += `
    <div class="message-row" id="${loadingId}">
      <div class="message-avatar assistant">
        <i data-lucide="bot" style="width:16px;height:16px;"></i>
      </div>
      <div class="message-bubble">
        <div style="font-size:0.75rem; color:var(--color-text-dim); margin-bottom:4px;">DocuMind Assistant</div>
        <div style="display:flex; align-items:center; gap:8px; color:var(--color-text-muted); font-size:0.85rem;">
          <span style="display:inline-block; animation: pulse 1s infinite;">Searching document passages...</span>
        </div>
      </div>
    </div>
  `;
  viewport.scrollTop = viewport.scrollHeight;
  if (window.lucide) lucide.createIcons();

  // 4. Send to Backend
  try {
    const assistantMsg = await api.sendMessage(activeConversationId, text, selectedChatDocId);
    
    // Remove loading row
    const loadingEl = document.getElementById(loadingId);
    if (loadingEl) loadingEl.remove();

    // Append Assistant response
    viewport.innerHTML += renderMessageBubble(assistantMsg);
    viewport.scrollTop = viewport.scrollHeight;
    if (window.lucide) lucide.createIcons();

    // Refresh sidebar conversations
    await loadSidebarChatHistory();

  } catch (err) {
    console.error('[Chat] Error sending message:', err);
    const loadingEl = document.getElementById(loadingId);
    if (loadingEl) {
      loadingEl.innerHTML = `
        <div class="message-avatar assistant">!</div>
        <div class="message-bubble" style="border-color:var(--color-danger);">
          <div style="color:var(--color-danger); font-size:0.85rem;">Error retrieving response: ${escapeHtml(err.message)}</div>
        </div>
      `;
    }
  } finally {
    if (btn) btn.disabled = false;
  }
}

function handleChatKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    submitChatMessage();
  }
}

function autoResizeComposer(el) {
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 120) + 'px';
}

function initNewChat(docId = null) {
  activeConversationId = null;
  selectedChatDocId = docId;
  const dropdown = document.getElementById('chat-doc-dropdown');
  if (dropdown) dropdown.value = docId || '';

  showChatZeroState();
  highlightActiveConversation(null);
}

// ─────────────────────────────────────────────────────────────
// SIDEBAR CHAT HISTORY CONTROLLER
// ─────────────────────────────────────────────────────────────

async function loadSidebarChatHistory() {
  const container = document.getElementById('sidebar-conversation-list');
  if (!container) return;

  try {
    allConversations = await api.getChats();
    renderSidebarConversationItems(allConversations);
  } catch (err) {
    console.error('[Chat] Failed to load conversation history:', err);
  }
}

function renderSidebarConversationItems(convs) {
  const container = document.getElementById('sidebar-conversation-list');
  if (!container) return;

  if (convs.length === 0) {
    container.innerHTML = `
      <div style="padding:14px 8px; text-align:center; color:var(--color-text-dim); font-size:0.75rem;">
        No conversations yet.
      </div>
    `;
    return;
  }

  let html = '';
  for (const c of convs) {
    const isAct = c.id === activeConversationId;
    html += `
      <div class="conv-item ${isAct ? 'active' : ''}" id="conv-item-${c.id}" onclick="selectConversation('${c.id}')">
        <span class="conv-title" title="${escapeHtml(c.title)}">${escapeHtml(c.title)}</span>
        <div class="conv-actions" onclick="event.stopPropagation()">
          <button class="conv-action-btn" onclick="promptRenameChat('${c.id}', '${escapeHtml(c.title)}')" title="Rename chat">
            <i data-lucide="edit-2" style="width:12px;height:12px;"></i>
          </button>
          <button class="conv-action-btn" onclick="confirmDeleteChat('${c.id}')" title="Delete chat">
            <i data-lucide="trash-2" style="width:12px;height:12px;"></i>
          </button>
        </div>
      </div>
    `;
  }
  container.innerHTML = html;
  if (window.lucide) lucide.createIcons();
}

function highlightActiveConversation(convId) {
  document.querySelectorAll('.conv-item').forEach(el => {
    el.classList.toggle('active', el.id === `conv-item-${convId}`);
  });
}

async function selectConversation(convId) {
  activeConversationId = convId;
  highlightActiveConversation(convId);

  // If right-side chatbot is present in current workspace, load directly into it
  const rightChatMessages = document.getElementById('right-chatbot-messages');
  if (rightChatMessages) {
    try {
      const conv = await api.getChat(convId);
      activeChatConversationId = conv.id;
      if (conv.document_id) {
        activeRightChatDocId = conv.document_id;
        const sel = document.getElementById('right-chat-doc-selector');
        if (sel) sel.value = conv.document_id;
      }

      let html = '';
      for (const m of conv.messages || []) {
        if (m.role === 'user') {
          html += `<div class="chat-bubble-user">${escapeHtml(m.content)}</div>`;
        } else {
          let citationsHtml = '';
          const evidenceList = m.evidence || [];
          if (evidenceList.length > 0) {
            citationsHtml = `
              <div style="margin-top:8px; display:flex; flex-direction:column; gap:6px;">
                <div style="font-size:0.74rem; font-weight:700; color:var(--color-electric); display:flex; align-items:center; gap:5px;">
                  <i data-lucide="bookmark" style="width:13px;height:13px;"></i>
                  Verified Page Citations (${evidenceList.length})
                </div>
                ${evidenceList.map((ev, i) => `
                  <div class="chat-citation-box">
                    <div style="font-weight:600; color:var(--color-highlight); margin-bottom:2px;">
                      [${i + 1}] [Doc: ${escapeHtml(ev.document_title)}, Page ${ev.page_number}]
                    </div>
                    "${escapeHtml(ev.text_snippet)}"
                  </div>
                `).join('')}
              </div>
            `;
          }
          html += `
            <div class="chat-bubble-assistant">
              <div style="font-size:0.83rem; line-height:1.55; white-space:pre-wrap;">${escapeHtml(m.content)}</div>
              ${citationsHtml}
            </div>
          `;
        }
      }
      rightChatMessages.innerHTML = html || `<div style="padding:14px; color:var(--color-text-dim);">No messages in this chat.</div>`;
      if (window.lucide) lucide.createIcons();
      rightChatMessages.scrollTop = rightChatMessages.scrollHeight;
    } catch (e) {
      console.error(e);
    }
  } else {
    navigateTo('chat', convId);
  }
}

async function promptRenameChat(convId, currentTitle) {
  const newTitle = prompt('Rename conversation:', currentTitle);
  if (!newTitle || newTitle.trim() === '' || newTitle === currentTitle) return;

  try {
    await api.renameChat(convId, newTitle.trim());
    showToast('Conversation renamed', 'success');
    await loadSidebarChatHistory();
  } catch (err) {
    showToast('Failed to rename conversation', 'error');
  }
}

async function confirmDeleteChat(convId) {
  if (!confirm('Are you sure you want to delete this conversation?')) return;

  try {
    await api.deleteChat(convId);
    showToast('Conversation deleted', 'success');
    if (activeConversationId === convId) {
      initNewChat();
    }
    await loadSidebarChatHistory();
  } catch (err) {
    showToast('Failed to delete conversation', 'error');
  }
}

function handleHistorySearch(e) {
  const q = e.target.value.toLowerCase().trim();
  if (!q) {
    renderSidebarConversationItems(allConversations);
    return;
  }
  const filtered = allConversations.filter(c => c.title.toLowerCase().includes(q));
  renderSidebarConversationItems(filtered);
}

// Global exports
window.renderChat = renderChat;
window.initNewChat = initNewChat;
window.submitChatMessage = submitChatMessage;
window.handleChatKeydown = handleChatKeydown;
window.autoResizeComposer = autoResizeComposer;
window.useSuggestedQuery = useSuggestedQuery;
window.loadSidebarChatHistory = loadSidebarChatHistory;
window.selectConversation = selectConversation;
window.promptRenameChat = promptRenameChat;
window.confirmDeleteChat = confirmDeleteChat;
window.handleHistorySearch = handleHistorySearch;
window.handleChatDocChange = handleChatDocChange;
