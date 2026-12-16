"""Robô principal: busca em todas as fontes, aplica os filtros, guarda o histórico,
gera os dados do painel e envia o e-mail com as novidades.

Para rodar no computador (opcional):  python -m robo.principal
"""
import importlib
import json
import os
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from .util import sem_acento
from . import email_alerta

RAIZ = Path(__file__).resolve().parent.parent
HISTORICO = RAIZ / "dados" / "historico.json"
PAINEL = RAIZ / "docs" / "dados.json"
FUSO = timezone(timedelta(hours=-3))  # horário de Brasília

FONTES = {
    "caixa": "caixa",
    "leiloes_judiciais": "leiloes_judiciais",
    "leiloes_uberlandia": "leiloes_uberlandia",
    "brasil_cassiano": "brasil_cassiano",
    "frazao": "frazao",
    "mega_leiloes": "mega_leiloes",
    "djen": "djen",
}
DIAS_SEM_DATA = 60  # editais sem data de leilão somem do painel depois de 60 dias
SITUACOES_FORA = ("ENCERRADO", "SUSPENSO", "CANCELADO", "ARREMATADO", "VENDIDO", "RETIRADO")


def ler_config():
    cfg = yaml.safe_load((RAIZ / "config.yml").read_text(encoding="utf-8")) or {}
    cidades = []
    for c in cfg.get("cidades") or []:
        nome, _, uf = str(c).rpartition("-")
        cidades.append((nome.strip(), uf.strip().upper()))
    cfg["_cidades"] = cidades
    return cfg


def passa_filtros(item, f, agora):
    f = f or {}
    if item.get("situacao") and any(s in sem_acento(item["situacao"]) for s in SITUACOES_FORA):
        return False
    datas = [d for d in (item.get("data_leilao"), item.get("data_leilao_2")) if d]
    if datas and max(datas) < agora.strftime("%Y-%m-%dT%H:%M"):
        return False  # leilão já passou
    if f.get("preco_maximo") and item.get("preco") and item["preco"] > float(f["preco_maximo"]):
        return False
    if f.get("desconto_minimo") and (item.get("desconto") or 0) < float(f["desconto_minimo"]):
        return False
    if f.get("somente_com_financiamento") and item.get("financiamento") != "Sim":
        return False
    tipos = [sem_acento(t) for t in (f.get("tipos") or [])]
    if tipos and sem_acento(item.get("tipo")) not in tipos:
        return False
    texto = sem_acento(f"{item.get('titulo')} {item.get('descricao')}")
    if any(sem_acento(p) in texto for p in (f.get("palavras_excluir") or [])):
        return False
    return True


def main():
    cfg = ler_config()
    agora = datetime.now(FUSO)
    hoje = agora.strftime("%Y-%m-%d")
    historico = json.loads(HISTORICO.read_text(encoding="utf-8")) if HISTORICO.exists() else {}

    encontrados, status = {}, []
    for chave, modulo in FONTES.items():
        if not (cfg.get("fontes") or {}).get(chave, True):
            continue
        mod = importlib.import_module(f"robo.fontes.{modulo}")
        try:
            itens = mod.buscar(cfg["_cidades"])
            for it in itens:
                encontrados[it["id"]] = it
            status.append({"fonte": mod.NOME, "site": mod.SITE, "ok": True, "qtd": len(itens)})
            print(f"[OK]   {mod.NOME}: {len(itens)} imóveis")
        except Exception as e:  # uma fonte com problema não derruba as outras
            status.append({"fonte": mod.NOME, "site": mod.SITE, "ok": False, "erro": str(e)[:200]})
            print(f"[ERRO] {mod.NOME}: {e}")
            traceback.print_exc()

    fontes_ok = {s["fonte"] for s in status if s["ok"]}
    # Fontes como o Diário da Justiça só mostram o que foi publicado nos últimos dias.
    # Nelas, o imóvel continua no painel até a data do leilão passar.
    fontes_por_data = {importlib.import_module(f"robo.fontes.{m}").NOME for m in FONTES.values()
                       if getattr(importlib.import_module(f"robo.fontes.{m}"), "MANTER_ATE_O_LEILAO", False)}
    limite_sem_data = (agora - timedelta(days=DIAS_SEM_DATA)).strftime("%Y-%m-%d")
    novos = []
    for id_, it in encontrados.items():
        antigo = historico.get(id_)
        it["primeira_vez"] = antigo["primeira_vez"] if antigo else hoje
        it["ultima_vez"] = hoje
        it["ativo"] = True
        if antigo and antigo.get("preco") and it.get("preco") and it["preco"] < antigo["preco"]:
            it["preco_anterior"] = antigo["preco"]
        historico[id_] = it
        if not antigo:
            novos.append(it)
    for id_, it in historico.items():
        if id_ in encontrados:
            continue
        if it.get("fonte") in fontes_por_data:
            sem_data = not (it.get("data_leilao") or it.get("data_leilao_2"))
            if sem_data and (it.get("primeira_vez") or "") < limite_sem_data:
                it["ativo"] = False
        elif it.get("fonte") in fontes_ok:
            it["ativo"] = False  # sumiu do site do leiloeiro

    filtros = cfg.get("filtros") or {}
    ativos = [it for it in historico.values() if it.get("ativo") and passa_filtros(it, filtros, agora)]
    novos = [it for it in novos if passa_filtros(it, filtros, agora)]
    ativos.sort(key=lambda x: (x.get("primeira_vez") or "", x.get("data_leilao") or ""), reverse=True)

    HISTORICO.parent.mkdir(parents=True, exist_ok=True)
    HISTORICO.write_text(json.dumps(historico, ensure_ascii=False, indent=1), encoding="utf-8")
    PAINEL.write_text(json.dumps({
        "atualizado_em": agora.strftime("%d/%m/%Y às %H:%M"),
        "hoje": hoje,
        "cidades": [f"{c}-{u}" for c, u in cfg["_cidades"]],
        "fontes": status,
        "imoveis": ativos,
    }, ensure_ascii=False), encoding="utf-8")
    print(f"\nTotal no painel: {len(ativos)} | Novos hoje: {len(novos)}")

    if "--sem-email" not in sys.argv:
        email_alerta.enviar(novos, ativos, status, cfg, agora)


if __name__ == "__main__":
    main()
