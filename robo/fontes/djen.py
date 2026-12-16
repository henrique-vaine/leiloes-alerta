"""Diário de Justiça Eletrônico Nacional (DJEN), do CNJ.

Todos os tribunais do país (Justiça Estadual, Federal e do Trabalho) publicam ali os editais
de leilão. O robô lê as publicações dos últimos dias que falam em leiloeiro/leilão e guarda
só as que citam um imóvel em uma das cidades do config.yml. Assim aparecem também os leilões
de processos de OUTROS ESTADOS, com leiloeiros de fora, que quase ninguém daqui vê.

Consulta pública e gratuita, sem cadastro: https://comunica.pje.jus.br
"""
import hashlib
import html
import re
from datetime import datetime, timedelta, timezone

from ..util import TIPOS, baixar, imovel, parece_imovel, sem_acento, valor

NOME = "Diário da Justiça (DJEN)"
SITE = "https://comunica.pje.jus.br/"
API = "https://comunicaapi.pje.jus.br/api/v1/comunicacao"
MANTER_ATE_O_LEILAO = True  # o diário só mostra os últimos dias; o imóvel fica no painel até o leilão

# A busca do DJEN procura a frase exata (sem diferenciar acentos).
TERMOS = ["leiloeiro oficial", "leiloeira oficial", "leilão eletrônico"]
DIAS_ATRAS = 4          # relê alguns dias para não perder nada em fim de semana ou falha
POR_PAGINA = 100
MAX_PAGINAS = 15        # por termo e por dia (um dia comum tem de 1 a 5 páginas)

# Tribunais "da casa" de cada estado. Edital de outro tribunal = processo de outro estado.
TRIBUNAIS_LOCAIS = {
    "MG": {"TJMG", "TJMMG", "TRT3", "TRF6", "TRF1"},
    "GO": {"TJGO", "TRT18", "TRF1"},
}

MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7,
         "AGOSTO": 8, "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}

_EDITAL_LEILAO = re.compile(r"EDITAL DE (1\S* E 2\S* )?(LEIL|PRACA|HASTA|ALIENACAO)|LEILAO (JUDICIAL|ELETRONICO|PUBLICO)|HASTA PUBLICA|PRIMEIRO LEILAO|1\S? LEILAO")
_PERTO_DE_IMOVEL = re.compile(r"IMOVE(L|IS)|MATRICULA|TERRENO|\bLOTE\b|GLEBA|FAZENDA|CHACARA|\bSITIO|\bCASA\b|APARTAMENTO|"
                              r"SITUAD|LOCALIZAD|HECTARE|AREA DE|\bCRI\b|REGISTRO DE IMOVEIS")


def _limpa(txt):
    txt = re.sub(r"<br\s*/?>|</p>|</div>|</li>", "\n", txt or "", flags=re.I)
    txt = html.unescape(re.sub(r"<[^>]+>", " ", txt))
    return re.sub(r"[ \t\r\f\v]+", " ", txt)


def _padrao_cidade(cidade, uf):
    c = re.escape(sem_acento(cidade)).replace(r"\ ", r"\s+")
    return re.compile(
        rf"(MUNICIPIO|COMARCA|CIDADE|DISTRITO) DE {c}\b(?!\s*[\-/–]\s*(?!{uf})[A-Z]{{2}}\b)"
        rf"|\b{c}\s*[\-/–,]\s*{uf}\b"
        rf"|\b{c}\s*\(\s*{uf}\s*\)"
    )


def achar_cidade(texto_sa, cidades):
    """Procura uma das cidades num texto (já sem acento e em maiúsculas).

    Só aceita quando a cidade aparece com o estado ("Araguari/MG") ou como
    "Município/Comarca de ...", e com palavras de imóvel por perto. Isso evita
    pegar uma "Rua Araguari" de outra cidade ou o endereço de uma das partes.
    Devolve (cidade, uf, posição) ou None.
    """
    for cidade, uf in cidades:
        for m in _padrao_cidade(cidade, uf).finditer(texto_sa):
            janela = texto_sa[max(0, m.start() - 350): m.end() + 350]
            if _PERTO_DE_IMOVEL.search(janela):
                return cidade, uf, m.start()
    return None


def _data_extenso_ou_numerica(trecho):
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", trecho)
    m2 = re.search(r"(\d{1,2})\s*(?:º|°)?\s*DE\s+([A-Z]+)\s+DE\s+(\d{4})", trecho)
    escolha = None
    if m and (not m2 or m.start() <= m2.start()):
        d, mes, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
        fim = m.end()
    elif m2 and m2.group(2) in MESES:
        d, mes, a = int(m2.group(1)), MESES[m2.group(2)], int(m2.group(3))
        fim = m2.end()
    else:
        return None
    hh, mm = 0, 0
    h = re.search(r"(\d{1,2})\s*(?:H|:)\s*(\d{2})?", trecho[fim:fim + 60])
    if h and int(h.group(1)) < 24:
        hh, mm = int(h.group(1)), int(h.group(2) or 0)
    try:
        escolha = datetime(a, mes, d, hh, mm).strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        return None
    return escolha


def datas_leilao(t):
    """Datas do 1º e do 2º leilão (ou praça), no formato '2027-02-23T10:00'."""
    r1 = r"(PRIMEIR[OA]|\b1\s*[ºª°OA]?)\s*(LEILAO|PRACA|HASTA)"
    r2 = r"(SEGUND[OA]|\b2\s*[ºª°OA]?)\s*(LEILAO|PRACA|HASTA)"
    qualquer = re.compile(r1 + "|" + r2)

    def procura(rotulo):
        for m in re.finditer(rotulo, t):
            trecho = t[m.end(): m.end() + 160]
            outro = qualquer.search(trecho)  # não invade o trecho do outro leilão
            if outro:
                trecho = trecho[: outro.start()]
            d = _data_extenso_ou_numerica(trecho)
            if d:
                return d
        return None
    d1 = procura(r1)
    d2 = procura(r2)
    return d1, d2


def valores(t):
    """Avaliação e lances mínimos encontrados no edital."""
    def primeiro(rotulo):
        m = re.search(rotulo + r"[^R]{0,80}R\$\s*(?:R\$\s*)?([\d\.]+,\d{2})", t)
        return valor(m.group(m.lastindex)) if m else None
    aval = primeiro(r"(AVALIAD[OA] EM|AVALIACAO|VALOR DA AVALIACAO)")
    lance2 = primeiro(r"(LANCE MINIMO (NO |DO |PARA O )?(2|SEGUNDO)\S*\s*(LEILAO|PRACA)|(2|SEGUND)\S*\s*(LEILAO|PRACA)[^R]{0,60}MINIMO)")
    lance1 = primeiro(r"(LANCE MINIMO (NO |DO |PARA O )?(1|PRIMEIRO)\S*\s*(LEILAO|PRACA)|LANCE INICIAL)")
    if not lance2:
        pct = re.search(r"(NAO INFERIOR A|MINIMO DE|INFERIOR A)\s*(\d{2})\s*%", t)
        if pct and aval:
            lance2 = round(aval * int(pct.group(2)) / 100, 2)
    return aval, lance1, lance2


def site_leiloeiro(texto):
    sites = re.findall(r"(?:https?://)?(?:www\.)?([a-z0-9\-]+(?:\.[a-z0-9\-]+)*\.(?:com|net|org|leilao)(?:\.br)?)", texto, re.I)
    for s in sites:
        s = s.lower()
        if "leil" in s or "lance" in s or "hasta" in s or "praca" in s:
            if not s.endswith("jus.br"):
                return s
    return None


def descricao_bem(texto_original, texto_sa, pos):
    """Pega o trecho do edital que descreve o imóvel."""
    m = re.search(r"DESCRICAO DO\(?S?\)? BE(M|NS)|BEM\(?NS\)? PENHORADO|DO\(?S\)? BE(M|NS)\s*:|LOTE\s*0?1\s*[:\-]", texto_sa)
    inicio = m.start() if m and abs(m.start() - pos) < 2500 else max(0, pos - 250)
    return texto_original[inicio: inicio + 700]


def tipo_pela_descricao(texto):
    """O tipo é o que aparece primeiro ("gleba ... com duas casas" = Rural)."""
    t = sem_acento(texto)
    achados = [(m.start(), nome) for nome, padrao in TIPOS if (m := re.search(padrao, t))]
    return min(achados)[1] if achados else "Outro"


def tribunal_de_fora(sigla, uf):
    return bool(sigla) and sigla.upper() not in TRIBUNAIS_LOCAIS.get(uf, set())


def converter(item, cidades):
    """Transforma uma publicação do DJEN num registro de imóvel (ou None se não servir)."""
    texto = _limpa(item.get("texto"))
    t = sem_acento(texto)
    tipo_doc = sem_acento(item.get("tipoDocumento"))
    if "EDITAL" not in tipo_doc and not re.search(r"EDITAL DE (1\S* E 2\S* )?(LEIL|PRACA|HASTA)", t):
        return None
    if not _EDITAL_LEILAO.search(t):
        return None
    achou = achar_cidade(t, cidades)
    if not achou:
        return None
    cidade, uf, pos = achou
    descricao = descricao_bem(texto, t, pos)
    if not parece_imovel(descricao) and not parece_imovel(t[max(0, pos - 400): pos + 400]):
        return None

    sigla = (item.get("siglaTribunal") or "").upper()
    orgao = item.get("nomeOrgao") or ""
    processo = item.get("numeroprocessocommascara") or item.get("numero_processo") or ""
    d1, d2 = datas_leilao(t)
    aval, lance1, lance2 = valores(t)
    site = site_leiloeiro(texto)
    fora = tribunal_de_fora(sigla, uf)

    chave = re.sub(r"\D", "", processo) or str(item.get("id"))
    id_ = "djen-" + hashlib.md5(f"{chave}-{cidade}".encode()).hexdigest()[:12]
    titulo = (f"⭐ Processo de outro estado ({sigla}) · " if fora else f"Edital {sigla} · ") + orgao
    return imovel(
        id=id_, fonte=NOME,
        leiloeiro=site or "ver edital",
        titulo=titulo, cidade=cidade, uf=uf, tipo=tipo_pela_descricao(descricao),
        preco=lance1 or aval, avaliacao=aval, preco_2=lance2,
        data_leilao=d1, data_leilao_2=d2,
        modalidade=f"Leilão judicial · {sigla} · {orgao} · processo {processo}".strip(),
        link=f"https://{site}" if site else (item.get("link") or SITE),
        edital=item.get("link") or SITE,
        descricao=descricao,
        fora_do_estado=fora,
        publicado_em=item.get("data_disponibilizacao"),
    )


def _publicacoes(termo, dia):
    for pagina in range(1, MAX_PAGINAS + 1):
        r = baixar(API, pausa=0.5, params={
            "texto": termo, "dataDisponibilizacaoInicio": dia, "dataDisponibilizacaoFim": dia,
            "itensPorPagina": POR_PAGINA, "pagina": pagina,
        })
        itens = r.json().get("items") or []
        yield from itens
        if len(itens) < POR_PAGINA:
            break


def buscar(cidades):
    hoje = datetime.now(timezone(timedelta(hours=-3))).date()
    dias = [(hoje - timedelta(days=n)).isoformat() for n in range(DIAS_ATRAS + 1)]
    vistos, resultado = set(), {}
    for termo in TERMOS:
        for dia in dias:
            for item in _publicacoes(termo, dia):
                if item.get("id") in vistos:
                    continue
                vistos.add(item.get("id"))
                reg = converter(item, cidades)
                if reg and reg["id"] not in resultado:
                    resultado[reg["id"]] = reg
    print(f"       DJEN: {len(vistos)} publicações lidas, {len(resultado)} editais nas cidades")
    return list(resultado.values())
