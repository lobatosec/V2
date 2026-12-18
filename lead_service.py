"""
SALGUEIRO IMÓVEIS — SERVIÇO DE CAPTURA DE LEADS, ANTI-SPAM, BOOKS E SUPABASE (FASE 2)
- Validação rigorosa no servidor (WhatsApp brasileiro, e-mail opcional, campos obrigatórios)
- Proteção contra spam (honeypot + rate limit por IP anonimizado)
- Persistência em banco real Supabase (PostgreSQL) via REST API com Service Role Key
- Nunca registra dados pessoais (PII) em logs ou arquivos locais
"""

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger('salgueiro.leads')

BASE_DIR = Path(__file__).resolve().parent
BOOKS_DIR = BASE_DIR / 'books'

CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
EMAIL_REGEX = re.compile(r'^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}$')

ALLOWED_OBJECTIVES = {'Morar', 'Investir', 'Ainda avaliando'}
ALLOWED_REQUEST_TYPES = {'tabela', 'book', 'simulacao', 'visita'}
ALLOWED_BEST_TIMES = {
    '',
    'Manhã (9h às 12h)',
    'Tarde (12h às 18h)',
    'Noite (18h às 20h)',
    'Qualquer horário',
}
ALLOWED_LGPD_TYPES = {'exportacao', 'exclusao', 'revogacao_marketing', 'correcao'}

# Catálogo oficial de empreendimentos presentes no site e sua região
DEVELOPMENT_REGION_MAP = {
    'Parque dos Cedros': 'Noroeste',
    'Parque das Palmeiras': 'Noroeste',
    'Parque das Oliveiras': 'Noroeste',
    'Parque das Castanheiras': 'Noroeste',
    'Parque dos Jasmins': 'Noroeste',
    'Jardins Azaleias': 'Noroeste',
    'Parque das Figueiras': 'Noroeste',
    'Parque dos Jequitibás': 'Noroeste',
    'Parque dos Buritis': 'Noroeste',
    'Parque das Gardênias': 'Noroeste',
    'Ilha Bella': 'Guará',
    'Horizon': 'Guará',
    'Residencial Topázio': 'Quadra 500 · Sudoeste',
    'Residencial Safira': 'Quadra 500 · Sudoeste',
    'Residencial Turmalina': 'Quadra 500 · Sudoeste',
    'Residencial Ametista': 'Quadra 500 · Sudoeste',
    'Residencial Âmbar': 'Quadra 500 · Sudoeste',
    'Residencial Rubi': 'Quadra 500 · Sudoeste',
    'Residencial Diamante': 'Quadra 500 · Sudoeste',
    'Residencial Esmeralda': 'Quadra 500 · Sudoeste',
    'Residencial Ágata': 'Quadra 500 · Sudoeste',
    'Ainda estou escolhendo / Indicação do corretor': 'Brasília',
}

# Rate limiter em memória por hash anônimo de IP
_rate_buckets: Dict[str, deque] = defaultdict(deque)
_ephemeral_secret = secrets.token_hex(32)


def _get_signing_secret() -> bytes:
    configured = (os.environ.get('APP_SECRET_KEY') or '').strip()
    if configured and len(configured) >= 16:
        return configured.encode('utf-8')
    return _ephemeral_secret.encode('utf-8')


def hash_ip(raw_ip: str) -> str:
    """Gera hash curto e irreversível do IP apenas para controle anti-spam."""
    clean = (raw_ip or 'unknown').split(',')[0].strip()
    digest = hmac.new(_get_signing_secret(), clean.encode('utf-8'), hashlib.sha256).hexdigest()
    return digest[:20]


def check_rate_limit(ip_hash: str, scope: str = 'lead') -> Tuple[bool, int]:
    """Limita envios repetidos por IP dentro da janela configurada."""
    max_requests = int(os.environ.get('LEAD_RATE_LIMIT_MAX', '5') or '5')
    window_seconds = int(os.environ.get('LEAD_RATE_LIMIT_WINDOW_SECONDS', '600') or '600')
    now = time.time()
    bucket_key = f'{scope}:{ip_hash}'
    bucket = _rate_buckets[bucket_key]

    while bucket and (now - bucket[0]) > window_seconds:
        bucket.popleft()

    if len(bucket) >= max_requests:
        retry_after = max(1, int(window_seconds - (now - bucket[0])))
        return False, retry_after

    bucket.append(now)
    return True, 0


def reset_rate_limiter() -> None:
    """Utilitário apenas para testes automatizados."""
    _rate_buckets.clear()


def _clean_text(value: Any, max_len: int = 160) -> str:
    if value is None:
        return ''
    text = re.sub(r'\s+', ' ', str(value)).strip()
    return text[:max_len]


def normalize_br_whatsapp(raw: Any) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Valida e normaliza telefone/WhatsApp brasileiro.
    Retorna (normalized_55, display_formatted, error_message).
    """
    digits = re.sub(r'\D', '', str(raw or ''))
    if digits.startswith('55') and len(digits) in (12, 13):
        digits = digits[2:]

    if len(digits) not in (10, 11):
        return None, None, 'Informe um WhatsApp válido com DDD (ex.: (61) 98206-3039).'

    ddd = int(digits[:2])
    if ddd < 11 or ddd > 99:
        return None, None, 'O DDD informado não parece válido.'

    subscriber = digits[2:]
    if len(set(subscriber)) == 1:
        return None, None, 'Informe um número de WhatsApp real.'

    if len(digits) == 11 and digits[2] != '9':
        return None, None, 'Celulares com 11 dígitos devem começar com 9 após o DDD.'

    normalized = f'55{digits}'
    if len(digits) == 11:
        display = f'({digits[:2]}) {digits[2:7]}-{digits[7:]}'
    else:
        display = f'({digits[:2]}) {digits[2:6]}-{digits[6:]}'
    return normalized, display, None


def generate_lead_code(prefix: str = 'SI') -> str:
    """Gera código único curto e legível (ex.: SI-2612-K8M4)."""
    now = datetime.now(timezone.utc)
    ym = now.strftime('%y%m')
    suffix = ''.join(secrets.choice(CODE_ALPHABET) for _ in range(4))
    return f'{prefix}-{ym}-{suffix}'


def get_valid_book_files() -> set:
    if not BOOKS_DIR.is_dir():
        return set()
    return {p.name for p in BOOKS_DIR.iterdir() if p.is_file() and p.suffix.lower() == '.pdf'}


def sanitize_book_file(raw_book_file: Any) -> str:
    raw = _clean_text(raw_book_file, 160)
    if not raw:
        return ''
    name = Path(raw.replace('\\', '/')).name
    if name in get_valid_book_files():
        return name
    return ''


def create_book_download_token(file_name: str, lead_code: str, ttl_seconds: int = 7200) -> str:
    """Gera token HMAC assinado com expiração para liberar o download do Book em PDF."""
    exp = int(time.time()) + ttl_seconds
    payload = f'{file_name}|{lead_code}|{exp}'
    sig = hmac.new(_get_signing_secret(), payload.encode('utf-8'), hashlib.sha256).hexdigest()[:32]
    return f'{exp}.{sig}'


def verify_book_download_token(file_name: str, lead_code: str, token: str) -> bool:
    if not file_name or not lead_code or not token or '.' not in token:
        return False
    if not re.fullmatch(r'SI-\d{4}-[A-Z0-9]{4}', lead_code):
        return False
    if file_name not in get_valid_book_files():
        return False
    try:
        exp_str, provided_sig = token.split('.', 1)
        exp = int(exp_str)
    except ValueError:
        return False

    if exp < int(time.time()):
        return False

    payload = f'{file_name}|{lead_code}|{exp}'
    expected_sig = hmac.new(_get_signing_secret(), payload.encode('utf-8'), hashlib.sha256).hexdigest()[:32]
    return hmac.compare_digest(expected_sig, provided_sig)


def is_honeypot_triggered(payload: Dict[str, Any]) -> bool:
    for field in ('website', 'company_url', 'hp_field'):
        val = str(payload.get(field) or '').strip()
        if val:
            return True
    return False


def _parse_iso_timestamp(value: Any) -> Optional[str]:
    text = _clean_text(value, 40)
    if not text:
        return None
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+\-]\d{2}:\d{2})', text):
        return text
    return None


def validate_lead_payload(payload: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """Valida todos os campos do formulário de captura no servidor."""
    errors: List[str] = []

    nome = _clean_text(payload.get('nome'), 120)
    if len(nome) < 2:
        errors.append('Informe seu nome completo (mínimo 2 caracteres).')

    wa_norm, wa_display, wa_err = normalize_br_whatsapp(payload.get('whatsapp'))
    if wa_err:
        errors.append(wa_err)

    email = _clean_text(payload.get('email'), 160).lower()
    if email and not EMAIL_REGEX.fullmatch(email):
        errors.append('O e-mail informado não parece válido.')

    empreendimento = _clean_text(payload.get('empreendimento'), 120)
    if not empreendimento:
        empreendimento = 'Ainda estou escolhendo / Indicação do corretor'

    regiao = _clean_text(payload.get('regiao'), 80) or DEVELOPMENT_REGION_MAP.get(empreendimento, 'Brasília')

    objetivo = _clean_text(payload.get('objetivo'), 40) or 'Ainda avaliando'
    if objetivo not in ALLOWED_OBJECTIVES:
        objetivo = 'Ainda avaliando'

    melhor_horario = _clean_text(payload.get('melhor_horario'), 40)
    if melhor_horario not in ALLOWED_BEST_TIMES:
        melhor_horario = ''

    tipo_solicitacao = _clean_text(payload.get('tipo_solicitacao'), 30).lower() or 'tabela'
    if tipo_solicitacao not in ALLOWED_REQUEST_TYPES:
        tipo_solicitacao = 'tabela'

    consent_contact = payload.get('consent_contact') is True
    if not consent_contact:
        errors.append('É necessário autorizar o contato para receber o material solicitado.')

    consent_marketing = payload.get('consent_marketing') is True
    book_file = sanitize_book_file(payload.get('book_file'))

    if errors:
        return None, errors

    now_iso = datetime.now(timezone.utc).isoformat()
    attribution = payload.get('attribution') if isinstance(payload.get('attribution'), dict) else {}
    first_touch = attribution.get('first_touch') if isinstance(attribution.get('first_touch'), dict) else {}

    cleaned = {
        'nome': nome,
        'whatsapp_normalized': wa_norm,
        'whatsapp_display': wa_display,
        'email': email or None,
        'empreendimento': empreendimento,
        'regiao': regiao,
        'objetivo': objetivo,
        'melhor_horario': melhor_horario or None,
        'tipo_solicitacao': tipo_solicitacao,
        'book_downloaded_file': book_file or None,
        'origem': 'site_salgueiro',
        'utm_source': _clean_text(attribution.get('utm_source'), 120) or 'direto',
        'utm_medium': _clean_text(attribution.get('utm_medium'), 120) or 'none',
        'utm_campaign': _clean_text(attribution.get('utm_campaign'), 160) or None,
        'utm_content': _clean_text(attribution.get('utm_content'), 160) or None,
        'utm_term': _clean_text(attribution.get('utm_term'), 160) or None,
        'gclid': _clean_text(attribution.get('gclid'), 160) or None,
        'fbclid': _clean_text(attribution.get('fbclid'), 160) or None,
        'landing_page': _clean_text(attribution.get('landing_page'), 300) or '/',
        'referrer': _clean_text(attribution.get('referrer'), 300) or 'direto',
        'cta_location': _clean_text(payload.get('cta_location'), 80) or 'formulario_site',
        'origin_code': _clean_text(payload.get('origin_code'), 60) or 'SI-SITE-TABELA',
        'first_touch_at': _parse_iso_timestamp(attribution.get('first_touch_at')) or now_iso,
        'last_touch_at': _parse_iso_timestamp(attribution.get('last_touch_at')) or now_iso,
        'first_touch_source': _clean_text(first_touch.get('utm_source'), 120) or None,
        'first_touch_medium': _clean_text(first_touch.get('utm_medium'), 120) or None,
        'first_touch_campaign': _clean_text(first_touch.get('utm_campaign'), 160) or None,
        'consent_contact': True,
        'consent_contact_at': now_iso,
        'consent_marketing': consent_marketing,
        'consent_marketing_at': now_iso if consent_marketing else None,
        'consent_version': '1.0',
        'status': 'Novo',
        'responsavel': 'Leonardo Salgueiro',
    }
    return cleaned, []


def validate_lgpd_request(payload: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    tipo = _clean_text(payload.get('tipo'), 40).lower()
    if tipo not in ALLOWED_LGPD_TYPES:
        errors.append('Selecione o tipo de solicitação LGPD.')

    nome = _clean_text(payload.get('nome'), 120)
    if len(nome) < 2:
        errors.append('Informe seu nome completo.')

    raw_wa = _clean_text(payload.get('whatsapp'), 30)
    raw_email = _clean_text(payload.get('email'), 160).lower()
    if not raw_wa and not raw_email:
        errors.append('Informe seu WhatsApp ou e-mail para localizarmos seu cadastro.')

    wa_norm = None
    if raw_wa:
        wa_norm, _, wa_err = normalize_br_whatsapp(raw_wa)
        if wa_err:
            errors.append(wa_err)

    if raw_email and not EMAIL_REGEX.fullmatch(raw_email):
        errors.append('O e-mail informado não parece válido.')

    detalhes = _clean_text(payload.get('detalhes'), 500)

    if errors:
        return None, errors

    return {
        'protocol': generate_lead_code('LGPD'),
        'tipo': tipo,
        'nome': nome,
        'whatsapp_normalized': wa_norm,
        'email': raw_email or None,
        'detalhes': detalhes or None,
        'status': 'pendente',
    }, []


class SupabaseRestClient:
    """Cliente REST minimalista e seguro para Supabase usando apenas a biblioteca padrão."""

    def __init__(self) -> None:
        self.url = (os.environ.get('SUPABASE_URL') or '').strip().rstrip('/')
        self.service_key = (os.environ.get('SUPABASE_SERVICE_ROLE_KEY') or '').strip()

    @property
    def is_configured(self) -> bool:
        if not self.url or not self.service_key:
            return False
        if 'PLACEHOLDER' in self.url.upper() or 'SEU_' in self.url.upper():
            return False
        return self.url.startswith('https://')

    def insert(self, table: str, row: Dict[str, Any], timeout: int = 8) -> Tuple[bool, Optional[Dict[str, Any]], str]:
        if not self.is_configured:
            return False, None, 'database_not_configured'

        endpoint = f'{self.url}/rest/v1/{table}'
        body = json.dumps(row, ensure_ascii=False).encode('utf-8')
        req = urllib.request.Request(
            endpoint,
            data=body,
            method='POST',
            headers={
                'Content-Type': 'application/json',
                'apikey': self.service_key,
                'Authorization': f'Bearer {self.service_key}',
                'Prefer': 'return=representation',
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_resp = resp.read().decode('utf-8')
                parsed = json.loads(raw_resp) if raw_resp else []
                record = parsed[0] if isinstance(parsed, list) and parsed else parsed
                return True, record, 'ok'
        except urllib.error.HTTPError as exc:
            # Nunca registrar dados pessoais (PII) no log
            logger.error('Erro HTTP ao gravar na tabela %s: status=%s', table, exc.code)
            return False, None, f'db_http_{exc.code}'
        except (urllib.error.URLError, TimeoutError, OSError):
            logger.error('Erro de conexão ao gravar na tabela %s', table)
            return False, None, 'db_connection_error'
        except ValueError:
            logger.error('Resposta inválida do banco ao gravar na tabela %s', table)
            return False, None, 'db_invalid_response'


def persist_lead(cleaned_lead: Dict[str, Any], ip_hash: str) -> Dict[str, Any]:
    """
    Salva o lead no Supabase, registra histórico inicial e (se houver) o download de book.
    Em caso de falha do banco, nunca perde o lead: devolve fallback estruturado para WhatsApp.
    """
    client = SupabaseRestClient()
    lead_code = generate_lead_code('SI')
    row_to_insert = dict(cleaned_lead)
    row_to_insert['lead_code'] = lead_code
    row_to_insert['ip_hash'] = ip_hash
    # Congela a versão vigente dos termos aceitos no momento em que o lead nasce
    terms_ver = '1.0'
    terms_pct = 5.0
    terms_win = 180
    if client.is_configured:
        try:
            from crm_service import get_effective_terms_for_new_lead
            eff = get_effective_terms_for_new_lead()
            terms_ver = str(eff.get('version') or '1.0')
            terms_pct = float(eff.get('commission_share_pct') or 5.0)
            terms_win = int(eff.get('attribution_window_days') or 180)
        except Exception:
            pass
    row_to_insert['terms_version_at_creation'] = terms_ver
    row_to_insert['share_pct_at_creation'] = terms_pct
    row_to_insert['attribution_window_days_at_creation'] = terms_win
    row_to_insert.setdefault('last_interaction_at', row_to_insert.get('consent_contact_at'))

    book_file = cleaned_lead.get('book_downloaded_file') or ''
    book_token = create_book_download_token(book_file, lead_code) if book_file else ''
    book_download_url = (
        f'/api/books/download?file={book_file}&lead_code={lead_code}&token={book_token}'
        if book_file else ''
    )

    if not client.is_configured:
        logger.warning('Supabase não configurado; ativando fallback seguro para WhatsApp (lead_code=%s)', lead_code)
        return {
            'saved_to_db': False,
            'fallback_whatsapp': True,
            'lead_code': lead_code,
            'book_download_url': book_download_url,
            'book_file': book_file,
            'error_code': 'database_not_configured',
        }

    ok, saved_record, err_code = client.insert('leads', row_to_insert)
    if not ok or not isinstance(saved_record, dict):
        return {
            'saved_to_db': False,
            'fallback_whatsapp': True,
            'lead_code': lead_code,
            'book_download_url': book_download_url,
            'book_file': book_file,
            'error_code': err_code,
        }

    lead_id = saved_record.get('id')
    if lead_id:
        client.insert('lead_history', {
            'lead_id': lead_id,
            'tipo': 'lead_criado',
            'descricao': (
                f"Lead captado pelo site ({cleaned_lead.get('tipo_solicitacao')}) — "
                f"Empreendimento: {cleaned_lead.get('empreendimento')} | Origem: {cleaned_lead.get('origin_code')}"
            ),
            'usuario': 'site_publico',
            'status_anterior': None,
            'novo_status': 'Novo',
            'metadata_json': {
                'origin_code': cleaned_lead.get('origin_code'),
                'cta_location': cleaned_lead.get('cta_location'),
                'utm_source': cleaned_lead.get('utm_source'),
                'utm_medium': cleaned_lead.get('utm_medium'),
                'utm_campaign': cleaned_lead.get('utm_campaign'),
            },
        })

        if book_file:
            client.insert('book_downloads', {
                'lead_id': lead_id,
                'lead_code': lead_code,
                'empreendimento': cleaned_lead.get('empreendimento'),
                'regiao': cleaned_lead.get('regiao'),
                'file_name': book_file,
                'origin_code': cleaned_lead.get('origin_code'),
                'utm_source': cleaned_lead.get('utm_source'),
                'utm_medium': cleaned_lead.get('utm_medium'),
                'utm_campaign': cleaned_lead.get('utm_campaign'),
            })

    try:
        from crm_service import dispatch_external_alert
        dispatch_external_alert(
            'novo_lead',
            f"Novo lead captado pelo site ({cleaned_lead.get('tipo_solicitacao')}) — Origem: {cleaned_lead.get('origin_code')}.",
            lead_code=lead_code,
            development=cleaned_lead.get('empreendimento') or '',
        )
    except Exception:
        pass

    return {
        'saved_to_db': True,
        'fallback_whatsapp': False,
        'lead_code': lead_code,
        'book_download_url': book_download_url,
        'book_file': book_file,
        'error_code': None,
    }


def persist_lgpd_request(cleaned_req: Dict[str, Any]) -> Dict[str, Any]:
    client = SupabaseRestClient()
    if not client.is_configured:
        return {
            'saved_to_db': False,
            'protocol': cleaned_req['protocol'],
            'error_code': 'database_not_configured',
        }
    ok, _, err_code = client.insert('lgpd_requests', cleaned_req)
    return {
        'saved_to_db': ok,
        'protocol': cleaned_req['protocol'],
        'error_code': None if ok else err_code,
    }
