const AGENT_ID = window.AGENT_ID;
let chatSessionId = null;

function updateActiveUI(isActive) {
  const badge = document.getElementById('active-status-badge');
  const btn = document.getElementById('active-toggle-btn');
  if (!badge || !btn) return;

  if (isActive) {
    badge.className = 'badge green';
    badge.textContent = '✅ Active';
    btn.textContent = '⏸️ Turn OFF';
    btn.className = 'danger';
  } else {
    badge.className = 'badge gray';
    badge.textContent = '⛔ Inactive';
    btn.textContent = '▶️ Turn ON';
    btn.className = 'primary';
  }
}

async function toggleActive() {
  const btn = document.getElementById('active-toggle-btn');
  if (!btn) return;

  const currentIsActive = btn.textContent.includes('Turn OFF');
  const newState = !currentIsActive;

  const confirmMsg = newState
    ? `Agent "${AGENT_ID}" को चालू करें?`
    : `Agent "${AGENT_ID}" को बंद करें?\n\nग्राहक अब से कोई जवाब नहीं पाएंगे (जब तक आप इसे दोबारा चालू न करें)।`;

  if (!confirm(confirmMsg)) return;

  try {
    await API.patch(`/agents/${AGENT_ID}`, { active: newState });
    toast(newState ? '✅ Agent ON' : '⛔ Agent OFF', 'success');
    updateActiveUI(newState);
  } catch (err) {
    toast('Toggle failed: ' + err.message, 'error');
  }
}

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
        <tr><th>Active</th><td>${a.active ? '<span class="badge green">Active</span>' : '<span class="badge gray">Inactive</span>'}</td></tr>
        <tr><th>System Prompt</th><td><pre class="code">${escapeHtml(a.system_prompt)}</pre></td></tr>
        <tr><th>Rules</th><td>${(a.rules || []).length ? '<ul>' + a.rules.map(r => `<li>${escapeHtml(r)}</li>`).join('') + '</ul>' : '—'}</td></tr>
        <tr><th>Escalation</th><td><pre class="code">${escapeHtml(JSON.stringify(a.escalation || {}, null, 2))}</pre></td></tr>
        <tr><th>Custom Slots</th><td><pre class="code">${escapeHtml(JSON.stringify(a.custom_slots || {}, null, 2))}</pre></td></tr>
        <tr><th>Custom LLM Key</th><td>${a.custom_llm_api_key ? '<span class="badge green">Set</span>' : '<span class="badge gray">Not set</span>'}</td></tr>
        <tr><th>Custom ElevenLabs Key</th><td>${a.custom_elevenlabs_key ? '<span class="badge green">Set</span>' : '<span class="badge gray">Not set</span>'}</td></tr>
        <tr><th>IVR Digit</th><td>${a.ivr_digit ? `<span class="badge green">${escapeHtml(a.ivr_digit)}</span>` : '<span class="badge gray">Not set</span>'}</td></tr>
        <tr><th>Created</th><td class="muted">${fmtDate(a.created_at)}</td></tr>
      </table>`;

    // Pre-fill keys form
    document.querySelector('[name="custom_llm_api_key"]').value = a.custom_llm_api_key || '';
    document.querySelector('[name="custom_elevenlabs_key"]').value = a.custom_elevenlabs_key || '';

    // Pre-fill IVR digit
    const ivrInput = document.getElementById('ivr-digit-input');
    if (ivrInput) ivrInput.value = a.ivr_digit || '';

    // Update active toggle UI
    updateActiveUI(!!a.active);
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

// Save custom keys
document.getElementById('keys-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  try {
    await API.patch(`/agents/${AGENT_ID}`, {
      custom_llm_api_key: (fd.get('custom_llm_api_key') || '').trim(),
      custom_elevenlabs_key: (fd.get('custom_elevenlabs_key') || '').trim(),
    });
    toast('✅ Keys saved', 'success');
    loadAgent();
  } catch (err) {
    toast('Save failed: ' + err.message, 'error');
  }
});

// Save IVR digit
async function saveIvrDigit() {
  const val = (document.getElementById('ivr-digit-input').value || '').trim();
  if (val && !/^[1-9]$/.test(val)) {
    toast('IVR digit must be a single digit 1-9', 'error');
    return;
  }
  try {
    await API.patch(`/agents/${AGENT_ID}`, { ivr_digit: val });
    toast('✅ IVR digit saved', 'success');
    loadAgent();
  } catch (err) {
    toast('Save failed: ' + err.message, 'error');
  }
}

async function loadAgentDocs() {
  const el = document.getElementById('agent-docs');
  try {
    const docs = await API.get(`/documents?agent_id=${encodeURIComponent(AGENT_ID)}`);
    if (!docs || !docs.length) {
      el.innerHTML = '<div class="empty">No documents uploaded yet.</div>';
      return;
    }
    el.innerHTML = `
      <table>
        <thead><tr><th>File</th><th>Type</th><th>Chunks</th><th>Status</th><th>Time</th><th></th></tr></thead>
        <tbody>
          ${docs.map(d => `
            <tr>
              <td><b>${escapeHtml(d.filename)}</b></td>
              <td><span class="badge blue">${escapeHtml(d.file_type.toUpperCase())}</span></td>
              <td>${d.chunk_count}</td>
              <td>${d.status === 'ready'
                ? '<span class="badge green">Ready</span>'
                : d.status === 'error'
                  ? `<span class="badge red" title="${escapeHtml(d.error)}">Error</span>`
                  : '<span class="badge yellow">Processing</span>'}</td>
              <td class="muted">${fmtDate(d.created_at)}</td>
              <td style="text-align:right"><button class="small danger" onclick="deleteDoc(${d.id})">Delete</button></td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

document.getElementById('doc-upload-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const form = e.target;
  const btn = document.getElementById('doc-upload-btn');
  const status = document.getElementById('doc-upload-status');

  const fd = new FormData(form);
  fd.append('agent_id', AGENT_ID);

  btn.disabled = true;
  status.textContent = 'Uploading & processing…';
  try {
    const res = await fetch('/documents', { method: 'POST', body: fd });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    const doc = await res.json();
    toast(`✅ ${doc.filename}: ${doc.chunk_count} chunks`, 'success');
    form.reset();
    loadAgentDocs();
  } catch (err) {
    toast('Upload failed: ' + err.message, 'error');
  } finally {
    btn.disabled = false;
    status.textContent = '';
  }
});

async function deleteDoc(id) {
  if (!confirm('Delete this document and its chunks?')) return;
  try {
    await API.del(`/documents/${id}`);
    toast('Deleted', 'success');
    loadAgentDocs();
  } catch (err) {
    toast('Delete failed: ' + err.message, 'error');
  }
}

async function loadKnowledge() {
  const el = document.getElementById('knowledge-list');
  try {
    const list = await API.get(`/knowledge?agent_id=${encodeURIComponent(AGENT_ID)}`);
    if (!list || !list.length) {
      el.innerHTML = '<div class="empty">No manual knowledge yet.</div>';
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
    if (res.needs_human) toast('🚨 Escalation triggered — webhook sent', 'info');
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
  loadAgentDocs();
  loadKnowledge();
});
