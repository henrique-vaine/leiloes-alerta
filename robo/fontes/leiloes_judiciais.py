"""leiloesjudiciais.com.br: vitrine oficial de vários leiloeiros, com consulta pública (sem cadastro)."""
import json
import re

from ..util import baixar, imovel, sem_acento, valor, data_br

NOME = "Leilões Judiciais"
SITE = "https://www.leiloesjudiciais.com.br/imoveis"
API = "https://www.leiloesjudiciais.com.br/api/mcp/messages"


def _consulta(cidade, uf):
    corpo = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "search_leiloes", "arguments": {"query": cidade, "estado": uf, "categoria": "imoveis"}}}
    r = baixar(API, metodo="POST", json=corpo)
    return json.loads(r.json()["result"]["content"][0]["text"]).get("results", [])


def _iso(dt):
    if not dt:
        return None
    m = re.match(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})", dt)
    return f"{m.group(1)}T{m.group(2)}" if m else data_br(dt)


def buscar(cidades):
    resultado = []
    for cidade, uf in cidades:
        for x in _consulta(cidade, uf):
            if sem_acento(x.get("nm_cidade")) != sem_acento(cidade):
                continue
            preco = valor(x.get("vl_lanceinicial"))
            ref = valor(x.get("vl_lanceminimo"))
            aval = ref if ref and preco and ref > preco else None
            anexos = x.get("anexos") or []
            edital = next((a.get("nm_path_completo") for a in anexos if "EDITAL" in sem_acento(a.get("nm"))), None)
            if not edital and anexos:
                edital = anexos[0].get("nm_path_completo")
            fotos = x.get("fotos") or []
            foto = fotos[0].get("nm_path_completo") if fotos else None
            parcelas = x.get("nu_parcelas") or 0
            pagamento = None
            if parcelas:
                pagamento = f"Parcelável: {x.get('vl_percentualentrada') or 25}% de entrada + até {parcelas}x"
            descricao = re.sub(r"<[^>]+>", " ", x.get("nm_descricao") or "")
            resultado.append(imovel(
                id=f"lj-{x.get('lote_id')}", fonte=NOME,
                leiloeiro=f"{x.get('nm_leiloeiro') or ''} ({x.get('nm_url_leiloeiro') or ''})".strip(),
                titulo=x.get("nm_titulo_lote"), cidade=cidade, uf=uf, preco=preco, avaliacao=aval,
                tipo=None, pagamento=pagamento,
                financiamento="Parcelamento" if parcelas else "Não informado",
                data_leilao=_iso(x.get("dt_fechamento")), preco_2=valor(x.get("vl_lanceinicialsegundoleilao")),
                modalidade=x.get("nm_titulo_leilao"), situacao=x.get("nm_statuslote"),
                link=f"https://www.leiloesjudiciais.com.br/lote/{x.get('leilao_id')}/{x.get('lote_id')}",
                edital=edital, foto=foto, descricao=descricao,
            ))
    return resultado
