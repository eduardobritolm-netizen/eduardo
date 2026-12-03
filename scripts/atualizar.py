"""Roda um ou mais GRUPOS de coletas, cada um pelo seu workflow.

Uso:  python -u atualizar.py GRUPO [GRUPO ...]
Grupos: despesas | pncp | judiciario | ouvidoria | transparencia | api

Cada coleta é independente: se uma falhar, as outras do mesmo grupo seguem e o arquivo
antigo daquela fonte é mantido. Os módulos são importados só quando o grupo roda, para
que um grupo não dependa das bibliotecas de outro (ex.: Playwright só em despesas).
"""
import importlib
import sys
import traceback

GRUPOS = {
    'despesas':      [('Despesas SEFAZ', 'sefaz_exec')],
    'pncp':          [('PNCP', 'pncp'), ('PCA (PNCP)', 'pca'), ('Preços de mercado', 'precos'),
                      ('Contratos SGC (coleta)', 'contratos_sefaz'),
                      ('Contratos SGC (processa)', 'contratos_sgc'),
                      ('Convênios sisconv', 'convenios_sefaz')],
    'judiciario':    [('DataJud', 'datajud'), ('Precedentes LAI', 'precedentes')],
    'ouvidoria':     [('Fala.BR API', 'falabr_api'), ('Ouvidoria CGU', 'ouvidoria'),
                      ('Ouvidoria (export Fala.BR)', 'ouvidoria_export'),
                      ('Ouvidoria diário (PGE)', 'ouvidoria_diario')],
    'transparencia': [('Transparência AM', 'transparencia'), ('Estagiários e residentes', 'estagiarios')],
    'api':           [],  # só regenera api/ a partir dos data/ já publicados
}


def rodar_grupo(grupo):
    falhas = 0
    for nome, modulo in GRUPOS[grupo]:
        print(f'=== {nome}')
        try:
            importlib.import_module(modulo).main()
        except Exception:
            falhas += 1
            traceback.print_exc()
            print(f'!!! {nome} falhou — mantidos os dados anteriores')
    if grupo == 'api':
        try:
            import api
            api.main()
        except Exception:
            falhas += 1
            traceback.print_exc()
    print(f'Grupo {grupo}: concluído com {falhas} falha(s).')
    return falhas


if __name__ == '__main__':
    pedidos = sys.argv[1:]
    if not pedidos or any(g not in GRUPOS for g in pedidos):
        print(f'Uso: python -u atualizar.py {{{"|".join(GRUPOS)}}} [...]')
        sys.exit(2)
    for g in pedidos:
        rodar_grupo(g)
    # Sai com 0 para que a etapa de publicação rode mesmo com falhas parciais.
    sys.exit(0)
