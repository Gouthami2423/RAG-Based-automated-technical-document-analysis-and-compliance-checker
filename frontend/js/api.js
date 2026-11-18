/**
 * api.js — DocuMind Client API
 * Connects frontend to the FastAPI backend for documents, stats, and chats.
 */

const API_BASE = 'http://127.0.0.1:8000/api';

async function request(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`;
  try {
    const response = await fetch(url, options);
    let data;
    try {
      data = await response.json();
    } catch {
      data = { detail: `Server returned ${response.status} ${response.statusText}` };
    }

    if (!response.ok) {
      const message =
        (typeof data.detail === 'string' ? data.detail : null) ||
        data.message ||
        `Request failed (${response.status})`;
      throw new Error(message);
    }

    return data;
  } catch (err) {
    if (err instanceof Error) throw err;
    throw new Error('Network error — ensure the backend server is active at http://127.0.0.1:8000');
  }
}

const api = {
  // Health
  health: () => request('/health'),

  // Dashboard stats
  getDashboardStats: () => request('/dashboard/stats'),

  // Documents
  getDocuments: () => request('/documents'),
  getDocument: (id) => request(`/documents/${id}`),
  getPage: (id, pageNumber) => request(`/documents/${id}/pages/${pageNumber}`),
  uploadDocument: (formData) => request('/documents/upload', {
    method: 'POST',
    body: formData,
  }),
  deleteDocument: (id) => request(`/documents/${id}`, {
    method: 'DELETE',
  }),

  // Chats
  getChats: () => request('/chats'),
  getChat: (chatId) => request(`/chats/${chatId}`),
  createChat: (title, documentId) => request('/chats', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, document_id: documentId }),
  }),
  sendMessage: (chatId, content, documentId) => request(`/chats/${chatId}/messages`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content, document_id: documentId }),
  }),
  renameChat: (chatId, title) => request(`/chats/${chatId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  }),
  deleteChat: (chatId) => request(`/chats/${chatId}`, {
    method: 'DELETE',
  }),
  retrieveEvidence: (query, documentId, maxResults = 3) => request('/chats/retrieve', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, document_id: documentId, max_results: maxResults }),
  }),
};

window.api = api;
