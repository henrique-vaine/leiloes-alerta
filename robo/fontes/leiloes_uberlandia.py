"""leiloesuberlandia.com.br: Rodrigo de Oliveira Lopes, leiloeiro oficial JUCEMG 613."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..util import baixar, imovel, valor, data_br, parece_imovel, cidade_no_texto

NOME = "Uberlândia Leilões"
SITE = "https://www.leiloesuberlandia.com.br/externo/"
BASE = "https://www.leiloesuberlandia.com.br"
LEILOEIRO = "Rodrigo de Oliveira Lopes (JUCEMG 613)"


def _texto(soup):
    for s in soup(["script", "style", "noscript"]):
        s.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" "))


def _ler_lote(url, cidades, leilao_id, titulo_leilao):
    soup = BeautifulSoup(baixar(url).text, "html.parser")
    foto = None
    img = soup.find("img", src=re.compile(r"bem_foto"))
    if img:
        foto = urljoin(url, img["src"])
    t = _texto(soup)
    ini = t.find("PRÓXIMOS LEILÕES")
    t = t[ini + 16:] if ini >= 0 else t
    fim = t.find("INSTITUCIONAL")
    t = t[:fim] if fim > 0 else t
    m = re.search(r"(DESCRI[ÇC][ÃA]O[^:]*:|BEM[^:]{0,20}:)(.*?)(Lote Favorito|Avalia[çc][ãa]o:|$)", t)
    descricao = m.group(2) if m else t[:600]
    local = cidade_no_texto(descricao, cidades) or cidade_no_texto(t[:400], cidades)
    if not local or not parece_imovel(descricao):
        return None
    aval = re.search(r"Avalia[çc][ãa]o:\s*R\$\s*([\d\.,]+)", t)
    lance = re.search(r"Lance M[íi]nimo:\s*R\$\s*([\d\.,]+)", t)
    h1 = re.search(r"1ª HASTA\s*:\s*([\d/]+\s*às\s*[\d:]+)", t)
    h2 = re.search(r"2ª HASTA\s*:\s*([\d/]+\s*às\s*[\d:]+)", t)
    sit = re.search(r"(ABERTO PARA LANCES|ENCERRADO|SUSPENSO|CANCELADO|ARREMATADO|EM BREVE|VENDIDO)", t)
    parcela = re.search(r"parcel[^.]{0,120}", descricao, re.I)
    lote_id = re.search(r"/lote/(\d+)", url).group(1)
    return imovel(
        id=f"udi-{lote_id}", fonte=NOME, leiloeiro=LEILOEIRO,
        titulo=descricao[:140], cidade=local[0], uf=local[1],
        preco=valor(lance.group(1)) if lance else None, avaliacao=valor(aval.group(1)) if aval else None,
        data_leilao=data_br(h1.group(1)) if h1 else None, data_leilao_2=data_br(h2.group(1)) if h2 else None,
        modalidade=titulo_leilao, situacao=sit.group(1).title() if sit else None,
        pagamento=parcela.group(0) if parcela else None,
        link=url, edital=f"{BASE}/externo/arquivos/{leilao_id}", foto=foto, descricao=descricao,
    )


def buscar(cidades):
    home = BeautifulSoup(baixar(f"{BASE}/externo/").text, "html.parser")
    leiloes = []
    for a in home.select("a[href*='/externo/leilao/']"):
        nome = a.select_one(".l-carta-nome-leilao")
        leiloes.append((urljoin(BASE, a["href"]), nome.get_text(" ", strip=True) if nome else ""))
    if not leiloes:
        raise RuntimeError("nenhum leilão encontrado na página inicial (o site pode ter mudado)")
    resultado, vistos = [], set()
    for url_leilao, titulo in leiloes[:40]:
        leilao_id = re.search(r"/leilao/(\d+)", url_leilao).group(1)
        soup = BeautifulSoup(baixar(url_leilao).text, "html.parser")
        lotes = {urljoin(BASE, a["href"]) for a in soup.select("a[href*='/externo/lote/']")}
        for url_lote in sorted(lotes)[:30]:
            if url_lote in vistos:
                continue
            vistos.add(url_lote)
            item = _ler_lote(url_lote, cidades, leilao_id, titulo)
            if item:
                resultado.append(item)
    return resultado
