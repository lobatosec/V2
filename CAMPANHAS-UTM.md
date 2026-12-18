# Guia de Links Rastreáveis (UTMs) — Salgueiro Imóveis

Este guia reúne exemplos prontos de links com **UTMs padronizadas** para você copiar, colar e reutilizar nas suas campanhas.  
Quando alguém clica em um desses links, o site guarda automaticamente a origem (`first-touch` e `last-touch`) e vincula ao formulário, ao `lead_code` e aos eventos do GA4/Meta Pixel.

---

## Regra simples de padronização

Use sempre letras minúsculas, sem acento e com `_` (underline) no lugar de espaço:
- `utm_source` = **de onde veio** (`instagram`, `google`, `qr_showroom`, `parceiro`)
- `utm_medium` = **formato do canal** (`reels`, `bio`, `stories`, `cpc`, `qrcode`, `indicacao`)
- `utm_campaign` = **nome da campanha ou região** (`noroeste_prontos`, `quadra500_esmeralda`, `guara_ilha_bella`, `geral_2026`)
- `utm_content` = **qual vídeo, arte ou criativo** (opcional, ex.: `video_fachada_01`)

---

## 1. Instagram (Bio, Reels e Stories)

- **Link da Bio (página inicial):**
  `https://salgueiroimoveis.com/?utm_source=instagram&utm_medium=bio&utm_campaign=perfil_oficial`

- **Reels sobre Setor Noroeste (página da região):**
  `https://salgueiroimoveis.com/regiao/noroeste?utm_source=instagram&utm_medium=reels&utm_campaign=noroeste_2026&utm_content=reel_01`

- **Reels sobre um empreendimento específico (ex.: Parque dos Cedros):**
  `https://salgueiroimoveis.com/empreendimento/parque-dos-cedros?utm_source=instagram&utm_medium=reels&utm_campaign=cedros_pronto&utm_content=tour_decorado`

- **Stories com link para o Quiz de Qualificação:**
  `https://salgueiroimoveis.com/?utm_source=instagram&utm_medium=stories&utm_campaign=quiz_encontre_imovel#quiz`

- **Anúncio pago (Meta Ads — Quadra 500):**
  `https://salgueiroimoveis.com/regiao/sudoeste-quadra-500?utm_source=meta&utm_medium=paid_social&utm_campaign=quadra500_lancamentos&utm_content=criativo_01`

---

## 2. Google Ads (Pesquisa)

- **Campanha Setor Noroeste:**
  `https://salgueiroimoveis.com/regiao/noroeste?utm_source=google&utm_medium=cpc&utm_campaign=pesquisa_noroeste`

- **Campanha Quadra 500 Sudoeste (ex.: Residencial Esmeralda):**
  `https://salgueiroimoveis.com/empreendimento/residencial-esmeralda?utm_source=google&utm_medium=cpc&utm_campaign=pesquisa_esmeralda`

- **Campanha Guará (Ilha Bella / Horizon):**
  `https://salgueiroimoveis.com/regiao/guara?utm_source=google&utm_medium=cpc&utm_campaign=pesquisa_guara`

---

## 3. QR Code do Showroom e Materiais Impressos

- **QR Code em totem/pasta do Showroom:**
  `https://salgueiroimoveis.com/?utm_source=qr_showroom&utm_medium=qrcode&utm_campaign=visita_showroom`

- **QR Code em cartão de visita do corretor:**
  `https://salgueiroimoveis.com/?utm_source=cartao_visita&utm_medium=qrcode&utm_campaign=atendimento_direto`

- **QR Code específico de Book impresso (ex.: Residencial Diamante):**
  `https://salgueiroimoveis.com/empreendimento/residencial-diamante?utm_source=qr_showroom&utm_medium=qrcode&utm_campaign=diamante_quadra500`

---

## 4. Parceiros e Indicações

Troque `nome_parceiro` pelo identificador curto do parceiro (ex.: `arquiteto_joao`, `clinica_asa_sul`):

- **Indicação geral:**
  `https://salgueiroimoveis.com/?utm_source=parceiro&utm_medium=indicacao&utm_campaign=nome_parceiro`

- **Indicação para Quadra 500:**
  `https://salgueiroimoveis.com/regiao/sudoeste-quadra-500?utm_source=parceiro&utm_medium=indicacao&utm_campaign=nome_parceiro`

---

## Lista completa de páginas dedicadas disponíveis

### Regiões
- `https://salgueiroimoveis.com/regiao/noroeste`
- `https://salgueiroimoveis.com/regiao/sudoeste-quadra-500`
- `https://salgueiroimoveis.com/regiao/guara`

### Empreendimentos
- **Noroeste:** `/empreendimento/parque-dos-cedros`, `/empreendimento/parque-das-palmeiras`, `/empreendimento/parque-das-oliveiras`, `/empreendimento/parque-das-castanheiras`, `/empreendimento/parque-dos-jasmins`, `/empreendimento/jardins-azaleias`, `/empreendimento/parque-das-figueiras`, `/empreendimento/parque-dos-jequitibas`, `/empreendimento/parque-dos-buritis`
- **Quadra 500 · Sudoeste:** `/empreendimento/residencial-topazio`, `/empreendimento/residencial-safira`, `/empreendimento/residencial-turmalina`, `/empreendimento/residencial-ametista`, `/empreendimento/residencial-ambar`, `/empreendimento/residencial-rubi`, `/empreendimento/residencial-diamante`, `/empreendimento/residencial-esmeralda`, `/empreendimento/residencial-agata`
- **Guará:** `/empreendimento/ilha-bella`, `/empreendimento/horizon`
