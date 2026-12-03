"""Baixa a relação de pagamentos da PGE (UG 011103) do portal de Pagamentos da SEFAZ-AM.

Usado pelo estagiarios.py (estagiários e residentes). Preenche Exercício, Mês início/fim e
Órgão na tela de Pagamentos e exporta o CSV pelo ícone de exportação. O arquivo é gravado em
fontes/pagamentos/ (fora do repositório, por ser um arquivo bruto com nomes de favorecidos).

ATENÇÃO: escrito sem acesso ao portal durante o desenvolvimento. Os seletores são tentativas e
podem precisar de ajuste na primeira execução real. Se algo falhar, o erro aparece no log do
workflow e o estagiarios.py mantém o último dado publicado.
"""
from __future__ import annotations

import csv
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://sistemas.sefaz.am.gov.br/transparencia/pagamentos"
UG_PGE = "011103"
PASTA = Path(__file__).resolve().parents[1] / "fontes" / "pagamentos"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho",
           "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]


def agora() -> datetime:
    return datetime.now(ZoneInfo("America/Manaus"))


def validar_csv(caminho: Path, ano: int) -> int:
    if not caminho.is_file() or caminho.stat().st_size < 1_000:
        raise RuntimeError("O portal não gerou um CSV válido (arquivo ausente ou muito pequeno).")
    for enc in ("cp1252", "latin-1", "utf-8-sig"):
        try:
            with caminho.open("r", encoding=enc, newline="") as f:
                leitor = csv.DictReader(f, delimiter=";")
                campos = set(leitor.fieldnames or [])
                for necessario in ("Cód. Órgão", "Cód. Natureza de Despesa", "data", "pago"):
                    if necessario not in campos:
                        raise RuntimeError(f"CSV fora do esperado; campo ausente: {necessario}")
                total = 0
                ugs = set()
                anos = set()
                for linha in leitor:
                    total += 1
                    ugs.add((linha.get("Cód. Órgão") or "").strip().strip('"'))
                    data = (linha.get("data") or "").strip()
                    if len(data) == 10:
                        anos.add(data[6:10])  # datas DD/MM/AAAA
            if total == 0:
                raise RuntimeError("O CSV de pagamentos está vazio.")
            if UG_PGE not in ugs:
                raise RuntimeError("O CSV não contém a UG da PGE (011103).")
            if anos and str(ano) not in anos:
                raise RuntimeError(f"O CSV não contém o exercício {ano}.")
            return total
        except UnicodeDecodeError:
            continue
    raise RuntimeError("Não foi possível decodificar o CSV de pagamentos.")


def selecionar(page, rotulo_opcao: str, indice: int, valor_texto: str) -> None:
    """Seleciona, no <select> de índice `indice` que contenha a opção, o texto pedido."""
    seletores = page.locator("select").filter(has=page.locator("option", has_text=rotulo_opcao))
    seletores.nth(indice).select_option(label=valor_texto)


def baixar(ano: int | None = None) -> Path | None:
    ano = ano or agora().year
    PASTA.mkdir(parents=True, exist_ok=True)

    local = os.environ.get("PAGAMENTOS_CSV")  # útil para testes locais
    if local:
        caminho = Path(local).expanduser().resolve()
        total = validar_csv(caminho, ano)
        print(f"Pagamentos: CSV local validado ({total:,} linhas).")
        return caminho

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Playwright não instalado.") from exc

    mes_fim = agora().month
    destino = PASTA / f"relacao_pagamento_pge_{ano}.csv"
    parcial = PASTA / f"relacao_pagamento_pge_{ano}.download"
    if parcial.exists():
        parcial.unlink()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(accept_downloads=True, locale="pt-BR")
        try:
            resposta = page.goto(URL, wait_until="domcontentloaded", timeout=120_000)
            if resposta and resposta.status >= 400:
                raise RuntimeError(f"Portal de Pagamentos respondeu HTTP {resposta.status}.")
            page.locator("select").first.wait_for(state="visible", timeout=90_000)

            selecionar(page, f"{ano}", 0, str(ano))                       # Exercício
            selecionar(page, "01 - Janeiro", 0, "01 - Janeiro")            # Mês início
            selecionar(page, "01 - Janeiro", 1, f"{mes_fim:02d} - {MESES[mes_fim - 1]}")  # Mês fim

            # O filtro Órgão só existe depois de marcado em "Adicionar Filtros".
            page.get_by_role("button", name=re.compile(r"Adicionar Filtros", re.I)).first.click()
            page.get_by_text("Órgão", exact=True).first.click()
            page.keyboard.press("Escape")
            orgao = page.locator("select").filter(has=page.locator('option[value="011103"]')).first
            orgao.wait_for(state="attached", timeout=30_000)
            orgao.select_option(value=UG_PGE)

            page.get_by_role("button", name=re.compile(r"pesquisar", re.I)).first.click()
            page.get_by_text(re.compile(r"Dados atualizados em", re.I)).first.wait_for(timeout=120_000)

            # A exportação pede confirmação ("Você deseja exportar os dados no formato CSV?").
            page.on("dialog", lambda dialogo: dialogo.accept())
            icone_csv = page.get_by_text(re.compile(r"Exportar Dados", re.I)).first.locator(
                "xpath=following::*[self::img or self::a or self::button][1]"
            )
            icone_csv.wait_for(state="visible", timeout=30_000)
            with page.expect_download(timeout=240_000) as evento:
                icone_csv.click()
            download = evento.value
            erro = download.failure()
            if erro:
                raise RuntimeError(f"Falha no download de pagamentos: {erro}")
            download.save_as(str(parcial))
        finally:
            browser.close()

    total = validar_csv(parcial, ano)
    os.replace(parcial, destino)
    print(f"Pagamentos: download concluído — PGE {ano} até {MESES[mes_fim - 1]}, {total:,} linhas.")
    return destino


if __name__ == "__main__":
    baixar()
