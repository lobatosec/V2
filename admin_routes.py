"""
SALGUEIRO IMÓVEIS — ROTAS PROTEGIDAS DO CRM (/admin e /api/admin/*) — FASE 4
"""

from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from flask import Blueprint, Response, jsonify, make_response, request

from crm_import_service import (
    TARGET_IMPORT_FIELDS,
    commit_import_to_supabase,
    export_leads_to_csv,
    export_sales_to_csv,
    parse_uploaded_file,
    reconcile_import_rows,
    suggest_column_mapping,
)
from crm_service import (
    ALLOWED_DISPUTE_STATUSES,
    ALLOWED_PAYMENT_STATUSES,
    ALLOWED_ROLES,
    PIPELINE_STAGES,
    SupabaseAdminClient,
    authenticate_admin,
    build_manual_lead_row,
    calculate_sale_share,
    compute_dashboard_summary,
    create_session_token,
    dispatch_external_alert,
    filter_leads_list,
    get_active_partnership_terms,
    get_effective_terms_for_new_lead,
    hash_password,
    verify_session_token,
)
from lead_service import _clean_text, hash_ip, normalize_br_whatsapp

BASE_DIR = Path(__file__).resolve().parent
SESSION_COOKIE_NAME = 'si_admin_session'

admin_bp = Blueprint('admin_crm', __name__)


def _client_ip() -> str:
    fwd = request.headers.get('X-Forwarded-For', '')
    return fwd.split(',')[0].strip() if fwd else (request.remote_addr or 'unknown')


def get_current_admin() -> Optional[Dict[str, Any]]:
    token = request.cookies.get(SESSION_COOKIE_NAME, '')
    return verify_session_token(token)


def require_admin(role: Optional[str] = None) -> Callable:
    def decorator(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_admin()
            if not user:
                return jsonify({'ok': False, 'error': 'Autenticação necessária.'}), 401
            if role and user.get('role') != role:
                return jsonify({'ok': False, 'error': 'Permissão restrita ao perfil Proprietário.'}), 403
            return fn(user, *args, **kwargs)
        return wrapper
    return decorator


def _log_sync(client: SupabaseAdminClient, user_name: str, action_type: str, summary: str, stats: Optional[Dict[str, Any]] = None) -> None:
    client.insert('crm_sync_logs', {
        'user_name': user_name,
        'action_type': action_type,
        'summary': summary[:300],
        'stats_json': stats or {},
    })


@admin_bp.route('/admin')
@admin_bp.route('/admin/')
def admin_page():
    """Serve a interface administrativa separada do site público."""
    admin_html = BASE_DIR / 'admin.html'
    if not admin_html.is_file():
        return Response('Painel /admin não encontrado.', status=404)
    resp = Response(admin_html.read_text(encoding='utf-8'), mimetype='text/html; charset=utf-8')
    resp.headers['Cache-Control'] = 'no-store'
    resp.headers['X-Robots-Tag'] = 'noindex, nofollow'
    return resp


@admin_bp.route('/api/admin/login', methods=['POST'])
def api_admin_login():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get('email') or '').strip()
    password = str(payload.get('password') or '')

    user, msg = authenticate_admin(email, password)
    if not user:
        return jsonify({'ok': False, 'error': msg}), 401

    token = create_session_token(user)
    is_https = request.is_secure or request.headers.get('X-Forwarded-Proto', '') == 'https'
    resp = make_response(jsonify({'ok': True, 'user': user}))
    resp.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        httponly=True,
        samesite='Lax',
        secure=is_https,
        path='/',
        max_age=12 * 3600,
    )
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/logout', methods=['POST'])
def api_admin_logout():
    resp = make_response(jsonify({'ok': True}))
    resp.delete_cookie(SESSION_COOKIE_NAME, path='/')
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/me', methods=['GET'])
@require_admin()
def api_admin_me(user: Dict[str, Any]):
    resp = jsonify({'ok': True, 'user': user})
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/dashboard', methods=['GET'])
@require_admin()
def api_admin_dashboard(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado nas variáveis de ambiente.'}), 503

    _, leads, _ = client.select('leads', {'order': 'created_at.desc', 'limit': '2000'})
    _, sales, _ = client.select('sales', {'order': 'created_at.desc', 'limit': '1000'})
    _, downloads, _ = client.select('book_downloads', {'select': 'id,lead_code,created_at', 'limit': '2000'})
    _, sync_logs, _ = client.select('crm_sync_logs', {'order': 'created_at.desc', 'limit': '20'})
    _, acceptances, _ = client.select('term_acceptances', {'order': 'accepted_at.desc', 'limit': '20'})
    active_terms = get_active_partnership_terms(client)

    summary = compute_dashboard_summary(leads, sales, downloads, sync_logs, active_terms, acceptances)
    resp = jsonify({'ok': True, 'user': user, 'dashboard': summary})
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/leads', methods=['GET'])
@require_admin()
def api_admin_list_leads(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    _, leads, _ = client.select('leads', {'order': 'created_at.desc', 'limit': '2000'})
    filtered = filter_leads_list(leads, request.args.to_dict())
    resp = jsonify({'ok': True, 'total': len(filtered), 'stages': PIPELINE_STAGES, 'leads': filtered})
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/leads', methods=['POST'])
@require_admin()
def api_admin_create_lead(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    payload = request.get_json(silent=True) or {}
    effective_terms = get_effective_terms_for_new_lead(client)
    row, errors = build_manual_lead_row(payload, user, effective_terms)
    if errors or not row:
        return jsonify({'ok': False, 'errors': errors}), 422

    ok, saved, err = client.insert('leads', row)
    if not ok or not isinstance(saved, dict):
        return jsonify({'ok': False, 'error': f'Erro ao salvar lead ({err}).'}), 500

    client.insert('lead_history', {
        'lead_id': saved['id'],
        'tipo': 'lead_criado_manual',
        'descricao': f"Lead criado manualmente no /admin por {user['name']} (origem: {row['origem']}).",
        'usuario': user['name'],
        'status_anterior': None,
        'novo_status': row['status'],
        'metadata_json': {'lead_code': row['lead_code'], 'origem': row['origem']},
    })
    _log_sync(client, user['name'], 'manual_update', f"Cadastro manual do lead {row['lead_code']}")
    return jsonify({'ok': True, 'lead': saved}), 201


@admin_bp.route('/api/admin/leads/<lead_id>', methods=['GET'])
@require_admin()
def api_admin_lead_detail(user: Dict[str, Any], lead_id: str):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    ok, rows, _ = client.select('leads', {'id': f'eq.{lead_id}', 'limit': '1'})
    if not ok or not rows:
        return jsonify({'ok': False, 'error': 'Lead não encontrado.'}), 404

    _, history, _ = client.select('lead_history', {'lead_id': f'eq.{lead_id}', 'order': 'created_at.desc'})
    _, sales, _ = client.select('sales', {'lead_id': f'eq.{lead_id}', 'order': 'created_at.desc'})
    _, books, _ = client.select('book_downloads', {'lead_id': f'eq.{lead_id}', 'order': 'created_at.desc'})

    resp = jsonify({
        'ok': True,
        'lead': rows[0],
        'history': history,
        'sales': sales,
        'book_downloads': books,
    })
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/leads/<lead_id>', methods=['PATCH'])
@require_admin()
def api_admin_update_lead(user: Dict[str, Any], lead_id: str):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    ok, rows, _ = client.select('leads', {'id': f'eq.{lead_id}', 'limit': '1'})
    if not ok or not rows:
        return jsonify({'ok': False, 'error': 'Lead não encontrado.'}), 404
    existing = rows[0]

    payload = request.get_json(silent=True) or {}
    updates: Dict[str, Any] = {}
    changes_desc = []
    now_iso = datetime.now(timezone.utc).isoformat()

    # Origem e lead_code são estritamente imutáveis (ignoramos/rejeitamos qualquer tentativa)
    if 'lead_code' in payload and payload['lead_code'] != existing.get('lead_code'):
        return jsonify({'ok': False, 'error': 'O lead_code não pode ser alterado ou apagado.'}), 400
    if 'origem' in payload and existing.get('origem') == 'site_salgueiro' and payload['origem'] != 'site_salgueiro':
        return jsonify({'ok': False, 'error': 'A origem de um lead nascido no site não pode ser removida.'}), 400

    old_status = existing.get('status') or 'Novo'
    new_status = old_status
    if 'status' in payload:
        candidate_status = _clean_text(payload.get('status'), 40)
        if candidate_status not in PIPELINE_STAGES:
            return jsonify({'ok': False, 'error': 'Etapa de pipeline inválida.'}), 422
        if candidate_status != old_status:
            updates['status'] = candidate_status
            new_status = candidate_status
            changes_desc.append(f'Status: {old_status} → {new_status}')
            if old_status == 'Novo' and not existing.get('first_response_at'):
                updates['first_response_at'] = now_iso

    editable_text_fields = [
        ('nome', 120),
        ('empreendimento', 120),
        ('regiao', 80),
        ('objetivo', 40),
        ('melhor_horario', 40),
        ('responsavel', 80),
        ('proxima_acao', 200),
        ('observacoes', 1200),
        ('external_crm_id', 80),
    ]
    for field, max_len in editable_text_fields:
        if field in payload:
            val = _clean_text(payload.get(field), max_len)
            if val != (existing.get(field) or ''):
                updates[field] = val or None
                changes_desc.append(f'{field} atualizado')

    if 'email' in payload:
        new_email = _clean_text(payload.get('email'), 160).lower() or None
        if new_email != existing.get('email'):
            updates['email'] = new_email
            changes_desc.append('e-mail atualizado')

    if 'whatsapp' in payload and str(payload.get('whatsapp') or '').strip():
        wa_norm, wa_disp, wa_err = normalize_br_whatsapp(payload.get('whatsapp'))
        if wa_err:
            return jsonify({'ok': False, 'error': wa_err}), 422
        if wa_norm != existing.get('whatsapp_normalized'):
            updates['whatsapp_normalized'] = wa_norm
            updates['whatsapp_display'] = wa_disp
            changes_desc.append('WhatsApp atualizado')

    if 'data_proxima_acao' in payload:
        updates['data_proxima_acao'] = payload.get('data_proxima_acao') or None
        changes_desc.append('data da próxima ação atualizada')

    if not updates:
        return jsonify({'ok': True, 'lead': existing, 'unchanged': True})

    updates['last_interaction_at'] = now_iso
    ok_patch, updated, err = client.patch('leads', {'id': f'eq.{lead_id}'}, updates)
    if not ok_patch:
        return jsonify({'ok': False, 'error': f'Falha ao atualizar lead ({err}).'}), 500

    note = _clean_text(payload.get('nota_auditoria'), 400)
    desc = '; '.join(changes_desc)
    if note:
        desc = f'{desc} — Nota: {note}' if desc else note

    client.insert('lead_history', {
        'lead_id': lead_id,
        'tipo': 'mudanca_status' if new_status != old_status else 'atualizacao_lead',
        'descricao': desc or 'Atualização de dados do lead',
        'usuario': user['name'],
        'status_anterior': old_status,
        'novo_status': new_status,
        'metadata_json': {'fields': list(updates.keys())},
    })
    _log_sync(client, user['name'], 'manual_update', f"Atualização do lead {existing.get('lead_code')}: {desc[:120]}")

    if new_status == 'Vendido' and old_status != 'Vendido':
        dispatch_external_alert(
            'lead_vendido',
            f"Lead {existing.get('lead_code')} marcado como VENDIDO por {user['name']}.",
            lead_code=existing.get('lead_code') or '',
            development=existing.get('empreendimento') or '',
        )

    return jsonify({'ok': True, 'lead': updated})


@admin_bp.route('/api/admin/leads/<lead_id>/interactions', methods=['POST'])
@require_admin()
def api_admin_add_interaction(user: Dict[str, Any], lead_id: str):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    ok, rows, _ = client.select('leads', {'id': f'eq.{lead_id}', 'limit': '1'})
    if not ok or not rows:
        return jsonify({'ok': False, 'error': 'Lead não encontrado.'}), 404
    lead = rows[0]

    payload = request.get_json(silent=True) or {}
    tipo = _clean_text(payload.get('tipo'), 40) or 'interacao'
    descricao = _clean_text(payload.get('descricao'), 1000)
    if len(descricao) < 2:
        return jsonify({'ok': False, 'error': 'Descreva a interação realizada.'}), 422

    now_iso = datetime.now(timezone.utc).isoformat()
    ok_ins, saved_hist, err = client.insert('lead_history', {
        'lead_id': lead_id,
        'tipo': tipo,
        'descricao': descricao,
        'usuario': user['name'],
        'status_anterior': lead.get('status'),
        'novo_status': lead.get('status'),
        'metadata_json': {},
    })
    if not ok_ins:
        return jsonify({'ok': False, 'error': f'Erro ao registrar interação ({err}).'}), 500

    patch_fields = {'last_interaction_at': now_iso}
    if not lead.get('first_response_at'):
        patch_fields['first_response_at'] = now_iso
    client.patch('leads', {'id': f'eq.{lead_id}'}, patch_fields)
    _log_sync(client, user['name'], 'manual_update', f"Interação registrada no lead {lead.get('lead_code')}")
    return jsonify({'ok': True, 'interaction': saved_hist}), 201


@admin_bp.route('/api/admin/sales', methods=['GET'])
@require_admin()
def api_admin_list_sales(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    _, sales, _ = client.select('sales', {'order': 'sale_date.desc,created_at.desc', 'limit': '1000'})
    resp = jsonify({'ok': True, 'sales': sales})
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/sales', methods=['POST'])
@require_admin()
def api_admin_create_sale(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    payload = request.get_json(silent=True) or {}
    lead_id = _clean_text(payload.get('lead_id'), 80)
    if not lead_id:
        return jsonify({'ok': False, 'error': 'Selecione o lead correspondente à venda.'}), 422

    ok_lead, rows, _ = client.select('leads', {'id': f'eq.{lead_id}', 'limit': '1'})
    if not ok_lead or not rows:
        return jsonify({'ok': False, 'error': 'Lead não encontrado.'}), 404
    lead = rows[0]

    try:
        sale_value = float(payload.get('sale_value') or 0)
        broker_commission = float(payload.get('broker_commission_value') or 0)
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'Informe valores numéricos válidos para venda e comissão.'}), 422

    if sale_value <= 0 or broker_commission < 0:
        return jsonify({'ok': False, 'error': 'Valor da venda deve ser maior que zero e comissão não pode ser negativa.'}), 422

    sale_date = _clean_text(payload.get('sale_date'), 20) or datetime.now(timezone.utc).strftime('%Y-%m-%d')
    proposal_date = _clean_text(payload.get('proposal_date'), 20) or None
    active_terms = get_active_partnership_terms(client)
    calc = calculate_sale_share(
        lead,
        sale_value,
        broker_commission,
        sale_date,
        payment_due_days=int(active_terms.get('payment_due_days') or 5),
    )

    pay_status = _clean_text(payload.get('payment_status'), 30) or ('previsto' if calc['eligible_for_share'] else 'nao_aplicavel')
    if pay_status not in ALLOWED_PAYMENT_STATUSES:
        pay_status = 'previsto'

    sale_row = {
        'lead_id': lead_id,
        'lead_code': lead['lead_code'],
        'empreendimento': _clean_text(payload.get('empreendimento'), 120) or lead.get('empreendimento') or 'Emplavi',
        'unidade': _clean_text(payload.get('unidade'), 60) or None,
        'proposal_date': proposal_date,
        'sale_date': sale_date[:10],
        'sale_value': calc['sale_value'],
        'broker_commission_value': calc['broker_commission_value'],
        'share_pct_applied': calc['share_pct_applied'],
        'share_amount_due': calc['share_amount_due'],
        'attribution_window_days_applied': calc['attribution_window_days_applied'],
        'within_attribution_window': calc['within_attribution_window'],
        'eligible_for_share': calc['eligible_for_share'],
        'payment_status': pay_status,
        'payment_due_date': _clean_text(payload.get('payment_due_date'), 20) or calc['suggested_payment_due_date'],
        'payment_received_date': _clean_text(payload.get('payment_received_date'), 20) or None,
        'notes': _clean_text(payload.get('notes'), 1000) or None,
        'dispute_status': 'nenhuma',
        'created_by': user['name'],
    }

    ok_ins, saved_sale, err = client.insert('sales', sale_row)
    if not ok_ins:
        return jsonify({'ok': False, 'error': f'Erro ao registrar venda ({err}).'}), 500

    # Atualiza status do lead para Vendido e grava trilha de auditoria
    now_iso = datetime.now(timezone.utc).isoformat()
    old_status = lead.get('status') or 'Novo'
    client.patch('leads', {'id': f'eq.{lead_id}'}, {'status': 'Vendido', 'last_interaction_at': now_iso})
    client.insert('lead_history', {
        'lead_id': lead_id,
        'tipo': 'venda_registrada',
        'descricao': f"Venda registrada por {user['name']}. {calc['memory_note']}",
        'usuario': user['name'],
        'status_anterior': old_status,
        'novo_status': 'Vendido',
        'metadata_json': calc,
    })
    _log_sync(client, user['name'], 'manual_update', f"Venda registrada no lead {lead['lead_code']}")
    dispatch_external_alert(
        'venda_registrada',
        f"Venda lançada para o lead {lead['lead_code']} ({sale_row['empreendimento']}).",
        lead_code=lead['lead_code'],
        development=sale_row['empreendimento'],
    )
    return jsonify({'ok': True, 'sale': saved_sale, 'calculation': calc}), 201


@admin_bp.route('/api/admin/sales/<sale_id>', methods=['PATCH'])
@require_admin()
def api_admin_update_sale(user: Dict[str, Any], sale_id: str):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    ok, rows, _ = client.select('sales', {'id': f'eq.{sale_id}', 'limit': '1'})
    if not ok or not rows:
        return jsonify({'ok': False, 'error': 'Venda não encontrada.'}), 404
    existing = rows[0]

    payload = request.get_json(silent=True) or {}
    updates: Dict[str, Any] = {'updated_at': datetime.now(timezone.utc).isoformat()}

    if 'payment_status' in payload:
        st = _clean_text(payload.get('payment_status'), 30)
        if st not in ALLOWED_PAYMENT_STATUSES:
            return jsonify({'ok': False, 'error': 'Status de pagamento inválido.'}), 422
        updates['payment_status'] = st
    if 'payment_due_date' in payload:
        updates['payment_due_date'] = _clean_text(payload.get('payment_due_date'), 20) or None
    if 'payment_received_date' in payload:
        updates['payment_received_date'] = _clean_text(payload.get('payment_received_date'), 20) or None
    if 'notes' in payload:
        updates['notes'] = _clean_text(payload.get('notes'), 1000) or None

    # Contestações: apenas o Proprietário resolve/altera estado de contestação
    if 'dispute_status' in payload or 'dispute_notes' in payload:
        if user.get('role') != 'proprietario':
            return jsonify({'ok': False, 'error': 'Gestão de contestações é restrita ao Proprietário.'}), 403
        if 'dispute_status' in payload:
            ds = _clean_text(payload.get('dispute_status'), 30)
            if ds not in ALLOWED_DISPUTE_STATUSES:
                return jsonify({'ok': False, 'error': 'Status de contestação inválido.'}), 422
            updates['dispute_status'] = ds
        if 'dispute_notes' in payload:
            updates['dispute_notes'] = _clean_text(payload.get('dispute_notes'), 1000) or None

    ok_p, updated, err = client.patch('sales', {'id': f'eq.{sale_id}'}, updates)
    if not ok_p:
        return jsonify({'ok': False, 'error': f'Falha ao atualizar venda ({err}).'}), 500

    client.insert('lead_history', {
        'lead_id': existing['lead_id'],
        'tipo': 'venda_atualizada',
        'descricao': f"Venda atualizada por {user['name']} (status pagamento: {updates.get('payment_status', existing.get('payment_status'))}).",
        'usuario': user['name'],
        'status_anterior': 'Vendido',
        'novo_status': 'Vendido',
        'metadata_json': {'sale_id': sale_id},
    })
    return jsonify({'ok': True, 'sale': updated})


@admin_bp.route('/api/admin/terms', methods=['GET'])
@require_admin()
def api_admin_get_terms(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    active_terms = get_active_partnership_terms(client)
    _, versions, _ = client.select('partnership_terms', {'order': 'created_at.desc', 'limit': '20'})
    _, acceptances, _ = client.select('term_acceptances', {'order': 'accepted_at.desc', 'limit': '30'})
    accepted_current = any(str(a.get('terms_version')) == str(active_terms.get('version')) for a in acceptances)

    resp = jsonify({
        'ok': True,
        'active_terms': active_terms,
        'accepted_current_version': accepted_current,
        'versions': versions,
        'acceptances': acceptances,
    })
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/terms/accept', methods=['POST'])
@require_admin()
def api_admin_accept_terms(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    active = get_active_partnership_terms(client)
    ok, saved, err = client.insert('term_acceptances', {
        'user_id': user['uid'],
        'user_name': user['name'],
        'user_email': user['email'],
        'terms_version': active['version'],
        'commission_share_pct': float(active['commission_share_pct']),
        'attribution_window_days': int(active['attribution_window_days']),
        'payment_due_days': int(active['payment_due_days']),
        'monthly_fee_enabled': bool(active.get('monthly_fee_enabled', False)),
        'monthly_fee_amount': float(active.get('monthly_fee_amount', 0.0)),
        'ip_hash': hash_ip(_client_ip()),
    })
    if not ok:
        return jsonify({'ok': False, 'error': f'Erro ao registrar aceite ({err}).'}), 500
    return jsonify({'ok': True, 'acceptance': saved}), 201


@admin_bp.route('/api/admin/terms/config', methods=['POST'])
@require_admin(role='proprietario')
def api_admin_config_terms(user: Dict[str, Any]):
    """Exclusivo do Proprietário (Leonardo Lobato): cria nova versão dos termos (não retroativa)."""
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    payload = request.get_json(silent=True) or {}
    try:
        pct = round(float(payload.get('commission_share_pct', 5.0)), 2)
        window_days = int(payload.get('attribution_window_days', 180))
        payment_due_days = int(payload.get('payment_due_days', 5))
        monthly_enabled = bool(payload.get('monthly_fee_enabled', False))
        monthly_amount = round(float(payload.get('monthly_fee_amount', 0.0)), 2) if monthly_enabled else 0.0
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'Parâmetros numéricos inválidos.'}), 422

    if not (0 <= pct <= 50) or not (1 <= window_days <= 1095) or not (0 <= payment_due_days <= 180) or monthly_amount < 0:
        return jsonify({'ok': False, 'error': 'Valores fora dos limites permitidos.'}), 422

    current = get_active_partnership_terms(client)
    try:
        major, minor = str(current.get('version') or '1.0').split('.', 1)
        next_version = f'{int(major)}.{int(minor) + 1}'
    except ValueError:
        next_version = f"1.{int(time.time()) % 1000}"

    fee_clause = (
        f' Mensalidade/manutenção ativa: R$ {monthly_amount:,.2f}/mês.'
        if monthly_enabled else
        ' Mensalidade/manutenção: desligada (R$ 0,00).'
    )
    summary = _clean_text(payload.get('terms_summary'), 1200) or (
        f'O uso do site Salgueiro Imóveis, do CRM integrado, do rastreamento de origem e dos relatórios '
        f'corresponde a uma participação de {pct:.2f}% sobre a comissão efetivamente recebida pelo corretor '
        f'em vendas originadas pelo site, dentro da janela de atribuição de {window_days} dias '
        f'(NÃO incide sobre o valor total do imóvel). Prazo de repasse: {payment_due_days} dias após recebimento da comissão.'
        f'{fee_clause} Vale somente para leads criados após o novo aceite.'
    )

    # Desativa versão anterior e grava a nova versão
    if current.get('id'):
        client.patch('partnership_terms', {'id': f"eq.{current['id']}"}, {'is_active': False})

    ok, saved, err = client.insert('partnership_terms', {
        'version': next_version,
        'updated_by': user['name'],
        'commission_share_pct': pct,
        'attribution_window_days': window_days,
        'payment_due_days': payment_due_days,
        'monthly_fee_enabled': monthly_enabled,
        'monthly_fee_amount': monthly_amount,
        'terms_summary': summary,
        'is_active': True,
    })
    if not ok:
        return jsonify({'ok': False, 'error': f'Erro ao publicar nova versão ({err}).'}), 500
    return jsonify({'ok': True, 'terms': saved}), 201


@admin_bp.route('/api/admin/users', methods=['GET'])
@require_admin(role='proprietario')
def api_admin_list_users(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503
    _, rows, _ = client.select(
        'admin_users',
        {'select': 'id,created_at,name,email,role,active,last_login_at', 'order': 'created_at.asc'},
    )
    return jsonify({'ok': True, 'users': rows})


@admin_bp.route('/api/admin/users', methods=['POST'])
@require_admin(role='proprietario')
def api_admin_create_user(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503
    payload = request.get_json(silent=True) or {}
    name = _clean_text(payload.get('name'), 120)
    email = _clean_text(payload.get('email'), 160).lower()
    role = _clean_text(payload.get('role'), 30)
    password = str(payload.get('password') or '')

    if len(name) < 2 or '@' not in email or role not in ALLOWED_ROLES or len(password) < 8:
        return jsonify({'ok': False, 'error': 'Informe nome, e-mail válido, perfil (proprietario/corretor) e senha com no mínimo 8 caracteres.'}), 422

    ok, saved, err = client.insert('admin_users', {
        'name': name,
        'email': email,
        'role': role,
        'password_hash': hash_password(password),
        'active': True,
    })
    if not ok:
        return jsonify({'ok': False, 'error': f'Não foi possível criar usuário ({err}). Verifique se o e-mail já existe.'}), 409
    saved.pop('password_hash', None)
    return jsonify({'ok': True, 'user': saved}), 201


@admin_bp.route('/api/admin/users/<target_id>', methods=['PATCH'])
@require_admin(role='proprietario')
def api_admin_update_user(user: Dict[str, Any], target_id: str):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503
    payload = request.get_json(silent=True) or {}
    updates: Dict[str, Any] = {'updated_at': datetime.now(timezone.utc).isoformat()}
    if 'active' in payload:
        updates['active'] = bool(payload['active'])
    if 'password' in payload and str(payload['password']):
        if len(str(payload['password'])) < 8:
            return jsonify({'ok': False, 'error': 'A nova senha deve ter no mínimo 8 caracteres.'}), 422
        updates['password_hash'] = hash_password(str(payload['password']))
    ok, updated, err = client.patch('admin_users', {'id': f'eq.{target_id}'}, updates)
    if not ok:
        return jsonify({'ok': False, 'error': f'Erro ao atualizar usuário ({err}).'}), 500
    if isinstance(updated, dict):
        updated.pop('password_hash', None)
    return jsonify({'ok': True, 'user': updated})


# ============================================================================
# FASE 5 — IMPORTAÇÃO CSV/XLSX COM PRÉ-VISUALIZAÇÃO & EXPORTAÇÃO CSV
# ============================================================================
@admin_bp.route('/api/admin/import/preview', methods=['POST'])
@require_admin()
def api_admin_import_preview(user: Dict[str, Any]):
    uploaded = request.files.get('file')
    if not uploaded or not uploaded.filename:
        return jsonify({'ok': False, 'error': 'Selecione um arquivo .csv ou .xlsx para pré-visualizar.'}), 422

    raw_bytes = uploaded.read()
    try:
        action_type, headers, rows = parse_uploaded_file(uploaded.filename, raw_bytes)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 422

    if not headers or not rows:
        return jsonify({'ok': False, 'error': 'O arquivo não contém linhas de dados após o cabeçalho.'}), 422

    suggested = suggest_column_mapping(headers)
    client = SupabaseAdminClient()
    existing_leads = []
    if client.is_configured:
        _, existing_leads, _ = client.select('leads', {'order': 'created_at.desc', 'limit': '3000'})

    dry_run = reconcile_import_rows(rows, suggested, existing_leads)
    resp = jsonify({
        'ok': True,
        'filename': uploaded.filename,
        'action_type': action_type,
        'headers': headers,
        'target_fields': [{'key': k, 'label': lbl} for k, lbl in TARGET_IMPORT_FIELDS],
        'suggested_mapping': suggested,
        'total_rows': len(rows),
        'preview_rows': rows[:10],
        'all_rows': rows,
        'dry_run_summary': dry_run['summary'],
    })
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/import/commit', methods=['POST'])
@require_admin()
def api_admin_import_commit(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    payload = request.get_json(silent=True) or {}
    rows = payload.get('rows')
    mapping = payload.get('mapping')
    action_type = payload.get('action_type') if payload.get('action_type') in {'csv_import', 'xlsx_import'} else 'csv_import'

    if not isinstance(rows, list) or not rows or not isinstance(mapping, dict):
        return jsonify({'ok': False, 'error': 'Envie os dados e o mapeamento de colunas para confirmar a importação.'}), 422

    _, existing_leads, _ = client.select('leads', {'order': 'created_at.desc', 'limit': '3000'})
    reconciled = reconcile_import_rows(rows, mapping, existing_leads)
    report = commit_import_to_supabase(client, reconciled, user['name'], action_type)

    resp = jsonify({'ok': True, 'report': report})
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@admin_bp.route('/api/admin/export/leads.csv', methods=['GET'])
@require_admin()
def api_admin_export_leads_csv(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    _, leads, _ = client.select('leads', {'order': 'created_at.desc', 'limit': '5000'})
    only_site = (request.args.get('only_site') or '').strip() in {'1', 'true', 'yes'}
    if only_site:
        leads = [l for l in leads if l.get('origem') == 'site_salgueiro']

    csv_text = export_leads_to_csv(leads)
    fname = 'salgueiro-leads-site.csv' if only_site else 'salgueiro-leads-todos.csv'
    resp = Response(csv_text, mimetype='text/csv; charset=utf-8')
    resp.headers['Content-Disposition'] = f'attachment; filename="{fname}"'
    resp.headers['Cache-Control'] = 'private, no-store'
    return resp


@admin_bp.route('/api/admin/export/sales.csv', methods=['GET'])
@require_admin()
def api_admin_export_sales_csv(user: Dict[str, Any]):
    client = SupabaseAdminClient()
    if not client.is_configured:
        return jsonify({'ok': False, 'error': 'Supabase não configurado.'}), 503

    _, sales, _ = client.select('sales', {'order': 'sale_date.desc,created_at.desc', 'limit': '2000'})
    csv_text = export_sales_to_csv(sales)
    resp = Response(csv_text, mimetype='text/csv; charset=utf-8')
    resp.headers['Content-Disposition'] = 'attachment; filename="salgueiro-vendas-participacao.csv"'
    resp.headers['Cache-Control'] = 'private, no-store'
    return resp
