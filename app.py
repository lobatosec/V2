import json
import os
import re
from pathlib import Path
from flask import Flask, Response, abort, jsonify, redirect, request, send_from_directory

from admin_routes import admin_bp
from lead_service import (
    BOOKS_DIR,
    check_rate_limit,
    hash_ip,
    is_honeypot_triggered,
    persist_lead,
    persist_lgpd_request,
    sanitize_book_file,
    validate_lead_payload,
    validate_lgpd_request,
    verify_book_download_token,
)
from seo_pages import (
    render_development_page,
    render_region_page,
    render_robots_txt,
    render_sitemap_xml,
)

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv(dotenv_path: Path) -> None:
    """Carrega variáveis de ambiente de um arquivo .env local sem sobrescrever as da hospedagem."""
    if not dotenv_path.is_file():
        return
    try:
        for raw_line in dotenv_path.read_text(encoding='utf-8').splitlines():
            line = raw_line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, value = line.split('=', 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


_load_dotenv(BASE_DIR / '.env')

app = Flask(__name__, static_folder=None)
app.register_blueprint(admin_bp)

# Apenas extensões e arquivos públicos permitidos (nunca expor código do servidor, .env ou SQL)
ALLOWED_PUBLIC_EXTENSIONS = {
    '.css', '.js', '.png', '.jpg', '.jpeg', '.jfif', '.webp', '.svg',
    '.ico', '.mp4', '.woff', '.woff2', '.txt', '.xml'
}
ALLOWED_PUBLIC_JSON_FILES = {'blog-posts.json'}
BLOCKED_PUBLIC_FILES = {
    'app.py', 'lead_service.py', 'seo_pages.py', 'crm_service.py',
    'crm_import_service.py', 'admin_routes.py', 'admin.html',
    'server.js', 'update_blog.js',
    'requirements.txt', 'package.json', 'package-lock.json'
}
BLOCKED_PUBLIC_DIRS = {'supabase', 'templates', '__pycache__', 'books', 'data'}


def _clean_tracking_id(raw_value: str, pattern: str) -> str:
    """Valida formato de IDs públicos de analytics e ignora placeholders vazios."""
    val = (raw_value or '').strip()
    if not val:
        return ''
    upper = val.upper()
    if 'XXXX' in upper or 'SEU_' in upper or 'PLACEHOLDER' in upper:
        return ''
    if not re.fullmatch(pattern, val):
        return ''
    return val


def get_public_config() -> dict:
    """Retorna apenas configurações públicas não-sensíveis para o navegador."""
    site_url = (os.environ.get('SITE_URL') or 'https://salgueiroimoveis.com').strip().rstrip('/')
    debug_flag = (os.environ.get('ANALYTICS_DEBUG') or '').strip().lower() in {'1', 'true', 'yes', 'on'}
    return {
        'siteUrl': site_url,
        'gaMeasurementId': _clean_tracking_id(os.environ.get('GA_MEASUREMENT_ID', ''), r'G-[A-Za-z0-9]{6,20}'),
        'gtmId': _clean_tracking_id(os.environ.get('GTM_ID', ''), r'GTM-[A-Za-z0-9]{4,20}'),
        'metaPixelId': _clean_tracking_id(os.environ.get('META_PIXEL_ID', ''), r'\d{10,20}'),
        'debug': debug_flag,
    }


def get_gsc_verification_token() -> str:
    """Retorna o token de verificação do Google Search Console, se configurado."""
    val = (os.environ.get('GSC_VERIFICATION_TOKEN') or '').strip()
    if not val or 'SEU_' in val.upper() or 'PLACEHOLDER' in val.upper():
        return ''
    if not re.fullmatch(r'[A-Za-z0-9_\-]{10,128}', val):
        return ''
    return val


def _render_html_page(filename: str) -> Response:
    page_path = BASE_DIR / filename
    if not page_path.is_file():
        abort(404)
    html = page_path.read_text(encoding='utf-8')

    config_json = json.dumps(get_public_config(), ensure_ascii=False).replace('<', '\\u003c')
    config_script = f'<script id="si-public-config">window.__SI_CONFIG__ = {config_json};</script>'

    gsc_token = get_gsc_verification_token()
    gsc_meta = (
        f'<meta name="google-site-verification" content="{gsc_token}">'
        if gsc_token else ''
    )

    if '<!-- SI_GSC_VERIFICATION -->' in html:
        html = html.replace('<!-- SI_GSC_VERIFICATION -->', gsc_meta, 1)
    elif gsc_meta:
        html = html.replace('</head>', f'  {gsc_meta}\n</head>', 1)

    if '<!-- SI_PUBLIC_CONFIG -->' in html:
        html = html.replace('<!-- SI_PUBLIC_CONFIG -->', config_script, 1)
    else:
        html = html.replace('</head>', f'  {config_script}\n</head>', 1)

    return Response(html, mimetype='text/html; charset=utf-8')


def _is_allowed_public_file(filename: str) -> bool:
    norm = filename.replace('\\', '/').lstrip('/')
    if not norm or '..' in norm.split('/'):
        return False

    parts = norm.split('/')
    if any(p.startswith('.') for p in parts):
        return False

    if len(parts) > 1 and parts[0].lower() in BLOCKED_PUBLIC_DIRS:
        return False

    base_name = parts[-1].lower()
    if base_name in BLOCKED_PUBLIC_FILES:
        return False

    if norm.lower() in ALLOWED_PUBLIC_JSON_FILES:
        return True

    ext = Path(base_name).suffix.lower()
    return ext in ALLOWED_PUBLIC_EXTENSIONS


def _get_client_ip() -> str:
    forwarded = request.headers.get('X-Forwarded-For', '')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.remote_addr or 'unknown'


@app.after_request
def add_security_headers(response: Response) -> Response:
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    return response


@app.route('/')
@app.route('/index.html')
def index():
    """Entrega a página principal com as variáveis públicas de medição injetadas."""
    return _render_html_page('index.html')


@app.route('/politica-de-privacidade')
@app.route('/politica-de-privacidade/')
def privacy_policy():
    """Página de Política de Privacidade e solicitações LGPD."""
    return _render_html_page('politica-de-privacidade.html')


@app.route('/termos-de-uso')
@app.route('/termos-de-uso/')
def terms_of_use():
    """Página de Termos de Uso do site."""
    return _render_html_page('termos-de-uso.html')


@app.route('/regiao/quadra-500')
@app.route('/regiao/quadra-500/')
def redirect_quadra_500():
    """Redireciona permanentemente a rota curta da Quadra 500 para a URL canônica."""
    return redirect('/regiao/sudoeste-quadra-500', code=301)


@app.route('/regiao/<slug>')
@app.route('/regiao/<slug>/')
def region_page(slug: str):
    """Página dedicada e indexável por região."""
    html_doc = render_region_page(slug, get_public_config(), get_gsc_verification_token())
    if not html_doc:
        abort(404)
    return Response(html_doc, mimetype='text/html; charset=utf-8')


@app.route('/empreendimento/<slug>')
@app.route('/empreendimento/<slug>/')
def development_page(slug: str):
    """Página dedicada e indexável por empreendimento."""
    html_doc = render_development_page(slug, get_public_config(), get_gsc_verification_token())
    if not html_doc:
        abort(404)
    return Response(html_doc, mimetype='text/html; charset=utf-8')


@app.route('/sitemap.xml')
def sitemap_xml():
    """Sitemap XML com home, regiões, empreendimentos e páginas institucionais."""
    site_url = get_public_config()['siteUrl']
    return Response(render_sitemap_xml(site_url), mimetype='application/xml; charset=utf-8')


@app.route('/robots.txt')
def robots_txt():
    """Arquivo robots.txt orientando buscadores e bloqueando /admin e /api/."""
    site_url = get_public_config()['siteUrl']
    return Response(render_robots_txt(site_url), mimetype='text/plain; charset=utf-8')


@app.route('/api/public-config')
def public_config():
    """Endpoint público com IDs não-sensíveis de analytics/marketing."""
    resp = jsonify(get_public_config())
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@app.route('/api/leads', methods=['POST'])
def create_lead():
    """Recebe, valida, protege contra spam e salva leads no banco Supabase."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'ok': False, 'errors': ['Formato de envio inválido.']}), 400

    # Honeypot anti-spam: descarta silenciosamente envios de robôs
    if is_honeypot_triggered(payload):
        return jsonify({'ok': True, 'ignored': True}), 200

    ip_digest = hash_ip(_get_client_ip())
    allowed, retry_after = check_rate_limit(ip_digest, scope='lead')
    if not allowed:
        resp = jsonify({
            'ok': False,
            'rate_limited': True,
            'retry_after': retry_after,
            'errors': ['Você atingiu o limite temporário de envios. Aguarde alguns minutos ou fale direto pelo WhatsApp.']
        })
        resp.headers['Retry-After'] = str(retry_after)
        return resp, 429

    cleaned, errors = validate_lead_payload(payload)
    if errors or not cleaned:
        return jsonify({'ok': False, 'errors': errors}), 422

    result = persist_lead(cleaned, ip_digest)
    status_code = 201 if result['saved_to_db'] else 200
    resp = jsonify({
        'ok': True,
        'saved_to_db': result['saved_to_db'],
        'fallback_whatsapp': result['fallback_whatsapp'],
        'lead_code': result['lead_code'],
        'empreendimento': cleaned['empreendimento'],
        'regiao': cleaned['regiao'],
        'tipo_solicitacao': cleaned['tipo_solicitacao'],
        'origin_code': cleaned['origin_code'],
        'book_download_url': result['book_download_url'],
        'book_file': result['book_file'],
        'message': (
            'Solicitação registrada com sucesso!'
            if result['saved_to_db']
            else 'Não foi possível salvar no sistema agora, mas você pode continuar imediatamente no WhatsApp sem perder seu atendimento.'
        )
    })
    resp.headers['Cache-Control'] = 'no-store'
    return resp, status_code


@app.route('/api/books/download', methods=['GET'])
def download_book():
    """Libera o PDF do Book somente com token assinado gerado após o formulário."""
    file_name = sanitize_book_file(request.args.get('file', ''))
    lead_code = (request.args.get('lead_code') or '').strip()
    token = (request.args.get('token') or '').strip()

    if not verify_book_download_token(file_name, lead_code, token):
        return redirect('/#workshop')

    resp = send_from_directory(str(BOOKS_DIR), file_name, as_attachment=True)
    resp.headers['Cache-Control'] = 'private, no-store'
    return resp


@app.route('/books/<path:_filename>')
def block_direct_book(_filename: str):
    """Redireciona acessos diretos aos PDFs para o fluxo com formulário."""
    return redirect('/#workshop')


@app.route('/api/lgpd-request', methods=['POST'])
def create_lgpd_request():
    """Registra solicitações de exclusão, exportação ou revogação de consentimento (LGPD)."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'ok': False, 'errors': ['Formato de envio inválido.']}), 400

    if is_honeypot_triggered(payload):
        return jsonify({'ok': True, 'ignored': True}), 200

    ip_digest = hash_ip(_get_client_ip())
    allowed, retry_after = check_rate_limit(ip_digest, scope='lgpd')
    if not allowed:
        resp = jsonify({
            'ok': False,
            'errors': ['Muitas solicitações em pouco tempo. Tente novamente em alguns minutos.']
        })
        resp.headers['Retry-After'] = str(retry_after)
        return resp, 429

    cleaned, errors = validate_lgpd_request(payload)
    if errors or not cleaned:
        return jsonify({'ok': False, 'errors': errors}), 422

    result = persist_lgpd_request(cleaned)
    resp = jsonify({
        'ok': True,
        'saved_to_db': result['saved_to_db'],
        'protocol': result['protocol'],
        'message': (
            f"Solicitação registrada sob o protocolo {result['protocol']}. Responderemos em até 15 dias."
            if result['saved_to_db']
            else f"Protocolo de referência {result['protocol']} gerado. Envie também pelo WhatsApp oficial (61) 98206-3039 para atendimento imediato."
        )
    })
    resp.headers['Cache-Control'] = 'no-store'
    return resp, 201 if result['saved_to_db'] else 200


@app.route('/health')
def health():
    """Verificação simples de saúde do servidor para a hospedagem."""
    return jsonify({'status': 'ok'})


@app.route('/<path:filename>')
def serve_static(filename: str):
    """Entrega apenas arquivos públicos autorizados (CSS, JS, imagens e vídeos)."""
    if not _is_allowed_public_file(filename):
        abort(404)

    target_path = (BASE_DIR / filename).resolve()
    try:
        target_path.relative_to(BASE_DIR)
    except ValueError:
        abort(404)

    if not target_path.is_file():
        abort(404)

    return send_from_directory(str(BASE_DIR), filename)


if __name__ == '__main__':
    # Porta injetada dinamicamente pelo Render (PORT) ou 9001 localmente
    port = int(os.environ.get('PORT', 9001))
    # '0.0.0.0' permite receber conexões externas no Render
    app.run(host='0.0.0.0', port=port)
