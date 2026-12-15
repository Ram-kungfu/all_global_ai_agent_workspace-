async function loadAgents() {
  const el = document.getElementById('agents-list');
  try {
    const agents = await API.get('/agents');
    if (!agents || !agents.length) {
      el.innerHTML = '<div class="empty">No agents yet. Click "➕ New Agent".</div>';
      return;
    }
    el.innerHTML = `
      <table>
        <thead><tr><th>ID</th><th>Name</th><th>Purpose</th><th>Languages</th><th>RAG</th><th>Active</th><th></th></tr></thead>
        <tbody>
          ${agents.map(a => `
            <tr>
              <td class="mono">${escapeHtml(a.id)}</td>
              <td><a href="/dashboard/agents/${escapeHtml(a.id)}"><b>${escapeHtml(a.name)}</b></a></td>
              <td class="muted">${escapeHtml(a.purpose || '—')}</td>
              <td class="muted">${escapeHtml((a.languages || []).join(', '))}</td>
              <td>${a.use_rag ? '<span class="badge green">On</span>' : '<span class="badge gray">Off</span>'}</td>
              <td>${a.active ? '<span class="badge green">Active</span>' : '<span class="badge gray">Inactive</span>'}</td>
              <td style="text-align:right">
                <a href="/dashboard/agents/${escapeHtml(a.id)}" class="btn small">Open</a>
                <button class="small danger" onclick="deleteAgent('${escapeHtml(a.id)}')">Delete</button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

function openCreateModal() {
  document.getElementById('modal').classList.remove('hidden');
  document.getElementById('agent-form').reset();
}

function closeModal() {
  document.getElementById('modal').classList.add('hidden');
}

document.getElementById('agent-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const langs = (fd.get('languages') || '').split(',').map(s => s.trim()).filter(Boolean);
  const rules = (fd.get('rules') || '').split('\n').map(s => s.trim()).filter(Boolean);
  const kw = (fd.get('escalation_keywords') || '').split(',').map(s => s.trim()).filter(Boolean);

  const payload = {
    id: fd.get('id').trim().toLowerCase(),
    name: fd.get('name').trim(),
    purpose: fd.get('purpose').trim(),
    system_prompt: fd.get('system_prompt').trim(),
    languages: langs.length ? langs : ['Hindi', 'English'],
    rules,
    escalation: kw.length ? { keywords: kw } : {},
    use_rag: fd.get('use_rag') === 'true',
    custom_llm_api_key: (fd.get('custom_llm_api_key') || '').trim(),
    custom_elevenlabs_key: (fd.get('custom_elevenlabs_key') || '').trim(),
  };

  try {
    await API.post('/agents', payload);
    toast('Agent created!', 'success');
    closeModal();
    loadAgents();
  } catch (err) {
    toast('Create failed: ' + err.message, 'error');
  }
});

async function deleteAgent(id) {
  if (!confirm(`Delete agent "${id}"? This will also delete its chats, records, and knowledge.`)) return;
  try {
    await API.del(`/agents/${id}`);
    toast('Deleted', 'success');
    loadAgents();
  } catch (err) {
    toast('Delete failed: ' + err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', loadAgents);
