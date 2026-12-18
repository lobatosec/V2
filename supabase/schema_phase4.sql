-- ============================================================================
-- SALGUEIRO IMÓVEIS — MIGRAÇÃO FASE 4 (CRM /admin, VENDAS, TERMOS E ALERTAS)
-- Execute no SQL Editor do Supabase APÓS ter executado supabase/schema.sql.
-- ============================================================================

-- 1. Colunas de snapshot dos termos comerciais no momento em que o lead nasceu
--    (garante que alterações futuras de % ou janela NUNCA alteram leads antigos)
ALTER TABLE public.leads
  ADD COLUMN IF NOT EXISTS terms_version_at_creation TEXT DEFAULT '1.0',
  ADD COLUMN IF NOT EXISTS share_pct_at_creation NUMERIC(5,2) DEFAULT 5.00,
  ADD COLUMN IF NOT EXISTS attribution_window_days_at_creation INTEGER DEFAULT 180,
  ADD COLUMN IF NOT EXISTS first_response_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS last_interaction_at TIMESTAMPTZ;

-- 2. Usuários do painel /admin (Proprietário: Leonardo Lobato | Corretor: Leonardo Salgueiro)
CREATE TABLE IF NOT EXISTS public.admin_users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  name TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  role TEXT NOT NULL CHECK (role IN ('proprietario', 'corretor')),
  password_hash TEXT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT true,
  last_login_at TIMESTAMPTZ
);

-- 3. Termos da Parceria (versões configuráveis apenas pelo Proprietário)
CREATE TABLE IF NOT EXISTS public.partnership_terms (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  version TEXT NOT NULL UNIQUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_by TEXT NOT NULL DEFAULT 'Leonardo Lobato',
  commission_share_pct NUMERIC(5,2) NOT NULL DEFAULT 5.00 CHECK (commission_share_pct >= 0 AND commission_share_pct <= 50),
  attribution_window_days INTEGER NOT NULL DEFAULT 180 CHECK (attribution_window_days >= 1 AND attribution_window_days <= 1095),
  payment_due_days INTEGER NOT NULL DEFAULT 5 CHECK (payment_due_days >= 0 AND payment_due_days <= 180),
  monthly_fee_enabled BOOLEAN NOT NULL DEFAULT false,
  monthly_fee_amount NUMERIC(10,2) NOT NULL DEFAULT 0.00 CHECK (monthly_fee_amount >= 0),
  terms_summary TEXT NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT true
);

-- Insere a versão inicial padrão (5% sobre a comissão do corretor, janela 180 dias, mensalidade desligada)
INSERT INTO public.partnership_terms (
  version, updated_by, commission_share_pct, attribution_window_days,
  payment_due_days, monthly_fee_enabled, monthly_fee_amount, terms_summary, is_active
)
VALUES (
  '1.0',
  'Leonardo Lobato',
  5.00,
  180,
  5,
  false,
  0.00,
  'O uso do site Salgueiro Imóveis, do CRM integrado, do rastreamento de origem e dos relatórios corresponde a uma participação de 5% sobre a comissão efetivamente recebida pelo corretor em vendas originadas pelo site dentro da janela de atribuição de 180 dias (NÃO incide sobre o valor total do imóvel). Alterações futuras valem somente para leads criados após novo aceite.',
  true
)
ON CONFLICT (version) DO NOTHING;

-- 4. Registro imutável de aceite dos Termos da Parceria pelo Corretor
CREATE TABLE IF NOT EXISTS public.term_acceptances (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  accepted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  user_id UUID REFERENCES public.admin_users(id) ON DELETE RESTRICT,
  user_name TEXT NOT NULL,
  user_email TEXT NOT NULL,
  terms_version TEXT NOT NULL REFERENCES public.partnership_terms(version) ON DELETE RESTRICT,
  commission_share_pct NUMERIC(5,2) NOT NULL,
  attribution_window_days INTEGER NOT NULL,
  payment_due_days INTEGER NOT NULL,
  monthly_fee_enabled BOOLEAN NOT NULL DEFAULT false,
  monthly_fee_amount NUMERIC(10,2) NOT NULL DEFAULT 0.00,
  ip_hash TEXT
);

CREATE OR REPLACE FUNCTION public.si_forbid_acceptance_mutation()
RETURNS TRIGGER AS $$
BEGIN
  RAISE EXCEPTION 'Registros de aceite dos termos da parceria são imutáveis.';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_si_forbid_acceptance_mutation ON public.term_acceptances;
CREATE TRIGGER trg_si_forbid_acceptance_mutation
  BEFORE UPDATE OR DELETE ON public.term_acceptances
  FOR EACH ROW
  EXECUTE FUNCTION public.si_forbid_acceptance_mutation();

-- 5. Vendas originadas e cálculo automático de participação (5% da comissão do corretor)
CREATE TABLE IF NOT EXISTS public.sales (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  lead_id UUID NOT NULL REFERENCES public.leads(id) ON DELETE RESTRICT,
  lead_code TEXT NOT NULL,
  empreendimento TEXT NOT NULL,
  unidade TEXT,
  proposal_date DATE,
  sale_date DATE NOT NULL,
  sale_value NUMERIC(14,2) NOT NULL CHECK (sale_value >= 0),
  broker_commission_value NUMERIC(14,2) NOT NULL CHECK (broker_commission_value >= 0),
  share_pct_applied NUMERIC(5,2) NOT NULL DEFAULT 5.00,
  share_amount_due NUMERIC(14,2) NOT NULL DEFAULT 0.00,
  attribution_window_days_applied INTEGER NOT NULL DEFAULT 180,
  within_attribution_window BOOLEAN NOT NULL DEFAULT true,
  eligible_for_share BOOLEAN NOT NULL DEFAULT true,
  payment_status TEXT NOT NULL DEFAULT 'previsto' CHECK (payment_status IN ('pendente', 'previsto', 'pago', 'contestado', 'nao_aplicavel')),
  payment_due_date DATE,
  payment_received_date DATE,
  notes TEXT,
  dispute_status TEXT NOT NULL DEFAULT 'nenhuma' CHECK (dispute_status IN ('nenhuma', 'aberta', 'resolvida')),
  dispute_notes TEXT,
  created_by TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sales_lead_id ON public.sales (lead_id);
CREATE INDEX IF NOT EXISTS idx_sales_sale_date ON public.sales (sale_date DESC);

-- 6. Registro de atualizações/importações do CRM espelho (para alerta de > 7 dias sem atualização)
CREATE TABLE IF NOT EXISTS public.crm_sync_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  user_name TEXT NOT NULL,
  action_type TEXT NOT NULL CHECK (action_type IN ('manual_update', 'csv_import', 'xlsx_import')),
  summary TEXT NOT NULL,
  stats_json JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_crm_sync_logs_created_at ON public.crm_sync_logs (created_at DESC);

-- 7. Segurança RLS — bloqueio total para chaves públicas do navegador
ALTER TABLE public.admin_users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.partnership_terms ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.term_acceptances ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sales ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.crm_sync_logs ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.admin_users FROM anon, authenticated;
REVOKE ALL ON public.partnership_terms FROM anon, authenticated;
REVOKE ALL ON public.term_acceptances FROM anon, authenticated;
REVOKE ALL ON public.sales FROM anon, authenticated;
REVOKE ALL ON public.crm_sync_logs FROM anon, authenticated;
