"""megaleiloes.com.br: leiloeiro oficial nacional, com página própria para cada cidade."""
import re

from bs4 import BeautifulSoup

from ..util import baixar, imovel, valor, data_br, slug, cidade_no_texto

NOME = "Mega Leilões"
SITE = "https://www.megaleiloes.com.br/imoveis/mg/uberlandia"
BASE = "https://www.megaleiloes.com.br"


def _txt(card, sel):
    el = card.select_one(sel)
    return el.get_text(" ", strip=True) if el else None


def buscar(cidades):
    resultado = []
    for cidade, uf in cidades:
        url = f"{BASE}/imoveis/{uf.lower()}/{slug(cidade)}"
        for _ in range(5):
            soup = BeautifulSoup(baixar(url).text, "html.parser")
            for card in soup.select("div.card"):
                a = card.select_one("a.card-title")
                if not a:
                    continue
                link = a["href"].split("?")[0]
                if not cidade_no_texto(f"{a.get_text(' ')} {_txt(card, '.card-locality')}", [(cidade, uf)]):
                    continue
                foto = card.select_one(".card-image")
                inst = card.select(".card-instance-info .instance")
                d1 = _txt(card, ".card-first-instance-date")
                d2 = _txt(card, ".card-second-instance-date")
                v = [valor(_txt(i, ".card-instance-value")) for i in inst]
                preco = valor(_txt(card, ".card-price"))
                numero = _txt(card, ".card-number") or link.rsplit("-", 1)[-1]
                resultado.append(imovel(
                    id=f"mega-{numero.lower()}", fonte=NOME, leiloeiro="Mega Leilões",
                    titulo=a.get_text(" ", strip=True), cidade=cidade, uf=uf,
                    preco=preco, avaliacao=v[0] if len(v) > 1 and v[0] and preco and v[0] > preco else None,
                    data_leilao=data_br(d1) if d1 else None, data_leilao_2=data_br(d2) if d2 else None,
                    preco_2=v[1] if len(v) > 1 else None,
                    modalidade=_txt(card, ".card-instance-title a"), situacao=_txt(card, ".card-status"),
                    link=link, edital=link, foto=foto.get("data-bg") if foto else None,
                ))
            prox = soup.select_one("a[rel=next], li.next a")
            if not prox or not prox.get("href"):
                break
            url = prox["href"] if prox["href"].startswith("http") else BASE + prox["href"]
    return resultado
