async function loadAgentsForSelect() {
  try {
    const agents = await API.get('/agents');
    const sel = document.getElementById('agent-select');
    (agents || []).forEach(a => {
      const opt = document.createElement('option');
      opt.value = a.id;
      opt.textContent = `${a.name} (${a.id})`;
      sel.appendChild(opt);
    });
  } catch (err) {
    toast('Agent load failed: ' + err.message, 'error');
  }
}

async function loadNumbers() {
  const el = document.getElementById('numbers-list');
  try {
    const list = await API.get('/phone-numbers');
    if (!list || !list.length) {
      el.innerHTML = '<div class="empty">No phone numbers mapped yet.</div>';
      return;
    }
    el.innerHTML = `
      <table>
        <thead><tr><th>Phone</th><th>Agent</th><th>Client</th><th>Added</th><th></th></tr></thead>
        <tbody>
          ${list.map(p => `
            <tr>
              <td class="mono">${escapeHtml(p.phone)}</td>
              <td><a href="/dashboard/agents/${escapeHtml(p.agent_id)}">${escapeHtml(p.agent_id)}</a></td>
              <td>${escapeHtml(p.client_name || '—')}</td>
              <td class="muted">${fmtDate(p.created_at)}</td>
              <td style="text-align:right">
                <button class="small danger" onclick="deleteNumber('${escapeHtml(p.phone)}')">Delete</button>
              </td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

document.getElementById('phone-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = {
    phone: (fd.get('phone') || '').trim(),
    agent_id: (fd.get('agent_id') || '').trim(),
    client_name: (fd.get('client_name') || '').trim(),
  };
  try {
    await API.post('/phone-numbers', payload);
    toast('✅ Mapping added', 'success');
    e.target.reset();
    loadNumbers();
  } catch (err) {
    toast('Add failed: ' + err.message, 'error');
  }
});

async function deleteNumber(phone) {
  if (!confirm(`Delete mapping for ${phone}?`)) return;
  try {
    await API.del(`/phone-numbers/${encodeURIComponent(phone)}`);
    toast('Deleted', 'success');
    loadNumbers();
  } catch (err) {
    toast('Delete failed: ' + err.message, 'error');
  }
}

document.addEventListener('DOMContentLoaded', async () => {
  await loadAgentsForSelect();
  loadNumbers();
});
