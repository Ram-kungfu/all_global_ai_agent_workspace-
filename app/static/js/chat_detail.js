const SESSION_ID = window.SESSION_ID;

async function loadHistory() {
  const t = document.getElementById('chat-transcript');
  try {
    const msgs = await API.get(`/chat/history/${encodeURIComponent(SESSION_ID)}`);
    if (!msgs.length) {
      t.innerHTML = '<div class="empty">No messages in this session.</div>';
      return;
    }
    t.innerHTML = '';
    msgs.forEach(m => {
      const div = document.createElement('div');
      div.className = `msg ${m.role}`;
      div.innerHTML = `${escapeHtml(m.content)}<div class="msg-meta">${fmtDate(m.created_at)}</div>`;
      t.appendChild(div);
    });
    t.scrollTop = t.scrollHeight;
  } catch (err) {
    t.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

document.addEventListener('DOMContentLoaded', loadHistory);
