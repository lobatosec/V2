"""
SALGUEIRO IMÓVEIS — MOTOR DO CRM INTEGRADO (/admin) — FASE 4
- Autenticação segura (PBKDF2-HMAC-SHA256 + sessão assinada HttpOnly)
- Controle estrito de 2 perfis:
    * proprietario (Leonardo Lobato): configura termos (5%, janela 180d), usuários e contestações
    * corretor (Leonardo Salgueiro): aceita termos, opera leads, vendas e importações
- Proteção absoluta: ninguém pode apagar origem do site, lead_code ou lead_history
- Dashboard, Pipeline de 10 etapas, Vendas com memória de cálculo de 5% sobre a comissão
- Central de Alertas Internos + Webhook/E-mail opcional (desligados por padrão)
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import smtplib
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any, Dict, List, Optional, Tuple

from lead_service import (
    DEVELOPMENT_REGION_MAP,
    SupabaseRestClient,
    _clean_text,
    _get_signing_secret,
    generate_lead_code,
    hash_ip,
    normalize_br_whatsapp,
)

logger = logging.getLogger('salgueiro.crm')

BRT = timezone(timedelta(hours=-3))

PIPELINE_STAGES = [
    'Novo',
    'Tentando contato',
    'Atendido',
    'Qualificado',
    'Visita agendada',
    'Visita realizada',
    'Proposta',
    'Vendido',
    'Perdido',
    'Sem resposta',
]
OPEN_STAGES = set(PIPELINE_STAGES) - {'Vendido', 'Perdido'}
VISIT_STAGES = {'Visita agendada', 'Visita realizada', 'Proposta', 'Vendido'}
ALLOWED_PAYMENT_STATUSES = {'pendente', 'previsto', 'pago', 'contestado', 'nao_aplicavel'}
ALLOWED_DISPUTE_STATUSES = {'nenhuma', 'aberta', 'resolvida'}
ALLOWED_ROLES = {'proprietario', 'corretor'}

DEFAULT_TERMS = {
    'version': '1.0',
    'updated_by': 'Leonardo Lobato',
    'commission_share_pct': 5.0,
    'attribution_window_days': 180,
    'payment_due_days': 5,
    'monthly_fee_enabled': False,
    'monthly_fee_amount': 0.0,
    'terms_summary': (
        'O uso do site Salgueiro Imóveis, do CRM integrado, do rastreamento de origem e dos relatórios '
        'corresponde a uma participação de 5% sobre a comissão efetivamente recebida pelo corretor '
        'em vendas originadas pelo site, dentro da janela de atribuição configurável (padrão inicial: 180 dias). '
        'Não é 5% sobre o valor do imóvel. Alterações futuras de percentual ou janela valem apenas para '
        'leads criados após o novo aceite, sem alterar retroativamente leads já registrados.'
    ),
    'is_active': True,
}


# ============================================================================
# 1. SENHAS (PBKDF2) & SESSÃO ASSINADA (HttpOnly)
# ============================================================================
def hash_password(plain_password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac('sha256', plain_password.encode('utf-8'), salt.encode('utf-8'), 260000)
    return f'pbkdf2_sha256$260000${salt}${dk.hex()}'


def verify_password(plain_password: str, stored_hash: str) -> bool:
    if not plain_password or not stored_hash or '$' not in stored_hash:
        return False
    try:
        algo, iter_str, salt, expected_hex = stored_hash.split('$', 3)
        if algo != 'pbkdf2_sha256':
            return False
        iterations = int(iter_str)
        dk = hashlib.pbkdf2_hmac('sha256', plain_password.encode('utf-8'), salt.encode('utf-8'), iterations)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


def create_session_token(user: Dict[str, Any]) -> str:
    hours = int(os.environ.get('ADMIN_SESSION_HOURS', '12') or '12')
    payload = {
        'uid': str(user['id']),
        'email': user['email'],
        'name': user['name'],
        'role': user['role'],
        'exp': int(time.time()) + (hours * 3600),
    }
    raw = json.dumps(payload, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    b64 = base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')
    sig = hmac.new(_get_signing_secret(), b64.encode('ascii'), hashlib.sha256).hexdigest()[:40]
    return f'{b64}.{sig}'


def verify_session_token(token: str) -> Optional[Dict[str, Any]]:
    if not token or '.' not in token:
        return None
    b64, sig = token.split('.', 1)
    expected = hmac.new(_get_signing_secret(), b64.encode('ascii'), hashlib.sha256).hexdigest()[:40]
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        padded = b64 + '=' * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode('ascii')).decode('utf-8'))
        if int(payload.get('exp', 0)) < int(time.time()):
            return None
        if payload.get('role') not in ALLOWED_ROLES:
            return None
        return payload
    except (ValueError, TypeError):
        return None


# ============================================================================
# 2. EXTENSÃO REST DO SUPABASE (GET / POST / PATCH)
# ============================================================================
class SupabaseAdminClient(SupabaseRestClient):
    def request(
        self,
        method: str,
        table: str,
        params: Optional[Dict[str, str]] = None,
        body: Optional[Any] = None,
        timeout: int = 10,
    ) -> Tuple[bool, Any, str]:
        if not self.is_configured:
            return False, None, 'database_not_configured'

        qs = f'?{urllib.parse.urlencode(params)}' if params else ''
        endpoint = f'{self.url}/rest/v1/{table}{qs}'
        data = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
        headers = {
            'apikey': self.service_key,
            'Authorization': f'Bearer {self.service_key}',
            'Accept': 'application/json',
        }
        if data is not None:
            headers['Content-Type'] = 'application/json'
            headers['Prefer'] = 'return=representation'

        req = urllib.request.Request(endpoint, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode('utf-8')
                parsed = json.loads(raw) if raw else []
                return True, parsed, 'ok'
        except urllib.error.HTTPError as exc:
            logger.error('Erro HTTP Supabase (%s %s): status=%s', method, table, exc.code)
            return False, None, f'db_http_{exc.code}'
        except (urllib.error.URLError, TimeoutError, OSError):
            logger.error('Erro de conexão Supabase (%s %s)', method, table)
            return False, None, 'db_connection_error'
        except ValueError:
            return False, None, 'db_invalid_response'

    def select(self, table: str, params: Optional[Dict[str, str]] = None) -> Tuple[bool, List[Dict[str, Any]], str]:
        ok, data, code = self.request('GET', table, params=params)
        return ok, (data if isinstance(data, list) else []), code

    def patch(self, table: str, params: Dict[str, str], updates: Dict[str, Any]) -> Tuple[bool, Any, str]:
        ok, data, code = self.request('PATCH', table, params=params, body=updates)
        record = data[0] if isinstance(data, list) and data else data
        return ok, record, code


# ============================================================================
# 3. BOOTSTRAP DE USUÁRIOS VIA VARIÁVEIS DE AMBIENTE (NUNCA SENHAS NO CÓDIGO)
# ============================================================================
def bootstrap_env_users(client: SupabaseAdminClient) -> None:
    """Cria usuários iniciais a partir das variáveis de ambiente se ainda não existirem no banco."""
    if not client.is_configured:
        return

    env_specs = [
        (
            (os.environ.get('ADMIN_OWNER_NAME') or 'Leonardo Lobato').strip(),
            (os.environ.get('ADMIN_OWNER_EMAIL') or '').strip().lower(),
            (os.environ.get('ADMIN_OWNER_PASSWORD') or '').strip(),
            'proprietario',
        ),
        (
            (os.environ.get('ADMIN_BROKER_NAME') or 'Leonardo Salgueiro').strip(),
            (os.environ.get('ADMIN_BROKER_EMAIL') or '').strip().lower(),
            (os.environ.get('ADMIN_BROKER_PASSWORD') or '').strip(),
            'corretor',
        ),
    ]

    for name, email, password, role in env_specs:
        if not email or len(password) < 8:
            continue
        ok, existing, _ = client.select('admin_users', {'email': f'eq.{email}', 'select': 'id'})
        if ok and not existing:
            client.insert('admin_users', {
                'name': name,
                'email': email,
                'role': role,
                'password_hash': hash_password(password),
                'active': True,
            })


def authenticate_admin(email: str, password: str) -> Tuple[Optional[Dict[str, Any]], str]:
    clean_email = (email or '').strip().lower()
    if not clean_email or not password:
        return None, 'Informe e-mail e senha.'

    client = SupabaseAdminClient()
    if not client.is_configured:
        return None, 'Banco de dados Supabase ainda não configurado nas variáveis de ambiente.'

    bootstrap_env_users(client)
    ok, rows, _ = client.select('admin_users', {'email': f'eq.{clean_email}', 'limit': '1'})
    if not ok:
        return None, 'Não foi possível validar o acesso no banco de dados agora.'
    if not rows:
        return None, 'E-mail ou senha inválidos.'

    user = rows[0]
    if not user.get('active', True):
        return None, 'Este usuário está desativado. Fale com o Proprietário.'
    if not verify_password(password, user.get('password_hash', '')):
        return None, 'E-mail ou senha inválidos.'

    now_iso = datetime.now(timezone.utc).isoformat()
    client.patch('admin_users', {'id': f"eq.{user['id']}"}, {'last_login_at': now_iso})
    return {
        'id': user['id'],
        'name': user['name'],
        'email': user['email'],
        'role': user['role'],
        'active': user.get('active', True),
    }, 'ok'


# ============================================================================
# 4. TERMOS DA PARCERIA & CÁLCULO AUTOMÁTICO DOS 5% SOBRE A COMISSÃO
# ============================================================================
def get_active_partnership_terms(client: Optional[SupabaseAdminClient] = None) -> Dict[str, Any]:
    cli = client or SupabaseAdminClient()
    if not cli.is_configured:
        return dict(DEFAULT_TERMS)
    ok, rows, _ = cli.select('partnership_terms', {'is_active': 'eq.true', 'order': 'created_at.desc', 'limit': '1'})
    if ok and rows:
        return rows[0]
    return dict(DEFAULT_TERMS)


def get_effective_terms_for_new_lead(client: Optional[SupabaseAdminClient] = None) -> Dict[str, Any]:
    """
    Regra obrigatória: alterações futuras de percentual/janela só valem para leads criados
    APÓS o novo aceite pelo corretor, sem alterar retroativamente leads já registrados.
    """
    cli = client or SupabaseAdminClient()
    if not cli.is_configured:
        return dict(DEFAULT_TERMS)
    ok_acc, acceptances, _ = cli.select('term_acceptances', {'order': 'accepted_at.desc', 'limit': '1'})
    if ok_acc and acceptances:
        latest = acceptances[0]
        return {
            'version': latest['terms_version'],
            'commission_share_pct': float(latest['commission_share_pct']),
            'attribution_window_days': int(latest['attribution_window_days']),
            'payment_due_days': int(latest['payment_due_days']),
            'monthly_fee_enabled': bool(latest.get('monthly_fee_enabled', False)),
            'monthly_fee_amount': float(latest.get('monthly_fee_amount', 0.0)),
        }
    return dict(DEFAULT_TERMS)


def _parse_iso_dt(value: Any) -> Optional[datetime]:
    if not value:
        return None
    text = str(value).strip()
    if text.endswith('Z'):
        text = text[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _parse_date(value: Any) -> Optional[date]:
    if not value:
        return None
    text = str(value).strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def calculate_sale_share(
    lead: Dict[str, Any],
    sale_value: float,
    broker_commission_value: float,
    sale_date_str: str,
    payment_due_days: int = 5,
) -> Dict[str, Any]:
    """
    Calcula a participação (5% sobre a comissão recebida pelo corretor — NÃO sobre o valor do imóvel)
    usando estritamente a regra congelada quando o lead nasceu.
    """
    pct = float(lead.get('share_pct_at_creation') if lead.get('share_pct_at_creation') is not None else 5.0)
    window_days = int(lead.get('attribution_window_days_at_creation') or 180)
    origin = (lead.get('origem') or '').strip()

    lead_created_dt = _parse_iso_dt(lead.get('created_at')) or datetime.now(timezone.utc)
    sale_dt = _parse_date(sale_date_str) or datetime.now(BRT).date()
    days_elapsed = max(0, (sale_dt - lead_created_dt.astimezone(BRT).date()).days)

    is_site_origin = origin == 'site_salgueiro'
    within_window = days_elapsed <= window_days
    eligible = is_site_origin and within_window
    share_due = round(broker_commission_value * (pct / 100.0), 2) if eligible else 0.0
    due_date = (sale_dt + timedelta(days=max(0, payment_due_days))).isoformat() if eligible else None

    return {
        'sale_value': round(sale_value, 2),
        'broker_commission_value': round(broker_commission_value, 2),
        'share_pct_applied': round(pct, 2),
        'share_amount_due': share_due,
        'attribution_window_days_applied': window_days,
        'days_from_lead_to_sale': days_elapsed,
        'within_attribution_window': within_window,
        'eligible_for_share': eligible,
        'suggested_payment_due_date': due_date,
        'memory_note': (
            f'Comissão do corretor R$ {broker_commission_value:,.2f} × {pct:.2f}% = R$ {share_due:,.2f} '
            f'(lead do site dentro da janela de {window_days} dias — {days_elapsed} dias decorridos).'
            if eligible else
            'Não gera participação automática: '
            + ('lead sem origem comprovada do site.' if not is_site_origin else f'venda após janela de {window_days} dias ({days_elapsed} dias).')
        ),
    }


# ============================================================================
# 5. MOTOR DE ALERTAS INTERNOS + NOTIFICAÇÕES EXTERNAS OPCIONAIS
# ============================================================================
def _business_hours_since(created_dt: datetime, now_dt: datetime) -> float:
    """Calcula horas úteis aproximadas (Seg-Sáb 08h às 19h horário de Brasília)."""
    cur = created_dt.astimezone(BRT)
    end = now_dt.astimezone(BRT)
    if end <= cur:
        return 0.0

    # Limita janela máxima a 30 dias para performance
    if (end - cur).days > 30:
        return 999.0

    total_seconds = 0.0
    day_cursor = cur.date()
    end_date = end.date()

    while day_cursor <= end_date:
        # 0=Seg .. 5=Sáb, 6=Dom
        if day_cursor.weekday() < 6:
            work_start = datetime(day_cursor.year, day_cursor.month, day_cursor.day, 8, 0, tzinfo=BRT)
            work_end = datetime(day_cursor.year, day_cursor.month, day_cursor.day, 19, 0, tzinfo=BRT)
            seg_start = max(cur, work_start)
            seg_end = min(end, work_end)
            if seg_end > seg_start:
                total_seconds += (seg_end - seg_start).total_seconds()
        day_cursor += timedelta(days=1)

    return total_seconds / 3600.0


def build_alerts(
    leads: List[Dict[str, Any]],
    sales: List[Dict[str, Any]],
    sync_logs: List[Dict[str, Any]],
    active_terms: Dict[str, Any],
    acceptances: List[Dict[str, Any]],
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    alerts: List[Dict[str, Any]] = []
    sold_lead_ids = {str(s.get('lead_id')) for s in sales}

    # 1. Termos da parceria pendentes de aceite pelo corretor
    active_ver = str(active_terms.get('version') or '1.0')
    accepted_active = any(str(a.get('terms_version')) == active_ver for a in acceptances)
    if not accepted_active:
        alerts.append({
            'id': f'terms-{active_ver}',
            'severity': 'alto',
            'type': 'termos_pendentes',
            'title': f'Termos da parceria v{active_ver} aguardando aceite do corretor',
            'detail': 'Leonardo Salgueiro precisa registrar o aceite da versão atual na aba Termos da Parceria.',
            'lead_code': '',
            'lead_id': '',
            'action_label': 'Abrir Termos',
            'target_tab': 'terms',
        })

    # 2. Alerta de CRM espelho sem atualização há > 7 dias
    if leads:
        last_sync_dt = _parse_iso_dt(sync_logs[0].get('created_at')) if sync_logs else None
        if not last_sync_dt or (now - last_sync_dt).days >= 7:
            days_txt = 'nunca registrado' if not last_sync_dt else f'há {(now - last_sync_dt).days} dias'
            alerts.append({
                'id': 'crm-sync-stale',
                'severity': 'alto',
                'type': 'crm_desatualizado',
                'title': f'CRM espelho sem atualização ({days_txt})',
                'detail': 'Faça a atualização rápida semanal ou importe o CSV/XLSX do CRM da empresa.',
                'lead_code': '',
                'lead_id': '',
                'action_label': 'Atualizar Leads',
                'target_tab': 'leads',
            })

    for lead in leads:
        lid = str(lead.get('id') or '')
        lcode = lead.get('lead_code') or ''
        status = lead.get('status') or 'Novo'
        dev = lead.get('empreendimento') or 'Empreendimento'
        created_dt = _parse_iso_dt(lead.get('created_at')) or now
        updated_dt = _parse_iso_dt(lead.get('last_interaction_at') or lead.get('updated_at') or lead.get('created_at')) or created_dt
        days_stalled = (now - updated_dt).days

        # A. Novo lead sem primeiro atendimento após 1 hora útil
        if status == 'Novo':
            biz_hours = _business_hours_since(created_dt, now)
            if biz_hours >= 1.0:
                alerts.append({
                    'id': f'sla1h-{lid}',
                    'severity': 'critico',
                    'type': 'novo_sem_atendimento_1h',
                    'title': f'Novo lead sem primeiro atendimento ({lcode})',
                    'detail': f'{dev} — aguardando retorno há mais de {biz_hours:.1f}h úteis.',
                    'lead_code': lcode,
                    'lead_id': lid,
                    'action_label': 'Atender agora',
                    'target_tab': 'leads',
                })

        # B. Próxima ação vencida
        next_action_dt = _parse_iso_dt(lead.get('data_proxima_acao'))
        if status in OPEN_STAGES and next_action_dt and next_action_dt < now:
            alerts.append({
                'id': f'overdue-{lid}',
                'severity': 'critico',
                'type': 'proxima_acao_vencida',
                'title': f'Próxima ação vencida ({lcode})',
                'detail': f"{dev} — {lead.get('proxima_acao') or 'Retorno agendado'} venceu em {next_action_dt.astimezone(BRT).strftime('%d/%m %H:%M')}.",
                'lead_code': lcode,
                'lead_id': lid,
                'action_label': 'Atualizar ação',
                'target_tab': 'leads',
            })

        # C. Visita ou Proposta sem atualização há > 3 dias
        if status in {'Visita agendada', 'Visita realizada', 'Proposta'} and days_stalled >= 3:
            alerts.append({
                'id': f'stage-{lid}',
                'severity': 'alto',
                'type': 'visita_proposta_parada',
                'title': f'{status} sem atualização há {days_stalled} dias ({lcode})',
                'detail': f'{dev} — etapa quente precisa de acompanhamento.',
                'lead_code': lcode,
                'lead_id': lid,
                'action_label': 'Ver lead',
                'target_tab': 'leads',
            })
        elif status in OPEN_STAGES:
            # D. Lead parado há 7 dias ou 3 dias
            if days_stalled >= 7:
                alerts.append({
                    'id': f'stalled7-{lid}',
                    'severity': 'alto',
                    'type': 'lead_parado_7d',
                    'title': f'Lead parado há {days_stalled} dias ({lcode})',
                    'detail': f'{dev} — etapa atual: {status}.',
                    'lead_code': lcode,
                    'lead_id': lid,
                    'action_label': 'Retomar contato',
                    'target_tab': 'leads',
                })
            elif days_stalled >= 3:
                alerts.append({
                    'id': f'stalled3-{lid}',
                    'severity': 'medio',
                    'type': 'lead_parado_3d',
                    'title': f'Lead sem atualização há {days_stalled} dias ({lcode})',
                    'detail': f'{dev} — etapa atual: {status}.',
                    'lead_code': lcode,
                    'lead_id': lid,
                    'action_label': 'Ver lead',
                    'target_tab': 'leads',
                })

        # E. Mudança para Vendido (e alerta se ainda falta registrar comissão/venda)
        if status == 'Vendido':
            if lid not in sold_lead_ids:
                alerts.append({
                    'id': f'sold-missing-{lid}',
                    'severity': 'alto',
                    'type': 'vendido_sem_registro_comissao',
                    'title': f'Lead marcado como Vendido sem valores lançados ({lcode})',
                    'detail': f'{dev} — registre valor da venda e comissão na aba Vendas para gerar a memória de cálculo dos 5%.',
                    'lead_code': lcode,
                    'lead_id': lid,
                    'action_label': 'Registrar Venda',
                    'target_tab': 'sales',
                })
            elif (now - updated_dt).days <= 14:
                alerts.append({
                    'id': f'sold-recent-{lid}',
                    'severity': 'info',
                    'type': 'mudanca_vendido',
                    'title': f'Venda confirmada registrada ({lcode})',
                    'detail': f'{dev} — confira memória de cálculo e status de pagamento na aba Vendas.',
                    'lead_code': lcode,
                    'lead_id': lid,
                    'action_label': 'Ver Venda',
                    'target_tab': 'sales',
                })

    priority_order = {'critico': 0, 'alto': 1, 'medio': 2, 'info': 3}
    alerts.sort(key=lambda a: priority_order.get(a['severity'], 9))

    counts = {
        'total': len(alerts),
        'critico': sum(1 for a in alerts if a['severity'] == 'critico'),
        'alto': sum(1 for a in alerts if a['severity'] == 'alto'),
        'medio': sum(1 for a in alerts if a['severity'] == 'medio'),
        'info': sum(1 for a in alerts if a['severity'] == 'info'),
    }

    webhook_url = (os.environ.get('ALERT_WEBHOOK_URL') or '').strip()
    email_enabled = (os.environ.get('ALERT_EMAIL_ENABLED') or '').strip().lower() in {'1', 'true', 'yes', 'on'}
    smtp_ready = bool(email_enabled and os.environ.get('SMTP_HOST') and os.environ.get('ALERT_EMAIL_TO'))

    return {
        'counts': counts,
        'items': alerts,
        'channels': {
            'internal_dashboard': True,
            'webhook_enabled': bool(webhook_url),
            'email_enabled': smtp_ready,
        },
    }


def dispatch_external_alert(event_type: str, summary: str, lead_code: str = '', development: str = '') -> None:
    """
    Dispara notificação externa opcional (Webhook e/ou E-mail SMTP) apenas se configurada
    nas variáveis de ambiente. Nunca envia telefone, e-mail ou nome do cliente (PII).
    """
    site_url = (os.environ.get('SITE_URL') or 'https://salgueiroimoveis.com').strip().rstrip('/')
    payload = {
        'source': 'salgueiro_imoveis_crm',
        'event_type': event_type,
        'lead_code': lead_code,
        'development': development,
        'summary': summary,
        'admin_url': f'{site_url}/admin',
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }

    webhook_url = (os.environ.get('ALERT_WEBHOOK_URL') or '').strip()
    if webhook_url.startswith('https://'):
        try:
            body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
            req = urllib.request.Request(
                webhook_url,
                data=body,
                method='POST',
                headers={'Content-Type': 'application/json'},
            )
            urllib.request.urlopen(req, timeout=4).read()
        except Exception:
            logger.warning('Falha não-bloqueante ao enviar alerta para webhook (event=%s)', event_type)

    email_enabled = (os.environ.get('ALERT_EMAIL_ENABLED') or '').strip().lower() in {'1', 'true', 'yes', 'on'}
    smtp_host = (os.environ.get('SMTP_HOST') or '').strip()
    smtp_to = (os.environ.get('ALERT_EMAIL_TO') or '').strip()
    if email_enabled and smtp_host and smtp_to:
        try:
            smtp_port = int(os.environ.get('SMTP_PORT') or '587')
            smtp_user = (os.environ.get('SMTP_USER') or '').strip()
            smtp_pass = (os.environ.get('SMTP_PASS') or '').strip()
            msg = EmailMessage()
            msg['Subject'] = f'[Salgueiro CRM] {event_type} · {lead_code or "Alerta"}'
            msg['From'] = smtp_user or 'noreply@salgueiroimoveis.com'
            msg['To'] = smtp_to
            msg.set_content(
                f"{summary}\n\nCódigo: {lead_code or '-'}\nEmpreendimento: {development or '-'}\n"
                f"Acesse o painel seguro: {site_url}/admin\n"
            )
            with smtplib.SMTP(smtp_host, smtp_port, timeout=5) as server:
                server.starttls()
                if smtp_user and smtp_pass:
                    server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        except Exception:
            logger.warning('Falha não-bloqueante ao enviar e-mail de alerta (event=%s)', event_type)


# ============================================================================
# 6. DASHBOARD, FILTROS DE LEADS, VENDAS E AUDITORIA
# ============================================================================
def compute_dashboard_summary(
    leads: List[Dict[str, Any]],
    sales: List[Dict[str, Any]],
    book_downloads: List[Dict[str, Any]],
    sync_logs: List[Dict[str, Any]],
    active_terms: Dict[str, Any],
    acceptances: List[Dict[str, Any]],
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    today_brt = now.astimezone(BRT).date()
    d7 = now - timedelta(days=7)
    d30 = now - timedelta(days=30)

    site_leads = [l for l in leads if (l.get('origem') or '') == 'site_salgueiro']
    leads_today = 0
    leads_7d = 0
    leads_30d = 0
    stalled_3d = 0
    stalled_7d = 0

    by_stage = {stage: 0 for stage in PIPELINE_STAGES}
    by_origin: Dict[str, int] = {}
    by_development: Dict[str, int] = {}

    for l in leads:
        created = _parse_iso_dt(l.get('created_at')) or now
        updated = _parse_iso_dt(l.get('last_interaction_at') or l.get('updated_at') or l.get('created_at')) or created
        if created.astimezone(BRT).date() == today_brt:
            leads_today += 1
        if created >= d7:
            leads_7d += 1
        if created >= d30:
            leads_30d += 1

        st = l.get('status') or 'Novo'
        by_stage[st] = by_stage.get(st, 0) + 1

        if st in OPEN_STAGES:
            gap_days = (now - updated).days
            if gap_days >= 3:
                stalled_3d += 1
            if gap_days >= 7:
                stalled_7d += 1

        orig_label = l.get('utm_source') or l.get('origem') or 'direto'
        if l.get('origem') != 'site_salgueiro':
            orig_label = 'CRM empresa / sem origem comprovada'
        by_origin[orig_label] = by_origin.get(orig_label, 0) + 1

        dev_label = l.get('empreendimento') or 'Não informado'
        by_development[dev_label] = by_development.get(dev_label, 0) + 1

    total_leads = len(leads)
    visits_reached = sum(1 for l in leads if (l.get('status') or '') in VISIT_STAGES)
    sold_leads_count = sum(1 for l in leads if (l.get('status') or '') == 'Vendido')

    site_sales = [s for s in sales if s.get('eligible_for_share')]
    total_sold_value = round(sum(float(s.get('sale_value') or 0) for s in site_sales), 2)
    total_commission_value = round(sum(float(s.get('broker_commission_value') or 0) for s in site_sales), 2)
    share_expected = round(
        sum(float(s.get('share_amount_due') or 0) for s in site_sales if s.get('payment_status') in {'pendente', 'previsto', 'contestado'}),
        2,
    )
    share_received = round(
        sum(float(s.get('share_amount_due') or 0) for s in site_sales if s.get('payment_status') == 'pago'),
        2,
    )

    alerts = build_alerts(leads, sales, sync_logs, active_terms, acceptances)
    latest_acceptance = acceptances[0] if acceptances else None
    last_sync = sync_logs[0] if sync_logs else None

    return {
        'kpis': {
            'total_leads': total_leads,
            'site_leads': len(site_leads),
            'leads_today': leads_today,
            'leads_7d': leads_7d,
            'leads_30d': leads_30d,
            'forms_submitted': len(site_leads),
            'book_downloads': len(book_downloads),
            'visits_count': visits_reached,
            'sold_leads_count': sold_leads_count,
            'rate_lead_to_visit': round((visits_reached / total_leads) * 100, 1) if total_leads else 0.0,
            'rate_lead_to_sale': round((sold_leads_count / total_leads) * 100, 1) if total_leads else 0.0,
            'site_sales_count': len(site_sales),
            'total_sold_value': total_sold_value,
            'total_commission_value': total_commission_value,
            'share_expected': share_expected,
            'share_received': share_received,
            'stalled_3d': stalled_3d,
            'stalled_7d': stalled_7d,
        },
        'funnel': [{'stage': s, 'count': by_stage.get(s, 0)} for s in PIPELINE_STAGES],
        'by_origin': sorted([{'label': k, 'count': v} for k, v in by_origin.items()], key=lambda x: -x['count']),
        'by_development': sorted([{'label': k, 'count': v} for k, v in by_development.items()], key=lambda x: -x['count']),
        'alerts': alerts,
        'active_terms': active_terms,
        'latest_acceptance': latest_acceptance,
        'terms_accepted_current_version': bool(
            latest_acceptance and str(latest_acceptance.get('terms_version')) == str(active_terms.get('version'))
        ),
        'last_sync': last_sync,
        'transparency_notice': (
            'Acessos, páginas vistas e cliques externos vêm do Google Analytics 4 e do Google Search Console. '
            'As etapas comerciais (visita, proposta e venda) só são confirmadas quando o corretor atualizar este CRM espelho.'
        ),
    }


def filter_leads_list(leads: List[Dict[str, Any]], args: Dict[str, str]) -> List[Dict[str, Any]]:
    q = (args.get('q') or '').strip().lower()
    status = (args.get('status') or '').strip()
    dev = (args.get('empreendimento') or '').strip().lower()
    origin = (args.get('origem') or '').strip().lower()
    date_from = _parse_date(args.get('date_from'))
    date_to = _parse_date(args.get('date_to'))
    stalled_days = int(args.get('stalled_days') or '0') if str(args.get('stalled_days') or '').isdigit() else 0
    now = datetime.now(timezone.utc)

    filtered = []
    for l in leads:
        if status and (l.get('status') or '') != status:
            continue
        if dev and dev not in (l.get('empreendimento') or '').lower():
            continue
        if origin:
            combined_orig = f"{l.get('origem') or ''} {l.get('utm_source') or ''} {l.get('origin_code') or ''}".lower()
            if origin not in combined_orig:
                continue
        if q:
            hay = ' '.join([
                str(l.get('nome') or ''),
                str(l.get('whatsapp_display') or ''),
                str(l.get('whatsapp_normalized') or ''),
                str(l.get('email') or ''),
                str(l.get('lead_code') or ''),
                str(l.get('empreendimento') or ''),
                str(l.get('external_crm_id') or ''),
            ]).lower()
            if q not in hay:
                continue

        created = _parse_iso_dt(l.get('created_at')) or now
        created_d = created.astimezone(BRT).date()
        if date_from and created_d < date_from:
            continue
        if date_to and created_d > date_to:
            continue

        if stalled_days > 0:
            if (l.get('status') or '') not in OPEN_STAGES:
                continue
            updated = _parse_iso_dt(l.get('last_interaction_at') or l.get('updated_at') or l.get('created_at')) or created
            if (now - updated).days < stalled_days:
                continue

        filtered.append(l)
    return filtered


def build_manual_lead_row(payload: Dict[str, Any], user: Dict[str, Any], active_terms: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    nome = _clean_text(payload.get('nome'), 120)
    if len(nome) < 2:
        errors.append('Informe o nome do lead.')

    wa_norm, wa_disp, wa_err = normalize_br_whatsapp(payload.get('whatsapp'))
    if wa_err:
        errors.append(wa_err)

    empreendimento = _clean_text(payload.get('empreendimento'), 120) or 'Ainda estou escolhendo / Indicação do corretor'
    regiao = _clean_text(payload.get('regiao'), 80) or DEVELOPMENT_REGION_MAP.get(empreendimento, 'Brasília')
    status = _clean_text(payload.get('status'), 40) or 'Novo'
    if status not in PIPELINE_STAGES:
        status = 'Novo'

    origem = _clean_text(payload.get('origem'), 60) or 'site_salgueiro'
    if origem not in {'site_salgueiro', 'crm_empresa'}:
        origem = 'site_salgueiro'

    if errors:
        return None, errors

    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        'lead_code': generate_lead_code('SI' if origem == 'site_salgueiro' else 'CRM'),
        'nome': nome,
        'whatsapp_normalized': wa_norm,
        'whatsapp_display': wa_disp,
        'email': _clean_text(payload.get('email'), 160).lower() or None,
        'empreendimento': empreendimento,
        'regiao': regiao,
        'objetivo': _clean_text(payload.get('objetivo'), 40) or 'Ainda avaliando',
        'melhor_horario': _clean_text(payload.get('melhor_horario'), 40) or None,
        'tipo_solicitacao': _clean_text(payload.get('tipo_solicitacao'), 30) or 'manual',
        'origem': origem,
        'utm_source': _clean_text(payload.get('utm_source'), 120) or ('manual_admin' if origem == 'site_salgueiro' else 'crm_empresa'),
        'utm_medium': _clean_text(payload.get('utm_medium'), 120) or 'manual',
        'utm_campaign': _clean_text(payload.get('utm_campaign'), 160) or None,
        'landing_page': '/admin',
        'referrer': 'cadastro_manual',
        'cta_location': 'admin_manual',
        'origin_code': _clean_text(payload.get('origin_code'), 60) or ('SI-MANUAL-GERAL' if origem == 'site_salgueiro' else 'CRM-EMPRESA'),
        'consent_contact': True,
        'consent_contact_at': now_iso,
        'consent_marketing': False,
        'status': status,
        'responsavel': _clean_text(payload.get('responsavel'), 80) or 'Leonardo Salgueiro',
        'proxima_acao': _clean_text(payload.get('proxima_acao'), 200) or None,
        'data_proxima_acao': payload.get('data_proxima_acao') or None,
        'observacoes': _clean_text(payload.get('observacoes'), 1000) or None,
        'external_crm_id': _clean_text(payload.get('external_crm_id'), 80) or None,
        'first_touch_at': now_iso,
        'last_touch_at': now_iso,
        'last_interaction_at': now_iso,
        'terms_version_at_creation': str(active_terms.get('version') or '1.0'),
        'share_pct_at_creation': float(active_terms.get('commission_share_pct') or 5.0),
        'attribution_window_days_at_creation': int(active_terms.get('attribution_window_days') or 180),
    }, []
