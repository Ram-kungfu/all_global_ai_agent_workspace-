const AGENT_ID = window.AGENT_ID;
let chatSessionId = null;

async function loadAgent() {
  const el = document.getElementById('agent-info');
  try {
    const a = await API.get(`/agents/${AGENT_ID}`);
    document.getElementById('agent-title').textContent = a.name;
    document.title = `${a.name} — Master Workspace`;
    el.innerHTML = `
      <table>
        <tr><th style="width:200px">ID</th><td class="mono">${escapeHtml(a.id)}</td></tr>
        <tr><th>Name</th><td>${escapeHtml(a.name)}</td></tr>
        <tr><th>Purpose</th><td>${escapeHtml(a.purpose || '—')}</td></tr>
        <tr><th>Languages</th><td>${escapeHtml((a.languages || []).join(', '))}</td></tr>
        <tr><th>Use RAG</th><td>${a.use_rag ? 'Yes' : 'No'}</td></tr>
        <tr><th>Active</th><td>${a.active ? 'Yes' : 'No'}</td></tr>
        <tr><th>System Prompt</th><td><pre class="code">${escapeHtml(a.system_prompt)}</pre></td></tr>
        <tr><th>Rules</th><td>${(a.rules || []).length ? '<ul>' + a.rules.map(r => `<li>${escapeHtml(r)}</li>`).join('') + '</ul>' : '—'}</td></tr>
        <tr><th>Escalation</th><td><pre class="code">${escapeHtml(JSON.stringify(a.escalation || {}, null, 2))}</pre></td></tr>
        <tr><th>Custom Slots</th><td><pre class="code">${escapeHtml(JSON.stringify(a.custom_slots || {}, null, 2))}</pre></td></tr>
        <tr><th>Created</th><td class="muted">${fmtDate(a.created_at)}</td></tr>
      </table>`;
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

async function loadKnowledge() {
  const el = document.getElementById('knowledge-list');
  try {
    const list = await API.get(`/knowledge?agent_id=${encodeURIComponent(AGENT_ID)}`);
    if (!list.length) {
      el.innerHTML = '<div class="empty">No knowledge entries yet.</div>';
      return;
    }
    el.innerHTML = `
      <table>
        <thead><tr><th>Title</th><th>Content</th><th>Tags</th><th></th></tr></thead>
        <tbody>
          ${list.map(k => `
            <tr>
              <td><b>${escapeHtml(k.title || '(untitled)')}</b></td>
              <td class="muted">${escapeHtml(truncate(k.content, 120))}</td>
              <td class="muted">${escapeHtml((k.tags || []).join(', ') || '—')}</td>
              <td style="text-align:right"><button class="small danger" onclick="deleteKnowledge(${k.id})">Delete</button></td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

document.getElementById('knowledge-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const tags = (fd.get('tags') || '').split(',').map(s => s.trim()).filter(Boolean);
  try {
    await API.post('/knowledge', {
      agent_id: AGENT_ID,
      title: fd.get('title').trim(),
      content: fd.get('content').trim(),
      tags,
    });
    toast('Knowledge added', 'success');
    e.target.reset();
    loadKnowledge();
  } catch (err) {
    toast('Add failed: ' + err.message, 'error');
  }
});

async function deleteKnowledge(id) {
  if (!confirm('Delete this knowledge entry?')) return;
  try {
    await API.del(`/knowledge/${id}`);
    toast('Deleted', 'success');
    loadKnowledge();
  } catch (err) {
    toast('Delete failed: ' + err.message, 'error');
  }
}

document.getElementById('chat-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const input = e.target.message;
  const text = input.value.trim();
  if (!text) return;
  input.value = '';

  const t = document.getElementById('chat-transcript');
  appendMsg(t, 'user', text);

  try {
    const res = await API.post('/chat', {
      agent_id: AGENT_ID,
      session_id: chatSessionId,
      message: text,
    });
    chatSessionId = res.session_id;
    appendMsg(t, 'assistant', res.reply);
    if (res.needs_human) {
      toast('🚨 Escalation triggered — webhook sent', 'info');
    }
  } catch (err) {
    appendMsg(t, 'assistant', '[error] ' + err.message);
  }
});

function appendMsg(container, role, text) {
  if (container.querySelector('.empty')) container.innerHTML = '';
  const div = document.createElement('div');
  div.className = `msg ${role}`;
  div.innerHTML = `${escapeHtml(text)}<div class="msg-meta">${fmtDate(new Date().toISOString())}</div>`;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

async function deleteThis() {
  if (!confirm(`Delete agent "${AGENT_ID}"? This is irreversible.`)) return;
  try {
    await API.del(`/agents/${AGENT_ID}`);
    toast('Deleted', 'success');
    setTimeout(() => location.href = '/dashboard/agents', 600);
  } catch (err) {
    toast('Delete failed: ' + err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadAgent();
  loadKnowledge();
});
