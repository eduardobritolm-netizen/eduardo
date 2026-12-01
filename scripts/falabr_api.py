"""Coleta manifestações da PGE direto da API do Fala.BR (CGU), por ANO.
Só roda se os segredos FALABR_CLIENT_ID, FALABR_CLIENT_SECRET, FALABR_USUARIO e FALABR_SENHA
estiverem configurados no GitHub (Settings -> Secrets -> Actions). Sem eles, não faz nada
e o painel continua usando o export manual (ouvidoria_export.py).

Documentação: https://falabr.cgu.gov.br/help — token OAuth2 válido por 1 dia;
consultas acima de 1000 registros exigem janelas de no máximo 5 dias de cadastro
(por isso há um fallback que fatia o ano em janelas de 5 dias se a consulta do ano
inteiro for recusada por volume).

Uso:
    python scripts/falabr_api.py            # ano corrente (ex.: 2026)
    python scripts/falabr_api.py 2025       # um ano específico
"""
import datetime as dt, json, os, sys, urllib.parse, urllib.request, urllib.error
from comum import RAIZ

BASE = os.environ.get('FALABR_BASE', 'https://falabr.cgu.gov.br')
SAIDA = os.path.join(RAIZ, 'fontes', 'ouvidoria', 'api')


def req(url, dados=None, token=None):
    h = {'Accept': 'application/json', 'User-Agent': 'painel-pge-am/1.0'}
    if token:
        h['Authorization'] = 'Bearer ' + token
    corpo = urllib.parse.urlencode(dados).encode() if dados else None
    with urllib.request.urlopen(urllib.request.Request(url, corpo, h), timeout=120) as r:
        return json.loads(r.read() or b'null')


def _lote(resposta):
    if isinstance(resposta, list):
        return resposta
    if isinstance(resposta, dict):
        return resposta.get('Manifestacoes') or resposta.get('manifestacoes') or resposta.get('Itens') or []
    return []


def _paginar(token, ini, fim):
    """Baixa todas as manifestações cadastradas entre ini e fim (inclusive), paginando de 1000."""
    todos, pos = [], 0
    while True:
        q = urllib.parse.urlencode({
            'DataCadastroInicio': ini.strftime('%d/%m/%Y'),
            'DataCadastroFim': fim.strftime('%d/%m/%Y'),
            'MaxResultados': 1000,
            'PosInicioPagina': pos,
            'OrderBy': 'DataCadastro',
        })
        lote = _lote(req(f'{BASE}/api/manifestacoes?{q}', token=token))
        todos += lote
        if len(lote) < 1000:
            break
        pos += 1000
    return todos


def _por_janelas(token, ano):
    """Fallback: percorre o ano em janelas de 5 dias (limite da API p/ >1000 registros)."""
    ini, fim_ano = dt.date(ano, 1, 1), dt.date(ano, 12, 31)
    todos = []
    while ini <= fim_ano:
        ate = min(ini + dt.timedelta(days=4), fim_ano)
        todos += _paginar(token, ini, ate)
        ini = ate + dt.timedelta(days=1)
    return todos


def main(ano=None):
    ano = int(ano or dt.date.today().year)
    e = os.environ
    if not all(e.get(k) for k in ('FALABR_CLIENT_ID', 'FALABR_CLIENT_SECRET', 'FALABR_USUARIO', 'FALABR_SENHA')):
        print('Fala.BR API: credenciais não configuradas — mantendo o export manual.')
        return False

    tok = req(BASE + '/oauth/token', {
        'client_id': e['FALABR_CLIENT_ID'], 'client_secret': e['FALABR_CLIENT_SECRET'],
        'grant_type': 'password', 'username': e['FALABR_USUARIO'], 'password': e['FALABR_SENHA'],
    })['access_token']

    ini, fim = dt.date(ano, 1, 1), dt.date(ano, 12, 31)
    try:
        todos = _paginar(tok, ini, fim)
    except urllib.error.HTTPError as err:
        # a API recusa intervalos > 5 dias quando o volume passa de 1000: cai p/ janelas
        if err.code in (400, 422):
            print(f'Fala.BR API: ano {ano} acima do limite por consulta — fatiando em janelas de 5 dias.')
            todos = _por_janelas(tok, ano)
        else:
            raise

    os.makedirs(SAIDA, exist_ok=True)
    caminho = os.path.join(SAIDA, f'manifestacoes_{ano}.json')
    with open(caminho, 'w', encoding='utf-8') as f:
        json.dump(todos, f, ensure_ascii=False)
    campos = sorted(todos[0].keys())[:15] if todos and isinstance(todos[0], dict) else '—'
    print(f'Fala.BR API: {len(todos)} manifestações de {ano} gravadas em {os.path.relpath(caminho, RAIZ)} (campos: {campos})')
    return True


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else None)
