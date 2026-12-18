/**
 * SALGUEIRO IMÓVEIS — CAPTURA DE LEADS & LIBERAÇÃO DE BOOKS (FASE 2)
 * - Máscara e validação de WhatsApp brasileiro
 * - Proteção honeypot + tratamento de rate-limit e fallback seguro para WhatsApp
 * - Nunca salva leads em localStorage e nunca registra dados pessoais no console
 * - Libera download de Book PDF somente após envio do formulário
 */
(function () {
  'use strict';

  const DEVELOPMENT_GROUPS = [
    {
      label: 'Setor Noroeste',
      region: 'Noroeste',
      items: [
        'Parque dos Cedros',
        'Parque das Palmeiras',
        'Parque das Oliveiras',
        'Parque das Castanheiras',
        'Parque dos Jasmins',
        'Jardins Azaleias',
        'Parque das Figueiras',
        'Parque dos Jequitibás',
        'Parque dos Buritis'
      ]
    },
    {
      label: 'Quadra 500 · Sudoeste',
      region: 'Quadra 500 · Sudoeste',
      items: [
        'Residencial Topázio',
        'Residencial Safira',
        'Residencial Turmalina',
        'Residencial Ametista',
        'Residencial Âmbar',
        'Residencial Rubi',
        'Residencial Diamante',
        'Residencial Esmeralda',
        'Residencial Ágata'
      ]
    },
    {
      label: 'Guará',
      region: 'Guará',
      items: ['Ilha Bella', 'Horizon']
    }
  ];

  const DEV_TO_REGION = {};
  DEVELOPMENT_GROUPS.forEach((group) => {
    group.items.forEach((name) => {
      DEV_TO_REGION[name] = group.region;
    });
  });

  const ACTION_META = {
    tabela: {
      title: 'Receber Tabela & Condições',
      subtitle: 'Preencha seus dados para receber a tabela atualizada e disponibilidade de unidades.',
      submitLabel: 'Solicitar Tabela Atualizada'
    },
    book: {
      title: 'Liberar Book Oficial em PDF',
      subtitle: 'Preencha rapidamente abaixo para liberar o download imediato do Book com plantas e diferenciais.',
      submitLabel: 'Liberar Download do Book em PDF'
    },
    simulacao: {
      title: 'Solicitar Simulação com o Corretor',
      subtitle: 'Informe seu objetivo para receber um estudo personalizado de fluxo de pagamento.',
      submitLabel: 'Solicitar Simulação Personalizada'
    },
    visita: {
      title: 'Agendar Visita ao Showroom / Decorado',
      subtitle: 'Escolha o empreendimento e o melhor horário para seu atendimento reservado.',
      submitLabel: 'Solicitar Agendamento de Visita'
    }
  };

  function getTracker() {
    return window.SalgueiroTracking || null;
  }

  function formatBrWhatsApp(raw) {
    let digits = String(raw || '').replace(/\D/g, '');
    if (digits.startsWith('55') && digits.length > 11) {
      digits = digits.slice(2);
    }
    digits = digits.slice(0, 11);
    if (digits.length === 0) return '';
    if (digits.length <= 2) return `(${digits}`;
    if (digits.length <= 6) return `(${digits.slice(0, 2)}) ${digits.slice(2)}`;
    if (digits.length <= 10) return `(${digits.slice(0, 2)}) ${digits.slice(2, 6)}-${digits.slice(6)}`;
    return `(${digits.slice(0, 2)}) ${digits.slice(2, 7)}-${digits.slice(7)}`;
  }

  function validateClientWhatsApp(raw) {
    let digits = String(raw || '').replace(/\D/g, '');
    if (digits.startsWith('55') && (digits.length === 12 || digits.length === 13)) {
      digits = digits.slice(2);
    }
    if (digits.length !== 10 && digits.length !== 11) {
      return 'Informe um WhatsApp válido com DDD (ex.: (61) 98206-3039).';
    }
    const ddd = parseInt(digits.slice(0, 2), 10);
    if (ddd < 11 || ddd > 99) return 'O DDD informado não parece válido.';
    if (new Set(digits.slice(2)).size === 1) return 'Informe um número de WhatsApp real.';
    if (digits.length === 11 && digits[2] !== '9') {
      return 'Celulares com 11 dígitos devem começar com 9 após o DDD.';
    }
    return '';
  }

  function buildDevelopmentOptionsHtml() {
    const groupsHtml = DEVELOPMENT_GROUPS.map((group) => `
      <optgroup label="${group.label}">
        ${group.items.map((name) => `<option value="${name}">${name}</option>`).join('')}
      </optgroup>
    `).join('');

    return `
      <option value="Ainda estou escolhendo / Indicação do corretor">Ainda estou escolhendo / Quero indicação</option>
      ${groupsHtml}
    `;
  }

  function buildFormInnerHtml(prefix) {
    return `
      <div class="si-lead-type-tabs" role="radiogroup" aria-label="Tipo de solicitação">
        <button type="button" class="si-type-tab active" data-request-type="tabela">Tabela</button>
        <button type="button" class="si-type-tab" data-request-type="book">Book PDF</button>
        <button type="button" class="si-type-tab" data-request-type="simulacao">Simulação</button>
        <button type="button" class="si-type-tab" data-request-type="visita">Visita</button>
      </div>

      <input type="hidden" name="tipo_solicitacao" value="tabela">
      <input type="hidden" name="book_file" value="">
      <input type="hidden" name="cta_location" value="${prefix}_formulario">

      <!-- Campo honeypot oculto contra spam automático -->
      <div class="si-hp-field" aria-hidden="true">
        <label for="${prefix}-website">Site</label>
        <input type="text" id="${prefix}-website" name="website" tabindex="-1" autocomplete="off">
      </div>

      <div class="si-form-grid">
        <div class="si-form-field">
          <label for="${prefix}-nome">Nome completo <span class="si-req">*</span></label>
          <input type="text" id="${prefix}-nome" name="nome" required minlength="2" maxlength="120" autocomplete="name" placeholder="Como podemos te chamar?">
        </div>

        <div class="si-form-field">
          <label for="${prefix}-whatsapp">WhatsApp (com DDD) <span class="si-req">*</span></label>
          <input type="tel" id="${prefix}-whatsapp" name="whatsapp" required maxlength="16" autocomplete="tel" inputmode="numeric" placeholder="(61) 99999-9999">
        </div>

        <div class="si-form-field">
          <label for="${prefix}-email">E-mail <span class="si-opt">(opcional)</span></label>
          <input type="email" id="${prefix}-email" name="email" maxlength="160" autocomplete="email" placeholder="seuemail@exemplo.com">
        </div>

        <div class="si-form-field">
          <label for="${prefix}-empreendimento">Empreendimento de interesse <span class="si-req">*</span></label>
          <select id="${prefix}-empreendimento" name="empreendimento" required>
            ${buildDevelopmentOptionsHtml()}
          </select>
        </div>

        <div class="si-form-field">
          <label for="${prefix}-objetivo">Qual seu objetivo? <span class="si-req">*</span></label>
          <select id="${prefix}-objetivo" name="objetivo" required>
            <option value="Morar">Morar</option>
            <option value="Investir">Investir</option>
            <option value="Ainda avaliando" selected>Ainda avaliando</option>
          </select>
        </div>

        <div class="si-form-field">
          <label for="${prefix}-horario">Melhor horário para contato <span class="si-opt">(opcional)</span></label>
          <select id="${prefix}-horario" name="melhor_horario">
            <option value="">Sem preferência</option>
            <option value="Manhã (9h às 12h)">Manhã (9h às 12h)</option>
            <option value="Tarde (12h às 18h)">Tarde (12h às 18h)</option>
            <option value="Noite (18h às 20h)">Noite (18h às 20h)</option>
            <option value="Qualquer horário">Qualquer horário</option>
          </select>
        </div>
      </div>

      <div class="si-consent-stack">
        <label class="si-checkbox-line" for="${prefix}-consent-contact">
          <input type="checkbox" id="${prefix}-consent-contact" name="consent_contact" required>
          <span>
            Autorizo Leonardo Salgueiro a entrar em contato por WhatsApp ou e-mail para enviar o material solicitado, conforme a
            <a href="/politica-de-privacidade" target="_blank" rel="noopener">Política de Privacidade</a> e os
            <a href="/termos-de-uso" target="_blank" rel="noopener">Termos de Uso</a>. <span class="si-req">*</span>
          </span>
        </label>

        <label class="si-checkbox-line si-checkbox-optional" for="${prefix}-consent-marketing">
          <input type="checkbox" id="${prefix}-consent-marketing" name="consent_marketing">
          <span>
            Desejo receber novidades, lançamentos e oportunidades da Emplavi (opcional — você pode cancelar quando quiser).
          </span>
        </label>
      </div>

      <div class="si-form-errors" role="alert" aria-live="polite" hidden></div>

      <button type="submit" class="btn btn-emplavi-primary btn-block si-lead-submit-btn">
        <span class="si-submit-label">Solicitar Tabela Atualizada</span>
      </button>
      <p class="si-form-security-note">Seus dados são usados apenas para este atendimento e protegidos conforme a LGPD.</p>
    `;
  }

  function bindLeadFormController(formEl, options) {
    if (!formEl) return null;
    const opts = options || {};
    const statusBox = opts.statusBox;
    const headingEl = opts.headingEl;
    const subtitleEl = opts.subtitleEl;

    const typeInput = formEl.querySelector('input[name="tipo_solicitacao"]');
    const bookFileInput = formEl.querySelector('input[name="book_file"]');
    const ctaLocationInput = formEl.querySelector('input[name="cta_location"]');
    const waInput = formEl.querySelector('input[name="whatsapp"]');
    const devSelect = formEl.querySelector('select[name="empreendimento"]');
    const errorBox = formEl.querySelector('.si-form-errors');
    const submitBtn = formEl.querySelector('.si-lead-submit-btn');
    const submitLabel = formEl.querySelector('.si-submit-label');
    const typeTabs = Array.from(formEl.querySelectorAll('.si-type-tab'));

    let formStartedTracked = false;

    function setRequestType(type, customTitle, customSubtitle) {
      const safeType = ACTION_META[type] ? type : 'tabela';
      typeInput.value = safeType;
      typeTabs.forEach((tab) => {
        tab.classList.toggle('active', tab.getAttribute('data-request-type') === safeType);
      });
      const meta = ACTION_META[safeType];
      if (submitLabel) submitLabel.textContent = meta.submitLabel;
      if (headingEl) headingEl.textContent = customTitle || meta.title;
      if (subtitleEl) subtitleEl.textContent = customSubtitle || meta.subtitle;
    }

    function showErrors(errors) {
      if (!errorBox) return;
      if (!errors || errors.length === 0) {
        errorBox.hidden = true;
        errorBox.innerHTML = '';
        return;
      }
      errorBox.innerHTML = errors.map((msg) => `<p>${msg}</p>`).join('');
      errorBox.hidden = false;
    }

    function resetToForm() {
      formEl.hidden = false;
      if (statusBox) {
        statusBox.hidden = true;
        statusBox.innerHTML = '';
      }
      showErrors([]);
    }

    typeTabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const nextType = tab.getAttribute('data-request-type');
        if (nextType !== 'book') {
          bookFileInput.value = '';
        }
        setRequestType(nextType);
      });
    });

    if (waInput) {
      waInput.addEventListener('input', () => {
        waInput.value = formatBrWhatsApp(waInput.value);
      });
    }

    formEl.addEventListener('focusin', () => {
      if (formStartedTracked) return;
      formStartedTracked = true;
      const tracker = getTracker();
      if (tracker && typeof tracker.trackEvent === 'function') {
        const devName = devSelect ? devSelect.value : '';
        tracker.trackEvent('form_start', {
          development_name: devName,
          region: DEV_TO_REGION[devName] || 'Brasília',
          cta_location: ctaLocationInput.value || 'formulario_site',
          action_type: typeInput.value || 'tabela'
        });
      }
    });

    formEl.addEventListener('submit', async (event) => {
      event.preventDefault();
      showErrors([]);

      const nome = (formEl.querySelector('input[name="nome"]').value || '').trim();
      const whatsapp = (waInput.value || '').trim();
      const email = (formEl.querySelector('input[name="email"]').value || '').trim();
      const empreendimento = devSelect.value || 'Ainda estou escolhendo / Indicação do corretor';
      const regiao = DEV_TO_REGION[empreendimento] || 'Brasília';
      const objetivo = formEl.querySelector('select[name="objetivo"]').value || 'Ainda avaliando';
      const melhorHorario = formEl.querySelector('select[name="melhor_horario"]').value || '';
      const tipoSolicitacao = typeInput.value || 'tabela';
      const bookFile = bookFileInput.value || '';
      const ctaLocation = ctaLocationInput.value || 'formulario_site';
      const consentContact = formEl.querySelector('input[name="consent_contact"]').checked;
      const consentMarketing = formEl.querySelector('input[name="consent_marketing"]').checked;
      const websiteHp = (formEl.querySelector('input[name="website"]').value || '').trim();

      const clientErrors = [];
      if (nome.length < 2) clientErrors.push('Informe seu nome completo (mínimo 2 caracteres).');
      const waErr = validateClientWhatsApp(whatsapp);
      if (waErr) clientErrors.push(waErr);
      if (email && !/^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}$/.test(email)) {
        clientErrors.push('O e-mail informado não parece válido.');
      }
      if (!consentContact) {
        clientErrors.push('Marque a autorização de contato para prosseguir.');
      }

      if (clientErrors.length > 0) {
        showErrors(clientErrors);
        return;
      }

      const tracker = getTracker();
      const attribution = tracker && typeof tracker.getAttributionData === 'function'
        ? tracker.getAttributionData()
        : {};
      const originCode = tracker && typeof tracker.getOriginCode === 'function'
        ? tracker.getOriginCode(
            empreendimento.startsWith('Ainda estou') ? 'SITE' : empreendimento,
            tipoSolicitacao
          )
        : 'SI-SITE-TABELA';

      const originalBtnText = submitLabel ? submitLabel.textContent : '';
      submitBtn.disabled = true;
      if (submitLabel) submitLabel.textContent = 'Enviando com segurança...';

      const buildFallbackWa = (leadCode) => {
        if (tracker && typeof tracker.buildWhatsAppUrl === 'function') {
          return tracker.buildWhatsAppUrl({
            developmentName: empreendimento.startsWith('Ainda estou') ? '' : empreendimento,
            region: regiao,
            action: tipoSolicitacao,
            originCode,
            leadCode: leadCode || ''
          });
        }
        const fallbackMsg = `Olá, vim pelo site Salgueiro Imóveis [${originCode}${leadCode ? ' | ' + leadCode : ''}] e gostaria de atendimento sobre ${empreendimento}.`;
        return `https://wa.me/5561982063039?text=${encodeURIComponent(fallbackMsg)}`;
      };

      try {
        const response = await fetch('/api/leads', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            nome,
            whatsapp,
            email,
            empreendimento,
            regiao,
            objetivo,
            melhor_horario: melhorHorario,
            tipo_solicitacao: tipoSolicitacao,
            book_file: bookFile,
            cta_location: ctaLocation,
            origin_code: originCode,
            consent_contact: consentContact,
            consent_marketing: consentMarketing,
            website: websiteHp,
            attribution
          })
        });

        const data = await response.json().catch(() => null);

        if (!response.ok || !data || data.ok === false) {
          if (response.status === 422 && data && Array.isArray(data.errors)) {
            showErrors(data.errors);
            return;
          }
          // Erro de rate-limit ou erro inesperado no servidor: oferecer alternativa imediata de WhatsApp sem perder o lead
          const waFallbackUrl = buildFallbackWa('');
          const errMessage = (data && Array.isArray(data.errors) && data.errors[0])
            ? data.errors[0]
            : 'Não foi possível concluir o envio agora. Continue imediatamente pelo WhatsApp para não perder seu atendimento.';
          renderFallbackState(errMessage, waFallbackUrl, '', '', empreendimento, regiao, originCode, tipoSolicitacao, ctaLocation);
          return;
        }

        const leadCode = data.lead_code || '';
        const waUrl = buildFallbackWa(leadCode);
        const bookDownloadUrl = data.book_download_url || '';
        const savedToDb = Boolean(data.saved_to_db);

        if (tracker && typeof tracker.trackEvent === 'function') {
          tracker.trackEvent('generate_lead', {
            development_name: empreendimento,
            region: regiao,
            cta_location: ctaLocation,
            origin_code: originCode,
            lead_code: leadCode,
            action_type: tipoSolicitacao,
            saved_to_db: savedToDb
          });

          if (bookDownloadUrl) {
            tracker.trackEvent('book_download', {
              development_name: empreendimento,
              region: regiao,
              cta_location: ctaLocation,
              origin_code: originCode,
              lead_code: leadCode,
              file_name: data.book_file || bookFile
            });
          }
        }

        renderSuccessState({
          savedToDb,
          leadCode,
          waUrl,
          bookDownloadUrl,
          bookFile: data.book_file || bookFile,
          empreendimento,
          regiao,
          originCode,
          tipoSolicitacao,
          ctaLocation,
          message: data.message
        });

        formEl.reset();
        formStartedTracked = false;
      } catch (_) {
        // Sem console com dados pessoais! Fallback limpo para WhatsApp.
        const waFallbackUrl = buildFallbackWa('');
        renderFallbackState(
          'Conexão instável no momento. Para não perder seu atendimento, clique abaixo para falar direto com Leonardo Salgueiro no WhatsApp.',
          waFallbackUrl,
          '',
          '',
          empreendimento,
          regiao,
          originCode,
          tipoSolicitacao,
          ctaLocation
        );
      } finally {
        submitBtn.disabled = false;
        if (submitLabel && originalBtnText) submitLabel.textContent = originalBtnText;
      }
    });

    function renderSuccessState(info) {
      if (!statusBox) return;
      const isFallback = !info.savedToDb;
      const bookBtnHtml = info.bookDownloadUrl
        ? `
          <a href="${info.bookDownloadUrl}"
             class="btn btn-emplavi-primary btn-block si-book-ready-btn"
             download="${info.bookFile || 'book-emplavi.pdf'}"
             data-development="${info.empreendimento}"
             data-region="${info.regiao}"
             data-cta-location="book_liberado_pos_form"
             data-origin-code="${info.originCode}"
             data-lead-code="${info.leadCode}">
            Baixar Book em PDF Agora
          </a>
        `
        : '';

      statusBox.innerHTML = `
        <div class="si-lead-success-card ${isFallback ? 'is-fallback' : ''}">
          <div class="si-success-icon">${isFallback ? '!' : '✓'}</div>
          <h4>${isFallback ? 'Continue seu atendimento no WhatsApp' : 'Solicitação confirmada!'}</h4>
          <p class="si-success-text">
            ${info.bookDownloadUrl
              ? `Seu acesso ao Book de <strong>${info.empreendimento}</strong> foi liberado abaixo.`
              : (info.message || 'Recebemos seu pedido com sucesso. Agora você pode continuar direto no WhatsApp com o corretor Leonardo Salgueiro.')}
          </p>
          ${info.leadCode ? `<div class="si-lead-code-badge">Código de atendimento: <strong>${info.leadCode}</strong></div>` : ''}
          <div class="si-success-actions">
            ${bookBtnHtml}
            <a href="${info.waUrl}"
               class="btn btn-wa-green btn-block"
               target="_blank"
               rel="noopener"
               data-development="${info.empreendimento}"
               data-region="${info.regiao}"
               data-cta-location="${info.ctaLocation}_pos_envio"
               data-origin-code="${info.originCode}"
               data-lead-code="${info.leadCode}"
               data-action="${info.tipoSolicitacao}">
              Continuar no WhatsApp com Leonardo
            </a>
            <button type="button" class="si-link-reset-form">Enviar outra solicitação</button>
          </div>
        </div>
      `;

      formEl.hidden = true;
      statusBox.hidden = false;

      const resetBtn = statusBox.querySelector('.si-link-reset-form');
      if (resetBtn) {
        resetBtn.addEventListener('click', () => {
          resetToForm();
        });
      }
    }

    function renderFallbackState(msg, waUrl, leadCode, bookUrl, empreendimento, regiao, originCode, tipoSolicitacao, ctaLocation) {
      renderSuccessState({
        savedToDb: false,
        leadCode,
        waUrl,
        bookDownloadUrl: bookUrl,
        bookFile: '',
        empreendimento,
        regiao,
        originCode,
        tipoSolicitacao,
        ctaLocation,
        message: msg
      });
    }

    return {
      configure(cfg) {
        resetToForm();
        const c = cfg || {};
        if (c.developmentName && devSelect) {
          const matchOpt = Array.from(devSelect.options).find(
            (opt) => opt.value.toLowerCase() === c.developmentName.toLowerCase()
          );
          if (matchOpt) devSelect.value = matchOpt.value;
        }
        bookFileInput.value = c.bookFile || '';
        ctaLocationInput.value = c.ctaLocation || `${opts.prefix || 'lead'}_formulario`;
        setRequestType(c.requestType || 'tabela', c.customTitle, c.customSubtitle);
      },
      resetToForm
    };
  }

  function createLeadModal() {
    if (document.getElementById('siLeadModal')) return null;

    const wrapper = document.createElement('div');
    wrapper.innerHTML = `
      <div id="siLeadModal" class="si-lead-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="siLeadModalTitle" hidden>
        <div class="si-lead-modal-card">
          <div class="si-lead-modal-header">
            <div>
              <span class="sub-label" style="margin-bottom: 4px; display: inline-block;">Atendimento Credenciado Emplavi</span>
              <h3 id="siLeadModalTitle">Receber Tabela & Book Oficial</h3>
              <p id="siLeadModalSubtitle" class="si-lead-modal-sub">Preencha em poucos segundos para liberar o material solicitado.</p>
            </div>
            <button type="button" class="si-cookie-modal-close" id="siLeadModalClose" aria-label="Fechar formulário">✕</button>
          </div>
          <form id="siModalLeadForm" class="si-lead-form" novalidate>
            ${buildFormInnerHtml('modal')}
          </form>
          <div id="siModalLeadStatus" class="si-lead-status-box" hidden></div>
        </div>
      </div>
    `;

    document.body.appendChild(wrapper);

    const backdrop = document.getElementById('siLeadModal');
    const closeBtn = document.getElementById('siLeadModalClose');
    const formEl = document.getElementById('siModalLeadForm');
    const statusBox = document.getElementById('siModalLeadStatus');
    const titleEl = document.getElementById('siLeadModalTitle');
    const subEl = document.getElementById('siLeadModalSubtitle');

    const controller = bindLeadFormController(formEl, {
      prefix: 'modal',
      statusBox,
      headingEl: titleEl,
      subtitleEl: subEl
    });

    function close() {
      backdrop.hidden = true;
      document.body.style.overflow = '';
    }

    function open(config) {
      controller.configure(config);
      backdrop.hidden = false;
      document.body.style.overflow = 'hidden';
      const nomeInput = formEl.querySelector('input[name="nome"]');
      if (nomeInput) setTimeout(() => nomeInput.focus(), 50);
    }

    closeBtn.addEventListener('click', close);
    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) close();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !backdrop.hidden) close();
    });

    return { open, close };
  }

  function initLeadCapture() {
    const inlineContainer = document.getElementById('siInlineLeadFormHost');
    if (inlineContainer) {
      inlineContainer.innerHTML = `
        <form id="siInlineLeadForm" class="si-lead-form" novalidate>
          ${buildFormInnerHtml('inline')}
        </form>
        <div id="siInlineLeadStatus" class="si-lead-status-box" hidden></div>
      `;
      bindLeadFormController(document.getElementById('siInlineLeadForm'), {
        prefix: 'inline',
        statusBox: document.getElementById('siInlineLeadStatus'),
        headingEl: document.getElementById('siInlineFormHeading'),
        subtitleEl: document.getElementById('siInlineFormSubtitle')
      });
    }

    const modalApi = createLeadModal();

    // Intercepta todos os botões de download de Book PDF para pedir o formulário antes de liberar o PDF
    document.addEventListener('click', (event) => {
      const bookBtn = event.target.closest('.btn-book-download-action');
      if (bookBtn && modalApi) {
        const bookFileAttr = (bookBtn.getAttribute('data-book-file') || '').trim();
        if (bookFileAttr && /\.pdf$/i.test(bookFileAttr)) {
          event.preventDefault();
          const fileName = bookFileAttr.split('/').pop();
          const devName = bookBtn.getAttribute('data-development') || '';
          const sizeMatch = (bookBtn.textContent || '').match(/\(([^)]+)\)/);
          const sizeLabel = sizeMatch ? ` (${sizeMatch[1]})` : '';
          modalApi.open({
            requestType: 'book',
            developmentName: devName,
            bookFile: fileName,
            ctaLocation: 'workshop_book_modal',
            customTitle: devName ? `Baixar Book em PDF — ${devName}` : 'Baixar Book Oficial em PDF',
            customSubtitle: `Preencha rapidamente para liberar o download imediato do PDF${sizeLabel}.`
          });
          return;
        }
      }

      // Botões explícitos que abrem o modal de formulário (ex.: dentro do modal de detalhes ou CTAs)
      const openFormTrigger = event.target.closest('[data-open-lead-form]');
      if (openFormTrigger && modalApi) {
        event.preventDefault();
        const requestType = openFormTrigger.getAttribute('data-open-lead-form') || 'tabela';
        const devName = openFormTrigger.getAttribute('data-development') || '';
        const ctaLocation = openFormTrigger.getAttribute('data-cta-location') || 'cta_modal_form';
        // Fecha modal de detalhes de imóvel se estiver aberto
        const propModal = document.getElementById('propertyModal');
        if (propModal && propModal.classList.contains('open')) {
          propModal.classList.remove('open');
          propModal.setAttribute('aria-hidden', 'true');
        }
        modalApi.open({
          requestType,
          developmentName: devName,
          bookFile: '',
          ctaLocation
        });
      }
    });

    window.SalgueiroLeadForm = {
      openModal: (cfg) => modalApi && modalApi.open(cfg),
      formatBrWhatsApp,
      validateClientWhatsApp
    };
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initLeadCapture);
  } else {
    initLeadCapture();
  }
})();
