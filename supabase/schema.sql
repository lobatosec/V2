-- ============================================================================
-- SALGUEIRO IMÓVEIS — BANCO DE DADOS SUPABASE (POSTGRESQL)
-- Fase 2 (Captura de Leads & LGPD) preparado para Fases 4 e 5 (CRM & Auditoria)
-- ============================================================================
-- Como usar:
-- 1. Acesse https://supabase.com e abra seu projeto.
-- 2. No menu esquerdo, clique em "SQL Editor" -> "New query".
-- 3. Cole todo o conteúdo deste arquivo e clique em "Run".
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ----------------------------------------------------------------------------
-- 1. TABELA DE LEADS (origem imutável + campos completos para o CRM)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.leads (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  lead_code TEXT NOT NULL UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

  -- Dados do interessado (coleta mínima LGPD)
  nome TEXT NOT NULL,
  whatsapp_normalized TEXT NOT NULL,
  whatsapp_display TEXT NOT NULL,
  email TEXT,

  -- Interesse comercial
  empreendimento TEXT NOT NULL,
  regiao TEXT,
  objetivo TEXT NOT NULL DEFAULT 'Ainda avaliando',
  melhor_horario TEXT,
  tipo_solicitacao TEXT NOT NULL DEFAULT 'tabela',
  book_downloaded_file TEXT,

  -- Rastreamento de origem e atribuição (first-touch e last-touch)
  origem TEXT NOT NULL DEFAULT 'site_salgueiro',
  utm_source TEXT,
  utm_medium TEXT,
  utm_campaign TEXT,
  utm_content TEXT,
  utm_term TEXT,
  gclid TEXT,
  fbclid TEXT,
  landing_page TEXT,
  referrer TEXT,
  cta_location TEXT,
  origin_code TEXT,
  first_touch_at TIMESTAMPTZ,
  last_touch_at TIMESTAMPTZ,
  first_touch_source TEXT,
  first_touch_medium TEXT,
  first_touch_campaign TEXT,

  -- Consentimentos LGPD separados (contato obrigatório / marketing opcional)
  consent_contact BOOLEAN NOT NULL DEFAULT true,
  consent_contact_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  consent_marketing BOOLEAN NOT NULL DEFAULT false,
  consent_marketing_at TIMESTAMPTZ,
  consent_version TEXT NOT NULL DEFAULT '1.0',

  -- Pipeline comercial (Fase 4 / Fase 5)
  status TEXT NOT NULL DEFAULT 'Novo',
  responsavel TEXT NOT NULL DEFAULT 'Leonardo Salgueiro',
  proxima_acao TEXT,
  data_proxima_acao TIMESTAMPTZ,
  observacoes TEXT,
  external_crm_id TEXT,

  -- Metadado técnico anonimizado para controle anti-spam (não armazena IP puro)
  ip_hash TEXT,

  CONSTRAINT leads_status_check CHECK (
    status IN (
      'Novo',
      'Tentando contato',
      'Atendido',
      'Qualificado',
      'Visita agendada',
      'Visita realizada',
      'Proposta',
      'Vendido',
      'Perdido',
      'Sem resposta'
    )
  )
);

CREATE INDEX IF NOT EXISTS idx_leads_created_at ON public.leads (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_leads_whatsapp_norm ON public.leads (whatsapp_normalized);
CREATE INDEX IF NOT EXISTS idx_leads_email_lower ON public.leads (lower(email)) WHERE email IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_leads_status ON public.leads (status);
CREATE INDEX IF NOT EXISTS idx_leads_empreendimento ON public.leads (empreendimento);
CREATE INDEX IF NOT EXISTS idx_leads_external_crm_id ON public.leads (external_crm_id) WHERE external_crm_id IS NOT NULL;

-- ----------------------------------------------------------------------------
-- 2. HISTÓRICO E AUDITORIA IMUTÁVEL DE INTERAÇÕES
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.lead_history (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  lead_id UUID NOT NULL REFERENCES public.leads(id) ON DELETE RESTRICT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  tipo TEXT NOT NULL,
  descricao TEXT NOT NULL,
  usuario TEXT NOT NULL DEFAULT 'site_publico',
  status_anterior TEXT,
  novo_status TEXT,
  metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_lead_history_lead_id ON public.lead_history (lead_id, created_at DESC);

-- ----------------------------------------------------------------------------
-- 3. REGISTRO DE DOWNLOADS DE BOOK VINCULADOS AO LEAD
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.book_downloads (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  lead_id UUID REFERENCES public.leads(id) ON DELETE RESTRICT,
  lead_code TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  empreendimento TEXT,
  regiao TEXT,
  file_name TEXT NOT NULL,
  origin_code TEXT,
  utm_source TEXT,
  utm_medium TEXT,
  utm_campaign TEXT
);

CREATE INDEX IF NOT EXISTS idx_book_downloads_lead_code ON public.book_downloads (lead_code);

-- ----------------------------------------------------------------------------
-- 4. SOLICITAÇÕES LGPD (EXCLUSÃO, EXPORTAÇÃO OU REVOGAÇÃO DE MARKETING)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.lgpd_requests (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  protocol TEXT NOT NULL UNIQUE,
  tipo TEXT NOT NULL CHECK (tipo IN ('exportacao', 'exclusao', 'revogacao_marketing', 'correcao')),
  nome TEXT NOT NULL,
  whatsapp_normalized TEXT,
  email TEXT,
  detalhes TEXT,
  status TEXT NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'em_analise', 'concluido'))
);

-- ----------------------------------------------------------------------------
-- 5. PROTEÇÕES DE INTEGRIDADE (ORIGEM E HISTÓRICO NUNCA PODEM SER APAGADOS)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.si_protect_lead_origin()
RETURNS TRIGGER AS $$
BEGIN
  IF NEW.lead_code IS DISTINCT FROM OLD.lead_code THEN
    RAISE EXCEPTION 'O lead_code não pode ser alterado após o registro.';
  END IF;
  IF OLD.origem = 'site_salgueiro' AND NEW.origem IS DISTINCT FROM OLD.origem THEN
    RAISE EXCEPTION 'A origem de um lead nascido no site não pode ser apagada ou sobrescrita.';
  END IF;
  NEW.updated_at = now();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_si_protect_lead_origin ON public.leads;
CREATE TRIGGER trg_si_protect_lead_origin
  BEFORE UPDATE ON public.leads
  FOR EACH ROW
  EXECUTE FUNCTION public.si_protect_lead_origin();

CREATE OR REPLACE FUNCTION public.si_forbid_history_delete()
RETURNS TRIGGER AS $$
BEGIN
  RAISE EXCEPTION 'Registros de auditoria em lead_history não podem ser excluídos.';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_si_forbid_history_delete ON public.lead_history;
CREATE TRIGGER trg_si_forbid_history_delete
  BEFORE DELETE ON public.lead_history
  FOR EACH ROW
  EXECUTE FUNCTION public.si_forbid_history_delete();

-- ----------------------------------------------------------------------------
-- 6. SEGURANÇA DE ACESSO (ROW LEVEL SECURITY — BLOQUEIO TOTAL A ACESSO PÚBLICO)
-- ----------------------------------------------------------------------------
-- Apenas o servidor Flask (usando SUPABASE_SERVICE_ROLE_KEY em variável de
-- ambiente) pode ler/gravar dados. Nenhuma chave pública no navegador tem acesso.
ALTER TABLE public.leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lead_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.book_downloads ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lgpd_requests ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.leads FROM anon, authenticated;
REVOKE ALL ON public.lead_history FROM anon, authenticated;
REVOKE ALL ON public.book_downloads FROM anon, authenticated;
REVOKE ALL ON public.lgpd_requests FROM anon, authenticated;
