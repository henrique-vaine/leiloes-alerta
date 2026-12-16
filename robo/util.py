"""Funções de apoio usadas por todas as fontes."""
import re
import time
import unicodedata
from datetime import datetime

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

_session = requests.Session()
_session.headers.update({
    "User-Agent": UA,
    "Accept-Language": "pt-BR,pt;q=0.9",
})


def baixar(url, metodo="GET", pausa=1.0, **kw):
    """Baixa uma página com educação: espera um pouco entre acessos e tenta 2 vezes."""
    kw.setdefault("timeout", 40)
    erro = None
    for tentativa in range(2):
        try:
            time.sleep(pausa)
            r = _session.request(metodo, url, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:  # noqa: PERF203
            erro = e
            time.sleep(3)
    raise erro


def sem_acento(txt):
    txt = unicodedata.normalize("NFKD", txt or "")
    return "".join(c for c in txt if not unicodedata.combining(c)).upper().strip()


def slug(txt):
    return re.sub(r"[^a-z0-9]+", "-", sem_acento(txt).lower()).strip("-")


def valor(txt):
    """'R$ 1.234,56' -> 1234.56 ; aceita também '1234.56'."""
    if txt is None:
        return None
    if isinstance(txt, (int, float)):
        return float(txt)
    s = str(txt).strip()
    m = re.search(r"\d[\d\.\,]*", s)
    if not m:
        return None
    s = m.group(0)
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def data_br(txt, hora=None):
    """'15/12/2026' (+ '14:30' ou '14h30') -> '2026-12-15T14:30'."""
    if not txt:
        return None
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", txt)
    if not m:
        return None
    d, mth, y = m.groups()
    hh, mm = "00", "00"
    fonte_hora = hora if hora else txt[m.end():m.end() + 15]
    h = re.search(r"(\d{1,2})\s*[:h]\s*(\d{2})", fonte_hora or "")
    if h:
        hh, mm = h.group(1).zfill(2), h.group(2)
    try:
        return datetime(int(y), int(mth), int(d), int(hh), int(mm)).strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        return None


TIPOS = [
    ("Apartamento", r"APART|APTO|\bAP\b|COBERTURA|FLAT|KITNET|LOFT"),
    ("Casa", r"\bCASA|SOBRADO|RESIDENCIA"),
    ("Rural", r"RURAL|FAZENDA|SITIO|CHACARA|GLEBA|HECTARE|\bHA\b|ALQUEIRE"),
    ("Comercial", r"COMERCIAL|LOJA|SALA|GALPAO|PREDIO|EDIFICACAO|BARRACAO|ARMAZEM|INDUSTRIAL"),
    ("Terreno", r"TERRENO|\bLOTE\b|LOTE URBANO|AREA DE TERRA"),
]


def tipo_imovel(*textos):
    t = sem_acento(" ".join(x or "" for x in textos))
    for nome, padrao in TIPOS:
        if re.search(padrao, t):
            return nome
    return "Outro"


PALAVRAS_IMOVEL = (
    r"IMOVEL|APART|APTO|CASA|TERRENO|LOTE URBANO|LOTE DE TERRENO|GLEBA|FAZENDA|SITIO|"
    r"CHACARA|MATRICULA|SALA COMERCIAL|LOJA|GALPAO|PREDIO|EDIFICACAO|SOBRADO|BARRACAO|HECTARE"
)
PALAVRAS_NAO_IMOVEL = r"VEICULO|MOTOCICLETA|\bMOTO\b|AUTOMOVEL|CAMINHAO|PLACA [A-Z]{3}|CHASSI|RENAVAM"


def parece_imovel(texto):
    t = sem_acento(texto)
    if re.search(PALAVRAS_NAO_IMOVEL, t) and not re.search(r"MATRICULA", t):
        return False
    return bool(re.search(PALAVRAS_IMOVEL, t))


def cidade_no_texto(texto, cidades):
    """Devolve (cidade, uf) da primeira cidade da lista citada no texto."""
    t = sem_acento(texto)
    for cidade, uf in cidades:
        if re.search(r"\b" + re.escape(sem_acento(cidade)) + r"\b", t):
            return cidade, uf
    return None


def imovel(**campos):
    """Cria o registro padrão de um imóvel (todas as fontes devolvem este formato)."""
    base = dict(
        id=None, fonte=None, leiloeiro=None, titulo=None, tipo=None, cidade=None, uf=None,
        endereco=None, preco=None, avaliacao=None, desconto=None,
        financiamento="Não informado", pagamento=None, data_leilao=None, data_leilao_2=None,
        preco_2=None, modalidade=None, situacao=None, link=None, edital=None, foto=None,
        descricao=None,
    )
    base.update(campos)
    if base["descricao"]:
        base["descricao"] = re.sub(r"\s+", " ", base["descricao"]).strip()[:600]
    if base["titulo"]:
        base["titulo"] = re.sub(r"\s+", " ", base["titulo"]).strip()[:160]
    if not base["tipo"]:
        base["tipo"] = tipo_imovel(base["titulo"], base["descricao"])
    if base["desconto"] is None and base["preco"] and base["avaliacao"] and base["avaliacao"] > base["preco"]:
        base["desconto"] = round((1 - base["preco"] / base["avaliacao"]) * 100, 1)
    return base
