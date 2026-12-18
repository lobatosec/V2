/**
 * SALGUEIRO IMÓVEIS — MÓDULO DE MEDIÇÃO, ORIGEM E CONSENTIMENTO (FASE 1)
 * - Consentimento de cookies compatível com LGPD (Google Consent Mode v2 + Meta Pixel)
 * - Captura de UTMs, página de entrada e referrer (first-touch e last-touch)
 * - Eventos padronizados para dataLayer / GA4 / Meta Pixel
 * - Códigos curtos e únicos de origem [SI-...] para todos os links de WhatsApp
 */
(function () {
  'use strict';

  const WHATSAPP_NUMBER = '5561982063039';
  const CONSENT_STORAGE_KEY = 'si_cookie_consent_v1';
  const CONSENT_COOKIE_NAME = 'si_consent_v1';
  const ATTRIBUTION_STORAGE_KEY = 'si_attribution_v1';
  const SESSION_ATTRIBUTION_KEY = 'si_session_attribution_v1';
  const CONSENT_VERSION = '1.0';

  const DEV_SLUGS = {
    'parque dos cedros': 'CEDROS',
    'parque das palmeiras': 'PALMEIRAS',
    'parque das oliveiras': 'OLIVEIRAS',
    'parque das castanheiras': 'CASTANHEIRAS',
    'parque dos jasmins': 'JASMINS',
    'jardins azaleias': 'AZALEIAS',
    'parque das figueiras': 'FIGUEIRAS',
    'parque dos jequitibas': 'JEQUITIBAS',
    'parque dos buritis': 'BURITIS',
    'parque das gardenias': 'GARDENIAS',
    'jardins gardenias': 'GARDENIAS',
    'ilha bella': 'ILHABELLA',
    'residencial ilha bella': 'ILHABELLA',
    'horizon': 'HORIZON',
    'horizon residencial': 'HORIZON',
    'residencial topazio': 'TOPAZIO',
    'residencial safira': 'SAFIRA',
    'residencial turmalina': 'TURMALINA',
    'residencial ametista': 'AMETISTA',
    'residencial ambar': 'AMBAR',
    'residencial rubi': 'RUBI',
    'residencial diamante': 'DIAMANTE',
    'residencial esmeralda': 'ESMERALDA',
    'residencial agata': 'AGATA'
  };

  const ACTION_SLUGS = {
    tabela: 'TABELA',
    book: 'BOOK',
    visita: 'VISITA',
    simulacao: 'SIMULACAO',
    geral: 'GERAL',
    blog: 'BLOG',
    quiz: 'QUIZ'
  };

  const PII_BLOCKED_KEYS = new Set([
    'name', 'nome', 'phone', 'telefone', 'whatsapp', 'email', 'e-mail', 'cpf', 'cnpj'
  ]);

  let runtimeConfig = Object.assign(
    {
      siteUrl: 'https://salgueiroimoveis.com',
      gaMeasurementId: '',
      gtmId: '',
      metaPixelId: '',
      debug: false
    },
    window.__SI_CONFIG__ || {}
  );

  const loadedTags = {
    gtm: false,
    ga4: false,
    meta: false,
    pageViewSent: false
  };

  const eventHistory = [];
  let currentConsent = null;
  let attributionState = null;

  function normalizeText(value) {
    return String(value || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .replace(/[^a-z0-9\s]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function isDebugEnabled() {
    try {
      const params = new URLSearchParams(window.location.search);
      if (params.get('si_debug') === '1') return true;
    } catch (_) {}
    return Boolean(runtimeConfig.debug);
  }

  function debugLog(label, payload) {
    if (!isDebugEnabled()) return;
    try {
      console.info('[SalgueiroTracking]', label, payload || '');
    } catch (_) {}
  }

  function sanitizeParams(rawParams) {
    const clean = {};
    if (!rawParams || typeof rawParams !== 'object') return clean;
    Object.keys(rawParams).forEach((key) => {
      if (PII_BLOCKED_KEYS.has(key.toLowerCase())) return;
      const val = rawParams[key];
      if (val !== undefined && val !== null && val !== '') {
        clean[key] = val;
      }
    });
    return clean;
  }

  /* ==========================================================================
     1. CÓDIGOS DE ORIGEM & CONSTRUTOR DE LINKS WHATSAPP
     ========================================================================== */
  function getDevelopmentSlug(developmentName, fallbackSlug) {
    const normalized = normalizeText(developmentName);
    if (normalized && DEV_SLUGS[normalized]) {
      return DEV_SLUGS[normalized];
    }
    if (fallbackSlug) {
      return String(fallbackSlug).toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 14) || 'SITE';
    }
    if (normalized) {
      const words = normalized.split(' ').filter((w) => !['de', 'do', 'da', 'dos', 'das', 'residencial', 'parque'].includes(w));
      const candidate = (words[0] || normalized.replace(/\s+/g, '')).toUpperCase().slice(0, 14);
      if (candidate) return candidate;
    }
    return 'SITE';
  }

  function getActionSlug(action) {
    const norm = normalizeText(action);
    return ACTION_SLUGS[norm] || 'GERAL';
  }

  function getOriginCode(developmentOrScope, action) {
    const scopeSlug = getDevelopmentSlug(developmentOrScope, developmentOrScope);
    const actionSlug = getActionSlug(action);
    return `SI-${scopeSlug}-${actionSlug}`;
  }

  function buildWhatsAppMessage(options) {
    const opts = options || {};
    const originCode = opts.originCode || getOriginCode(opts.developmentName || opts.scope || 'SITE', opts.action || 'geral');
    const codeTag = opts.leadCode ? `[${originCode} | ${opts.leadCode}]` : `[${originCode}]`;

    if (opts.customBody) {
      return `Olá, vim pelo site Salgueiro Imóveis ${codeTag} ${opts.customBody}`;
    }

    const devName = opts.developmentName || '';
    const action = normalizeText(opts.action || 'geral');

    if (devName) {
      if (action === 'book') {
        return `Olá, vim pelo site Salgueiro Imóveis ${codeTag} e quero receber o book oficial e a tabela do ${devName}.`;
      }
      if (action === 'visita') {
        return `Olá, vim pelo site Salgueiro Imóveis ${codeTag} e quero agendar uma visita para conhecer o ${devName}.`;
      }
      if (action === 'simulacao') {
        return `Olá, vim pelo site Salgueiro Imóveis ${codeTag} e quero solicitar uma simulação para o ${devName}.`;
      }
      return `Olá, vim pelo site Salgueiro Imóveis ${codeTag} e quero a tabela do ${devName}.`;
    }

    if (action === 'visita') {
      return `Olá, vim pelo site Salgueiro Imóveis ${codeTag} e quero agendar um atendimento no Showroom da Emplavi.`;
    }
    if (action === 'simulacao') {
      return `Olá, vim pelo site Salgueiro Imóveis ${codeTag} e quero solicitar uma simulação personalizada de empreendimentos Emplavi.`;
    }
    if (action === 'book') {
      const regionLabel = opts.region ? ` da região ${opts.region}` : '';
      return `Olá, vim pelo site Salgueiro Imóveis ${codeTag} e quero receber o book oficial${regionLabel}.`;
    }
    return `Olá, vim pelo site Salgueiro Imóveis ${codeTag} e gostaria de atendimento sobre os empreendimentos Emplavi.`;
  }

  function buildWhatsAppUrl(options) {
    const message = buildWhatsAppMessage(options);
    return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(message)}`;
  }

  /* ==========================================================================
     2. CONSENTIMENTO DE COOKIES (LGPD) & GOOGLE CONSENT MODE V2
     ========================================================================== */
  function readCookie(name) {
    try {
      const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      const match = document.cookie.match(new RegExp('(?:^|; )' + escaped + '=([^;]*)'));
      return match ? decodeURIComponent(match[1]) : '';
    } catch (_) {
      return '';
    }
  }

  function writeCookie(name, value, days) {
    try {
      const maxAge = days * 24 * 60 * 60;
      const secure = window.location.protocol === 'https:' ? '; Secure' : '';
      document.cookie = `${name}=${encodeURIComponent(value)}; path=/; max-age=${maxAge}; SameSite=Lax${secure}`;
    } catch (_) {}
  }

  function loadStoredConsent() {
    try {
      const raw = localStorage.getItem(CONSENT_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && parsed.version === CONSENT_VERSION) {
          return {
            version: CONSENT_VERSION,
            essential: true,
            analytics: Boolean(parsed.analytics),
            marketing: Boolean(parsed.marketing),
            updated_at: parsed.updated_at || new Date().toISOString()
          };
        }
      }
    } catch (_) {}

    const cookieVal = readCookie(CONSENT_COOKIE_NAME);
    if (cookieVal) {
      const parts = cookieVal.split('|');
      if (parts.length === 3 && parts[0] === CONSENT_VERSION) {
        return {
          version: CONSENT_VERSION,
          essential: true,
          analytics: parts[1] === '1',
          marketing: parts[2] === '1',
          updated_at: new Date().toISOString()
        };
      }
    }
    return null;
  }

  function saveConsent(analytics, marketing) {
    const record = {
      version: CONSENT_VERSION,
      essential: true,
      analytics: Boolean(analytics),
      marketing: Boolean(marketing),
      updated_at: new Date().toISOString()
    };
    currentConsent = record;

    try {
      localStorage.setItem(CONSENT_STORAGE_KEY, JSON.stringify(record));
    } catch (_) {}
    writeCookie(
      CONSENT_COOKIE_NAME,
      `${CONSENT_VERSION}|${record.analytics ? '1' : '0'}|${record.marketing ? '1' : '0'}`,
      180
    );

    applyConsentToVendors(record);
    syncAttributionPersistence();
    debugLog('Consentimento salvo', record);
    return record;
  }

  function hasConsent(category) {
    if (category === 'essential') return true;
    if (!currentConsent) return false;
    return Boolean(currentConsent[category]);
  }

  function initGoogleConsentModeDefault() {
    window.dataLayer = window.dataLayer || [];
    if (typeof window.gtag !== 'function') {
      window.gtag = function () {
        window.dataLayer.push(arguments);
      };
    }
    window.gtag('consent', 'default', {
      analytics_storage: 'denied',
      ad_storage: 'denied',
      ad_user_data: 'denied',
      ad_personalization: 'denied',
      functionality_storage: 'granted',
      security_storage: 'granted',
      wait_for_update: 500
    });
  }

  function loadGtmIfConfigured() {
    if (loadedTags.gtm || !runtimeConfig.gtmId) return;
    loadedTags.gtm = true;
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({ 'gtm.start': new Date().getTime(), event: 'gtm.js' });
    const script = document.createElement('script');
    script.async = true;
    script.src = `https://www.googletagmanager.com/gtm.js?id=${encodeURIComponent(runtimeConfig.gtmId)}`;
    script.id = 'si-gtm-script';
    document.head.appendChild(script);
    debugLog('GTM carregado', runtimeConfig.gtmId);
  }

  function loadGa4IfConfigured() {
    if (loadedTags.ga4 || !runtimeConfig.gaMeasurementId) return;
    loadedTags.ga4 = true;
    const script = document.createElement('script');
    script.async = true;
    script.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(runtimeConfig.gaMeasurementId)}`;
    script.id = 'si-ga4-script';
    document.head.appendChild(script);
    window.gtag('js', new Date());
    window.gtag('config', runtimeConfig.gaMeasurementId, {
      send_page_view: false,
      anonymize_ip: true
    });
    debugLog('GA4 carregado', runtimeConfig.gaMeasurementId);
  }

  function loadMetaPixelIfConfigured() {
    if (loadedTags.meta || !runtimeConfig.metaPixelId) return;
    loadedTags.meta = true;
    if (typeof window.fbq !== 'function') {
      const n = function () {
        n.callMethod ? n.callMethod.apply(n, arguments) : n.queue.push(arguments);
      };
      if (!window._fbq) window._fbq = n;
      n.push = n;
      n.loaded = true;
      n.version = '2.0';
      n.queue = [];
      window.fbq = n;
      const script = document.createElement('script');
      script.async = true;
      script.src = 'https://connect.facebook.net/en_US/fbevents.js';
      script.id = 'si-meta-pixel-script';
      document.head.appendChild(script);
    }
    window.fbq('consent', 'grant');
    window.fbq('init', runtimeConfig.metaPixelId);
    debugLog('Meta Pixel carregado', runtimeConfig.metaPixelId);
  }

  function applyConsentToVendors(consent) {
    const analyticsState = consent.analytics ? 'granted' : 'denied';
    const marketingState = consent.marketing ? 'granted' : 'denied';

    if (typeof window.gtag === 'function') {
      window.gtag('consent', 'update', {
        analytics_storage: analyticsState,
        ad_storage: marketingState,
        ad_user_data: marketingState,
        ad_personalization: marketingState
      });
    }

    if (consent.analytics || consent.marketing) {
      loadGtmIfConfigured();
    }
    if (consent.analytics) {
      loadGa4IfConfigured();
    }
    if (consent.marketing) {
      loadMetaPixelIfConfigured();
      if (typeof window.fbq === 'function') {
        window.fbq('consent', 'grant');
      }
    } else if (typeof window.fbq === 'function') {
      window.fbq('consent', 'revoke');
    }

    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({
      event: 'consent_updated',
      consent_analytics: consent.analytics,
      consent_marketing: consent.marketing
    });

    if ((consent.analytics || consent.marketing) && !loadedTags.pageViewSent) {
      loadedTags.pageViewSent = true;
      trackEvent('page_view', {
        page_title: document.title,
        page_path: window.location.pathname + window.location.search
      });
    }
  }

  /* ==========================================================================
     3. CAPTURA DE UTMS, REFERRER, FIRST-TOUCH E LAST-TOUCH
     ========================================================================== */
  function readCurrentUrlAttribution() {
    const params = new URLSearchParams(window.location.search);
    const utms = {
      utm_source: (params.get('utm_source') || '').trim(),
      utm_medium: (params.get('utm_medium') || '').trim(),
      utm_campaign: (params.get('utm_campaign') || '').trim(),
      utm_content: (params.get('utm_content') || '').trim(),
      utm_term: (params.get('utm_term') || '').trim(),
      gclid: (params.get('gclid') || '').trim(),
      fbclid: (params.get('fbclid') || '').trim()
    };

    const hasCampaignParams = Object.values(utms).some(Boolean);
    let externalReferrer = '';
    if (document.referrer) {
      try {
        const refUrl = new URL(document.referrer);
        if (refUrl.hostname !== window.location.hostname) {
          externalReferrer = document.referrer;
        }
      } catch (_) {}
    }

    let inferredSource = utms.utm_source;
    let inferredMedium = utms.utm_medium;
    if (!inferredSource) {
      if (utms.gclid) {
        inferredSource = 'google';
        inferredMedium = inferredMedium || 'cpc';
      } else if (utms.fbclid) {
        inferredSource = 'meta';
        inferredMedium = inferredMedium || 'paid_social';
      } else if (externalReferrer) {
        try {
          inferredSource = new URL(externalReferrer).hostname.replace(/^www\./, '');
          inferredMedium = inferredMedium || 'referral';
        } catch (_) {
          inferredSource = 'referral';
          inferredMedium = inferredMedium || 'referral';
        }
      } else {
        inferredSource = 'direto';
        inferredMedium = inferredMedium || 'none';
      }
    }

    return {
      utm_source: inferredSource,
      utm_medium: inferredMedium,
      utm_campaign: utms.utm_campaign,
      utm_content: utms.utm_content,
      utm_term: utms.utm_term,
      gclid: utms.gclid,
      fbclid: utms.fbclid,
      landing_page: window.location.pathname + window.location.search,
      referrer: externalReferrer || 'direto',
      captured_at: new Date().toISOString(),
      has_explicit_touch: hasCampaignParams || Boolean(externalReferrer)
    };
  }

  function loadAttribution() {
    const currentTouch = readCurrentUrlAttribution();
    let stored = null;

    if (hasConsent('analytics') || hasConsent('marketing')) {
      try {
        stored = JSON.parse(localStorage.getItem(ATTRIBUTION_STORAGE_KEY) || 'null');
      } catch (_) {}
    }

    if (!stored) {
      try {
        stored = JSON.parse(sessionStorage.getItem(SESSION_ATTRIBUTION_KEY) || 'null');
      } catch (_) {}
    }

    if (!stored || !stored.first_touch) {
      attributionState = {
        first_touch: currentTouch,
        last_touch: currentTouch,
        last_development: '',
        last_region: '',
        last_cta_location: '',
        last_origin_code: ''
      };
    } else {
      attributionState = {
        first_touch: stored.first_touch,
        last_touch: currentTouch.has_explicit_touch ? currentTouch : (stored.last_touch || currentTouch),
        last_development: stored.last_development || '',
        last_region: stored.last_region || '',
        last_cta_location: stored.last_cta_location || '',
        last_origin_code: stored.last_origin_code || ''
      };
    }

    syncAttributionPersistence();
  }

  function syncAttributionPersistence() {
    if (!attributionState) return;
    try {
      sessionStorage.setItem(SESSION_ATTRIBUTION_KEY, JSON.stringify(attributionState));
    } catch (_) {}

    if (hasConsent('analytics') || hasConsent('marketing')) {
      try {
        localStorage.setItem(ATTRIBUTION_STORAGE_KEY, JSON.stringify(attributionState));
      } catch (_) {}
    } else {
      try {
        localStorage.removeItem(ATTRIBUTION_STORAGE_KEY);
      } catch (_) {}
    }
  }

  function updateAttributionContext(ctx) {
    if (!attributionState) loadAttribution();
    if (!ctx) return;
    if (ctx.development_name) attributionState.last_development = ctx.development_name;
    if (ctx.region) attributionState.last_region = ctx.region;
    if (ctx.cta_location) attributionState.last_cta_location = ctx.cta_location;
    if (ctx.origin_code) attributionState.last_origin_code = ctx.origin_code;
    syncAttributionPersistence();
  }

  function getAttributionData() {
    if (!attributionState) loadAttribution();
    const first = attributionState.first_touch || {};
    const last = attributionState.last_touch || first;
    return {
      first_touch: Object.assign({}, first),
      last_touch: Object.assign({}, last),
      utm_source: last.utm_source || first.utm_source || 'direto',
      utm_medium: last.utm_medium || first.utm_medium || 'none',
      utm_campaign: last.utm_campaign || first.utm_campaign || '',
      utm_content: last.utm_content || first.utm_content || '',
      utm_term: last.utm_term || first.utm_term || '',
      landing_page: first.landing_page || (window.location.pathname + window.location.search),
      referrer: first.referrer || 'direto',
      first_touch_at: first.captured_at || '',
      last_touch_at: last.captured_at || '',
      last_development: attributionState.last_development || '',
      last_region: attributionState.last_region || '',
      last_cta_location: attributionState.last_cta_location || '',
      last_origin_code: attributionState.last_origin_code || ''
    };
  }

  /* ==========================================================================
     4. DISPARO PADRONIZADO DE EVENTOS (dataLayer / GA4 / Meta Pixel)
     ========================================================================== */
  function mapMetaEvent(eventName) {
    switch (eventName) {
      case 'page_view':
        return { method: 'track', name: 'PageView' };
      case 'view_development':
        return { method: 'track', name: 'ViewContent' };
      case 'whatsapp_click':
      case 'phone_click':
        return { method: 'track', name: 'Contact' };
      case 'generate_lead':
      case 'book_download':
        return { method: 'track', name: 'Lead' };
      case 'schedule_visit_click':
        return { method: 'track', name: 'Schedule' };
      case 'quiz_complete':
        return { method: 'track', name: 'CompleteRegistration' };
      default:
        return { method: 'trackCustom', name: eventName };
    }
  }

  function trackEvent(eventName, params) {
    if (!eventName) return;
    const attr = getAttributionData();
    const safeCustom = sanitizeParams(params);

    updateAttributionContext(safeCustom);

    const payload = sanitizeParams(
      Object.assign(
        {
          utm_source: attr.utm_source,
          utm_medium: attr.utm_medium,
          utm_campaign: attr.utm_campaign,
          utm_content: attr.utm_content,
          utm_term: attr.utm_term,
          landing_page: attr.landing_page,
          referrer: attr.referrer
        },
        safeCustom
      )
    );

    const historyEntry = {
      timestamp: new Date().toISOString(),
      event: eventName,
      params: payload,
      dispatched: {
        dataLayer: false,
        ga4: false,
        meta: false
      }
    };

    const canAnalytics = hasConsent('analytics');
    const canMarketing = hasConsent('marketing');

    if (canAnalytics || canMarketing) {
      window.dataLayer = window.dataLayer || [];
      window.dataLayer.push(Object.assign({ event: eventName }, payload));
      historyEntry.dispatched.dataLayer = true;
    }

    if (canAnalytics && loadedTags.ga4 && typeof window.gtag === 'function') {
      window.gtag('event', eventName, payload);
      historyEntry.dispatched.ga4 = true;
    }

    if (canMarketing && loadedTags.meta && typeof window.fbq === 'function') {
      const meta = mapMetaEvent(eventName);
      if (meta.name === 'PageView') {
        window.fbq('track', 'PageView');
      } else {
        window.fbq(meta.method, meta.name, {
          content_name: payload.development_name || payload.cta_location || eventName,
          content_category: payload.region || 'Emplavi Brasília',
          origin_code: payload.origin_code || '',
          cta_location: payload.cta_location || '',
          utm_source: payload.utm_source || '',
          utm_campaign: payload.utm_campaign || ''
        });
      }
      historyEntry.dispatched.meta = true;
    }

    eventHistory.push(historyEntry);
    if (eventHistory.length > 100) eventHistory.shift();

    debugLog(`Evento: ${eventName}`, historyEntry);
    return historyEntry;
  }

  /* ==========================================================================
     5. INTERCEPTAÇÃO AUTOMÁTICA DE CLIQUES (WHATSAPP, TELEFONE, BOOK, EMPLAVI)
     ========================================================================== */
  function extractOriginCodeFromHref(href) {
    try {
      const url = new URL(href, window.location.origin);
      const text = url.searchParams.get('text') || '';
      const match = text.match(/\[(SI-[A-Z0-9-]+)(?:\s*\|[^\]]+)?\]/);
      return match ? match[1] : '';
    } catch (_) {
      return '';
    }
  }

  function setupAutomaticClickTracking() {
    document.addEventListener('click', (event) => {
      const link = event.target.closest('a[href]');
      if (!link) return;

      const href = link.getAttribute('href') || '';
      const developmentName = link.getAttribute('data-development') || '';
      const region = link.getAttribute('data-region') || '';
      const ctaLocation = link.getAttribute('data-cta-location') || '';
      const actionType = normalizeText(link.getAttribute('data-action') || '');
      const leadCode = link.getAttribute('data-lead-code') || '';
      const originCode = link.getAttribute('data-origin-code') || extractOriginCodeFromHref(href);

      // 1. Links de WhatsApp
      if (/^https?:\/\/(wa\.me|api\.whatsapp\.com)\//i.test(href)) {
        const basePayload = {
          development_name: developmentName,
          region: region,
          cta_location: ctaLocation || 'whatsapp_generico',
          origin_code: originCode,
          lead_code: leadCode,
          action_type: actionType || 'geral'
        };
        trackEvent('whatsapp_click', basePayload);

        if (actionType === 'visita') {
          trackEvent('schedule_visit_click', basePayload);
        }
        return;
      }

      // 2. Links de telefone (se existirem)
      if (/^tel:/i.test(href)) {
        trackEvent('phone_click', {
          development_name: developmentName,
          region: region,
          cta_location: ctaLocation || 'telefone',
          origin_code: originCode,
          lead_code: leadCode
        });
        return;
      }

      // 3. Download direto de Book PDF (ignora botões que abrem o formulário antes de liberar o PDF)
      if (/\.pdf(\?.*)?$/i.test(href) && !link.classList.contains('btn-book-download-action') && link.hasAttribute('download')) {
        const fileName = href.split('/').pop().split('?')[0];
        trackEvent('book_download', {
          development_name: developmentName,
          region: region,
          cta_location: ctaLocation || 'workshop_book_download',
          origin_code: originCode || getOriginCode(developmentName || region || 'BOOK', 'book'),
          lead_code: leadCode,
          file_name: fileName
        });
        return;
      }

      // 4. Links de saída para o site da Emplavi
      if (/^https?:\/\/(www\.)?emplavi\.com\.br\b/i.test(href)) {
        trackEvent('outbound_emplavi_click', {
          development_name: developmentName,
          region: region,
          cta_location: ctaLocation || 'link_externo_emplavi',
          destination_url: href
        });
      }
    });
  }

  /* ==========================================================================
     6. INTERFACE DO BANNER DE COOKIES & MODAL DE PREFERÊNCIAS (LGPD)
     ========================================================================== */
  function createConsentUI() {
    if (document.getElementById('siCookieBanner')) return;

    const container = document.createElement('div');
    container.innerHTML = `
      <aside id="siCookieBanner" class="si-cookie-banner" role="dialog" aria-live="polite" aria-label="Preferências de cookies e privacidade" hidden>
        <div class="si-cookie-banner-inner">
          <div class="si-cookie-copy">
            <strong class="si-cookie-title">Sua privacidade neste site</strong>
            <p class="si-cookie-text">
              Usamos cookies essenciais para o funcionamento do site e, com a sua permissão, cookies de medição e marketing para entender quais empreendimentos interessam mais e melhorar o atendimento. Você pode escolher agora ou mudar quando quiser.
            </p>
          </div>
          <div class="si-cookie-actions">
            <button type="button" class="si-cookie-btn si-cookie-btn-ghost" id="siCookieCustomizeBtn">Personalizar</button>
            <button type="button" class="si-cookie-btn si-cookie-btn-outline" id="siCookieRejectBtn">Apenas essenciais</button>
            <button type="button" class="si-cookie-btn si-cookie-btn-primary" id="siCookieAcceptAllBtn">Aceitar todos</button>
          </div>
        </div>
      </aside>

      <div id="siCookieModal" class="si-cookie-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="siCookieModalTitle" hidden>
        <div class="si-cookie-modal-card">
          <div class="si-cookie-modal-header">
            <h3 id="siCookieModalTitle">Preferências de Cookies</h3>
            <button type="button" class="si-cookie-modal-close" id="siCookieModalClose" aria-label="Fechar preferências de cookies">✕</button>
          </div>
          <p class="si-cookie-modal-intro">
            Escolha quais categorias você autoriza. Cookies de medição e marketing só são ativados após o seu consentimento.
          </p>

          <div class="si-cookie-category">
            <div class="si-cookie-cat-info">
              <strong>Cookies essenciais</strong>
              <span>Necessários para o funcionamento do site e para lembrar sua escolha de privacidade.</span>
            </div>
            <span class="si-cookie-always-on">Sempre ativo</span>
          </div>

          <label class="si-cookie-category si-cookie-toggle-row" for="siToggleAnalytics">
            <div class="si-cookie-cat-info">
              <strong>Estatísticas e medição (Analytics)</strong>
              <span>Ajuda a medir visitas, páginas e empreendimentos mais procurados (Google Analytics / Tag Manager).</span>
            </div>
            <input type="checkbox" id="siToggleAnalytics" class="si-cookie-checkbox">
          </label>

          <label class="si-cookie-category si-cookie-toggle-row" for="siToggleMarketing">
            <div class="si-cookie-cat-info">
              <strong>Marketing e campanhas</strong>
              <span>Ajuda a medir o resultado de anúncios no Instagram, Facebook e Google (Meta Pixel).</span>
            </div>
            <input type="checkbox" id="siToggleMarketing" class="si-cookie-checkbox">
          </label>

          <div class="si-cookie-modal-footer">
            <button type="button" class="si-cookie-btn si-cookie-btn-outline" id="siCookieModalRejectBtn">Apenas essenciais</button>
            <button type="button" class="si-cookie-btn si-cookie-btn-primary" id="siCookieSavePrefsBtn">Salvar preferências</button>
          </div>
        </div>
      </div>
    `;

    document.body.appendChild(container);

    const banner = document.getElementById('siCookieBanner');
    const modal = document.getElementById('siCookieModal');
    const toggleAnalytics = document.getElementById('siToggleAnalytics');
    const toggleMarketing = document.getElementById('siToggleMarketing');

    function hideBanner() {
      if (banner) banner.hidden = true;
    }

    function showBanner() {
      if (banner) banner.hidden = false;
    }

    function openPreferencesModal() {
      if (!modal) return;
      toggleAnalytics.checked = currentConsent ? Boolean(currentConsent.analytics) : true;
      toggleMarketing.checked = currentConsent ? Boolean(currentConsent.marketing) : true;
      modal.hidden = false;
      document.body.style.overflow = 'hidden';
      const closeBtn = document.getElementById('siCookieModalClose');
      if (closeBtn) closeBtn.focus();
    }

    function closePreferencesModal() {
      if (!modal) return;
      modal.hidden = true;
      document.body.style.overflow = '';
    }

    document.getElementById('siCookieAcceptAllBtn').addEventListener('click', () => {
      saveConsent(true, true);
      hideBanner();
      closePreferencesModal();
    });

    document.getElementById('siCookieRejectBtn').addEventListener('click', () => {
      saveConsent(false, false);
      hideBanner();
      closePreferencesModal();
    });

    document.getElementById('siCookieCustomizeBtn').addEventListener('click', () => {
      openPreferencesModal();
    });

    document.getElementById('siCookieModalClose').addEventListener('click', () => {
      closePreferencesModal();
    });

    document.getElementById('siCookieModalRejectBtn').addEventListener('click', () => {
      saveConsent(false, false);
      hideBanner();
      closePreferencesModal();
    });

    document.getElementById('siCookieSavePrefsBtn').addEventListener('click', () => {
      saveConsent(toggleAnalytics.checked, toggleMarketing.checked);
      hideBanner();
      closePreferencesModal();
    });

    modal.addEventListener('click', (e) => {
      if (e.target === modal) closePreferencesModal();
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && modal && !modal.hidden) {
        closePreferencesModal();
      }
    });

    document.addEventListener('click', (e) => {
      const trigger = e.target.closest('[data-open-cookie-settings]');
      if (trigger) {
        e.preventDefault();
        openPreferencesModal();
      }
    });

    if (!currentConsent) {
      showBanner();
    }

    window.SalgueiroTracking.openCookieSettings = openPreferencesModal;
  }

  /* ==========================================================================
     7. INICIALIZAÇÃO
     ========================================================================== */
  function loadPublicConfigFallback(onLoaded) {
    if (window.__SI_CONFIG__) {
      if (typeof onLoaded === 'function') onLoaded();
      return;
    }
    if (typeof fetch !== 'function') {
      if (typeof onLoaded === 'function') onLoaded();
      return;
    }
    fetch('/api/public-config', { cache: 'no-store' })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) runtimeConfig = Object.assign(runtimeConfig, data);
      })
      .catch(() => {})
      .finally(() => {
        if (typeof onLoaded === 'function') onLoaded();
      });
  }

  function init() {
    initGoogleConsentModeDefault();
    currentConsent = loadStoredConsent();
    loadAttribution();
    setupAutomaticClickTracking();
    createConsentUI();

    loadPublicConfigFallback(() => {
      if (currentConsent) {
        applyConsentToVendors(currentConsent);
      }

      debugLog('Inicializado (Fase 1)', {
        config: {
          gaConfigured: Boolean(runtimeConfig.gaMeasurementId),
          gtmConfigured: Boolean(runtimeConfig.gtmId),
          metaConfigured: Boolean(runtimeConfig.metaPixelId)
        },
        consent: currentConsent,
        attribution: getAttributionData()
      });
    });
  }

  window.SalgueiroTracking = {
    WHATSAPP_NUMBER,
    getOriginCode,
    buildWhatsAppMessage,
    buildWhatsAppUrl,
    trackEvent,
    getAttributionData,
    getConsent: () => (currentConsent ? Object.assign({}, currentConsent) : null),
    setConsent: saveConsent,
    hasConsent,
    getEventHistory: () => eventHistory.slice(),
    openCookieSettings: () => {}
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
