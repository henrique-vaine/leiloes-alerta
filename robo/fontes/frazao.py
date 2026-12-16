"""frazaoleiloes.com.br: leiloeiro oficial de bancos (Itaú, Santander, Sicoob e outros)."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..util import baixar, imovel, valor, data_br, cidade_no_texto

NOME = "Frazão Leilões"
SITE = "https://www.frazaoleiloes.com.br/"
BASE = "https://www.frazaoleiloes.com.br"


def buscar(cidades):
    resultado = []
    for cidade, uf in cidades:
        params = {"uf": uf, "cidade": cidade, "start": 0, "limit": 60, "page": 1, "loteAtivo": "true"}
        soup = BeautifulSoup(baixar(f"{BASE}/Sale/SearchLotResult", params=params).text, "html.parser")
        for card in soup.select("#card-lote"):
            a = card.select_one("a.visualizar_lote, a[href*='/lote/']")
            if not a:
                continue
            link = urljoin(BASE, a["href"])
            t = re.sub(r"\s+", " ", card.get_text(" ")).strip()
            m = re.search(r"Lote n[ºo°]\s*\S+\s+(?:\d+\s+){0,2}(.*?)\s+Leil[ãa]o:\s*([\d/]+(?:\s*às\s*[\dh:]+)?)", t)
            titulo = m.group(1) if m else (a.get("data-tipo") or "Imóvel")
            # quando a cidade não tem imóveis, o site devolve o estado inteiro: conferir a cidade no título
            if not cidade_no_texto(titulo, [(cidade, uf)]):
                continue
            corte = re.search(re.escape(cidade) + r"\W+" + uf + r"\b", titulo)
            if corte:
                titulo = titulo[:corte.end()]
            preco = re.search(r"R\$\s*([\d\.,]+)", t)
            sit = re.search(r"PRÉ-VISUALIZAR\s+(.*)$", t)
            img = card.find("img", src=re.compile(r"/images/lot/"))
            lote_id = a.get("data-lote-id") or re.search(r"/lote/(\d+)", link).group(1)
            resultado.append(imovel(
                id=f"frz-{lote_id}", fonte=NOME, leiloeiro="Frazão Leilões",
                titulo=titulo, cidade=cidade, uf=uf, endereco=a.get("data-addr"),
                tipo=None, preco=valor(preco.group(1)) if preco else None,
                data_leilao=data_br(m.group(2)) if m else None,
                situacao=sit.group(1).title() if sit else None,
                link=link, edital=link, foto=img["src"] if img else None, descricao=t,
            ))
    return resultado
