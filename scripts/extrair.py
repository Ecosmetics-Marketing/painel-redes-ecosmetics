"""
Extrator de métricas orgânicas do Instagram (API oficial da Meta) -> Google Sheets -> docs/data.json

Variáveis de ambiente (cadastradas como Secrets no GitHub):
  META_TOKEN          token do Usuário do Sistema (Business Manager)
  GOOGLE_CREDENTIALS  conteúdo do JSON da conta de serviço do Google
  SHEET_ID            ID da planilha (trecho da URL entre /d/ e /edit)

Uso:
  python scripts/extrair.py            -> coleta o dia anterior e atualiza tudo
  python scripts/extrair.py --listar   -> lista as contas de Instagram que o token enxerga

Os perfis são encontrados automaticamente pelo @ informado em "usuario" no config.json.
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
API = f"https://graph.facebook.com/{CONFIG['api_version']}"
TZ = ZoneInfo(CONFIG.get("fuso_horario", "America/Sao_Paulo"))
TOKEN = os.environ.get("META_TOKEN", "")

COLUNAS_DIARIO = ["data", "perfil", "seguidores", "seguindo", "total_posts",
                  "alcance", "visualizacoes", "contas_engajadas", "interacoes",
                  "visitas_perfil", "curtidas", "comentarios", "compartilhamentos", "salvos"]
COLUNAS_POSTS = ["perfil", "id", "data", "tipo", "legenda", "link",
                 "curtidas", "comentarios", "alcance", "visualizacoes",
                 "salvos", "compartilhamentos", "interacoes", "seguidores_ganhos"]

# métrica da conta na API -> coluna na planilha
METRICAS_CONTA = {
    "reach": "alcance",
    "views": "visualizacoes",
    "accounts_engaged": "contas_engajadas",
    "total_interactions": "interacoes",
    "profile_views": "visitas_perfil",
    "likes": "curtidas",
    "comments": "comentarios",
    "shares": "compartilhamentos",
    "saves": "salvos",
}
METRICAS_POST = {
    "reach": "alcance",
    "views": "visualizacoes",
    "saved": "salvos",
    "shares": "compartilhamentos",
    "total_interactions": "interacoes",
    "follows": "seguidores_ganhos",  # a Meta só fornece para posts de feed (imagem/carrossel), não para Reels
}


def get(caminho, **params):
    params["access_token"] = TOKEN
    r = requests.get(f"{API}/{caminho}", params=params, timeout=60)
    dados = r.json()
    if "error" in dados:
        raise RuntimeError(dados["error"].get("message", "erro desconhecido na API da Meta"))
    return dados


def listar_contas():
    dados = get("me/accounts", fields="name,instagram_business_account{id,username}", limit=100)
    for pagina in dados.get("data", []):
        ig = pagina.get("instagram_business_account")
        if ig:
            print(f"@{ig.get('username')}  ->  ig_id: {ig['id']}   (Página: {pagina['name']})")
    if not dados.get("data"):
        print("Nenhuma Página encontrada. Confira se as Páginas foram atribuídas ao Usuário do Sistema.")


def mapa_contas():
    """@usuario -> ig_id de todas as contas de Instagram que o token enxerga."""
    mapa, params, caminho = {}, dict(fields="name,instagram_business_account{id,username}", limit=100), "me/accounts"
    while True:
        d = get(caminho, **params)
        for pagina in d.get("data", []):
            ig = pagina.get("instagram_business_account")
            if ig and ig.get("username"):
                mapa[ig["username"].lower()] = ig["id"]
        nxt = d.get("paging", {}).get("cursors", {}).get("after")
        if not nxt or not d.get("paging", {}).get("next"):
            return mapa
        params["after"] = nxt


def metricas_conta(ig_id, inicio, fim):
    """Busca cada métrica separadamente: se a Meta remover uma, as outras continuam funcionando."""
    linha = {}
    for metrica, coluna in METRICAS_CONTA.items():
        try:
            d = get(f"{ig_id}/insights", metric=metrica, period="day", metric_type="total_value",
                    since=int(inicio.timestamp()), until=int(fim.timestamp()))
            item = (d.get("data") or [{}])[0]
            linha[coluna] = item.get("total_value", {}).get("value", "")
        except Exception as e:  # noqa: BLE001
            print(f"  aviso: {metrica} indisponível ({e})")
            linha[coluna] = ""
    return linha


def posts_recentes(nome, ig_id, desde):
    posts, url_params = [], dict(
        fields="id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count",
        limit=50)
    caminho = f"{ig_id}/media"
    while caminho:
        d = get(caminho, **url_params)
        parar = False
        for m in d.get("data", []):
            quando = datetime.fromisoformat(m["timestamp"].replace("+0000", "+00:00")).astimezone(TZ)
            if quando < desde:
                parar = True
                break
            tipo = "Reels" if m.get("media_product_type") == "REELS" else {
                "CAROUSEL_ALBUM": "Carrossel", "IMAGE": "Imagem", "VIDEO": "Vídeo"}.get(m.get("media_type"), m.get("media_type"))
            post = {"perfil": nome, "id": m["id"], "data": quando.strftime("%Y-%m-%d"), "tipo": tipo,
                    "legenda": (m.get("caption") or "").replace("\n", " ")[:140], "link": m.get("permalink", ""),
                    "curtidas": m.get("like_count", ""), "comentarios": m.get("comments_count", "")}
            for metrica, coluna in METRICAS_POST.items():
                try:
                    ins = get(f"{m['id']}/insights", metric=metrica)
                    post[coluna] = (ins.get("data") or [{}])[0].get("values", [{}])[0].get("value", "")
                except Exception:  # noqa: BLE001
                    post[coluna] = ""
            posts.append(post)
        nxt = d.get("paging", {}).get("cursors", {}).get("after")
        if parar or not nxt or not d.get("paging", {}).get("next"):
            break
        url_params["after"] = nxt
    return posts


def abrir_planilha():
    import gspread
    cred = json.loads(os.environ["GOOGLE_CREDENTIALS"])
    gc = gspread.service_account_from_dict(cred)
    return gc.open_by_key(os.environ["SHEET_ID"])


def aba(planilha, nome, colunas):
    import gspread
    try:
        ws = planilha.worksheet(nome)
    except gspread.WorksheetNotFound:
        ws = planilha.add_worksheet(title=nome, rows=1000, cols=len(colunas))
        ws.update([colunas], "A1")
    return ws


def mesclar(ws, colunas, novas, chave):
    """Atualiza linhas existentes pela chave e acrescenta as novas; reescreve a aba ordenada."""
    atuais = {tuple(str(r.get(c, "")) for c in chave): r for r in ws.get_all_records()}
    for n in novas:
        atuais[tuple(str(n.get(c, "")) for c in chave)] = n
    linhas = sorted(atuais.values(), key=lambda r: (str(r.get("data", "")), str(r.get("perfil", ""))))
    ws.clear()
    ws.update([colunas] + [[r.get(c, "") for c in colunas] for r in linhas], "A1")
    return linhas


def main():
    if not TOKEN:
        sys.exit("META_TOKEN não definido.")
    if "--listar" in sys.argv:
        listar_contas()
        return

    hoje = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    ontem = hoje - timedelta(days=1)
    desde_posts = hoje - timedelta(days=int(CONFIG.get("dias_de_posts", 90)))

    diario, posts = [], []
    contas = mapa_contas()
    print("Contas de Instagram encontradas: " + ", ".join("@" + u for u in sorted(contas)))
    for perfil in CONFIG["perfis"]:
        nome = perfil["nome"]
        usuario = perfil.get("usuario", "").lstrip("@").lower()
        ig_id = perfil.get("ig_id") or contas.get(usuario)
        if not ig_id:
            print(f"Pulando {nome}: @{usuario} não foi encontrado entre as contas liberadas para o token.")
            continue
        print(f"Coletando {nome}…")
        conta = get(ig_id, fields="username,followers_count,follows_count,media_count")
        linha = {"data": ontem.strftime("%Y-%m-%d"), "perfil": nome,
                 "seguidores": conta.get("followers_count", ""), "seguindo": conta.get("follows_count", ""),
                 "total_posts": conta.get("media_count", "")}
        linha.update(metricas_conta(ig_id, ontem, hoje))
        diario.append(linha)
        posts.extend(posts_recentes(nome, ig_id, desde_posts))

    planilha = abrir_planilha()
    hist = mesclar(aba(planilha, "diario", COLUNAS_DIARIO), COLUNAS_DIARIO, diario, ["data", "perfil"])
    todos_posts = mesclar(aba(planilha, "posts", COLUNAS_POSTS), COLUNAS_POSTS, posts, ["perfil", "id"])

    saida = {
        "atualizado_em": datetime.now(TZ).isoformat(timespec="minutes"),
        "perfis": [p["nome"] for p in CONFIG["perfis"]],
        "metas": CONFIG.get("metas", []),
        "diario": hist,
        "posts": todos_posts,  # histórico completo, para o Top 3 de cada mês
    }
    destino = RAIZ / "docs" / "data.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK: {len(diario)} perfis, {len(posts)} posts recentes. data.json atualizado.")


if __name__ == "__main__":
    main()
