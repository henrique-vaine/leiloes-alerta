"""Caixa Econômica Federal: planilha oficial publicada todo dia, por estado."""
import csv
import io

from ..util import baixar, imovel, sem_acento, valor

NOME = "Caixa"
SITE = "https://venda-imoveis.caixa.gov.br/sistema/busca-imovel.asp"
URL = "https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_{uf}.csv"


def buscar(cidades):
    resultado = []
    for uf in sorted({uf for _, uf in cidades}):
        r = baixar(URL.format(uf=uf), headers={"Referer": "https://venda-imoveis.caixa.gov.br/sistema/download-lista.asp"})
        texto = r.content.decode("latin-1")
        if "N° do imóvel" not in texto and "N° do im" not in texto:
            raise RuntimeError("a Caixa não devolveu a planilha (possível bloqueio de robôs)")
        linhas = texto.splitlines()
        inicio = next(i for i, l in enumerate(linhas) if "do im" in l and "UF" in l)
        leitor = csv.reader(io.StringIO("\n".join(linhas[inicio + 1:])), delimiter=";")
        alvo = {(sem_acento(c), uf2) for c, uf2 in cidades}
        nomes = {sem_acento(c): c for c, _ in cidades}
        for col in leitor:
            if len(col) < 12:
                continue
            numero, uf_l, cidade, bairro, endereco, preco, aval, desc, fin, descricao, modal, link = [c.strip() for c in col[:12]]
            if (sem_acento(cidade), uf_l) not in alvo:
                continue
            tipo_txt = descricao.split(",")[0].strip()
            resultado.append(imovel(
                id=f"caixa-{numero}", fonte=NOME, leiloeiro="Caixa Econômica Federal",
                titulo=f"{tipo_txt} - {bairro.title()}", cidade=nomes[sem_acento(cidade)], uf=uf_l,
                endereco=f"{endereco.title()}, {bairro.title()}", preco=valor(preco), avaliacao=valor(aval),
                desconto=valor(desc.replace(".", ",")) if desc else None,
                financiamento="Sim" if sem_acento(fin).startswith("SIM") else "Não",
                modalidade=modal, situacao="Disponível", link=link or None,
                edital=link or None, descricao=descricao,
            ))
    return resultado
