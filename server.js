const http = require('http');
const https = require('https');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { syncEmplaviBlog } = require('./update_blog');

// Carrega .env local (apenas para desenvolvimento no computador do dono)
(function loadLocalEnv() {
  const envPath = path.join(__dirname, '.env');
  if (!fs.existsSync(envPath)) return;
  try {
    const lines = fs.readFileSync(envPath, 'utf8').split(/\r?\n/);
    for (const raw of lines) {
      const line = raw.trim();
      if (!line || line.startsWith('#') || !line.includes('=')) continue;
      const idx = line.indexOf('=');
      const k = line.slice(0, idx).trim();
      const v = line.slice(idx + 1).trim().replace(/^["']|["']$/g, '');
      if (k && !(k in process.env)) process.env[k] = v;
    }
  } catch (_) {}
})();

let PORT = parseInt(process.env.PORT || '9001', 10);
const HOST = '127.0.0.1';
const BASE_DIR = __dirname;
const BOOKS_DIR = path.join(BASE_DIR, 'books');
const SIGNING_SECRET = (process.env.APP_SECRET_KEY && process.env.APP_SECRET_KEY.length >= 16)
  ? process.env.APP_SECRET_KEY
  : crypto.randomBytes(32).toString('hex');

const CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
const EMAIL_REGEX = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}$/;
const rateBuckets = new Map();

const MIME_TYPES = {
  '.html': 'text/html; charset=UTF-8',
  '.css': 'text/css; charset=UTF-8',
  '.js': 'application/javascript; charset=UTF-8',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.jfif': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.webp': 'image/webp',
  '.ico': 'image/x-icon',
  '.json': 'application/json; charset=UTF-8',
  '.pdf': 'application/pdf',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.mp4': 'video/mp4'
};

const BLOCKED_FILES = new Set([
  'app.py', 'lead_service.py', 'seo_pages.py', 'crm_service.py',
  'crm_import_service.py', 'admin_routes.py', 'admin.html',
  'server.js', 'update_blog.js',
  'requirements.txt', 'package.json', 'package-lock.json', '.env', '.env.example'
]);

function loadCatalog() {
  return JSON.parse(fs.readFileSync(path.join(BASE_DIR, 'data', 'catalog.json'), 'utf8'));
}

function escHtml(v) {
  return String(v || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function waLink(originCode, body) {
  const msg = `Olá, vim pelo site Salgueiro Imóveis [${originCode}] ${body}`;
  return `https://wa.me/5561982063039?text=${encodeURIComponent(msg)}`;
}

function renderLocalRegionPage(slug) {
  const catalog = loadCatalog();
  const region = catalog.regions.find(r => r.slug === slug);
  if (!region) return null;
  const cfg = getLocalPublicConfig();
  const siteUrl = cfg.siteUrl;
  const canonical = `${siteUrl}/regiao/${region.slug}`;
  const devs = catalog.developments.filter(d => d.regionSlug === slug);
  const cards = devs.map(d => {
    const code = `SI-${d.codeSlug}-TABELA`;
    return `<article class="emplavi-card">
      <div class="card-region-top-bar">${escHtml(region.name.toUpperCase())}</div>
      <a href="/empreendimento/${escHtml(d.slug)}" class="emplavi-card-media" style="display:block;">
        <img src="/${encodeURIComponent(d.image)}" alt="Fachada do ${escHtml(d.name)} Emplavi em ${escHtml(d.label)}" loading="lazy">
        <span class="card-tag-status ${escHtml(d.statusClass)}">${escHtml(d.statusText)}</span>
      </a>
      <div class="emplavi-card-body">
        <div class="card-emplavi-label">${escHtml(d.label)}</div>
        <h2 class="card-prop-title"><a href="/empreendimento/${escHtml(d.slug)}" style="color:inherit;">${escHtml(d.name)}</a></h2>
        <div class="card-mini-divider"></div>
        <p class="card-prop-subtitle">${escHtml(d.cardSubtitle)}</p>
        <div class="card-specs-emplavi">
          <span class="spec-tag"><span class="spec-text">${escHtml(d.area)}</span></span>
          <span class="spec-tag"><span class="spec-text">${escHtml(d.rooms)}</span></span>
          <span class="spec-tag"><span class="spec-text">${escHtml(d.parking)}</span></span>
        </div>
        <p class="card-prop-text">${escHtml(d.description)}</p>
        <div class="card-footer-actions">
          <a href="/empreendimento/${escHtml(d.slug)}" class="btn btn-outline-navy btn-card-details">Ver Página</a>
          <a href="${escHtml(waLink(code, `e quero a tabela do ${d.name}.`))}" class="btn btn-emplavi-primary btn-card-wa" target="_blank" rel="noopener"
             data-development="${escHtml(d.name)}" data-region="${escHtml(d.region)}" data-cta-location="pagina_regiao_card" data-origin-code="${escHtml(code)}" data-action="tabela">Tabela & WhatsApp</a>
        </div>
      </div>
    </article>`;
  }).join('');
  const schema = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Início', item: `${siteUrl}/` },
      { '@type': 'ListItem', position: 2, name: region.name, item: canonical }
    ]
  });
  return `<!DOCTYPE html><html lang="pt-BR"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
  <title>${escHtml(region.seoTitle)}</title><meta name="description" content="${escHtml(region.seoDescription)}">
  <link rel="canonical" href="${escHtml(canonical)}"><meta property="og:title" content="${escHtml(region.seoTitle)}">
  <meta property="og:description" content="${escHtml(region.seoDescription)}"><meta property="og:url" content="${escHtml(canonical)}">
  <meta property="og:image" content="${escHtml(`${siteUrl}/${encodeURIComponent(region.heroImage)}`)}">
  <link rel="stylesheet" href="/style.css"><script type="application/ld+json">${schema}</script></head>
  <body class="emplavi-theme"><header class="site-header"><div class="header-container"><a href="/" class="brand"><div class="brand-logo-wrap"><img src="/logo-credenciado.png" alt="Corretor Credenciado Emplavi" class="brand-emplavi-logo"><span class="brand-divider-v"></span><div class="brand-agent-info"><span class="brand-agent-name">Leonardo Salgueiro</span><span class="brand-agent-role"><span class="status-dot"></span> Corretor Credenciado Emplavi</span></div></div></a><nav class="desktop-nav"><a href="/regiao/noroeste" class="nav-item">Noroeste</a><a href="/regiao/sudoeste-quadra-500" class="nav-item">Quadra 500</a><a href="/regiao/guara" class="nav-item">Guará</a><a href="/" class="nav-item">Catálogo</a></nav></div></header>
  <div class="emplavi-top-banner"><div class="container banner-inner"><nav class="emplavi-breadcrumbs"><a href="/" style="color:inherit;text-decoration:underline;">Início</a> » <span class="breadcrumb-current">${escHtml(region.name)}</span></nav><h1 class="banner-title">${escHtml(region.headline)}</h1><p class="banner-subtitle">${escHtml(region.intro)}</p></div></div>
  <main class="si-seo-main"><section class="section-portfolio"><div class="container"><div class="properties-grid-emplavi">${cards}</div></div></section></main>
  <script src="/tracking.js"></script><script src="/lead-form.js"></script></body></html>`;
}

function renderLocalDevPage(slug) {
  const catalog = loadCatalog();
  const d = catalog.developments.find(item => item.slug === slug);
  if (!d) return null;
  const region = catalog.regions.find(r => r.slug === d.regionSlug);
  const regionName = region ? region.name : d.region;
  const cfg = getLocalPublicConfig();
  const siteUrl = cfg.siteUrl;
  const canonical = `${siteUrl}/empreendimento/${d.slug}`;
  const codeTabela = `SI-${d.codeSlug}-TABELA`;
  const bookBtn = d.bookFile
    ? `<button type="button" class="btn btn-outline-navy btn-block btn-book-download-action" data-book-file="${escHtml(d.bookFile)}" data-development="${escHtml(d.name)}" data-region="${escHtml(d.region)}" data-origin-code="SI-${escHtml(d.codeSlug)}-BOOK" data-action="book">Baixar Book Oficial em PDF</button>`
    : '';
  const schema = JSON.stringify({
    '@context': 'https://schema.org',
    '@type': 'ApartmentComplex',
    name: d.name,
    description: d.description,
    url: canonical
  });
  return `<!DOCTYPE html><html lang="pt-BR"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
  <title>${escHtml(d.seoTitle)}</title><meta name="description" content="${escHtml(d.seoDescription)}">
  <link rel="canonical" href="${escHtml(canonical)}"><meta property="og:title" content="${escHtml(d.seoTitle)}">
  <meta property="og:description" content="${escHtml(d.seoDescription)}"><meta property="og:url" content="${escHtml(canonical)}">
  <meta property="og:image" content="${escHtml(`${siteUrl}/${encodeURIComponent(d.image)}`)}">
  <link rel="stylesheet" href="/style.css"><script type="application/ld+json">${schema}</script></head>
  <body class="emplavi-theme"><header class="site-header"><div class="header-container"><a href="/" class="brand"><div class="brand-logo-wrap"><img src="/logo-credenciado.png" alt="Corretor Credenciado Emplavi" class="brand-emplavi-logo"><span class="brand-divider-v"></span><div class="brand-agent-info"><span class="brand-agent-name">Leonardo Salgueiro</span><span class="brand-agent-role"><span class="status-dot"></span> Corretor Credenciado Emplavi</span></div></div></a><nav class="desktop-nav"><a href="/regiao/noroeste" class="nav-item">Noroeste</a><a href="/regiao/sudoeste-quadra-500" class="nav-item">Quadra 500</a><a href="/regiao/guara" class="nav-item">Guará</a><a href="/" class="nav-item">Catálogo</a></nav></div></header>
  <div class="emplavi-top-banner"><div class="container banner-inner"><nav class="emplavi-breadcrumbs"><a href="/" style="color:inherit;text-decoration:underline;">Início</a> » <a href="/regiao/${escHtml(d.regionSlug)}" style="color:inherit;text-decoration:underline;">${escHtml(regionName)}</a> » <span class="breadcrumb-current">${escHtml(d.name)}</span></nav><h1 class="banner-title">${escHtml(d.name)}</h1><p class="banner-subtitle">${escHtml(d.label)} · ${escHtml(d.rooms)} · ${escHtml(d.area)}</p></div></div>
  <main class="si-seo-main"><section class="si-dev-detail-section"><div class="container"><div class="si-dev-detail-grid"><div class="si-dev-media-col"><div class="si-dev-hero-frame"><img src="/${encodeURIComponent(d.image)}" alt="Fachada ${escHtml(d.name)}"><span class="card-tag-status ${escHtml(d.statusClass)}">${escHtml(d.statusText)}</span></div><div class="si-dev-copy-block"><h2>Sobre o ${escHtml(d.name)}</h2><p>${escHtml(d.description)}</p></div></div><aside class="si-dev-cta-col"><div class="si-dev-cta-card"><h3>${escHtml(d.name)}</h3><div class="si-dev-cta-buttons"><button type="button" class="btn btn-emplavi-primary btn-block" data-open-lead-form="tabela" data-development="${escHtml(d.name)}">Solicitar Tabela & Simulação</button>${bookBtn}<a href="${escHtml(waLink(codeTabela, `e quero a tabela do ${d.name}.`))}" class="btn btn-wa-green btn-block" target="_blank" rel="noopener" data-development="${escHtml(d.name)}" data-region="${escHtml(d.region)}" data-origin-code="${escHtml(codeTabela)}" data-action="tabela">Pedir Tabela no WhatsApp</a></div></div></aside></div></div></section></main>
  <script src="/tracking.js"></script><script src="/lead-form.js"></script></body></html>`;
}

function getLocalPublicConfig() {
  return {
    siteUrl: (process.env.SITE_URL || 'https://salgueiroimoveis.com').trim().replace(/\/+$/, ''),
    gaMeasurementId: (process.env.GA_MEASUREMENT_ID || '').trim(),
    gtmId: (process.env.GTM_ID || '').trim(),
    metaPixelId: (process.env.META_PIXEL_ID || '').trim(),
    debug: /^(1|true|yes|on)$/i.test(process.env.ANALYTICS_DEBUG || '')
  };
}

function generateCode(prefix = 'SI') {
  const now = new Date();
  const ym = String(now.getUTCFullYear()).slice(-2) + String(now.getUTCMonth() + 1).padStart(2, '0');
  let suffix = '';
  for (let i = 0; i < 4; i++) {
    suffix += CODE_ALPHABET[crypto.randomInt(0, CODE_ALPHABET.length)];
  }
  return `${prefix}-${ym}-${suffix}`;
}

function normalizeBrWhatsApp(raw) {
  let digits = String(raw || '').replace(/\D/g, '');
  if (digits.startsWith('55') && (digits.length === 12 || digits.length === 13)) {
    digits = digits.slice(2);
  }
  if (digits.length !== 10 && digits.length !== 11) {
    return { error: 'Informe um WhatsApp válido com DDD (ex.: (61) 98206-3039).' };
  }
  const ddd = parseInt(digits.slice(0, 2), 10);
  if (ddd < 11 || ddd > 99) return { error: 'O DDD informado não parece válido.' };
  if (new Set(digits.slice(2)).size === 1) return { error: 'Informe um número de WhatsApp real.' };
  if (digits.length === 11 && digits[2] !== '9') {
    return { error: 'Celulares com 11 dígitos devem começar com 9 após o DDD.' };
  }
  const display = digits.length === 11
    ? `(${digits.slice(0, 2)}) ${digits.slice(2, 7)}-${digits.slice(7)}`
    : `(${digits.slice(0, 2)}) ${digits.slice(2, 6)}-${digits.slice(6)}`;
  return { normalized: `55${digits}`, display };
}

function getValidBooks() {
  if (!fs.existsSync(BOOKS_DIR)) return new Set();
  return new Set(fs.readdirSync(BOOKS_DIR).filter(f => f.toLowerCase().endsWith('.pdf')));
}

function signBookToken(fileName, leadCode) {
  const exp = Math.floor(Date.now() / 1000) + 7200;
  const sig = crypto.createHmac('sha256', SIGNING_SECRET)
    .update(`${fileName}|${leadCode}|${exp}`)
    .digest('hex')
    .slice(0, 32);
  return `${exp}.${sig}`;
}

function verifyBookToken(fileName, leadCode, token) {
  if (!fileName || !leadCode || !token || !token.includes('.')) return false;
  if (!getValidBooks().has(fileName)) return false;
  const [expStr, sig] = token.split('.');
  const exp = parseInt(expStr, 10);
  if (!exp || exp < Math.floor(Date.now() / 1000)) return false;
  const expected = crypto.createHmac('sha256', SIGNING_SECRET)
    .update(`${fileName}|${leadCode}|${exp}`)
    .digest('hex')
    .slice(0, 32);
  if (sig.length !== expected.length) return false;
  return crypto.timingSafeEqual(Buffer.from(sig), Buffer.from(expected));
}

function checkRateLimit(ip, scope) {
  const maxReq = parseInt(process.env.LEAD_RATE_LIMIT_MAX || '5', 10);
  const winMs = parseInt(process.env.LEAD_RATE_LIMIT_WINDOW_SECONDS || '600', 10) * 1000;
  const key = `${scope}:${ip}`;
  const now = Date.now();
  const list = (rateBuckets.get(key) || []).filter(ts => (now - ts) < winMs);
  if (list.length >= maxReq) {
    rateBuckets.set(key, list);
    return { allowed: false, retryAfter: Math.max(1, Math.ceil((winMs - (now - list[0])) / 1000)) };
  }
  list.push(now);
  rateBuckets.set(key, list);
  return { allowed: true, retryAfter: 0 };
}

function readJsonBody(req) {
  return new Promise((resolve, reject) => {
    let raw = '';
    req.on('data', chunk => {
      raw += chunk;
      if (raw.length > 64 * 1024) {
        reject(new Error('payload_too_large'));
        req.destroy();
      }
    });
    req.on('end', () => {
      try {
        resolve(JSON.parse(raw || '{}'));
      } catch (e) {
        reject(e);
      }
    });
    req.on('error', reject);
  });
}

function insertSupabase(table, row) {
  return new Promise((resolve) => {
    const url = (process.env.SUPABASE_URL || '').trim().replace(/\/+$/, '');
    const key = (process.env.SUPABASE_SERVICE_ROLE_KEY || '').trim();
    if (!url || !key || !url.startsWith('https://')) {
      return resolve({ ok: false, errorCode: 'database_not_configured' });
    }
    const target = new URL(`${url}/rest/v1/${table}`);
    const body = Buffer.from(JSON.stringify(row), 'utf8');
    const req = https.request(target, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Content-Length': body.length,
        'apikey': key,
        'Authorization': `Bearer ${key}`,
        'Prefer': 'return=representation'
      },
      timeout: 8000
    }, (res) => {
      let data = '';
      res.on('data', d => { data += d; });
      res.on('end', () => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          try {
            const parsed = JSON.parse(data || '[]');
            return resolve({ ok: true, record: Array.isArray(parsed) ? parsed[0] : parsed });
          } catch (_) {
            return resolve({ ok: true, record: null });
          }
        }
        resolve({ ok: false, errorCode: `db_http_${res.statusCode}` });
      });
    });
    req.on('error', () => resolve({ ok: false, errorCode: 'db_connection_error' }));
    req.on('timeout', () => { req.destroy(); resolve({ ok: false, errorCode: 'db_timeout' }); });
    req.write(body);
    req.end();
  });
}

function sendJson(res, status, data, extraHeaders = {}) {
  res.writeHead(status, Object.assign({
    'Content-Type': 'application/json; charset=UTF-8',
    'Cache-Control': 'no-store'
  }, extraHeaders));
  res.end(JSON.stringify(data));
}

const server = http.createServer(async (req, res) => {
  const urlObj = new URL(req.url, `http://${HOST}:${PORT}`);
  let safePath = decodeURIComponent(urlObj.pathname);

  if (safePath === '/api/public-config') {
    return sendJson(res, 200, getLocalPublicConfig());
  }

  if (safePath === '/health') {
    return sendJson(res, 200, { status: 'ok' });
  }

  if (safePath === '/api/leads' && req.method === 'POST') {
    let payload;
    try {
      payload = await readJsonBody(req);
    } catch (_) {
      return sendJson(res, 400, { ok: false, errors: ['Formato de envio inválido.'] });
    }
    if (String(payload.website || payload.company_url || '').trim()) {
      return sendJson(res, 200, { ok: true, ignored: true });
    }
    const ip = (req.headers['x-forwarded-for'] || req.socket.remoteAddress || 'local').toString().split(',')[0].trim();
    const rl = checkRateLimit(ip, 'lead');
    if (!rl.allowed) {
      return sendJson(res, 429, {
        ok: false,
        rate_limited: true,
        retry_after: rl.retryAfter,
        errors: ['Você atingiu o limite temporário de envios. Aguarde alguns minutos ou fale direto pelo WhatsApp.']
      }, { 'Retry-After': String(rl.retryAfter) });
    }

    const errors = [];
    const nome = String(payload.nome || '').replace(/\s+/g, ' ').trim().slice(0, 120);
    if (nome.length < 2) errors.push('Informe seu nome completo (mínimo 2 caracteres).');
    const wa = normalizeBrWhatsApp(payload.whatsapp);
    if (wa.error) errors.push(wa.error);
    const email = String(payload.email || '').trim().toLowerCase().slice(0, 160);
    if (email && !EMAIL_REGEX.test(email)) errors.push('O e-mail informado não parece válido.');
    if (payload.consent_contact !== true) errors.push('É necessário autorizar o contato para receber o material solicitado.');
    if (errors.length) return sendJson(res, 422, { ok: false, errors });

    const leadCode = generateCode('SI');
    const validBooks = getValidBooks();
    const rawBook = path.basename(String(payload.book_file || '').replace(/\\/g, '/'));
    const bookFile = validBooks.has(rawBook) ? rawBook : '';
    const bookToken = bookFile ? signBookToken(bookFile, leadCode) : '';
    const bookDownloadUrl = bookFile
      ? `/api/books/download?file=${encodeURIComponent(bookFile)}&lead_code=${encodeURIComponent(leadCode)}&token=${encodeURIComponent(bookToken)}`
      : '';

    const empreendimento = String(payload.empreendimento || '').trim().slice(0, 120) || 'Ainda estou escolhendo / Indicação do corretor';
    const regiao = String(payload.regiao || '').trim().slice(0, 80) || 'Brasília';
    const tipoSolicitacao = String(payload.tipo_solicitacao || 'tabela').trim().toLowerCase();
    const originCode = String(payload.origin_code || 'SI-SITE-TABELA').trim().slice(0, 60);
    const attr = (payload.attribution && typeof payload.attribution === 'object') ? payload.attribution : {};

    const dbRes = await insertSupabase('leads', {
      lead_code: leadCode,
      nome,
      whatsapp_normalized: wa.normalized,
      whatsapp_display: wa.display,
      email: email || null,
      empreendimento,
      regiao,
      objetivo: String(payload.objetivo || 'Ainda avaliando').trim(),
      melhor_horario: String(payload.melhor_horario || '').trim() || null,
      tipo_solicitacao: tipoSolicitacao,
      book_downloaded_file: bookFile || null,
      origem: 'site_salgueiro',
      utm_source: attr.utm_source || 'direto',
      utm_medium: attr.utm_medium || 'none',
      utm_campaign: attr.utm_campaign || null,
      landing_page: attr.landing_page || '/',
      referrer: attr.referrer || 'direto',
      cta_location: String(payload.cta_location || 'formulario_site').slice(0, 80),
      origin_code: originCode,
      consent_contact: true,
      consent_marketing: payload.consent_marketing === true,
      status: 'Novo',
      responsavel: 'Leonardo Salgueiro'
    });

    return sendJson(res, dbRes.ok ? 201 : 200, {
      ok: true,
      saved_to_db: dbRes.ok,
      fallback_whatsapp: !dbRes.ok,
      lead_code: leadCode,
      empreendimento,
      regiao,
      tipo_solicitacao: tipoSolicitacao,
      origin_code: originCode,
      book_download_url: bookDownloadUrl,
      book_file: bookFile,
      message: dbRes.ok
        ? 'Solicitação registrada com sucesso!'
        : 'Não foi possível salvar no sistema agora, mas você pode continuar imediatamente no WhatsApp sem perder seu atendimento.'
    });
  }

  if (safePath === '/api/books/download' && req.method === 'GET') {
    const fileName = path.basename(urlObj.searchParams.get('file') || '');
    const leadCode = (urlObj.searchParams.get('lead_code') || '').trim();
    const token = (urlObj.searchParams.get('token') || '').trim();
    if (!verifyBookToken(fileName, leadCode, token)) {
      res.writeHead(302, { Location: '/#workshop' });
      return res.end();
    }
    const pdfPath = path.join(BOOKS_DIR, fileName);
    res.writeHead(200, {
      'Content-Type': 'application/pdf',
      'Content-Disposition': `attachment; filename="${fileName}"`,
      'Cache-Control': 'private, no-store'
    });
    return fs.createReadStream(pdfPath).pipe(res);
  }

  if (safePath.startsWith('/books/')) {
    res.writeHead(302, { Location: '/#workshop' });
    return res.end();
  }

  if (safePath === '/api/lgpd-request' && req.method === 'POST') {
    let payload;
    try {
      payload = await readJsonBody(req);
    } catch (_) {
      return sendJson(res, 400, { ok: false, errors: ['Formato de envio inválido.'] });
    }
    if (String(payload.website || '').trim()) return sendJson(res, 200, { ok: true, ignored: true });
    const errors = [];
    const nome = String(payload.nome || '').trim();
    if (nome.length < 2) errors.push('Informe seu nome completo.');
    const rawWa = String(payload.whatsapp || '').trim();
    const rawEmail = String(payload.email || '').trim().toLowerCase();
    if (!rawWa && !rawEmail) errors.push('Informe seu WhatsApp ou e-mail para localizarmos seu cadastro.');
    if (rawEmail && !EMAIL_REGEX.test(rawEmail)) errors.push('O e-mail informado não parece válido.');
    if (errors.length) return sendJson(res, 422, { ok: false, errors });

    const protocol = generateCode('LGPD');
    return sendJson(res, 200, {
      ok: true,
      saved_to_db: false,
      protocol,
      message: `Protocolo de referência ${protocol} gerado. Envie também pelo WhatsApp oficial (61) 98206-3039 para atendimento imediato.`
    });
  }

  if (safePath === '/api/blog-posts') {
    try {
      const data = await syncEmplaviBlog();
      return sendJson(res, 200, data);
    } catch (err) {
      const fallbackPath = path.join(BASE_DIR, 'blog-posts.json');
      if (fs.existsSync(fallbackPath)) {
        res.writeHead(200, { 'Content-Type': 'application/json; charset=UTF-8' });
        return res.end(fs.readFileSync(fallbackPath, 'utf8'));
      }
      return sendJson(res, 500, { error: err.message });
    }
  }

  if (safePath === '/admin' || safePath === '/admin/') {
    const adminHtmlPath = path.join(BASE_DIR, 'admin.html');
    res.writeHead(200, {
      'Content-Type': 'text/html; charset=UTF-8',
      'Cache-Control': 'no-store',
      'X-Robots-Tag': 'noindex, nofollow'
    });
    return fs.createReadStream(adminHtmlPath).pipe(res);
  }

  if (safePath === '/sitemap.xml') {
    const catalog = loadCatalog();
    const base = getLocalPublicConfig().siteUrl;
    const today = new Date().toISOString().slice(0, 10);
    const urls = [
      `${base}/`,
      `${base}/politica-de-privacidade`,
      `${base}/termos-de-uso`,
      ...catalog.regions.map(r => `${base}/regiao/${r.slug}`),
      ...catalog.developments.map(d => `${base}/empreendimento/${d.slug}`)
    ];
    const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.map(u => `  <url><loc>${escHtml(u)}</loc><lastmod>${today}</lastmod></url>`).join('\n')}\n</urlset>\n`;
    res.writeHead(200, { 'Content-Type': 'application/xml; charset=UTF-8' });
    return res.end(xml);
  }

  if (safePath === '/robots.txt') {
    const base = getLocalPublicConfig().siteUrl;
    res.writeHead(200, { 'Content-Type': 'text/plain; charset=UTF-8' });
    return res.end(`User-agent: *\nAllow: /\nDisallow: /admin\nDisallow: /api/\n\nSitemap: ${base}/sitemap.xml\n`);
  }

  if (safePath === '/regiao/quadra-500' || safePath === '/regiao/quadra-500/') {
    res.writeHead(301, { Location: '/regiao/sudoeste-quadra-500' });
    return res.end();
  }

  const regMatch = safePath.match(/^\/regiao\/([a-z0-9-]+)\/?$/);
  if (regMatch) {
    const html = renderLocalRegionPage(regMatch[1]);
    if (!html) { res.writeHead(404); return res.end('404 Região Não Encontrada'); }
    res.writeHead(200, { 'Content-Type': 'text/html; charset=UTF-8' });
    return res.end(html);
  }

  const devMatch = safePath.match(/^\/empreendimento\/([a-z0-9-]+)\/?$/);
  if (devMatch) {
    const html = renderLocalDevPage(devMatch[1]);
    if (!html) { res.writeHead(404); return res.end('404 Empreendimento Não Encontrado'); }
    res.writeHead(200, { 'Content-Type': 'text/html; charset=UTF-8' });
    return res.end(html);
  }

  if (safePath === '/' || safePath === '') safePath = '/index.html';
  if (safePath === '/politica-de-privacidade' || safePath === '/politica-de-privacidade/') safePath = '/politica-de-privacidade.html';
  if (safePath === '/termos-de-uso' || safePath === '/termos-de-uso/') safePath = '/termos-de-uso.html';

  const cleanRel = safePath.replace(/^\/+/, '');
  const parts = cleanRel.split('/');
  if (parts.some(p => p.startsWith('.') || p === '..') || parts[0] === 'supabase' || parts[0] === 'data' || BLOCKED_FILES.has(parts[parts.length - 1].toLowerCase())) {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=UTF-8' });
    return res.end('404 Arquivo Não Encontrado');
  }

  const filePath = path.normalize(path.join(BASE_DIR, cleanRel));
  if (!filePath.startsWith(BASE_DIR)) {
    res.writeHead(403, { 'Content-Type': 'text/plain; charset=UTF-8' });
    return res.end('403 Acesso Negado');
  }

  fs.stat(filePath, (err, stats) => {
    if (err || !stats.isFile()) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=UTF-8' });
      return res.end('404 Arquivo Não Encontrado');
    }

    const ext = path.extname(filePath).toLowerCase();
    const contentType = MIME_TYPES[ext] || 'application/octet-stream';

    res.writeHead(200, {
      'Content-Type': contentType,
      'Cache-Control': 'no-cache'
    });
    fs.createReadStream(filePath).pipe(res);
  });
});

function startServer(portToTry) {
  server.listen(portToTry, HOST, () => {
    console.log(`\n======================================================`);
    console.log(`[Salgueiro Imóveis — Servidor Local de Testes]`);
    console.log(`> Endereço: http://localhost:${portToTry}`);
    console.log(`======================================================\n`);
  });
}

server.on('error', (err) => {
  if (err.code === 'EACCES' || err.code === 'EADDRINUSE') {
    PORT = 9001;
    setTimeout(() => startServer(PORT), 200);
  } else {
    console.error('Erro no servidor:', err);
  }
});

startServer(PORT);
