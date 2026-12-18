import json
import os
import re
from pathlib import Path
from flask import Flask, Response, abort, jsonify, send_from_directory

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

# Apenas extensões e arquivos públicos permitidos (nunca expor código do servidor ou .env)
ALLOWED_PUBLIC_EXTENSIONS = {
    '.css', '.js', '.png', '.jpg', '.jpeg', '.jfif', '.webp', '.svg',
    '.ico', '.mp4', '.pdf', '.woff', '.woff2', '.txt', '.xml'
}
ALLOWED_PUBLIC_JSON_FILES = {'blog-posts.json'}
BLOCKED_PUBLIC_FILES = {
    'app.py', 'server.js', 'update_blog.js', 'requirements.txt',
    'package.json', 'package-lock.json'
}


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


def _render_index_html() -> Response:
    index_path = BASE_DIR / 'index.html'
    html = index_path.read_text(encoding='utf-8')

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

    base_name = parts[-1].lower()
    if base_name in BLOCKED_PUBLIC_FILES:
        return False

    if norm.lower() in ALLOWED_PUBLIC_JSON_FILES:
        return True

    ext = Path(base_name).suffix.lower()
    return ext in ALLOWED_PUBLIC_EXTENSIONS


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
    return _render_index_html()


@app.route('/api/public-config')
def public_config():
    """Endpoint público com IDs não-sensíveis de analytics/marketing."""
    resp = jsonify(get_public_config())
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@app.route('/health')
def health():
    """Verificação simples de saúde do servidor para a hospedagem."""
    return jsonify({'status': 'ok'})


@app.route('/<path:filename>')
def serve_static(filename: str):
    """Entrega apenas arquivos públicos autorizados (CSS, JS, imagens, vídeos e books PDF)."""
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
