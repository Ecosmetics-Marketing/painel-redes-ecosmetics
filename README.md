# Painel de Redes Sociais · Ecosmetics

Painel gratuito de métricas orgânicas do Instagram, com atualização diária automática.

**Fluxo:** API oficial da Meta (extrator) → Google Sheets (base de dados) → `docs/data.json` → GitHub Pages (painel). O cron do GitHub Actions roda tudo **todo dia às 7h (Brasília)**.

> ⚠️ No plano gratuito do GitHub, o repositório e o painel são **públicos**: qualquer pessoa com o link vê os números. Nenhuma senha ou token fica exposto, porque eles ficam guardados como *Secrets*.

---

## 1. Meta: acessos e token (≈ 30 min, precisa de admin do Business Manager)

1. Confirme que cada Instagram (Oficial, Store, Education) é **conta profissional** e está ligado a uma **Página do Facebook** dentro do Business Manager da Ecosmetics.
2. Em **developers.facebook.com → Meus apps → Criar app**, escolha o tipo **Business** e vincule ao Business Manager da Ecosmetics.
3. No **Business Manager → Configurações do negócio → Usuários → Usuários do sistema**:
   - crie um usuário do sistema (função *Admin*);
   - em **Atribuir ativos**, dê acesso às Páginas ligadas aos Instagrams e ao app criado;
   - clique em **Gerar novo token**, escolha o app e marque as permissões: `instagram_basic`, `instagram_manage_insights`, `pages_show_list`, `pages_read_engagement`.
   - Copie o token e guarde em local seguro (ele não aparece de novo).

## 2. Google Sheets: base de dados (≈ 15 min)

1. Crie uma planilha vazia, ex. **"Base · Redes Sociais Ecosmetics"**. Copie o ID dela: é o trecho da URL entre `/d/` e `/edit`.
2. Em **console.cloud.google.com**: crie um projeto → ative a **Google Sheets API** → em **IAM → Contas de serviço**, crie uma conta → **Chaves → Adicionar chave → JSON** (baixa um arquivo).
3. Na planilha, clique em **Compartilhar** e adicione o e-mail da conta de serviço (termina em `iam.gserviceaccount.com`) como **Editor**.

As abas `diario` e `posts` são criadas automaticamente na primeira execução.

## 3. GitHub: repositório e secrets (≈ 10 min)

1. Crie um repositório **público**, ex. `painel-redes-ecosmetics`, e envie todos os arquivos desta pasta (inclusive a pasta `.github`).
2. Em **Settings → Secrets and variables → Actions → New repository secret**, crie:
   | Nome | Valor |
   |---|---|
   | `META_TOKEN` | token do passo 1 |
   | `GOOGLE_CREDENTIALS` | conteúdo inteiro do arquivo JSON do passo 2 |
   | `SHEET_ID` | ID da planilha |

## 4. Preencher os IDs dos perfis

Os IDs do Instagram ficam no `config.json`. Para descobrir, rode uma vez no computador (com Python instalado):

```bash
pip install requests
META_TOKEN="seu_token" python scripts/extrair.py --listar
```

Ele lista `@perfil -> ig_id`. Cole cada ID no `config.json`, no lugar de `PREENCHER_...`.
Para incluir outro perfil (Franchising, Guatemala…), basta adicionar uma linha em `"perfis"`. Metas ficam em `"metas"`.

## 5. Ligar o painel e o cron

1. **Settings → Pages → Source: Deploy from a branch → Branch: `main` / pasta `/docs`** → Save. O link aparece ali em 1–2 minutos.
2. **Actions → Atualizar painel de redes sociais → Run workflow** para a primeira coleta.
3. Confira se a planilha recebeu os dados e compare os números com o Insights do app do Instagram.

A partir daí, o cron roda sozinho todo dia às 7h.

---

## Bom saber

- **O histórico começa no dia em que o cron liga.** A Meta guarda as métricas diárias de conta por apenas 90 dias; a planilha vai acumulando o histórico daí em diante.
- **Seguidores** são lidos no momento da coleta (~7h) e registrados na data do dia anterior, junto com o alcance daquele dia.
- Se a Meta descontinuar alguma métrica, o script segue funcionando e deixa só aquela coluna em branco (o aviso aparece no log do Actions).
- Se o workflow falhar, o GitHub envia um e-mail. Em **Actions** dá para ver o log de cada execução.
- Repositórios públicos sem nenhuma atividade por 60 dias têm o cron pausado pelo GitHub. Como o próprio robô faz um commit por dia com os dados, isso não deve acontecer; se acontecer, basta reativar em **Actions**.
