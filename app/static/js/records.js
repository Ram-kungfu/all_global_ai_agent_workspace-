async function loadAgentFilter() {
  try {
    const agents = await API.get('/agents');
    const sel = document.getElementById('agent-filter');
    agents.forEach(a => {
      const opt = document.createElement('option');
      opt.value = a.id;
      opt.textContent = a.name;
      sel.appendChild(opt);
    });
  } catch {}
}

async function loadRecords() {
  const el = document.getElementById('records-list');
  const agentId = document.getElementById('agent-filter').value;
  const qs = agentId ? `?agent_id=${encodeURIComponent(agentId)}` : '';
  try {
    const records = await API.get('/records' + qs);
    if (!records.length) {
      el.innerHTML = '<div class="empty">No records yet.</div>';
      return;
    }
    el.innerHTML = `
      <table>
        <thead><tr><th>#</th><th>Name</th><th>Phone</th><th>Address</th><th>Summary</th><th>Agent</th><th>Status</th><th>Slots</th><th>Time</th></tr></thead>
        <tbody>
          ${records.map(r => `
            <tr>
              <td class="mono">${r.id}</td>
              <td><b>${escapeHtml(r.caller_name || '—')}</b></td>
              <td>${escapeHtml(r.phone || '—')}</td>
              <td class="muted">${escapeHtml(truncate(r.address, 40) || '—')}</td>
              <td class="muted">${escapeHtml(truncate(r.summary, 60) || '—')}</td>
              <td><a href="/dashboard/agents/${escapeHtml(r.agent_id)}">${escapeHtml(r.agent_id)}</a></td>
              <td>${r.needs_human
                ? '<span class="badge red">Escalated</span>'
                : '<span class="badge green">Auto</span>'}</td>
              <td><button class="small" onclick='showSlots(${r.id}, ${JSON.stringify(JSON.stringify(r.slots_json || {}))})'>View</button></td>
              <td class="muted">${fmtDate(r.created_at)}</td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

function showSlots(id, slotsJsonStr) {
  let slots = {};
  try { slots = JSON.parse(slotsJsonStr); } catch {}
  alert(`Record #${id}\n\n` + JSON.stringify(slots, null, 2));
}

document.addEventListener('DOMContentLoaded', async () => {
  await loadAgentFilter();
  loadRecords();
});
