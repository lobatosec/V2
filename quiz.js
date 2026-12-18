/**
 * SALGUEIRO IMÓVEIS — QUIZ / SIMULADOR INICIAL DE INTERESSE (FASE 3)
 * - Qualifica interesse (região, quartos, objetivo, prazo e faixa opcional)
 * - Sugere apenas empreendimentos reais do catálogo já existente no site
 * - Não calcula financiamento nem promete aprovação: encaminha para simulação com o corretor
 * - Dispara evento quiz_complete e termina em Formulário ou WhatsApp com código [SI-QUIZ-SIMULACAO]
 */
(function () {
  'use strict';

  const QUIZ_CATALOG = [
    { name: 'Parque dos Cedros', slug: 'parque-dos-cedros', region: 'Noroeste', rooms: ['4'], status: 'Pronto', area: '165 a 374 m²' },
    { name: 'Parque das Palmeiras', slug: 'parque-das-palmeiras', region: 'Noroeste', rooms: ['2'], status: 'Pronto', area: '68 a 153 m²' },
    { name: 'Parque das Oliveiras', slug: 'parque-das-oliveiras', region: 'Noroeste', rooms: ['4'], status: 'Pronto', area: '145 a 322 m²' },
    { name: 'Parque das Castanheiras', slug: 'parque-das-castanheiras', region: 'Noroeste', rooms: ['3'], status: 'Pronto', area: '124 a 305 m²' },
    { name: 'Parque dos Jasmins', slug: 'parque-dos-jasmins', region: 'Noroeste', rooms: ['2'], status: 'Pronto', area: '73 a 165 m²' },
    { name: 'Jardins Azaleias', slug: 'jardins-azaleias', region: 'Noroeste', rooms: ['4'], status: 'Pronto', area: '145 a 324 m²' },
    { name: 'Parque das Figueiras', slug: 'parque-das-figueiras', region: 'Noroeste', rooms: ['3'], status: 'Pronto', area: '101 a 208 m²' },
    { name: 'Parque dos Jequitibás', slug: 'parque-dos-jequitibas', region: 'Noroeste', rooms: ['2'], status: 'Em obras', area: '62 a 178 m²' },
    { name: 'Parque dos Buritis', slug: 'parque-dos-buritis', region: 'Noroeste', rooms: ['4'], status: 'Em obras', area: '212 a 456 m²' },
    { name: 'Ilha Bella', slug: 'ilha-bella', region: 'Guará', rooms: ['3'], status: 'Pronto', area: '97 a 109 m²' },
    { name: 'Horizon', slug: 'horizon', region: 'Guará', rooms: ['3', '4'], status: 'Pronto', area: '110 a 162 m²' },
    { name: 'Residencial Topázio', slug: 'residencial-topazio', region: 'Quadra 500 · Sudoeste', rooms: ['3'], status: 'Pronto', area: '139 a 211 m²' },
    { name: 'Residencial Safira', slug: 'residencial-safira', region: 'Quadra 500 · Sudoeste', rooms: ['4'], status: 'Pronto', area: '175 a 393 m²' },
    { name: 'Residencial Turmalina', slug: 'residencial-turmalina', region: 'Quadra 500 · Sudoeste', rooms: ['4'], status: 'Pronto', area: '238 a 518 m²' },
    { name: 'Residencial Ametista', slug: 'residencial-ametista', region: 'Quadra 500 · Sudoeste', rooms: ['2'], status: 'Em obras', area: '76 a 179 m²' },
    { name: 'Residencial Âmbar', slug: 'residencial-ambar', region: 'Quadra 500 · Sudoeste', rooms: ['3'], status: 'Em obras', area: '118 a 151 m²' },
    { name: 'Residencial Rubi', slug: 'residencial-rubi', region: 'Quadra 500 · Sudoeste', rooms: ['4'], status: 'Em obras', area: '239 a 505 m²' },
    { name: 'Residencial Diamante', slug: 'residencial-diamante', region: 'Quadra 500 · Sudoeste', rooms: ['4', '5'], status: 'Em obras', area: '343 a 796 m²' },
    { name: 'Residencial Esmeralda', slug: 'residencial-esmeralda', region: 'Quadra 500 · Sudoeste', rooms: ['4'], status: 'Em obras', area: '210 a 628 m²' },
    { name: 'Residencial Ágata', slug: 'residencial-agata', region: 'Quadra 500 · Sudoeste', rooms: ['2'], status: 'Em obras', area: '76 a 89 m²' }
  ];

  function matchDevelopments(answers) {
    return QUIZ_CATALOG
      .map((item) => {
        let score = 0;
        if (!answers.region || answers.region === 'Todas' || item.region === answers.region) score += 3;
        if (!answers.rooms || answers.rooms === 'Qualquer') {
          score += 2;
        } else if (answers.rooms === '4+' && (item.rooms.includes('4') || item.rooms.includes('5'))) {
          score += 3;
        } else if (item.rooms.includes(answers.rooms)) {
          score += 3;
        }
        if (answers.timeline === 'Imediato / Pronto' && item.status === 'Pronto') score += 2;
        if (answers.timeline === 'Acima de 12 meses / Na planta' && item.status === 'Em obras') score += 2;
        return { item, score };
      })
      .filter((entry) => {
        if (answers.region && answers.region !== 'Todas' && entry.item.region !== answers.region) return false;
        if (answers.rooms && answers.rooms !== 'Qualquer') {
          const roomMatch = answers.rooms === '4+'
            ? (entry.item.rooms.includes('4') || entry.item.rooms.includes('5'))
            : entry.item.rooms.includes(answers.rooms);
          if (!roomMatch) return false;
        }
        return true;
      })
      .sort((a, b) => b.score - a.score)
      .slice(0, 4)
      .map((entry) => entry.item);
  }

  function initQuiz() {
    const form = document.getElementById('siQualificationQuiz');
    const resultBox = document.getElementById('siQuizResult');
    if (!form || !resultBox) return;

    form.addEventListener('submit', (event) => {
      event.preventDefault();

      const answers = {
        region: form.quiz_region.value || 'Todas',
        rooms: form.quiz_rooms.value || 'Qualquer',
        objective: form.quiz_objective.value || 'Ainda avaliando',
        timeline: form.quiz_timeline.value || 'Em até 12 meses',
        budget: form.quiz_budget.value || 'Avaliar com o corretor'
      };

      const matches = matchDevelopments(answers);
      const primaryDev = matches[0] ? matches[0].name : 'Ainda estou escolhendo / Indicação do corretor';
      const tracker = window.SalgueiroTracking || null;
      const originCode = 'SI-QUIZ-SIMULACAO';

      if (tracker && typeof tracker.trackEvent === 'function') {
        tracker.trackEvent('quiz_complete', {
          development_name: matches[0] ? matches[0].name : '',
          region: answers.region,
          rooms: answers.rooms,
          objective: answers.objective,
          timeline: answers.timeline,
          cta_location: 'quiz_qualificacao',
          origin_code: originCode
        });
      }

      const summaryParts = [
        `Região: ${answers.region === 'Todas' ? 'Aberta em Brasília' : answers.region}`,
        `Quartos: ${answers.rooms === 'Qualquer' ? 'Indiferente' : answers.rooms}`,
        `Objetivo: ${answers.objective}`,
        `Prazo: ${answers.timeline}`
      ];
      if (answers.budget && answers.budget !== 'Avaliar com o corretor') {
        summaryParts.push(`Faixa estimada: ${answers.budget}`);
      }

      const customWaBody = `e fiz a qualificação no site (${summaryParts.join(' | ')}). Gostaria de uma simulação personalizada com a tabela vigente.`;
      const waUrl = tracker && typeof tracker.buildWhatsAppUrl === 'function'
        ? tracker.buildWhatsAppUrl({
            scope: 'QUIZ',
            action: 'simulacao',
            originCode,
            customBody: customWaBody
          })
        : `https://wa.me/5561982063039?text=${encodeURIComponent(`Olá, vim pelo site Salgueiro Imóveis [${originCode}] ${customWaBody}`)}`;

      const matchesHtml = matches.length > 0
        ? `<div class="si-quiz-matches-grid">
            ${matches.map((m) => `
              <a href="/empreendimento/${m.slug}" class="si-quiz-match-card">
                <span class="si-quiz-match-badge">${m.status} · ${m.region}</span>
                <strong>${m.name}</strong>
                <span>${m.area}</span>
              </a>
            `).join('')}
          </div>`
        : `<p class="si-quiz-empty-match">Não encontramos combinação exata com esses filtros, mas Leonardo Salgueiro pode montar uma seleção personalizada com a disponibilidade atual da Emplavi.</p>`;

      resultBox.innerHTML = `
        <div class="si-quiz-result-card">
          <div class="si-quiz-result-head">
            <span class="sub-label">Seleção Inicial Sugerida</span>
            <h3>Empreendimentos alinhados ao seu perfil</h3>
            <p>Perfil informado: <strong>${summaryParts.join(' · ')}</strong></p>
          </div>
          ${matchesHtml}
          <p class="si-quiz-disclaimer">
            Nota importante: esta etapa apenas identifica empreendimentos compatíveis com seu perfil. Valores, disponibilidade e simulações de pagamento ou financiamento são elaborados exclusivamente pelo corretor com base na tabela oficial vigente, sem promessa prévia de aprovação bancária.
          </p>
          <div class="si-quiz-result-actions">
            <button type="button" class="btn btn-emplavi-primary" id="siQuizOpenFormBtn">
              Solicitar Simulação Oficial pelo Formulário
            </button>
            <a href="${waUrl}" class="btn btn-wa-green" target="_blank" rel="noopener"
               data-development="${matches[0] ? matches[0].name : ''}"
               data-region="${answers.region}"
               data-cta-location="quiz_resultado_whatsapp"
               data-origin-code="${originCode}"
               data-action="simulacao">
              Enviar meu Perfil no WhatsApp
            </a>
          </div>
        </div>
      `;

      resultBox.hidden = false;
      resultBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });

      const openFormBtn = document.getElementById('siQuizOpenFormBtn');
      if (openFormBtn) {
        openFormBtn.addEventListener('click', () => {
          if (window.SalgueiroLeadForm && typeof window.SalgueiroLeadForm.openModal === 'function') {
            window.SalgueiroLeadForm.openModal({
              requestType: 'simulacao',
              developmentName: primaryDev,
              ctaLocation: 'quiz_resultado_formulario',
              customTitle: 'Solicitar Simulação Personalizada',
              customSubtitle: `Perfil: ${summaryParts.join(' · ')}. Preencha para receber a simulação oficial com Leonardo Salgueiro.`
            });
            const modalObj = document.querySelector('#siModalLeadForm select[name="objetivo"]');
            if (modalObj) modalObj.value = answers.objective;
          }
        });
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initQuiz);
  } else {
    initQuiz();
  }
})();
