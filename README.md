# Salgueiro Imóveis — Guia Completo do Site e CRM Integrado

Manual em português simples para **Leonardo Lobato (Proprietário)** e **Leonardo Salgueiro (Corretor Credenciado Emplavi)** operarem o site `https://salgueiroimoveis.com` e o painel administrativo `/admin`.

---

## 1. Visão Geral da Arquitetura

- **Site público + servidor**: Python + Flask + Gunicorn rodando no **Render** (`app.py`).
- **Domínio**: `https://salgueiroimoveis.com` gerenciado na **Hostinger** (não alterar DNS sem necessidade).
- **Banco de dados**: **Supabase (PostgreSQL)** com Row Level Security (RLS) ativado — nenhum lead fica salvo em `localStorage`, arquivo público ou planilha pública.
- **Páginas indexáveis de SEO**: página inicial (`/`), 3 páginas de regiões (`/regiao/noroeste`, `/regiao/sudoeste-quadra-500`, `/regiao/guara`), 20 páginas individuais de empreendimentos (`/empreendimento/...`), `/politica-de-privacidade`, `/termos-de-uso`, `/sitemap.xml` e `/robots.txt`.
- **Painel CRM protegido**: `https://salgueiroimoveis.com/admin` (separado do site público e bloqueado para indexação no Google).

---

## 2. Configurar o Banco de Dados (Supabase — Gratuito)

1. Acesse `https://supabase.com`, crie sua conta gratuita e clique em **New Project** (região recomendada: **South America / São Paulo**).
2. No menu lateral esquerdo do projeto, clique em **SQL Editor** → **New query**.
3. Cole todo o conteúdo de `supabase/schema.sql` e clique em **Run**.
4. Abra uma nova query, cole todo o conteúdo de `supabase/schema_phase4.sql` e clique em **Run**.
5. Vá em **Project Settings** → **API** e copie:
   - **Project URL** → vai em `SUPABASE_URL` no Render.
   - **service_role key** *(chave secreta)* → vai em `SUPABASE_SERVICE_ROLE_KEY` no Render. **Nunca** compartilhe nem cole essa chave em código público ou no navegador.

---

## 3. Configurar Variáveis de Ambiente no Render

No painel do **Render** → abra seu serviço web → menu **Environment** → **Environment Variables**.  
Use o arquivo `.env.example` como referência. Nunca salve senhas dentro do repositório Git.

| Variável | Obrigatória? | Para que serve |
| :--- | :--- | :--- |
| `SITE_URL` | Sim | `https://salgueiroimoveis.com` (sem barra no final) |
| `SUPABASE_URL` | Sim (Fase 2+) | URL do projeto Supabase |
| `SUPABASE_SERVICE_ROLE_KEY` | Sim (Fase 2+) | Chave secreta `service_role` do Supabase |
| `APP_SECRET_KEY` | Sim (Fase 2+) | Frase aleatória longa (32+ caracteres) para assinar sessões do `/admin` e tokens de download de Book |
| `ADMIN_OWNER_NAME` | Sim (1º acesso) | `Leonardo Lobato` |
| `ADMIN_OWNER_EMAIL` | Sim (1º acesso) | E-mail de login do Proprietário |
| `ADMIN_OWNER_PASSWORD` | Sim (1º acesso) | Senha forte (mínimo 8 caracteres) |
| `ADMIN_BROKER_NAME` | Sim (1º acesso) | `Leonardo Salgueiro` |
| `ADMIN_BROKER_EMAIL` | Sim (1º acesso) | E-mail de login do Corretor |
| `ADMIN_BROKER_PASSWORD` | Sim (1º acesso) | Senha forte (mínimo 8 caracteres) |
| `GA_MEASUREMENT_ID` | Opcional | ID do Google Analytics 4 (`G-XXXXXXXXXX`) |
| `GTM_ID` | Opcional | ID do Google Tag Manager (`GTM-XXXXXXX`) |
| `META_PIXEL_ID` | Opcional | Número do Meta Pixel (15 dígitos) |
| `GSC_VERIFICATION_TOKEN` | Opcional | Código da meta tag do Google Search Console |
| `ANALYTICS_DEBUG` | Opcional | Deixe `false` em produção (para testar eventos no navegador, basta adicionar `?si_debug=1` na URL) |
| `ALERT_WEBHOOK_URL` | Opcional | URL de webhook (Make/n8n/Zapier/Slack) — desligado se vazio |
| `ALERT_EMAIL_ENABLED` | Opcional | `false` por padrão; mude para `true` se configurar `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `ALERT_EMAIL_TO` |

---

## 4. Onde Obter GA4, GTM, Google Search Console e Meta Pixel

Todas essas ferramentas são gratuitas e só disparam no site **após o consentimento do visitante no banner de cookies**:

- **Google Analytics 4 (`GA_MEASUREMENT_ID`)**: acesse `https://analytics.google.com` → criar propriedade para `salgueiroimoveis.com` → *Fluxos de dados* → *Web* → copie o **ID da métrica** (`G-...`).
- **Google Tag Manager (`GTM_ID`)**: acesse `https://tagmanager.google.com` → criar contêiner *Web* → copie o código `GTM-...`.
- **Google Search Console (`GSC_VERIFICATION_TOKEN`)**: acesse `https://search.google.com/search-console` → *Adicionar propriedade* → escolha verificação por **Tag HTML** → copie apenas o texto dentro de `content="..."`. Após publicar, envie o sitemap `https://salgueiroimoveis.com/sitemap.xml` no menu *Sitemaps*.
- **Meta Pixel (`META_PIXEL_ID`)**: acesse o *Gerenciador de Eventos da Meta* (`https://business.facebook.com/events_manager`) → *Conectar fontes de dados* → *Web* → copie o **ID do conjunto de dados / Pixel** (apenas números).

---

## 5. Como Acessar o `/admin` e Criar Usuários

1. Acesse `https://salgueiroimoveis.com/admin`.
2. No primeiro login, o sistema cria automaticamente os usuários definidos em `ADMIN_OWNER_*` (perfil **Proprietário**) e `ADMIN_BROKER_*` (perfil **Corretor**).
3. Depois de logar como **Proprietário (Leonardo Lobato)**:
   - Use a aba **Usuários** para criar novos acessos, desativar ou reativar usuários.
   - Use a aba **Termos da Parceria** para revisar ou ajustar o percentual (padrão **5% sobre a comissão efetivamente recebida pelo corretor**), janela de atribuição (padrão **180 dias**), prazo de pagamento e eventual mensalidade (inicialmente desligada / R\$ 0,00).
   - **Regra de proteção**: alterações de percentual/janela valem **somente para leads criados após o novo aceite** do corretor, sem mudar leads antigos.

---

## 6. Como Importar o CRM da Empresa (CSV ou XLSX)

O sistema **nunca** tenta logar ou raspar o CRM oficial da empresa. O corretor exporta uma planilha autorizada (`.csv` ou `.xlsx`) e segue 3 passos na aba **Importar & Rotina**:

1. Selecione o arquivo `.csv` ou `.xlsx` e clique em **1. Pré-visualizar & Mapear Colunas**.
2. Confira o mapeamento automático das colunas (ID CRM empresa, Nome, Telefone, E-mail, Empreendimento, Status, Próxima ação, Valor, Data da venda, Observações) e ajuste se necessário.
3. Clique em **3. Confirmar Importação no CRM** e confira o relatório:
   - **Reconciliação automática na ordem**: `ID CRM empresa` → `Telefone normalizado` → `E-mail`.
   - **Leads nascidos no site**: mantêm `lead_code`, origem do site e data original intactos.
   - **Leads novos vindos do CRM da empresa**: entram como *"CRM empresa/sem origem comprovada"* e **não** entram automaticamente no cálculo dos 5%.
   - **Duplicados e Conflitos**: nunca são fundidos silenciosamente — aparecem listados no relatório para revisão.

---

## 7. Rotina Recomendada do Corretor

- **Rotina Diária (5 minutos)**:
  1. Abrir `/admin` → aba **Alertas** e atender qualquer novo lead em até **1 hora útil**.
  2. Abrir **Importar & Rotina** → usar a **Atualização Manual Rápida** para atualizar etapa e próxima ação dos clientes atendidos no dia.
- **Reconciliação Semanal (10 minutos)**:
  1. Exportar CSV/XLSX do CRM oficial da empresa e importar em **Importar & Rotina**.
  2. Revisar leads em *Visita* e *Proposta* e registrar qualquer negócio fechado na aba **Vendas & Participação (5%)** informando valor da venda e comissão recebida.
  3. O dashboard avisa automaticamente se o CRM espelho ficar mais de **7 dias** sem atualização.

---

## 8. Backup, Exportação e Reversão de Publicação (Rollback)

### Como fazer backup / exportação
- **No `/admin`**: use os botões **Exportar Leads do Site (CSV)**, **Exportar Todos (CSV)** e **Exportar Vendas & 5% (CSV)** (abrem direto no Excel com acentos corretos).
- **No Supabase**: no painel do projeto → *Database* → *Backups* (ou exportação das tabelas no *Table Editor*).

### Como reverter uma publicação se algo der errado
- **Pelo painel do Render (mais rápido — 1 minuto)**:
  1. Acesse seu serviço no Render → aba **Events** ou **Deploys**.
  2. Localize o deploy anterior que estava funcionando perfeitamente e clique em **Rollback to this deploy**.
- **Pelo Git / GitHub**:
  - A versão original do site antes das melhorias permanece intacta na branch `main` (enquanto todas as fases estão organizadas em commits separados na branch `fase-1-medicao-origem`). Se precisar voltar um commit específico, basta usar `git revert <hash>` na branch publicada.

---

## 9. Links Rastreáveis de Campanha (UTMs)

Consulte exemplos prontos para copiar e colar (Instagram/Reels, Google Ads, QR Code do Showroom e Parceiros) no arquivo `CAMPANHAS-UTM.md`.

---

## 10. Itens Pendentes antes da Publicação Definitiva

- [ ] Preencher o número real do **CRECI** onde hoje consta `CRECI-DF XXXXX` (`index.html`, `politica-de-privacidade.html`, `termos-de-uso.html` e `seo_pages.py`).
- [ ] Preencher o **e-mail oficial de contato / LGPD** em `politica-de-privacidade.html` e `termos-de-uso.html` e revisar os textos legais antes da publicação definitiva.
- [ ] Criar o projeto gratuito no **Supabase**, rodar `supabase/schema.sql` e `supabase/schema_phase4.sql`, e cadastrar as variáveis de ambiente no **Render**.
- [ ] Cadastrar (quando desejar) `GA_MEASUREMENT_ID`, `GTM_ID`, `META_PIXEL_ID` e `GSC_VERIFICATION_TOKEN` no **Render**.
