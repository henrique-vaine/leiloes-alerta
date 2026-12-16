"""leiloesbrasilcassiano.com.br: Glener Brasil Cassiano, leiloeiro oficial JUCEMG 470."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..util import baixar, imovel, valor, data_br, parece_imovel, cidade_no_texto

NOME = "Brasil Cassiano Leilões"
SITE = "https://leiloesbrasilcassiano.com.br/"
BASE = "https://leiloesbrasilcassiano.com.br"
LEILOEIRO = "Glener Brasil Cassiano (JUCEMG 470)"


def _texto(soup):
    for s in soup(["script", "style", "noscript"]):
        s.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" "))


def buscar(cidades):
    leiloes = {}
    for pagina in range(1, 6):
        html = baixar(f"{BASE}/?page={pagina}").text
        novos = {urljoin(BASE, u) for u in re.findall(r"/leiloes/leilao/[^\"'#?\s]+", html)}
        if not novos - set(leiloes):
            break
        soup = BeautifulSoup(html, "html.parser")
        for u in novos:
            a = soup.find("a", href=u.replace(BASE, ""))
            leiloes.setdefault(u, a.get_text(" ", strip=True) if a else "")
    if not leiloes:
        raise RuntimeError("nenhum leilão encontrado na página inicial (o site pode ter mudado)")
    resultado, vistos = [], set()
    for url_leilao, titulo_leilao in list(leiloes.items())[:40]:
        html = baixar(url_leilao).text
        lotes = sorted({urljoin(BASE, u) for u in re.findall(r"/leiloes/lote/[^\"'#?\s]+", html)})
        soup_leilao = BeautifulSoup(html, "html.parser")
        h1 = soup_leilao.find(["h1", "h2"])
        titulo_leilao = titulo_leilao or (h1.get_text(" ", strip=True) if h1 else "")
        for url in lotes[:40]:
            if url in vistos:
                continue
            vistos.add(url)
            soup = BeautifulSoup(baixar(url).text, "html.parser")
            edital = None
            for a in soup.find_all("a", href=True):
                if a["href"].lower().endswith(".pdf"):
                    edital = urljoin(BASE, a["href"])
                    if "EDITAL" in a.get_text().upper():
                        break
            img = soup.find("img", src=re.compile(r"/media/.*\.(jpe?g|png|webp)", re.I))
            foto = urljoin(BASE, img["src"]) if img else None
            t = _texto(soup)
            m = re.search(r"Descri[çc][ãa]o(.*?)(Arquivos para download|Lan[çc]os|$)", t)
            descricao = m.group(1).strip() if m else t[:600]
            local = cidade_no_texto(descricao, cidades)
            if not local or not parece_imovel(descricao):
                continue
            lance = re.search(r"Lan[çc]o Inicial:\s*R\$\s*([\d\.,]+)", t)
            aval = re.search(r"avaliad[oa][^R]{0,40}R\$\s*([\d\.,]+)", descricao, re.I)
            quando = re.search(r"iniciar[áa] em:\s*([\d/]+\s*às\s*[\dh:]+)", t)
            sit = re.search(r"\b(Encerrado|Suspenso|Cancelado|Arrematado|Aberto|Em andamento|Vendido)\b", t)
            resultado.append(imovel(
                id="cas-" + url.rstrip("/").rsplit("/", 1)[-1][-60:], fonte=NOME, leiloeiro=LEILOEIRO,
                titulo=descricao[:140], cidade=local[0], uf=local[1],
                preco=valor(lance.group(1)) if lance else None, avaliacao=valor(aval.group(1)) if aval else None,
                data_leilao=data_br(quando.group(1)) if quando else None, modalidade=titulo_leilao,
                situacao=sit.group(1) if sit else None, link=url, edital=edital, foto=foto, descricao=descricao,
            ))
    return resultado
