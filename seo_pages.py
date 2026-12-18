"""
SALGUEIRO IMÓVEIS — PÁGINAS DEDICADAS DE SEO (REGIÕES, EMPREENDIMENTOS, SITEMAP E ROBOTS)
Fase 3: gera páginas indexáveis usando exclusivamente os dados reais em data/catalog.json.
"""

import html
import json
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
CATALOG_PATH = BASE_DIR / 'data' / 'catalog.json'
WHATSAPP_NUMBER = '5561982063039'


def load_catalog() -> Dict[str, Any]:
    raw = CATALOG_PATH.read_text(encoding='utf-8')
    return json.loads(raw)


def _esc(val: Any) -> str:
    return html.escape(str(val or ''), quote=True)


def _wa_url(origin_code: str, body: str) -> str:
    msg = f'Olá, vim pelo site Salgueiro Imóveis [{origin_code}] {body}'
    return f'https://wa.me/{WHATSAPP_NUMBER}?text={urllib.parse.quote(msg)}'


def _image_url(site_url: str, image_name: str) -> str:
    encoded = urllib.parse.quote(image_name or 'Leonardo_Salgueiro.png')
    return f'{site_url}/{encoded}'


def _render_head(
    title: str,
    description: str,
    canonical_url: str,
    og_image: str,
    schema_ld: Dict[str, Any],
    public_config: Dict[str, Any],
    gsc_token: str,
) -> str:
    config_json = json.dumps(public_config, ensure_ascii=False).replace('<', '\\u003c')
    schema_json = json.dumps(schema_ld, ensure_ascii=False).replace('<', '\\u003c')
    gsc_meta = f'  <meta name="google-site-verification" content="{_esc(gsc_token)}">\n' if gsc_token else ''

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0, viewport-fit=cover">
  <title>{_esc(title)}</title>
  <meta name="description" content="{_esc(description)}">
  <link rel="canonical" href="{_esc(canonical_url)}">
  <meta name="theme-color" content="#1E2F47">
  <meta property="og:locale" content="pt_BR">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="Salgueiro Imóveis · Emplavi Brasília">
  <meta property="og:title" content="{_esc(title)}">
  <meta property="og:description" content="{_esc(description)}">
  <meta property="og:url" content="{_esc(canonical_url)}">
  <meta property="og:image" content="{_esc(og_image)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{_esc(title)}">
  <meta name="twitter:description" content="{_esc(description)}">
  <meta name="twitter:image" content="{_esc(og_image)}">
{gsc_meta}  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Nunito+Sans:wght@400;600;700;800;900&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="/style.css">
  <script type="application/ld+json">{schema_json}</script>
  <script id="si-public-config">window.__SI_CONFIG__ = {config_json};</script>
</head>"""


def _render_header() -> str:
    return """  <a href="#conteudo-principal" class="si-skip-link">Pular para o conteúdo principal</a>
  <header class="site-header" id="header">
    <div class="header-container">
      <a href="/" class="brand">
        <div class="brand-logo-wrap">
          <img src="/logo-credenciado.png" alt="Corretor Credenciado Emplavi" class="brand-emplavi-logo">
          <span class="brand-divider-v"></span>
          <div class="brand-agent-info">
            <span class="brand-agent-name">Leonardo Salgueiro</span>
            <span class="brand-agent-role"><span class="status-dot"></span> Corretor Credenciado Emplavi</span>
          </div>
        </div>
      </a>
      <nav class="desktop-nav" aria-label="Navegação Principal">
        <a href="/regiao/noroeste" class="nav-item">Noroeste</a>
        <a href="/regiao/sudoeste-quadra-500" class="nav-item">Quadra 500</a>
        <a href="/regiao/guara" class="nav-item">Guará</a>
        <a href="/#quiz" class="nav-item">Encontrar Imóvel</a>
        <a href="/#solicitar" class="nav-item">Solicitar Tabela</a>
      </nav>
    </div>
  </header>"""


def _render_footer() -> str:
    wa_footer = _wa_url('SI-RODAPE-GERAL', 'e gostaria de atendimento sobre os empreendimentos Emplavi.')
    return f"""  <footer class="site-footer-emplavi">
    <div class="container">
      <div class="footer-top-grid">
        <div class="footer-brand-column">
          <p class="footer-emplavi-text">
            Leonardo Frausino Salgueiro — Corretor Credenciado Emplavi em Brasília/DF.
          </p>
        </div>
        <div class="footer-col-nav">
          <h4>Páginas por Região</h4>
          <ul>
            <li><a href="/regiao/sudoeste-quadra-500">Sudoeste (Quadra 500)</a></li>
            <li><a href="/regiao/noroeste">Setor Noroeste</a></li>
            <li><a href="/regiao/guara">Guará</a></li>
            <li><a href="/">Catálogo Completo</a></li>
          </ul>
        </div>
        <div class="footer-col-nav">
          <h4>Institucional & LGPD</h4>
          <ul>
            <li><a href="/politica-de-privacidade">Política de Privacidade</a></li>
            <li><a href="/termos-de-uso">Termos de Uso</a></li>
            <li><a href="#cookies" data-open-cookie-settings>Preferências de Cookies</a></li>
          </ul>
        </div>
        <div class="footer-col-contact">
          <h4>Contato Direto</h4>
          <a href="{_esc(wa_footer)}" class="footer-wa-link" target="_blank" rel="noopener"
             data-cta-location="rodape_pagina_seo" data-origin-code="SI-RODAPE-GERAL" data-action="geral">
            <span>WhatsApp: (61) 98206-3039</span>
          </a>
          <p class="footer-addr">Brasília · Distrito Federal</p>
        </div>
      </div>
      <div class="footer-bottom-bar">
        <p>© 2026 Salgueiro Imóveis · Leonardo Frausino Salgueiro.</p>
        <p>Perspectivas artísticas, plantas e condições sujeitas à confirmação na tabela oficial vigente.</p>
      </div>
    </div>
  </footer>
  <script src="/tracking.js"></script>
  <script src="/lead-form.js"></script>"""


def render_region_page(region_slug: str, public_config: Dict[str, Any], gsc_token: str) -> Optional[str]:
    catalog = load_catalog()
    region = next((r for r in catalog['regions'] if r['slug'] == region_slug), None)
    if not region:
        return None

    site_url = public_config.get('siteUrl', 'https://salgueiroimoveis.com').rstrip('/')
    canonical = f"{site_url}/regiao/{region['slug']}"
    devs = [d for d in catalog['developments'] if d['regionSlug'] == region_slug]
    other_regions = [r for r in catalog['regions'] if r['slug'] != region_slug]

    schema_ld = {
        '@context': 'https://schema.org',
        '@graph': [
            {
                '@type': 'BreadcrumbList',
                'itemListElement': [
                    {'@type': 'ListItem', 'position': 1, 'name': 'Início', 'item': f'{site_url}/'},
                    {'@type': 'ListItem', 'position': 2, 'name': region['name'], 'item': canonical},
                ],
            },
            {
                '@type': 'CollectionPage',
                'name': region['headline'],
                'description': region['seoDescription'],
                'url': canonical,
                'about': {
                    '@type': 'RealEstateAgent',
                    'name': 'Leonardo Salgueiro — Corretor Credenciado Emplavi',
                    'areaServed': f"{region['name']}, Brasília - DF",
                    'telephone': '+55-61-98206-3039',
                    'url': f'{site_url}/',
                },
            },
        ],
    }

    cards_html: List[str] = []
    for d in devs:
        origin_code = f"SI-{d['codeSlug']}-TABELA"
        wa_link = _wa_url(origin_code, f"e quero a tabela do {d['name']}.")
        img_src = '/' + urllib.parse.quote(d['image'])
        cards_html.append(f"""
        <article class="emplavi-card">
          <div class="card-region-top-bar">{_esc(region['name'].upper())}</div>
          <a href="/empreendimento/{_esc(d['slug'])}" class="emplavi-card-media" style="display:block;">
            <img src="{img_src}" alt="Fachada do {_esc(d['name'])} Emplavi em {_esc(d['label'])}" loading="lazy">
            <span class="card-tag-status {_esc(d['statusClass'])}">{_esc(d['statusText'])}</span>
          </a>
          <div class="emplavi-card-body">
            <div class="card-emplavi-label">{_esc(d['label'])}</div>
            <h2 class="card-prop-title"><a href="/empreendimento/{_esc(d['slug'])}" style="color:inherit;">{_esc(d['name'])}</a></h2>
            <div class="card-mini-divider"></div>
            <p class="card-prop-subtitle">{_esc(d['cardSubtitle'])}</p>
            <div class="card-specs-emplavi">
              <span class="spec-tag"><span class="spec-text">{_esc(d['area'])}</span></span>
              <span class="spec-tag"><span class="spec-text">{_esc(d['rooms'])}</span></span>
              <span class="spec-tag"><span class="spec-text">{_esc(d['parking'])}</span></span>
            </div>
            <p class="card-prop-text">{_esc(d['description'])}</p>
            <div class="card-footer-actions">
              <a href="/empreendimento/{_esc(d['slug'])}" class="btn btn-outline-navy btn-card-details">Ver Página</a>
              <a href="{_esc(wa_link)}" class="btn btn-emplavi-primary btn-card-wa" target="_blank" rel="noopener"
                 data-development="{_esc(d['name'])}" data-region="{_esc(d['region'])}"
                 data-cta-location="pagina_regiao_card" data-origin-code="{_esc(origin_code)}" data-action="tabela">
                Tabela & WhatsApp
              </a>
            </div>
          </div>
        </article>""")

    region_wa_code = f"SI-{region['shortCode']}-GERAL"
    region_wa = _wa_url(region_wa_code, f"e gostaria de receber opções de empreendimentos Emplavi em {region['name']}.")
    other_links = ''.join(
        f'<a href="/regiao/{_esc(r["slug"])}" class="btn btn-outline-navy">{_esc(r["name"])}</a>'
        for r in other_regions
    )

    head = _render_head(
        region['seoTitle'],
        region['seoDescription'],
        canonical,
        _image_url(site_url, region['heroImage']),
        schema_ld,
        public_config,
        gsc_token,
    )

    return f"""{head}
<body class="emplavi-theme">
{_render_header()}
  <div class="emplavi-top-banner">
    <div class="container banner-inner">
      <nav class="emplavi-breadcrumbs" aria-label="Breadcrumb">
        <a href="/" style="color:inherit;text-decoration:underline;">Início</a> » <span class="breadcrumb-current">{_esc(region['name'])}</span>
      </nav>
      <h1 class="banner-title">{_esc(region['headline'])}</h1>
      <p class="banner-subtitle">{_esc(region['intro'])}</p>
    </div>
  </div>

  <main id="conteudo-principal" class="si-seo-main">
    <section class="section-portfolio">
      <div class="container">
        <div class="si-seo-cta-strip">
          <div>
            <strong>{len(devs)} empreendimentos Emplavi em {_esc(region['name'])}</strong>
            <p>Solicite a tabela atualizada, Book oficial em PDF ou agende uma visita ao Showroom.</p>
          </div>
          <div class="si-seo-cta-actions">
            <button type="button" class="btn btn-emplavi-primary"
                    data-open-lead-form="tabela" data-cta-location="pagina_regiao_topo_form">
              Solicitar Tabela da Região
            </button>
            <a href="{_esc(region_wa)}" class="btn btn-wa-green" target="_blank" rel="noopener"
               data-region="{_esc(region['filterValue'])}" data-cta-location="pagina_regiao_topo_wa"
               data-origin-code="{_esc(region_wa_code)}" data-action="geral">
              Falar no WhatsApp
            </a>
          </div>
        </div>

        <div class="properties-grid-emplavi">
          {''.join(cards_html)}
        </div>

        <div class="si-seo-crosslinks">
          <h3>Explore também outras regiões Emplavi em Brasília</h3>
          <div class="si-seo-crosslinks-row">
            {other_links}
            <a href="/" class="btn btn-outline-navy">Ver Catálogo Completo</a>
          </div>
        </div>
      </div>
    </section>
  </main>
{_render_footer()}
</body>
</html>"""


def render_development_page(dev_slug: str, public_config: Dict[str, Any], gsc_token: str) -> Optional[str]:
    catalog = load_catalog()
    dev = next((d for d in catalog['developments'] if d['slug'] == dev_slug), None)
    if not dev:
        return None
    region = next((r for r in catalog['regions'] if r['slug'] == dev['regionSlug']), None)
    region_name = region['name'] if region else dev['region']

    site_url = public_config.get('siteUrl', 'https://salgueiroimoveis.com').rstrip('/')
    canonical = f"{site_url}/empreendimento/{dev['slug']}"
    region_url = f"{site_url}/regiao/{dev['regionSlug']}"
    img_url = _image_url(site_url, dev['image'])
    img_src = '/' + urllib.parse.quote(dev['image'])

    code_tabela = f"SI-{dev['codeSlug']}-TABELA"
    code_visita = f"SI-{dev['codeSlug']}-VISITA"
    wa_tabela = _wa_url(code_tabela, f"e quero a tabela do {dev['name']}.")
    wa_visita = _wa_url(code_visita, f"e quero agendar uma visita para conhecer o {dev['name']}.")

    related = [
        d for d in catalog['developments']
        if d['regionSlug'] == dev['regionSlug'] and d['slug'] != dev['slug']
    ][:4]

    schema_ld = {
        '@context': 'https://schema.org',
        '@graph': [
            {
                '@type': 'BreadcrumbList',
                'itemListElement': [
                    {'@type': 'ListItem', 'position': 1, 'name': 'Início', 'item': f'{site_url}/'},
                    {'@type': 'ListItem', 'position': 2, 'name': region_name, 'item': region_url},
                    {'@type': 'ListItem', 'position': 3, 'name': dev['name'], 'item': canonical},
                ],
            },
            {
                '@type': 'ApartmentComplex',
                'name': dev['name'],
                'description': dev['description'],
                'url': canonical,
                'image': img_url,
                'address': {
                    '@type': 'PostalAddress',
                    'addressLocality': 'Brasília',
                    'addressRegion': 'DF',
                    'addressCountry': 'BR',
                    'streetAddress': dev['label'],
                },
            },
        ],
    }

    specs_html = ''.join(
        f'<div class="modal-spec-item"><span>{_esc(s["label"])}</span><strong>{_esc(s["value"])}</strong></div>'
        for s in dev.get('specs', [])
    )
    features_html = ''.join(
        f'<div class="modal-feat-point"><span>✓</span><p>{_esc(feat)}</p></div>'
        for feat in dev.get('features', [])
    )

    book_cta_html = ''
    if dev.get('bookFile'):
        book_code = f"SI-{dev['codeSlug']}-BOOK"
        book_cta_html = f"""
        <button type="button"
                class="btn btn-outline-navy btn-block btn-book-download-action"
                data-book-file="{_esc(dev['bookFile'])}"
                data-development="{_esc(dev['name'])}"
                data-region="{_esc(dev['region'])}"
                data-cta-location="pagina_empreendimento_book"
                data-origin-code="{_esc(book_code)}"
                data-action="book">
          Baixar Book Oficial em PDF
        </button>"""

    official_html = ''
    if dev.get('officialLink'):
        official_html = f"""
        <a href="{_esc(dev['officialLink'])}" target="_blank" rel="noopener"
           class="si-link-official-ext"
           data-development="{_esc(dev['name'])}" data-region="{_esc(dev['region'])}"
           data-cta-location="pagina_empreendimento_emplavi">
          Consultar página institucional na Emplavi ↗
        </a>"""

    related_html = ''.join(
        f"""
        <a href="/empreendimento/{_esc(item['slug'])}" class="si-related-card">
          <img src="/{urllib.parse.quote(item['image'])}" alt="Fachada {_esc(item['name'])}" loading="lazy">
          <div>
            <span class="si-related-tag">{_esc(item['statusText'])} · {_esc(item['rooms'])}</span>
            <strong>{_esc(item['name'])}</strong>
            <span>{_esc(item['area'])}</span>
          </div>
        </a>"""
        for item in related
    )

    head = _render_head(
        dev['seoTitle'],
        dev['seoDescription'],
        canonical,
        img_url,
        schema_ld,
        public_config,
        gsc_token,
    )

    view_payload_json = json.dumps({
        'development_name': dev['name'],
        'region': dev['region'],
        'cta_location': 'pagina_empreendimento',
        'origin_code': code_tabela,
    }, ensure_ascii=False).replace('<', '\\u003c')

    return f"""{head}
<body class="emplavi-theme">
{_render_header()}
  <div class="emplavi-top-banner">
    <div class="container banner-inner">
      <nav class="emplavi-breadcrumbs" aria-label="Breadcrumb">
        <a href="/" style="color:inherit;text-decoration:underline;">Início</a> »
        <a href="/regiao/{_esc(dev['regionSlug'])}" style="color:inherit;text-decoration:underline;">{_esc(region_name)}</a> »
        <span class="breadcrumb-current">{_esc(dev['name'])}</span>
      </nav>
      <h1 class="banner-title">{_esc(dev['name'])}</h1>
      <p class="banner-subtitle">{_esc(dev['label'])} · {_esc(dev['rooms'])} · {_esc(dev['area'])} ({_esc(dev['statusText'])})</p>
    </div>
  </div>

  <main id="conteudo-principal" class="si-seo-main">
    <section class="si-dev-detail-section">
      <div class="container">
        <div class="si-dev-detail-grid">
          <div class="si-dev-media-col">
            <div class="si-dev-hero-frame">
              <img src="{img_src}" alt="Fachada do empreendimento {_esc(dev['name'])} Emplavi em {_esc(dev['label'])}">
              <span class="card-tag-status {_esc(dev['statusClass'])}">{_esc(dev['statusText'])}</span>
            </div>
            <div class="modal-specs-grid" style="margin-top: 18px;">
              {specs_html}
            </div>
            <div class="si-dev-copy-block">
              <h2>Sobre o {_esc(dev['name'])}</h2>
              <p>{_esc(dev['description'])}</p>
              <h3>Principais diferenciais</h3>
              <div class="modal-feature-list">{features_html}</div>
              <p class="si-disclaimer-note">
                Valores, disponibilidade de unidades e condições de negociação são confirmados exclusivamente na tabela oficial vigente durante o atendimento com o corretor credenciado.
              </p>
            </div>
          </div>

          <aside class="si-dev-cta-col">
            <div class="si-dev-cta-card">
              <span class="sub-label">Atendimento Credenciado</span>
              <h3>Receba Tabela, Book e Simulação do {_esc(dev['name'])}</h3>
              <p>Atendimento reservado com Leonardo Salgueiro para apresentação de plantas, fluxo de pagamento e visita ao Showroom.</p>
              <div class="si-dev-cta-buttons">
                <button type="button" class="btn btn-emplavi-primary btn-block"
                        data-open-lead-form="tabela"
                        data-development="{_esc(dev['name'])}"
                        data-cta-location="pagina_empreendimento_form_tabela">
                  Solicitar Tabela & Simulação
                </button>
                {book_cta_html}
                <a href="{_esc(wa_tabela)}" class="btn btn-wa-green btn-block" target="_blank" rel="noopener"
                   data-development="{_esc(dev['name'])}" data-region="{_esc(dev['region'])}"
                   data-cta-location="pagina_empreendimento_wa_tabela"
                   data-origin-code="{_esc(code_tabela)}" data-action="tabela">
                  Pedir Tabela no WhatsApp
                </a>
                <a href="{_esc(wa_visita)}" class="btn btn-outline-navy btn-block" target="_blank" rel="noopener"
                   data-development="{_esc(dev['name'])}" data-region="{_esc(dev['region'])}"
                   data-cta-location="pagina_empreendimento_wa_visita"
                   data-origin-code="{_esc(code_visita)}" data-action="visita">
                  Agendar Visita no Showroom
                </a>
              </div>
              {official_html}
            </div>
          </aside>
        </div>

        <section class="si-related-section">
          <div class="si-related-header">
            <h2>Outros empreendimentos em {_esc(region_name)}</h2>
            <a href="/regiao/{_esc(dev['regionSlug'])}" class="btn btn-outline-navy">Ver todos de {_esc(region_name)}</a>
          </div>
          <div class="si-related-grid">{related_html}</div>
        </section>
      </div>
    </section>
  </main>
{_render_footer()}
  <script>
    window.addEventListener('DOMContentLoaded', function () {{
      if (window.SalgueiroTracking) {{
        window.SalgueiroTracking.trackEvent('view_development', {view_payload_json});
      }}
    }});
  </script>
</body>
</html>"""


def render_sitemap_xml(site_url: str) -> str:
    catalog = load_catalog()
    base = site_url.rstrip('/')
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')

    urls = [
        (f'{base}/', '1.0', 'weekly'),
        (f'{base}/politica-de-privacidade', '0.3', 'monthly'),
        (f'{base}/termos-de-uso', '0.3', 'monthly'),
    ]
    for region in catalog['regions']:
        urls.append((f"{base}/regiao/{region['slug']}", '0.9', 'weekly'))
    for dev in catalog['developments']:
        urls.append((f"{base}/empreendimento/{dev['slug']}", '0.85', 'weekly'))

    items = '\n'.join(
        f"""  <url>
    <loc>{_esc(loc)}</loc>
    <lastmod>{today}</lastmod>
    <changefreq>{freq}</changefreq>
    <priority>{prio}</priority>
  </url>"""
        for loc, prio, freq in urls
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{items}
</urlset>
"""


def render_robots_txt(site_url: str) -> str:
    base = site_url.rstrip('/')
    return f"""User-agent: *
Allow: /
Disallow: /admin
Disallow: /api/

Sitemap: {base}/sitemap.xml
"""
