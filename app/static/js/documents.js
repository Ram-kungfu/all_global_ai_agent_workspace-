async function loadAgentOptions() {
  try {
    const agents = await API.get('/agents');
    const filter = document.getElementById('agent-filter');
    const upload = document.getElementById('upload-agent');
    agents.forEach(a => {
      const opt = document.createElement('option');
      opt.value = a.id;
      opt.textContent = `${a.name} (${a.id})`;
      filter.appendChild(opt);
      upload.appendChild(opt.cloneNode(true));
    });
  } catch (err) {
    toast('Failed to load agents: ' + err.message, 'error');
  }
}

async function loadDocuments() {
  const el = document.getElementById('docs-list');
  const agentId = document.getElementById('agent-filter').value;
  const qs = agentId ? `?agent_id=${encodeURIComponent(agentId)}` : '';
  try {
    const docs = await API.get('/documents' + qs);
    if (!docs.length) {
      el.innerHTML = '<div class="empty">No documents yet. Upload a PDF/DOCX/TXT above.</div>';
      return;
    }
    el.innerHTML = `
      <table>
        <thead><tr>
          <th>#</th><th>File</th><th>Type</th><th>Size</th>
          <th>Chunks</th><th>Chars</th><th>Agent</th>
          <th>Status</th><th>Time</th><th></th>
        </tr></thead>
        <tbody>
          ${docs.map(d => `
            <tr>
              <td class="mono">${d.id}</td>
              <td><b>${escapeHtml(d.filename)}</b></td>
              <td><span class="badge blue">${escapeHtml(d.file_type.toUpperCase())}</span></td>
              <td class="muted">${(d.file_size/1024).toFixed(1)} KB</td>
              <td>${d.chunk_count}</td>
              <td class="muted">${d.char_count.toLocaleString()}</td>
              <td><a href="/dashboard/agents/${escapeHtml(d.agent_id)}">${escapeHtml(d.agent_id)}</a></td>
              <td>${statusBadge(d)}</td>
              <td class="muted">${fmtDate(d.created_at)}</td>
              <td style="text-align:right">
                <button class="small danger" onclick="deleteDoc(${d.id})">Delete</button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

function statusBadge(d) {
  if (d.status === 'ready') return '<span class="badge green">Ready</span>';
  if (d.status === 'error') return `<span class="badge red" title="${escapeHtml(d.error)}">Error</span>`;
  return '<span class="badge yellow">Processing</span>';
}

document.getElementById('upload-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const form = e.target;
  const btn = document.getElementById('upload-btn');
  const status = document.getElementById('upload-status');

  const fd = new FormData(form);
  if (!fd.get('agent_id')) {
    toast('Select an agent first', 'error');
    return;
  }
  if (!fd.get('file') || !fd.get('file').name) {
    toast('Select a file', 'error');
    return;
  }

  btn.disabled = true;
  status.textContent = 'Uploading & processing…';
  try {
    const res = await fetch('/documents', { method: 'POST', body: fd });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    const doc = await res.json();
    toast(`✅ ${doc.filename}: ${doc.chunk_count} chunks ready`, 'success');
    form.reset();
    loadDocuments();
  } catch (err) {
    toast('Upload failed: ' + err.message, 'error');
  } finally {
    btn.disabled = false;
    status.textContent = '';
  }
});

async function deleteDoc(id) {
  if (!confirm('Delete this document and all its chunks from knowledge base?')) return;
  try {
    await API.del(`/documents/${id}`);
    toast('Deleted', 'success');
    loadDocuments();
  } catch (err) {
    toast('Delete failed: ' + err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', async () => {
  await loadAgentOptions();
  loadDocuments();
});
