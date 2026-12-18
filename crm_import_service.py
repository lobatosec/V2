"""
SALGUEIRO IMÓVEIS — IMPORTAÇÃO CSV/XLSX, DEDUPLICAÇÃO E EXPORTAÇÃO CSV (FASE 5)
- Lê CSV (UTF-8/BOM/Latin-1, delimitador ; ou ,) e XLSX (XML/ZIP nativo, sem dependências extras)
- Mapeamento automático + ajustável de colunas antes de salvar
- Deduplicação e reconciliação estrita na ordem:
    1) external_crm_id
    2) telefone normalizado (whatsapp_normalized)
    3) e-mail (lowercase)
- Regra de atribuição:
    * Lead nascido no site preserva origem, lead_code e data original sempre.
    * Lead novo vindo do CRM da empresa entra como "CRM empresa/sem origem comprovada"
      e NÃO conta automaticamente para a participação de 5%.
- Exportação CSV compatível com Excel brasileiro (UTF-8 com BOM e proteção contra Formula Injection)
"""

import csv
import io
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from crm_service import PIPELINE_STAGES, SupabaseAdminClient
from lead_service import DEVELOPMENT_REGION_MAP, _clean_text, generate_lead_code, normalize_br_whatsapp

MAX_IMPORT_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_IMPORT_ROWS = 2000

TARGET_IMPORT_FIELDS = [
    ('external_crm_id', 'ID no CRM da empresa'),
    ('nome', 'Nome do cliente'),
    ('telefone', 'Telefone / WhatsApp'),
    ('email', 'E-mail'),
    ('empreendimento', 'Empreendimento'),
    ('status', 'Status / Etapa no CRM da empresa'),
    ('ultima_interacao', 'Data da última interação'),
    ('proxima_acao', 'Próxima ação'),
    ('valor_proposta_venda', 'Valor da proposta / venda'),
    ('data_venda', 'Data da venda'),
    ('observacoes', 'Observações'),
]

HEADER_ALIASES = {
    'external_crm_id': ['external_crm_id', 'id_crm', 'crm_id', 'id', 'codigo', 'codigo_crm', 'protocolo', 'id_externo'],
    'nome': ['nome', 'cliente', 'lead', 'nome_completo', 'contato', 'interessado'],
    'telefone': ['telefone', 'whatsapp', 'celular', 'fone', 'tel', 'numero', 'telefone_whatsapp'],
    'email': ['email', 'e_mail', 'correio', 'mail'],
    'empreendimento': ['empreendimento', 'imovel', 'produto', 'interesse', 'residencial', 'projeto'],
    'status': ['status', 'etapa', 'fase', 'situacao', 'estagio', 'funil', 'status_crm'],
    'ultima_interacao': ['ultima_interacao', 'ultimo_contato', 'data_interacao', 'atualizado_em', 'ultima_atualizacao'],
    'proxima_acao': ['proxima_acao', 'proximo_passo', 'tarefa', 'follow_up', 'followup'],
    'valor_proposta_venda': ['valor_proposta_venda', 'valor_venda', 'valor_proposta', 'valor', 'vgv', 'preco'],
    'data_venda': ['data_venda', 'fechamento', 'data_fechamento'],
    'observacoes': ['observacoes', 'observacao', 'notas', 'comentarios', 'historico', 'detalhes'],
}

STATUS_SYNONYMS = {
    'novo': 'Novo',
    'new': 'Novo',
    'lead novo': 'Novo',
    'tentando contato': 'Tentando contato',
    'em contato': 'Tentando contato',
    'tentativa': 'Tentando contato',
    'atendido': 'Atendido',
    'em atendimento': 'Atendido',
    'contato realizado': 'Atendido',
    'qualificado': 'Qualificado',
    'oportunidade': 'Qualificado',
    'visita agendada': 'Visita agendada',
    'agendado': 'Visita agendada',
    'visita realizada': 'Visita realizada',
    'visitou': 'Visita realizada',
    'proposta': 'Proposta',
    'negociacao': 'Proposta',
    'em negociacao': 'Proposta',
    'vendido': 'Vendido',
    'venda': 'Vendido',
    'fechado': 'Vendido',
    'ganho': 'Vendido',
    'perdido': 'Perdido',
    'descartado': 'Perdido',
    'desistiu': 'Perdido',
    'sem resposta': 'Sem resposta',
    'nao respondeu': 'Sem resposta',
}


def _norm_key(text: Any) -> str:
    raw = unicodedata.normalize('NFD', str(text or ''))
    no_acc = ''.join(ch for ch in raw if unicodedata.category(ch) != 'Mn')
    return re.sub(r'[^a-z0-9]+', '_', no_acc.lower()).strip('_')


def map_external_status(raw_status: Any) -> Optional[str]:
    clean = _clean_text(raw_status, 80)
    if not clean:
        return None
    if clean in PIPELINE_STAGES:
        return clean
    norm = _norm_key(clean).replace('_', ' ')
    if norm in STATUS_SYNONYMS:
        return STATUS_SYNONYMS[norm]
    for key, stage in STATUS_SYNONYMS.items():
        if key in norm:
            return stage
    return None


def suggest_column_mapping(headers: List[str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    used_headers = set()
    norm_headers = [(h, _norm_key(h)) for h in headers]

    for target_field, aliases in HEADER_ALIASES.items():
        matched = ''
        for orig_h, norm_h in norm_headers:
            if orig_h in used_headers:
                continue
            if norm_h in aliases:
                matched = orig_h
                break
        if not matched:
            for orig_h, norm_h in norm_headers:
                if orig_h in used_headers:
                    continue
                if any(alias in norm_h for alias in aliases if len(alias) >= 4):
                    matched = orig_h
                    break
        if matched:
            mapping[target_field] = matched
            used_headers.add(matched)
        else:
            mapping[target_field] = ''
    return mapping


# ============================================================================
# 1. LEITORES DE CSV E XLSX (SEM DEPENDÊNCIAS EXTERNAS)
# ============================================================================
def parse_csv_bytes(raw_bytes: bytes) -> Tuple[List[str], List[Dict[str, str]]]:
    text = None
    for enc in ('utf-8-sig', 'utf-8', 'latin-1'):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError('Não foi possível ler a codificação do arquivo CSV.')

    sample = text[:4096]
    delimiter = ';' if sample.count(';') >= sample.count(',') else ','
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows_raw = [r for r in reader if any(cell.strip() for cell in r)]
    if not rows_raw:
        return [], []

    headers = [h.strip() or f'Coluna_{idx + 1}' for idx, h in enumerate(rows_raw[0])]
    records: List[Dict[str, str]] = []
    for raw_row in rows_raw[1:MAX_IMPORT_ROWS + 1]:
        item: Dict[str, str] = {}
        for i, header in enumerate(headers):
            item[header] = raw_row[i].strip() if i < len(raw_row) else ''
        records.append(item)
    return headers, records


def _col_letters_to_index(cell_ref: str) -> int:
    letters = ''.join(ch for ch in cell_ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord('A') + 1)
    return max(0, idx - 1)


def parse_xlsx_bytes(raw_bytes: bytes) -> Tuple[List[str], List[Dict[str, str]]]:
    """Lê a primeira planilha de um arquivo .xlsx padrão usando zipfile + ElementTree."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError('Arquivo XLSX inválido ou corrompido.') from exc

    with zf:
        shared_strings: List[str] = []
        if 'xl/sharedStrings.xml' in zf.namelist():
            ss_root = ET.fromstring(zf.read('xl/sharedStrings.xml'))
            for si in ss_root.findall('.//{*}si'):
                parts = [t.text or '' for t in si.findall('.//{*}t')]
                shared_strings.append(''.join(parts))

        sheet_candidates = sorted(
            name for name in zf.namelist()
            if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', name)
        )
        if not sheet_candidates:
            raise ValueError('Nenhuma planilha encontrada no arquivo XLSX.')

        sheet_root = ET.fromstring(zf.read(sheet_candidates[0]))
        matrix: List[List[str]] = []

        for row_el in sheet_root.findall('.//{*}sheetData/{*}row'):
            cells_map: Dict[int, str] = {}
            max_col = -1
            for c_el in row_el.findall('{*}c'):
                ref = c_el.attrib.get('r', '')
                col_idx = _col_letters_to_index(ref) if ref else (max_col + 1)
                max_col = max(max_col, col_idx)
                cell_type = c_el.attrib.get('t', '')
                val_text = ''

                if cell_type == 's':
                    v_el = c_el.find('{*}v')
                    if v_el is not None and v_el.text and v_el.text.isdigit():
                        s_idx = int(v_el.text)
                        if 0 <= s_idx < len(shared_strings):
                            val_text = shared_strings[s_idx]
                elif cell_type == 'inlineStr':
                    val_text = ''.join(t.text or '' for t in c_el.findall('.//{*}t'))
                else:
                    v_el = c_el.find('{*}v')
                    if v_el is not None and v_el.text is not None:
                        val_text = v_el.text

                cells_map[col_idx] = val_text.strip()

            if max_col >= 0:
                row_vals = [cells_map.get(i, '') for i in range(max_col + 1)]
                if any(v for v in row_vals):
                    matrix.append(row_vals)

        if not matrix:
            return [], []

        headers = [h.strip() or f'Coluna_{idx + 1}' for idx, h in enumerate(matrix[0])]
        records: List[Dict[str, str]] = []
        for raw_row in matrix[1:MAX_IMPORT_ROWS + 1]:
            item: Dict[str, str] = {}
            for i, header in enumerate(headers):
                item[header] = raw_row[i].strip() if i < len(raw_row) else ''
            records.append(item)
        return headers, records


def parse_uploaded_file(filename: str, raw_bytes: bytes) -> Tuple[str, List[str], List[Dict[str, str]]]:
    if len(raw_bytes) > MAX_IMPORT_BYTES:
        raise ValueError('O arquivo ultrapassa o limite de 5 MB.')
    lower = (filename or '').lower()
    if lower.endswith('.xlsx'):
        headers, rows = parse_xlsx_bytes(raw_bytes)
        return 'xlsx_import', headers, rows
    if lower.endswith('.csv') or lower.endswith('.txt'):
        headers, rows = parse_csv_bytes(raw_bytes)
        return 'csv_import', headers, rows
    raise ValueError('Formato não suportado. Envie um arquivo .csv ou .xlsx exportado do CRM.')


# ============================================================================
# 2. MOTOR DE RECONCILIAÇÃO, DEDUPLICAÇÃO E PRESERVAÇÃO DE ORIGEM
# ============================================================================
def _extract_mapped_row(row: Dict[str, Any], mapping: Dict[str, str]) -> Dict[str, str]:
    extracted: Dict[str, str] = {}
    for target, _ in TARGET_IMPORT_FIELDS:
        source_col = (mapping.get(target) or '').strip()
        extracted[target] = str(row.get(source_col, '')).strip() if source_col else ''
    return extracted


def _parse_money(raw: str) -> Optional[float]:
    clean = re.sub(r'[^\d,\.]', '', str(raw or ''))
    if not clean:
        return None
    if ',' in clean and '.' in clean:
        clean = clean.replace('.', '').replace(',', '.')
    elif ',' in clean:
        clean = clean.replace(',', '.')
    try:
        return round(float(clean), 2)
    except ValueError:
        return None


def reconcile_import_rows(
    raw_rows: List[Dict[str, Any]],
    mapping: Dict[str, str],
    existing_leads: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Executa a lógica de deduplicação e classificação sem efeitos colaterais (usada tanto
    na pré-visualização quanto no commit real).
    Ordem obrigatória: 1) external_crm_id -> 2) telefone normalizado -> 3) e-mail.
    """
    by_ext_id: Dict[str, Dict[str, Any]] = {}
    by_phone: Dict[str, Dict[str, Any]] = {}
    by_email: Dict[str, Dict[str, Any]] = {}

    for lead in existing_leads:
        ext_id = _clean_text(lead.get('external_crm_id'), 80).lower()
        if ext_id:
            by_ext_id[ext_id] = lead
        phone = _clean_text(lead.get('whatsapp_normalized'), 30)
        if phone:
            by_phone[phone] = lead
        em = _clean_text(lead.get('email'), 160).lower()
        if em:
            by_email[em] = lead

    seen_in_batch = set()
    to_create: List[Dict[str, Any]] = []
    to_update: List[Dict[str, Any]] = []
    duplicates: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []

    for idx, raw_row in enumerate(raw_rows, start=2):  # Linha 1 = cabeçalho
        data = _extract_mapped_row(raw_row, mapping)
        ext_id = _clean_text(data['external_crm_id'], 80)
        nome = _clean_text(data['nome'], 120)
        email = _clean_text(data['email'], 160).lower()

        wa_norm = ''
        wa_disp = ''
        if data['telefone']:
            norm, disp, _ = normalize_br_whatsapp(data['telefone'])
            if norm:
                wa_norm = norm
                wa_disp = disp or data['telefone']

        if not ext_id and not wa_norm and not email:
            errors.append({'line': idx, 'reason': 'Linha sem ID do CRM, telefone válido ou e-mail para identificação.'})
            continue
        if not nome and not ext_id:
            errors.append({'line': idx, 'reason': 'Nome do cliente ausente.'})
            continue

        # Deduplicação interna no próprio arquivo
        dedup_keys = []
        if ext_id:
            dedup_keys.append(f'ext:{ext_id.lower()}')
        if wa_norm:
            dedup_keys.append(f'tel:{wa_norm}')
        if email:
            dedup_keys.append(f'email:{email}')

        if any(k in seen_in_batch for k in dedup_keys):
            duplicates.append({
                'line': idx,
                'nome': nome or '—',
                'reason': 'Registro duplicado dentro da mesma planilha (ignorado).',
            })
            continue
        for k in dedup_keys:
            seen_in_batch.add(k)

        # Reconciliação na ordem obrigatória + detecção de conflito entre leads diferentes
        match_ext = by_ext_id.get(ext_id.lower()) if ext_id else None
        match_phone = by_phone.get(wa_norm) if wa_norm else None
        match_email = by_email.get(email) if email else None

        matched_ids = {
            str(m['id']) for m in (match_ext, match_phone, match_email) if m is not None
        }
        if len(matched_ids) > 1:
            conflicts.append({
                'line': idx,
                'nome': nome or '—',
                'reason': 'Conflito: esta linha coincide com mais de um lead diferente no CRM (ex.: ID de um lead e telefone/e-mail de outro). Revisar manualmente.',
            })
            continue

        matched_lead = match_ext or match_phone or match_email
        matched_by = 'external_crm_id' if match_ext else ('telefone' if match_phone else ('email' if match_email else ''))
        mapped_status = map_external_status(data['status'])

        if matched_lead:
            to_update.append({
                'line': idx,
                'lead': matched_lead,
                'matched_by': matched_by,
                'is_site_origin': (matched_lead.get('origem') == 'site_salgueiro'),
                'data': data,
                'ext_id': ext_id,
                'wa_norm': wa_norm,
                'wa_disp': wa_disp,
                'email': email,
                'mapped_status': mapped_status,
                'money_value': _parse_money(data['valor_proposta_venda']),
            })
        else:
            if len(nome) < 2:
                errors.append({'line': idx, 'reason': 'Novo lead sem nome válido (mínimo 2 caracteres).'})
                continue
            if not wa_norm:
                errors.append({'line': idx, 'reason': 'Novo lead sem telefone/WhatsApp brasileiro válido.'})
                continue
            to_create.append({
                'line': idx,
                'data': data,
                'ext_id': ext_id,
                'nome': nome,
                'wa_norm': wa_norm,
                'wa_disp': wa_disp,
                'email': email,
                'mapped_status': mapped_status or 'Novo',
                'money_value': _parse_money(data['valor_proposta_venda']),
            })

    return {
        'to_create': to_create,
        'to_update': to_update,
        'duplicates': duplicates,
        'conflicts': conflicts,
        'errors': errors,
        'summary': {
            'total_rows': len(raw_rows),
            'novos': len(to_create),
            'atualizados': len(to_update),
            'atualizados_do_site': sum(1 for u in to_update if u['is_site_origin']),
            'duplicados': len(duplicates),
            'conflitos': len(conflicts),
            'erros': len(errors),
        },
    }


def commit_import_to_supabase(
    client: SupabaseAdminClient,
    reconciled: Dict[str, Any],
    user_name: str,
    action_type: str,
) -> Dict[str, Any]:
    """Aplica o plano reconciliado no Supabase preservando sempre origem e lead_code do site."""
    now_iso = datetime.now(timezone.utc).isoformat()
    created_count = 0
    updated_count = 0
    updated_site_count = 0
    runtime_errors = list(reconciled['errors'])

    # 1. Atualizar leads existentes (PRESERVANDO origem, lead_code e created_at originais!)
    for item in reconciled['to_update']:
        lead = item['lead']
        data = item['data']
        updates: Dict[str, Any] = {'last_interaction_at': now_iso}
        notes_parts = []

        if item['ext_id'] and not lead.get('external_crm_id'):
            updates['external_crm_id'] = item['ext_id']
        if item['mapped_status'] and item['mapped_status'] != lead.get('status'):
            updates['status'] = item['mapped_status']
            notes_parts.append(f"Status: {lead.get('status')} → {item['mapped_status']}")
        if data['proxima_acao']:
            updates['proxima_acao'] = _clean_text(data['proxima_acao'], 200)
        if data['observacoes']:
            prev_obs = (lead.get('observacoes') or '').strip()
            new_obs = _clean_text(data['observacoes'], 600)
            if new_obs and new_obs not in prev_obs:
                updates['observacoes'] = f'{prev_obs}\n[Import CRM] {new_obs}'.strip()[:1200]
        if item['money_value']:
            notes_parts.append(f"Valor informado no CRM empresa: R$ {item['money_value']:,.2f}")
        if data['data_venda']:
            notes_parts.append(f"Data venda CRM empresa: {data['data_venda']}")

        ok_p, _, err = client.patch('leads', {'id': f"eq.{lead['id']}"}, updates)
        if not ok_p:
            runtime_errors.append({'line': item['line'], 'reason': f'Falha ao atualizar no banco ({err}).'})
            continue

        updated_count += 1
        if item['is_site_origin']:
            updated_site_count += 1

        desc = (
            f"Reconciliado via {action_type} (chave: {item['matched_by']}). "
            + ('; '.join(notes_parts) if notes_parts else 'Dados sincronizados preservando origem original.')
        )
        client.insert('lead_history', {
            'lead_id': lead['id'],
            'tipo': 'importacao_crm',
            'descricao': desc[:900],
            'usuario': user_name,
            'status_anterior': lead.get('status'),
            'novo_status': updates.get('status', lead.get('status')),
            'metadata_json': {'matched_by': item['matched_by'], 'preserved_site_origin': item['is_site_origin']},
        })

    # 2. Criar novos leads vindos do CRM da empresa (sem origem comprovada do site -> 0% automático)
    for item in reconciled['to_create']:
        data = item['data']
        dev = _clean_text(data['empreendimento'], 120) or 'Não informado (CRM empresa)'
        regiao = DEVELOPMENT_REGION_MAP.get(dev, 'Brasília')
        lead_code = generate_lead_code('CRM')
        obs_parts = [data['observacoes']] if data['observacoes'] else []
        if item['money_value']:
            obs_parts.append(f"Valor CRM empresa: R$ {item['money_value']:,.2f}")
        if data['data_venda']:
            obs_parts.append(f"Data venda CRM empresa: {data['data_venda']}")

        new_row = {
            'lead_code': lead_code,
            'nome': item['nome'],
            'whatsapp_normalized': item['wa_norm'],
            'whatsapp_display': item['wa_disp'],
            'email': item['email'] or None,
            'empreendimento': dev,
            'regiao': regiao,
            'objetivo': 'Ainda avaliando',
            'tipo_solicitacao': 'importacao_crm',
            'origem': 'crm_empresa',
            'utm_source': 'CRM empresa/sem origem comprovada',
            'utm_medium': 'importacao',
            'landing_page': '/admin',
            'referrer': 'crm_empresa',
            'cta_location': action_type,
            'origin_code': 'CRM-EMPRESA',
            'consent_contact': True,
            'consent_contact_at': now_iso,
            'consent_marketing': False,
            'status': item['mapped_status'],
            'responsavel': 'Leonardo Salgueiro',
            'proxima_acao': _clean_text(data['proxima_acao'], 200) or None,
            'observacoes': ' | '.join(obs_parts)[:1200] or None,
            'external_crm_id': item['ext_id'] or None,
            'first_touch_at': now_iso,
            'last_touch_at': now_iso,
            'last_interaction_at': now_iso,
            'terms_version_at_creation': 'nao_aplicavel',
            'share_pct_at_creation': 0.0,
            'attribution_window_days_at_creation': 0,
        }
        ok_ins, saved, err = client.insert('leads', new_row)
        if not ok_ins or not isinstance(saved, dict):
            runtime_errors.append({'line': item['line'], 'reason': f'Falha ao criar lead ({err}).'})
            continue

        created_count += 1
        client.insert('lead_history', {
            'lead_id': saved['id'],
            'tipo': 'importacao_crm',
            'descricao': 'Lead importado do CRM da empresa como "CRM empresa/sem origem comprovada" (não conta automaticamente para participação de 5%).',
            'usuario': user_name,
            'status_anterior': None,
            'novo_status': item['mapped_status'],
            'metadata_json': {'external_crm_id': item['ext_id']},
        })

    report = {
        'novos': created_count,
        'atualizados': updated_count,
        'atualizados_do_site': updated_site_count,
        'duplicados': len(reconciled['duplicates']),
        'conflitos': len(reconciled['conflicts']),
        'erros': len(runtime_errors),
        'duplicate_details': reconciled['duplicates'][:50],
        'conflict_details': reconciled['conflicts'][:50],
        'error_details': runtime_errors[:50],
    }

    client.insert('crm_sync_logs', {
        'user_name': user_name,
        'action_type': action_type,
        'summary': (
            f"Importação concluída: {created_count} novos, {updated_count} atualizados "
            f"({updated_site_count} do site), {report['duplicados']} duplicados, "
            f"{report['conflitos']} conflitos, {report['erros']} erros."
        ),
        'stats_json': {
            'novos': created_count,
            'atualizados': updated_count,
            'atualizados_do_site': updated_site_count,
            'duplicados': report['duplicados'],
            'conflitos': report['conflitos'],
            'erros': report['erros'],
        },
    })
    return report


# ============================================================================
# 3. EXPORTAÇÃO CSV SEGURA (EXCEL-COMPATÍVEL + ANTI FORMULA INJECTION)
# ============================================================================
def _csv_safe_cell(val: Any) -> str:
    text = '' if val is None else str(val).replace('\r\n', ' ').replace('\n', ' ')
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


def export_leads_to_csv(leads: List[Dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=';')
    headers = [
        'lead_code', 'created_at', 'nome', 'whatsapp', 'email', 'empreendimento',
        'regiao', 'objetivo', 'origem', 'utm_source', 'utm_medium', 'utm_campaign',
        'origin_code', 'status', 'responsavel', 'proxima_acao', 'data_proxima_acao',
        'external_crm_id', 'share_pct_regra', 'janela_dias_regra', 'observacoes'
    ]
    writer.writerow(headers)
    for l in leads:
        writer.writerow([
            _csv_safe_cell(l.get('lead_code')),
            _csv_safe_cell(l.get('created_at')),
            _csv_safe_cell(l.get('nome')),
            _csv_safe_cell(l.get('whatsapp_display') or l.get('whatsapp_normalized')),
            _csv_safe_cell(l.get('email')),
            _csv_safe_cell(l.get('empreendimento')),
            _csv_safe_cell(l.get('regiao')),
            _csv_safe_cell(l.get('objetivo')),
            _csv_safe_cell('Site Salgueiro Imóveis' if l.get('origem') == 'site_salgueiro' else 'CRM empresa/sem origem comprovada'),
            _csv_safe_cell(l.get('utm_source')),
            _csv_safe_cell(l.get('utm_medium')),
            _csv_safe_cell(l.get('utm_campaign')),
            _csv_safe_cell(l.get('origin_code')),
            _csv_safe_cell(l.get('status')),
            _csv_safe_cell(l.get('responsavel')),
            _csv_safe_cell(l.get('proxima_acao')),
            _csv_safe_cell(l.get('data_proxima_acao')),
            _csv_safe_cell(l.get('external_crm_id')),
            _csv_safe_cell(l.get('share_pct_at_creation')),
            _csv_safe_cell(l.get('attribution_window_days_at_creation')),
            _csv_safe_cell(l.get('observacoes')),
        ])
    return '\ufeff' + buf.getvalue()


def export_sales_to_csv(sales: List[Dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=';')
    headers = [
        'lead_code', 'empreendimento', 'unidade', 'proposal_date', 'sale_date',
        'sale_value', 'broker_commission_value', 'share_pct_applied', 'share_amount_due',
        'within_attribution_window', 'eligible_for_share', 'payment_status',
        'payment_due_date', 'payment_received_date', 'dispute_status', 'notes'
    ]
    writer.writerow(headers)
    for s in sales:
        writer.writerow([
            _csv_safe_cell(s.get('lead_code')),
            _csv_safe_cell(s.get('empreendimento')),
            _csv_safe_cell(s.get('unidade')),
            _csv_safe_cell(s.get('proposal_date')),
            _csv_safe_cell(s.get('sale_date')),
            _csv_safe_cell(s.get('sale_value')),
            _csv_safe_cell(s.get('broker_commission_value')),
            _csv_safe_cell(s.get('share_pct_applied')),
            _csv_safe_cell(s.get('share_amount_due')),
            _csv_safe_cell('Sim' if s.get('within_attribution_window') else 'Não'),
            _csv_safe_cell('Sim' if s.get('eligible_for_share') else 'Não'),
            _csv_safe_cell(s.get('payment_status')),
            _csv_safe_cell(s.get('payment_due_date')),
            _csv_safe_cell(s.get('payment_received_date')),
            _csv_safe_cell(s.get('dispute_status')),
            _csv_safe_cell(s.get('notes')),
        ])
    return '\ufeff' + buf.getvalue()
