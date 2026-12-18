/**
 * SALGUEIRO IMÓVEIS — FRONTEND DO CRM ADMINISTRATIVO (/admin) — FASE 4
 */
(function () {
  'use strict';

  const state = {
    user: null,
    dashboard: null,
    leads: [],
    sales: [],
    termsData: null,
    users: [],
    importPreview: null
  };

  const STAGES = [
    'Novo', 'Tentando contato', 'Atendido', 'Qualificado',
    'Visita agendada', 'Visita realizada', 'Proposta',
    'Vendido', 'Perdido', 'Sem resposta'
  ];

  const BRL = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });

  function esc(v) {
    return String(v ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtMoney(v) {
    return BRL.format(Number(v || 0));
  }

  function fmtDateTime(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
  }

  function fmtDate(dStr) {
    if (!dStr) return '—';
    const parts = String(dStr).slice(0, 10).split('-');
    return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : dStr;
  }

  function showBanner(message, isError = false) {
    const el = document.getElementById('adminGlobalBanner');
    if (!el) return;
    el.textContent = message;
    el.classList.toggle('is-error', isError);
    el.hidden = false;
    setTimeout(() => { el.hidden = true; }, 6000);
  }

  async function api(path, options = {}) {
    const opts = Object.assign({ headers: {} }, options);
    if (opts.body && typeof opts.body !== 'string') {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(path, opts);
    const data = await res.json().catch(() => ({ ok: false, error: 'Resposta inválida do servidor.' }));
    if (res.status === 401 && path !== '/api/admin/login') {
      showLoginView();
      throw new Error('Sessão expirada. Faça login novamente.');
    }
    if (!res.ok || data.ok === false) {
      const msg = data.error || (Array.isArray(data.errors) ? data.errors.join(' ') : 'Erro ao processar solicitação.');
      throw new Error(msg);
    }
    return data;
  }

  function showLoginView() {
    document.getElementById('adminLoginView').hidden = false;
    document.getElementById('adminAppView').hidden = true;
  }

  function showAppView(user) {
    state.user = user;
    document.getElementById('adminLoginView').hidden = true;
    document.getElementById('adminAppView').hidden = false;

    const roleLabel = user.role === 'proprietario' ? 'Proprietário' : 'Corretor';
    document.getElementById('adminUserBadge').textContent = `${user.name} · ${roleLabel}`;
    document.getElementById('tabBtnUsers').hidden = user.role !== 'proprietario';
    document.getElementById('ownerTermsConfigCard').hidden = user.role !== 'proprietario';
  }

  function switchTab(tabName) {
    document.querySelectorAll('.admin-tab').forEach((btn) => {
      btn.classList.toggle('active', btn.getAttribute('data-tab') === tabName);
    });
    document.querySelectorAll('.admin-panel').forEach((panel) => {
      panel.hidden = panel.getAttribute('data-panel') !== tabName;
    });

    if (tabName === 'dashboard') loadDashboard();
    if (tabName === 'leads') loadLeads();
    if (tabName === 'sales') loadSales();
    if (tabName === 'sync') loadSyncTab();
    if (tabName === 'alerts') loadDashboard();
    if (tabName === 'terms') loadTerms();
    if (tabName === 'users' && state.user?.role === 'proprietario') loadUsers();
  }

  function openModal(title, bodyHtml) {
    document.getElementById('adminModalTitle').textContent = title;
    document.getElementById('adminModalBody').innerHTML = bodyHtml;
    document.getElementById('adminModalBackdrop').hidden = false;
  }

  function closeModal() {
    document.getElementById('adminModalBackdrop').hidden = true;
    document.getElementById('adminModalBody').innerHTML = '';
  }

  /* ========================================================================
     DASHBOARD & ALERTAS
     ======================================================================== */
  async function loadDashboard() {
    try {
      const res = await api('/api/admin/dashboard');
      state.dashboard = res.dashboard;
      renderDashboard(res.dashboard);
    } catch (err) {
      showBanner(err.message, true);
    }
  }

  function renderFixedTermsStrip(dash) {
    const terms = dash.active_terms || {};
    const accepted = dash.terms_accepted_current_version;
    const accInfo = dash.latest_acceptance;
    const pct = Number(terms.commission_share_pct ?? 5).toFixed(2);
    const win = terms.attribution_window_days || 180;

    const statusHtml = accepted
      ? `<span style="color:#86efac;font-weight:800;">✓ Aceito (v${esc(terms.version)} em ${fmtDateTime(accInfo?.accepted_at)})</span>`
      : `<button type="button" class="abtn abtn-gold abtn-sm" id="btnStripAcceptTerms">Revisar e Aceitar Termos v${esc(terms.version)}</button>`;

    document.getElementById('fixedTermsStrip').innerHTML = `
      <div>
        <strong>Termos da Parceria (v${esc(terms.version)}):</strong>
        Participação de <strong>${pct}% sobre a comissão efetivamente recebida pelo corretor</strong> em vendas originadas pelo site dentro da janela de <strong>${win} dias</strong> (não é sobre o valor do imóvel).
      </div>
      <div>${statusHtml}</div>
    `;

    const acceptBtn = document.getElementById('btnStripAcceptTerms');
    if (acceptBtn) {
      acceptBtn.addEventListener('click', () => switchTab('terms'));
    }
  }

  function renderDashboard(dash) {
    renderFixedTermsStrip(dash);
    document.getElementById('transparencyNotice').textContent = dash.transparency_notice || '';

    const k = dash.kpis;
    const alertTotal = dash.alerts?.counts?.total || 0;
    ['topAlertCount', 'tabAlertCount'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) {
        el.textContent = String(alertTotal);
        el.classList.toggle('is-zero', alertTotal === 0);
      }
    });

    document.getElementById('dashboardKpis').innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Leads Hoje / 7d / 30d</div>
        <div class="kpi-value">${k.leads_today} / ${k.leads_7d} / ${k.leads_30d}</div>
        <div class="kpi-sub">Total no CRM: ${k.total_leads} (${k.site_leads} do site)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Formulários & Books</div>
        <div class="kpi-value">${k.forms_submitted} / ${k.book_downloads}</div>
        <div class="kpi-sub">Conversão Lead → Visita: ${k.rate_lead_to_visit}%</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Vendas do Site</div>
        <div class="kpi-value">${k.site_sales_count}</div>
        <div class="kpi-sub">Lead → Venda: ${k.rate_lead_to_sale}% · Valor: ${fmtMoney(k.total_sold_value)}</div>
      </div>
      <div class="kpi-card kpi-highlight">
        <div class="kpi-label">Participação Prevista (5% Com.)</div>
        <div class="kpi-value">${fmtMoney(k.share_expected)}</div>
        <div class="kpi-sub">Recebida: ${fmtMoney(k.share_received)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Leads Parados</div>
        <div class="kpi-value">${k.stalled_3d} / ${k.stalled_7d}</div>
        <div class="kpi-sub">Sem atualização há 3+ dias / 7+ dias</div>
      </div>
    `;

    // Alertas priorizados
    const alertItems = dash.alerts?.items || [];
    const renderAlertsList = (items, limit) => {
      const slice = limit ? items.slice(0, limit) : items;
      if (!slice.length) return '<p class="muted-text">Nenhum alerta pendente no momento.</p>';
      return slice.map((a) => `
        <div class="alert-item sev-${esc(a.severity)}">
          <div>
            <strong>${esc(a.title)}</strong>
            <p>${esc(a.detail)}</p>
          </div>
          <button type="button" class="abtn abtn-sm abtn-outline"
                  data-alert-tab="${esc(a.target_tab)}" data-alert-lead="${esc(a.lead_id)}">
            ${esc(a.action_label || 'Abrir')}
          </button>
        </div>
      `).join('');
    };

    document.getElementById('dashPriorityAlerts').innerHTML = renderAlertsList(alertItems, 6);
    document.getElementById('alertsFullList').innerHTML = renderAlertsList(alertItems, 0);

    const ch = dash.alerts?.channels || {};
    document.getElementById('alertChannelsInfo').innerHTML = `
      <p><strong>Central interna no Dashboard:</strong> <span style="color:#067647;font-weight:800;">Ativa</span></p>
      <p><strong>Webhook externo:</strong> ${ch.webhook_enabled ? '<span style="color:#067647;font-weight:800;">Ativo</span>' : '<span style="color:#64748b;">Desligado (configure <code>ALERT_WEBHOOK_URL</code> no Render)</span>'}</p>
      <p><strong>E-mail SMTP:</strong> ${ch.email_enabled ? '<span style="color:#067647;font-weight:800;">Ativo</span>' : '<span style="color:#64748b;">Desligado (configure <code>ALERT_EMAIL_ENABLED=true</code> e chaves SMTP no Render)</span>'}</p>
      <p class="muted-text" style="margin-top:12px;">Por privacidade (LGPD), alertas externos enviam apenas o código do lead, empreendimento, tipo do alerta e link para o /admin — sem telefone ou e-mail do cliente.</p>
    `;

    const maxFunnel = Math.max(1, ...dash.funnel.map((f) => f.count));
    document.getElementById('dashFunnel').innerHTML = dash.funnel.map((f) => `
      <div class="bar-row">
        <span>${esc(f.stage)}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.round((f.count / maxFunnel) * 100)}%"></div></div>
        <strong>${f.count}</strong>
      </div>
    `).join('');

    const renderRank = (rows) => {
      if (!rows.length) return '<p class="muted-text">Ainda sem dados.</p>';
      const maxVal = Math.max(1, ...rows.map((r) => r.count));
      return rows.slice(0, 8).map((r) => `
        <div class="bar-row">
          <span title="${esc(r.label)}">${esc(r.label.slice(0, 22))}</span>
          <div class="bar-track"><div class="bar-fill" style="width:${Math.round((r.count / maxVal) * 100)}%"></div></div>
          <strong>${r.count}</strong>
        </div>
      `).join('');
    };

    document.getElementById('dashByOrigin').innerHTML = renderRank(dash.by_origin || []);
    document.getElementById('dashByDev').innerHTML = renderRank(dash.by_development || []);
  }

  /* ========================================================================
     LEADS & PIPELINE
     ======================================================================== */
  async function loadLeads() {
    const form = document.getElementById('leadsFilterForm');
    const qs = new URLSearchParams();
    if (form) {
      new FormData(form).forEach((val, key) => {
        if (String(val).trim()) qs.set(key, String(val).trim());
      });
    }
    try {
      const res = await api(`/api/admin/leads?${qs.toString()}`);
      state.leads = res.leads || [];
      renderLeadsTable(state.leads);
    } catch (err) {
      showBanner(err.message, true);
    }
  }

  function renderLeadsTable(leads) {
    const tbody = document.getElementById('leadsTableBody');
    if (!leads.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="muted-text">Nenhum lead encontrado para os filtros aplicados.</td></tr>';
      return;
    }

    tbody.innerHTML = leads.map((l) => {
      const st = l.status || 'Novo';
      const stClass = st === 'Vendido' ? 'is-sold' : (st === 'Novo' ? 'is-new' : (st === 'Perdido' ? 'is-lost' : ''));
      const isSite = l.origem === 'site_salgueiro';
      const origLabel = isSite ? `Site (${l.utm_source || 'direto'})` : 'CRM empresa / sem origem';

      return `
        <tr>
          <td>
            <strong>${esc(l.lead_code)}</strong><br>
            <span class="muted-text">${fmtDateTime(l.created_at)}</span>
          </td>
          <td>
            <strong>${esc(l.nome)}</strong><br>
            <a href="https://wa.me/${esc(l.whatsapp_normalized)}" target="_blank" rel="noopener">${esc(l.whatsapp_display)}</a>
            ${l.email ? `<br><span class="muted-text">${esc(l.email)}</span>` : ''}
          </td>
          <td>
            <strong>${esc(l.empreendimento)}</strong><br>
            <span class="muted-text">${esc(l.objetivo || '')}</span>
          </td>
          <td>
            <span class="origin-tag ${isSite ? '' : 'is-crm'}">${esc(origLabel)}</span><br>
            <span class="muted-text">${esc(l.origin_code || '')}</span>
          </td>
          <td><span class="stage-badge ${stClass}">${esc(st)}</span></td>
          <td>
            ${l.proxima_acao ? esc(l.proxima_acao) : '<span class="muted-text">—</span>'}
            ${l.data_proxima_acao ? `<br><span class="muted-text">${fmtDateTime(l.data_proxima_acao)}</span>` : ''}
          </td>
          <td>
            <button type="button" class="abtn abtn-sm abtn-outline" data-open-lead="${esc(l.id)}">Abrir Ficha</button>
          </td>
        </tr>
      `;
    }).join('');
  }

  async function openLeadDetail(leadId) {
    try {
      const res = await api(`/api/admin/leads/${encodeURIComponent(leadId)}`);
      const l = res.lead;
      const history = res.history || [];

      const stageOptions = STAGES.map((s) => `<option value="${esc(s)}" ${s === l.status ? 'selected' : ''}>${esc(s)}</option>`).join('');
      const dtLocal = l.data_proxima_acao ? String(l.data_proxima_acao).slice(0, 16) : '';

      openModal(`Lead ${l.lead_code} · ${l.nome}`, `
        <div class="readonly-origin-box">
          <strong>Origem protegida (não pode ser apagada):</strong>
          Código <code>${esc(l.lead_code)}</code> · Origem: <strong>${esc(l.origem)}</strong> ·
          UTM: ${esc(l.utm_source || 'direto')} / ${esc(l.utm_medium || 'none')} ${l.utm_campaign ? `/ ${esc(l.utm_campaign)}` : ''} ·
          Botão: <code>${esc(l.origin_code || '—')}</code> ·
          Regra congelada: <strong>${Number(l.share_pct_at_creation ?? 5).toFixed(2)}% da comissão / ${l.attribution_window_days_at_creation || 180} dias (v${esc(l.terms_version_at_creation || '1.0')})</strong>
        </div>

        <form id="editLeadForm" class="admin-form two-col-form">
          <div class="af-field">
            <label>Etapa do Pipeline</label>
            <select name="status">${stageOptions}</select>
          </div>
          <div class="af-field">
            <label>Responsável</label>
            <input type="text" name="responsavel" value="${esc(l.responsavel || 'Leonardo Salgueiro')}">
          </div>
          <div class="af-field">
            <label>Próxima ação</label>
            <input type="text" name="proxima_acao" value="${esc(l.proxima_acao || '')}" placeholder="Ex.: Enviar simulação atualizada">
          </div>
          <div class="af-field">
            <label>Data da próxima ação</label>
            <input type="datetime-local" name="data_proxima_acao" value="${esc(dtLocal)}">
          </div>
          <div class="af-field">
            <label>ID no CRM da empresa (opcional)</label>
            <input type="text" name="external_crm_id" value="${esc(l.external_crm_id || '')}">
          </div>
          <div class="af-field">
            <label>Empreendimento</label>
            <input type="text" name="empreendimento" value="${esc(l.empreendimento || '')}">
          </div>
          <div class="af-field full-span">
            <label>Observações comerciais</label>
            <textarea name="observacoes" rows="3">${esc(l.observacoes || '')}</textarea>
          </div>
          <div class="af-field full-span" style="flex-direction:row;gap:10px;flex-wrap:wrap;">
            <button type="submit" class="abtn abtn-primary">Salvar Alterações</button>
            <button type="button" class="abtn abtn-gold" id="btnRegisterSaleFromLead">Registrar Venda deste Lead</button>
          </div>
        </form>

        <hr style="margin:20px 0;border:none;border-top:1px solid #dce3ec;">

        <form id="addInteractionForm" class="admin-form">
          <strong>Registrar Nova Interação</strong>
          <div class="two-col-form">
            <div class="af-field">
              <label>Tipo</label>
              <select name="tipo">
                <option value="whatsapp">WhatsApp</option>
                <option value="ligacao">Ligação</option>
                <option value="visita">Visita ao Showroom</option>
                <option value="proposta">Proposta</option>
                <option value="observacao">Observação</option>
              </select>
            </div>
            <div class="af-field">
              <label>Descrição</label>
              <input type="text" name="descricao" required placeholder="Resumo breve do atendimento...">
            </div>
          </div>
          <button type="submit" class="abtn abtn-outline abtn-sm" style="align-self:flex-start;">+ Adicionar ao Histórico</button>
        </form>

        <div style="margin-top:20px;">
          <strong>Histórico Imutável de Auditoria (${history.length})</strong>
          <div class="history-list">
            ${history.map((h) => `
              <div class="history-item">
                <div class="history-meta">${fmtDateTime(h.created_at)} · <strong>${esc(h.usuario)}</strong> · ${esc(h.tipo)} ${h.status_anterior !== h.novo_status && h.novo_status ? `(${esc(h.status_anterior || '—')} → ${esc(h.novo_status)})` : ''}</div>
                <div>${esc(h.descricao)}</div>
              </div>
            `).join('') || '<p class="muted-text">Sem histórico ainda.</p>'}
          </div>
        </div>
      `);

      document.getElementById('editLeadForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((val, key) => { body[key] = val; });
        if (body.data_proxima_acao) {
          body.data_proxima_acao = new Date(body.data_proxima_acao).toISOString();
        } else {
          body.data_proxima_acao = null;
        }
        try {
          await api(`/api/admin/leads/${encodeURIComponent(leadId)}`, { method: 'PATCH', body });
          showBanner('Lead atualizado e registrado em auditoria.');
          closeModal();
          loadLeads();
          loadDashboard();
        } catch (err) {
          showBanner(err.message, true);
        }
      });

      document.getElementById('addInteractionForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api(`/api/admin/leads/${encodeURIComponent(leadId)}/interactions`, {
            method: 'POST',
            body: { tipo: fd.get('tipo'), descricao: fd.get('descricao') }
          });
          openLeadDetail(leadId);
        } catch (err) {
          showBanner(err.message, true);
        }
      });

      document.getElementById('btnRegisterSaleFromLead').addEventListener('click', () => {
        openNewSaleModal(l);
      });
    } catch (err) {
      showBanner(err.message, true);
    }
  }

  function openNewLeadModal() {
    openModal('Cadastrar Novo Lead Manual', `
      <form id="createManualLeadForm" class="admin-form two-col-form">
        <div class="af-field"><label>Nome *</label><input type="text" name="nome" required></div>
        <div class="af-field"><label>WhatsApp com DDD *</label><input type="tel" name="whatsapp" required placeholder="(61) 99999-9999"></div>
        <div class="af-field"><label>E-mail (opcional)</label><input type="email" name="email"></div>
        <div class="af-field"><label>Empreendimento</label><input type="text" name="empreendimento" placeholder="Ex.: Parque dos Cedros"></div>
        <div class="af-field">
          <label>Origem</label>
          <select name="origem">
            <option value="site_salgueiro">Originado pelo site (Salgueiro Imóveis)</option>
            <option value="crm_empresa">CRM empresa / sem origem comprovada</option>
          </select>
        </div>
        <div class="af-field">
          <label>Etapa inicial</label>
          <select name="status">${STAGES.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join('')}</select>
        </div>
        <div class="af-field full-span"><label>Observações</label><textarea name="observacoes" rows="3"></textarea></div>
        <div class="af-field full-span"><button type="submit" class="abtn abtn-primary">Salvar Lead</button></div>
      </form>
    `);

    document.getElementById('createManualLeadForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const body = {};
      new FormData(e.target).forEach((v, k) => { body[k] = v; });
      try {
        await api('/api/admin/leads', { method: 'POST', body });
        showBanner('Lead criado com sucesso.');
        closeModal();
        loadLeads();
        loadDashboard();
      } catch (err) {
        showBanner(err.message, true);
      }
    });
  }

  /* ========================================================================
     VENDAS & CÁLCULO AUTOMÁTICO DE PARTICIPAÇÃO (5% SOBRE A COMISSÃO)
     ======================================================================== */
  async function loadSales() {
    try {
      const [salesRes, leadsRes] = await Promise.all([
        api('/api/admin/sales'),
        state.leads.length ? Promise.resolve({ leads: state.leads }) : api('/api/admin/leads')
      ]);
      state.sales = salesRes.sales || [];
      state.leads = leadsRes.leads || [];
      renderSalesList(state.sales);
    } catch (err) {
      showBanner(err.message, true);
    }
  }

  function renderSalesList(sales) {
    const container = document.getElementById('salesListContainer');
    if (!sales.length) {
      container.innerHTML = '<p class="muted-text">Nenhuma venda registrada ainda. Quando um lead fechar negócio, clique em "+ Registrar Venda".</p>';
      return;
    }

    const isOwner = state.user?.role === 'proprietario';
    container.innerHTML = sales.map((s) => `
      <div class="sale-card">
        <div class="card-head-row" style="margin-bottom:6px;">
          <div>
            <strong>${esc(s.empreendimento)} ${s.unidade ? `· Unidade ${esc(s.unidade)}` : ''}</strong>
            <span class="muted-text"> · Lead <code>${esc(s.lead_code)}</code> · Venda em ${fmtDate(s.sale_date)}</span>
          </div>
          <span class="stage-badge ${s.payment_status === 'pago' ? 'is-sold' : ''}">Pagamento: ${esc(s.payment_status)}</span>
        </div>

        <div class="sale-memory-grid">
          <div class="sale-memory-box"><span>Valor da Venda do Imóvel</span><strong>${fmtMoney(s.sale_value)}</strong></div>
          <div class="sale-memory-box"><span>Comissão do Corretor</span><strong>${fmtMoney(s.broker_commission_value)}</strong></div>
          <div class="sale-memory-box"><span>Percentual Aplicado</span><strong>${Number(s.share_pct_applied).toFixed(2)}% da comissão</strong></div>
          <div class="sale-memory-box"><span>Valor Devido (Participação)</span><strong>${fmtMoney(s.share_amount_due)}</strong></div>
          <div class="sale-memory-box"><span>Vencimento / Recebimento</span><strong>${fmtDate(s.payment_due_date)} / ${fmtDate(s.payment_received_date)}</strong></div>
          <div class="sale-memory-box"><span>Janela de Atribuição</span><strong>${s.within_attribution_window ? `Dentro (${s.attribution_window_days_applied}d)` : `Fora (${s.attribution_window_days_applied}d)`}</strong></div>
        </div>

        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;font-size:13px;">
          <button type="button" class="abtn abtn-sm abtn-outline" data-edit-sale="${esc(s.id)}">
            ${isOwner ? 'Atualizar Pagamento / Contestação' : 'Atualizar Pagamento'}
          </button>
          ${s.dispute_status && s.dispute_status !== 'nenhuma' ? `<span class="stage-badge is-lost">Contestação: ${esc(s.dispute_status)}</span>` : ''}
          ${s.notes ? `<span class="muted-text">Obs.: ${esc(s.notes)}</span>` : ''}
        </div>
      </div>
    `).join('');
  }

  function openNewSaleModal(preselectedLead = null) {
    const leadOpts = state.leads.map((l) => `
      <option value="${esc(l.id)}" data-pct="${esc(l.share_pct_at_creation ?? 5)}" data-dev="${esc(l.empreendimento)}"
              ${preselectedLead && preselectedLead.id === l.id ? 'selected' : ''}>
        ${esc(l.lead_code)} — ${esc(l.nome)} (${esc(l.empreendimento)})
      </option>
    `).join('');

    const today = new Date().toISOString().slice(0, 10);
    openModal('Registrar Venda & Calcular Participação (5% da Comissão)', `
      <form id="createSaleForm" class="admin-form two-col-form">
        <div class="af-field full-span">
          <label>Lead *</label>
          <select name="lead_id" id="saleLeadSelect" required>${leadOpts}</select>
        </div>
        <div class="af-field"><label>Empreendimento</label><input type="text" name="empreendimento" id="saleDevInput" value="${esc(preselectedLead?.empreendimento || '')}"></div>
        <div class="af-field"><label>Unidade (opcional)</label><input type="text" name="unidade" placeholder="Ex.: Apto 402"></div>
        <div class="af-field"><label>Data da Proposta</label><input type="date" name="proposal_date"></div>
        <div class="af-field"><label>Data da Venda *</label><input type="date" name="sale_date" value="${today}" required></div>
        <div class="af-field"><label>Valor Total da Venda (R$) *</label><input type="number" step="0.01" min="1" name="sale_value" required placeholder="Ex.: 2400000"></div>
        <div class="af-field"><label>Comissão Recebida pelo Corretor (R$) *</label><input type="number" step="0.01" min="0" name="broker_commission_value" id="saleCommInput" required placeholder="Ex.: 48000"></div>
        <div class="af-field full-span">
          <div id="salePreviewCalc" class="info-notice-box" style="margin:0;">
            Informe a comissão recebida pelo corretor para visualizar a memória de cálculo automática (5% sobre a comissão).
          </div>
        </div>
        <div class="af-field">
          <label>Status do pagamento da participação</label>
          <select name="payment_status">
            <option value="previsto">Previsto</option>
            <option value="pendente">Pendente</option>
            <option value="pago">Pago</option>
          </select>
        </div>
        <div class="af-field"><label>Data prevista de vencimento (opcional)</label><input type="date" name="payment_due_date"></div>
        <div class="af-field full-span"><label>Observações</label><textarea name="notes" rows="2"></textarea></div>
        <div class="af-field full-span"><button type="submit" class="abtn abtn-primary">Confirmar Venda e Salvar Memória de Cálculo</button></div>
      </form>
    `);

    const leadSel = document.getElementById('saleLeadSelect');
    const devInp = document.getElementById('saleDevInput');
    const commInp = document.getElementById('saleCommInput');
    const preview = document.getElementById('salePreviewCalc');

    const updatePreview = () => {
      const opt = leadSel.options[leadSel.selectedIndex];
      const pct = Number(opt?.getAttribute('data-pct') || 5);
      if (opt && !devInp.value) devInp.value = opt.getAttribute('data-dev') || '';
      const comm = Number(commInp.value || 0);
      const share = (comm * pct) / 100;
      preview.innerHTML = `<strong>Memória de cálculo prevista:</strong> Comissão ${fmtMoney(comm)} × ${pct.toFixed(2)}% = <strong>${fmtMoney(share)}</strong> (não incide sobre o valor total do imóvel).`;
    };
    leadSel.addEventListener('change', () => {
      const opt = leadSel.options[leadSel.selectedIndex];
      if (opt) devInp.value = opt.getAttribute('data-dev') || '';
      updatePreview();
    });
    commInp.addEventListener('input', updatePreview);
    updatePreview();

    document.getElementById('createSaleForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const body = {};
      new FormData(e.target).forEach((v, k) => { body[k] = v; });
      try {
        await api('/api/admin/sales', { method: 'POST', body });
        showBanner('Venda registrada e participação calculada automaticamente.');
        closeModal();
        loadSales();
        loadDashboard();
      } catch (err) {
        showBanner(err.message, true);
      }
    });
  }

  function openEditSaleModal(sale) {
    const isOwner = state.user?.role === 'proprietario';
    openModal(`Atualizar Venda · ${sale.lead_code}`, `
      <form id="editSaleForm" class="admin-form two-col-form">
        <div class="af-field">
          <label>Status de Pagamento</label>
          <select name="payment_status">
            ${['previsto', 'pendente', 'pago', 'contestado', 'nao_aplicavel'].map((st) => `<option value="${st}" ${sale.payment_status === st ? 'selected' : ''}>${st}</option>`).join('')}
          </select>
        </div>
        <div class="af-field"><label>Data Prevista</label><input type="date" name="payment_due_date" value="${esc((sale.payment_due_date || '').slice(0, 10))}"></div>
        <div class="af-field"><label>Data de Recebimento</label><input type="date" name="payment_received_date" value="${esc((sale.payment_received_date || '').slice(0, 10))}"></div>
        ${isOwner ? `
          <div class="af-field">
            <label>Contestação (Exclusivo Proprietário)</label>
            <select name="dispute_status">
              ${['nenhuma', 'aberta', 'resolvida'].map((d) => `<option value="${d}" ${sale.dispute_status === d ? 'selected' : ''}>${d}</option>`).join('')}
            </select>
          </div>
          <div class="af-field full-span"><label>Notas da Contestação</label><textarea name="dispute_notes" rows="2">${esc(sale.dispute_notes || '')}</textarea></div>
        ` : ''}
        <div class="af-field full-span"><label>Observações</label><textarea name="notes" rows="2">${esc(sale.notes || '')}</textarea></div>
        <div class="af-field full-span"><button type="submit" class="abtn abtn-primary">Salvar Atualização</button></div>
      </form>
    `);

    document.getElementById('editSaleForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const body = {};
      new FormData(e.target).forEach((v, k) => { body[k] = v; });
      try {
        await api(`/api/admin/sales/${encodeURIComponent(sale.id)}`, { method: 'PATCH', body });
        showBanner('Registro de venda atualizado.');
        closeModal();
        loadSales();
        loadDashboard();
      } catch (err) {
        showBanner(err.message, true);
      }
    });
  }

  /* ========================================================================
     TERMOS DA PARCERIA & USUÁRIOS
     ======================================================================== */
  async function loadTerms() {
    try {
      const res = await api('/api/admin/terms');
      state.termsData = res;
      const t = res.active_terms;
      const accepted = res.accepted_current_version;

      document.getElementById('termsOverviewCard').innerHTML = `
        <div class="card-head-row">
          <div>
            <h2>Termos da Parceria · Versão ${esc(t.version)}</h2>
            <p class="muted-text">Regra comercial clara entre Leonardo Lobato (Proprietário do site/CRM) e Leonardo Salgueiro (Corretor).</p>
          </div>
          ${accepted
            ? '<span class="stage-badge is-sold">✓ Versão Atual Aceita</span>'
            : '<button type="button" class="abtn abtn-gold" id="btnAcceptActiveTerms">Registrar Aceite desta Versão</button>'}
        </div>
        <p style="font-size:15px;line-height:1.65;">${esc(t.terms_summary)}</p>
        <div class="sale-memory-grid">
          <div class="sale-memory-box"><span>Participação sobre Comissão</span><strong>${Number(t.commission_share_pct).toFixed(2)}% (não sobre o imóvel)</strong></div>
          <div class="sale-memory-box"><span>Janela de Atribuição</span><strong>${t.attribution_window_days} dias</strong></div>
          <div class="sale-memory-box"><span>Prazo após Recebimento</span><strong>${t.payment_due_days} dias</strong></div>
          <div class="sale-memory-box"><span>Mensalidade / Manutenção</span><strong>${t.monthly_fee_enabled ? fmtMoney(t.monthly_fee_amount) : 'Desligada (R$ 0,00)'}</strong></div>
        </div>
      `;

      const accBtn = document.getElementById('btnAcceptActiveTerms');
      if (accBtn) {
        accBtn.addEventListener('click', async () => {
          try {
            await api('/api/admin/terms/accept', { method: 'POST', body: {} });
            showBanner('Aceite dos Termos da Parceria registrado com data/hora.');
            loadTerms();
            loadDashboard();
          } catch (err) {
            showBanner(err.message, true);
          }
        });
      }

      // Preenche formulário do proprietário
      if (state.user?.role === 'proprietario') {
        document.getElementById('cfgPct').value = t.commission_share_pct;
        document.getElementById('cfgWindow').value = t.attribution_window_days;
        document.getElementById('cfgDueDays').value = t.payment_due_days;
        document.getElementById('cfgMonthlyEnabled').value = String(Boolean(t.monthly_fee_enabled));
        document.getElementById('cfgMonthlyAmount').value = t.monthly_fee_amount || 0;
      }

      const accList = res.acceptances || [];
      document.getElementById('termsAcceptancesList').innerHTML = accList.length
        ? `<div class="history-list">${accList.map((a) => `
            <div class="history-item">
              <div class="history-meta">${fmtDateTime(a.accepted_at)} · Versão <strong>${esc(a.terms_version)}</strong></div>
              <div>Aceito por <strong>${esc(a.user_name)}</strong> (${esc(a.user_email)}) — ${Number(a.commission_share_pct).toFixed(2)}% da comissão · janela ${a.attribution_window_days} dias · prazo ${a.payment_due_days} dias.</div>
            </div>
          `).join('')}</div>`
        : '<p class="muted-text">Nenhum aceite registrado ainda.</p>';
    } catch (err) {
      showBanner(err.message, true);
    }
  }

  async function loadUsers() {
    try {
      const res = await api('/api/admin/users');
      state.users = res.users || [];
      document.getElementById('usersListContainer').innerHTML = state.users.map((u) => `
        <div class="history-item" style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
          <div>
            <strong>${esc(u.name)}</strong> (${esc(u.email)})<br>
            <span class="muted-text">Perfil: ${u.role === 'proprietario' ? 'Proprietário' : 'Corretor'} · Status: ${u.active ? 'Ativo' : 'Desativado'} · Último acesso: ${fmtDateTime(u.last_login_at)}</span>
          </div>
          <button type="button" class="abtn abtn-sm abtn-outline" data-toggle-user="${esc(u.id)}" data-active="${u.active ? '1' : '0'}">
            ${u.active ? 'Desativar' : 'Reativar'}
          </button>
        </div>
      `).join('') || '<p class="muted-text">Nenhum usuário cadastrado.</p>';
    } catch (err) {
      showBanner(err.message, true);
    }
  }

  /* ========================================================================
     FASE 5 — IMPORTAÇÃO CSV/XLSX & ATUALIZAÇÃO MANUAL RÁPIDA
     ======================================================================== */
  async function loadSyncTab() {
    try {
      const [dashRes, leadsRes] = await Promise.all([
        state.dashboard ? Promise.resolve({ dashboard: state.dashboard }) : api('/api/admin/dashboard'),
        api('/api/admin/leads')
      ]);
      state.dashboard = dashRes.dashboard;
      state.leads = leadsRes.leads || [];

      const lastSync = state.dashboard.last_sync;
      const box = document.getElementById('lastSyncStatusBox');
      if (lastSync) {
        const diffDays = Math.floor((Date.now() - new Date(lastSync.created_at).getTime()) / (86400000));
        box.innerHTML = `<strong>Última atualização / importação do CRM espelho:</strong> ${fmtDateTime(lastSync.created_at)} por <strong>${esc(lastSync.user_name)}</strong> (${esc(lastSync.summary)})${diffDays >= 7 ? ' — <span style="color:#b42318;font-weight:800;">Atenção: mais de 7 dias sem atualização!</span>' : ''}`;
      } else {
        box.innerHTML = '<strong>CRM espelho:</strong> nenhuma atualização ou importação registrada ainda.';
      }
      renderQuickUpdateList('');
    } catch (err) {
      showBanner(err.message, true);
    }
  }

  function renderQuickUpdateList(query) {
    const q = (query || '').trim().toLowerCase();
    const listEl = document.getElementById('quickUpdateList');
    if (!listEl) return;

    const matches = state.leads.filter((l) => {
      if (!q) return true;
      return `${l.nome} ${l.whatsapp_display} ${l.whatsapp_normalized} ${l.lead_code} ${l.empreendimento}`.toLowerCase().includes(q);
    }).slice(0, 8);

    if (!matches.length) {
      listEl.innerHTML = '<p class="muted-text">Nenhum lead encontrado.</p>';
      return;
    }

    listEl.innerHTML = matches.map((l) => `
      <div class="history-item" style="margin-bottom:10px;">
        <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
          <strong>${esc(l.nome)} <span class="muted-text">(${esc(l.lead_code)} · ${esc(l.whatsapp_display)})</span></strong>
          <span class="muted-text">${esc(l.empreendimento)}</span>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr auto;gap:8px;align-items:center;">
          <select class="quick-stage-sel" data-lead-id="${esc(l.id)}" style="padding:6px 8px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;">
            ${STAGES.map((s) => `<option value="${esc(s)}" ${s === l.status ? 'selected' : ''}>${esc(s)}</option>`).join('')}
          </select>
          <input type="text" class="quick-next-inp" data-lead-id="${esc(l.id)}" value="${esc(l.proxima_acao || '')}" placeholder="Próxima ação..." style="padding:6px 8px;border:1px solid #cbd5e1;border-radius:6px;font-size:13px;">
          <button type="button" class="abtn abtn-sm abtn-primary" data-quick-save="${esc(l.id)}">Salvar</button>
        </div>
      </div>
    `).join('');
  }

  function renderImportPreview(preview) {
    state.importPreview = preview;
    const area = document.getElementById('importPreviewArea');
    const reportArea = document.getElementById('importReportArea');
    if (reportArea) reportArea.hidden = true;

    const headerOpts = (selectedCol) => [
      '<option value="">— Ignorar / Não existe na planilha —</option>',
      ...preview.headers.map((h) => `<option value="${esc(h)}" ${h === selectedCol ? 'selected' : ''}>${esc(h)}</option>`)
    ].join('');

    const mappingFieldsHtml = preview.target_fields.map((tf) => `
      <div class="af-field">
        <label>${esc(tf.label)}</label>
        <select data-map-target="${esc(tf.key)}">
          ${headerOpts(preview.suggested_mapping[tf.key] || '')}
        </select>
      </div>
    `).join('');

    const sampleCols = preview.headers.slice(0, 6);
    const sampleRowsHtml = preview.preview_rows.slice(0, 5).map((r) => `
      <tr>${sampleCols.map((c) => `<td>${esc(r[c] || '')}</td>`).join('')}</tr>
    `).join('');

    const dry = preview.dry_run_summary || {};
    area.innerHTML = `
      <div class="info-notice-box">
        <strong>Arquivo analisado:</strong> ${esc(preview.filename)} (${preview.total_rows} linhas) ·
        Prévia com mapeamento sugerido: <strong>${dry.novos || 0} novos</strong>,
        <strong>${dry.atualizados || 0} atualizados</strong> (${dry.atualizados_do_site || 0} do site),
        <strong>${dry.duplicados || 0} duplicados</strong>,
        <strong>${dry.conflitos || 0} conflitos</strong>,
        <strong>${dry.erros || 0} erros</strong>.
      </div>
      <h3 style="margin:12px 0 10px;font-size:16px;color:#162438;">2. Confirme ou ajuste o mapeamento das colunas</h3>
      <div class="two-col-form" id="importMappingGrid">${mappingFieldsHtml}</div>

      <h3 style="margin:18px 0 8px;font-size:15px;color:#162438;">Pré-visualização das primeiras linhas</h3>
      <div class="table-wrap">
        <table class="admin-table">
          <thead><tr>${sampleCols.map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead>
          <tbody>${sampleRowsHtml}</tbody>
        </table>
      </div>

      <div style="margin-top:16px;display:flex;gap:10px;flex-wrap:wrap;">
        <button type="button" class="abtn abtn-primary" id="btnConfirmImportCommit">3. Confirmar Importação no CRM</button>
        <button type="button" class="abtn abtn-outline" id="btnCancelImport">Cancelar</button>
      </div>
    `;
    area.hidden = false;

    document.getElementById('btnCancelImport').addEventListener('click', () => {
      area.hidden = true;
      state.importPreview = null;
    });

    document.getElementById('btnConfirmImportCommit').addEventListener('click', async () => {
      const mapping = {};
      area.querySelectorAll('[data-map-target]').forEach((sel) => {
        mapping[sel.getAttribute('data-map-target')] = sel.value;
      });
      try {
        const res = await api('/api/admin/import/commit', {
          method: 'POST',
          body: {
            action_type: preview.action_type,
            mapping,
            rows: preview.all_rows
          }
        });
        area.hidden = true;
        renderImportReport(res.report);
        showBanner('Importação concluída com sucesso.');
        loadSyncTab();
        loadDashboard();
      } catch (err) {
        showBanner(err.message, true);
      }
    });
  }

  function renderImportReport(rep) {
    const area = document.getElementById('importReportArea');
    const detailBlock = (title, list) => {
      if (!list || !list.length) return '';
      return `<div style="margin-top:12px;"><strong>${title} (${list.length}):</strong><ul style="margin:6px 0 0;padding-left:18px;font-size:13px;">${list.map((i) => `<li>Linha ${i.line}${i.nome ? ` (${esc(i.nome)})` : ''}: ${esc(i.reason)}</li>`).join('')}</ul></div>`;
    };
    area.innerHTML = `
      <div class="sale-card">
        <h3 style="margin:0 0 10px;color:#162438;">Relatório da Importação</h3>
        <div class="sale-memory-grid">
          <div class="sale-memory-box"><span>Novos (CRM empresa)</span><strong>${rep.novos}</strong></div>
          <div class="sale-memory-box"><span>Atualizados (Reconciliados)</span><strong>${rep.atualizados} (${rep.atualizados_do_site} do site)</strong></div>
          <div class="sale-memory-box"><span>Duplicados ignorados</span><strong>${rep.duplicados}</strong></div>
          <div class="sale-memory-box"><span>Conflitos para revisão</span><strong>${rep.conflitos}</strong></div>
          <div class="sale-memory-box"><span>Linhas com erro</span><strong>${rep.erros}</strong></div>
        </div>
        ${detailBlock('Conflitos encontrados', rep.conflict_details)}
        ${detailBlock('Duplicados ignorados', rep.duplicate_details)}
        ${detailBlock('Linhas com erro', rep.error_details)}
      </div>
    `;
    area.hidden = false;
  }

  /* ========================================================================
     EVENTOS GERAIS & INICIALIZAÇÃO
     ======================================================================== */
  document.addEventListener('DOMContentLoaded', async () => {
    document.getElementById('adminLoginForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('adminLoginError');
      errBox.hidden = true;
      const fd = new FormData(e.target);
      try {
        const res = await api('/api/admin/login', {
          method: 'POST',
          body: { email: fd.get('email'), password: fd.get('password') }
        });
        showAppView(res.user);
        switchTab('dashboard');
      } catch (err) {
        errBox.textContent = err.message;
        errBox.hidden = false;
      }
    });

    document.getElementById('btnLogout').addEventListener('click', async () => {
      await fetch('/api/admin/logout', { method: 'POST' }).catch(() => {});
      state.user = null;
      showLoginView();
    });

    document.getElementById('btnTopAlerts').addEventListener('click', () => switchTab('alerts'));
    document.getElementById('btnNewLead').addEventListener('click', openNewLeadModal);
    document.getElementById('btnOpenNewSale').addEventListener('click', () => openNewSaleModal());
    document.getElementById('adminModalClose').addEventListener('click', closeModal);
    document.getElementById('adminModalBackdrop').addEventListener('click', (e) => {
      if (e.target.id === 'adminModalBackdrop') closeModal();
    });

    document.querySelectorAll('.admin-tab').forEach((btn) => {
      btn.addEventListener('click', () => switchTab(btn.getAttribute('data-tab')));
    });

    document.getElementById('leadsFilterForm').addEventListener('submit', (e) => {
      e.preventDefault();
      loadLeads();
    });

    document.getElementById('btnResetLeadFilters').addEventListener('click', () => {
      document.getElementById('leadsFilterForm').reset();
      loadLeads();
    });

    document.getElementById('ownerTermsForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      try {
        await api('/api/admin/terms/config', {
          method: 'POST',
          body: {
            commission_share_pct: Number(fd.get('commission_share_pct')),
            attribution_window_days: Number(fd.get('attribution_window_days')),
            payment_due_days: Number(fd.get('payment_due_days')),
            monthly_fee_enabled: fd.get('monthly_fee_enabled') === 'true',
            monthly_fee_amount: Number(fd.get('monthly_fee_amount') || 0)
          }
        });
        showBanner('Nova versão dos Termos publicada (válida para novos leads após aceite).');
        loadTerms();
        loadDashboard();
      } catch (err) {
        showBanner(err.message, true);
      }
    });

    document.getElementById('createUserForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const body = {};
      new FormData(e.target).forEach((v, k) => { body[k] = v; });
      try {
        await api('/api/admin/users', { method: 'POST', body });
        showBanner('Usuário criado com sucesso.');
        e.target.reset();
        loadUsers();
      } catch (err) {
        showBanner(err.message, true);
      }
    });

    const quickSearch = document.getElementById('quickUpdateSearch');
    if (quickSearch) {
      quickSearch.addEventListener('input', () => renderQuickUpdateList(quickSearch.value));
    }

    const importForm = document.getElementById('importUploadForm');
    if (importForm) {
      importForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fileInp = document.getElementById('importFileInput');
        if (!fileInp || !fileInp.files.length) {
          showBanner('Selecione um arquivo .csv ou .xlsx.', true);
          return;
        }
        const fd = new FormData();
        fd.append('file', fileInp.files[0]);
        try {
          const res = await fetch('/api/admin/import/preview', { method: 'POST', body: fd });
          const data = await res.json();
          if (!res.ok || data.ok === false) {
            throw new Error(data.error || 'Erro ao analisar planilha.');
          }
          renderImportPreview(data);
        } catch (err) {
          showBanner(err.message, true);
        }
      });
    }

    document.addEventListener('click', async (e) => {
      const jump = e.target.closest('[data-jump-tab]');
      if (jump) { switchTab(jump.getAttribute('data-jump-tab')); return; }

      const alertBtn = e.target.closest('[data-alert-tab]');
      if (alertBtn) {
        const lid = alertBtn.getAttribute('data-alert-lead');
        const tab = alertBtn.getAttribute('data-alert-tab') || 'leads';
        switchTab(tab);
        if (lid) openLeadDetail(lid);
        return;
      }

      const openLeadBtn = e.target.closest('[data-open-lead]');
      if (openLeadBtn) { openLeadDetail(openLeadBtn.getAttribute('data-open-lead')); return; }

      const editSaleBtn = e.target.closest('[data-edit-sale]');
      if (editSaleBtn) {
        const sale = state.sales.find((s) => String(s.id) === editSaleBtn.getAttribute('data-edit-sale'));
        if (sale) openEditSaleModal(sale);
        return;
      }

      const toggleUserBtn = e.target.closest('[data-toggle-user]');
      if (toggleUserBtn) {
        const uid = toggleUserBtn.getAttribute('data-toggle-user');
        const nextActive = toggleUserBtn.getAttribute('data-active') !== '1';
        try {
          await api(`/api/admin/users/${encodeURIComponent(uid)}`, { method: 'PATCH', body: { active: nextActive } });
          loadUsers();
        } catch (err) {
          showBanner(err.message, true);
        }
        return;
      }

      const quickSaveBtn = e.target.closest('[data-quick-save]');
      if (quickSaveBtn) {
        const lid = quickSaveBtn.getAttribute('data-quick-save');
        const stageSel = document.querySelector(`.quick-stage-sel[data-lead-id="${lid}"]`);
        const nextInp = document.querySelector(`.quick-next-inp[data-lead-id="${lid}"]`);
        try {
          await api(`/api/admin/leads/${encodeURIComponent(lid)}`, {
            method: 'PATCH',
            body: {
              status: stageSel ? stageSel.value : undefined,
              proxima_acao: nextInp ? nextInp.value : ''
            }
          });
          showBanner('Lead atualizado rapidamente.');
          loadSyncTab();
        } catch (err) {
          showBanner(err.message, true);
        }
      }
    });

    // Verifica sessão existente
    try {
      const res = await api('/api/admin/me');
      showAppView(res.user);
      switchTab('dashboard');
    } catch (_) {
      showLoginView();
    }
  });
})();
