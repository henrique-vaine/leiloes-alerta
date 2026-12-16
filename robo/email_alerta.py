"""Monta e envia o e-mail diário (via Gmail, com 'senha de app')."""
import html
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

MAX_NO_EMAIL = 60


def brl(v):
    if v is None:
        return "—"
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def data(iso):
    if not iso:
        return "—"
    d, _, h = iso.partition("T")
    y, m, dd = d.split("-")
    return f"{dd}/{m}/{y}" + (f" {h}" if h and h != "00:00" else "")


def _cartao(it):
    e = html.escape
    foto = f'<img src="{e(it["foto"])}" width="140" style="border-radius:8px;display:block">' if it.get("foto") else ""
    desconto = f'<span style="background:#e6f4ea;color:#137333;padding:2px 8px;border-radius:10px;font-weight:bold">{it["desconto"]:.0f}% abaixo da avaliação</span>' if it.get("desconto") else ""
    fin = {"Sim": "✅ Aceita financiamento", "Não": "❌ Não aceita financiamento",
           "Parcelamento": "💳 Aceita parcelamento"}.get(it.get("financiamento"), "")
    edital = f' · <a href="{e(it["edital"])}">Edital / documentos</a>' if it.get("edital") and it.get("edital") != it.get("link") else ""
    return f"""
<tr><td style="padding:12px 0;border-bottom:1px solid #eee">
 <table cellpadding="0" cellspacing="0"><tr>
  <td valign="top" style="padding-right:12px">{foto}</td>
  <td valign="top" style="font-family:Arial,sans-serif;font-size:14px;color:#222">
   <div style="font-size:12px;color:#666">{e(it.get('cidade') or '')}-{e(it.get('uf') or '')} · {e(it.get('tipo') or '')} · {e(it.get('fonte') or '')}</div>
   <div style="font-size:16px;font-weight:bold;margin:4px 0">{e(it.get('titulo') or '')}</div>
   <div><b style="font-size:18px;color:#0b57d0">{brl(it.get('preco'))}</b>
        {'<span style="color:#888"> · avaliação ' + brl(it.get('avaliacao')) + '</span>' if it.get('avaliacao') else ''}</div>
   <div style="margin:4px 0">{desconto} {fin}</div>
   <div style="color:#555">Leilão: {data(it.get('data_leilao'))}{' · 2ª data: ' + data(it.get('data_leilao_2')) if it.get('data_leilao_2') else ''}</div>
   <div style="margin-top:6px"><a href="{e(it.get('link') or '#')}" style="color:#0b57d0;font-weight:bold">Ver no site do leiloeiro</a>{edital}</div>
  </td></tr></table>
</td></tr>"""


def montar(novos, ativos, status, cfg, agora):
    link_painel = (cfg.get("email") or {}).get("link_painel") or ""
    falhas = [s for s in status if not s["ok"]]
    aviso = ""
    if falhas:
        nomes = ", ".join(f'<a href="{html.escape(s.get("site") or "#")}">{html.escape(s["fonte"])}</a>' for s in falhas)
        aviso = f'<p style="background:#fff4e5;padding:10px;border-radius:8px">⚠️ Estes sites não deixam o robô entrar, então confira manualmente: <b>{nomes}</b>. Os outros sites foram verificados normalmente.</p>'
    botao = f'<p><a href="{html.escape(link_painel)}" style="background:#0b57d0;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:bold">Abrir o painel completo</a></p>' if link_painel else ""
    if link_painel and not (cfg.get("fontes") or {}).get("djen"):
        botao += ('<p style="font-size:13px;color:#555">⭐ Ao abrir, o painel também procura editais de leilão no '
                  "<b>Diário da Justiça de todo o Brasil</b>, inclusive de processos de outros estados.</p>")
    if novos:
        intro = f"<p>Encontrei <b>{len(novos)} imóve{'is' if len(novos) > 1 else 'l'} novo{'s' if len(novos) > 1 else ''}</b> em leilão hoje. No total, há {len(ativos)} imóveis ativos no painel.</p>"
    else:
        intro = f"<p>Nenhum imóvel novo hoje. Há {len(ativos)} imóveis ativos no painel.</p>"
    novos = sorted(novos, key=lambda x: not x.get("fora_do_estado"))  # outros estados primeiro
    fora = sum(1 for it in novos if it.get("fora_do_estado"))
    if fora:
        intro += (f'<p style="background:#fef7e0;padding:10px;border-radius:8px">⭐ <b>{fora} deles vêm de processos de outros estados</b> '
                  "(achados no Diário da Justiça). São os leilões que quase ninguém daqui vê. Estão no topo da lista.</p>")
    lista = "".join(_cartao(it) for it in novos[:MAX_NO_EMAIL])
    resto = f"<p>… e mais {len(novos) - MAX_NO_EMAIL}. Veja todos no painel.</p>" if len(novos) > MAX_NO_EMAIL else ""
    corpo = f"""<html><body style="font-family:Arial,sans-serif;max-width:680px;margin:auto;color:#222">
<h2 style="color:#0b57d0">🏠 Alerta de leilões · {agora.strftime('%d/%m/%Y')}</h2>
{intro}{aviso}{botao}
<table width="100%" cellpadding="0" cellspacing="0">{lista}</table>{resto}
<p style="font-size:12px;color:#888;margin-top:24px">Cidades: {html.escape(', '.join(f'{c}-{u}' for c, u in cfg['_cidades']))}.
Dados copiados dos sites oficiais dos leiloeiros. Confira sempre o edital antes de dar lance.</p>
</body></html>"""
    assunto = f"🏠 {len(novos)} imóve{'is' if len(novos) != 1 else 'l'} novo{'s' if len(novos) != 1 else ''} em leilão · {agora.strftime('%d/%m')}" if novos else f"Leilões: nada novo hoje · {agora.strftime('%d/%m')}"
    return assunto, corpo


def enviar(novos, ativos, status, cfg, agora):
    enviar_sempre = (cfg.get("email") or {}).get("enviar_mesmo_sem_novidades")
    falhou_tudo = status and not any(s["ok"] for s in status)
    teste = os.environ.get("EMAIL_TESTE") == "true"
    if teste and not novos:
        novos = ativos  # no teste, mostra o que está no painel
    if not novos and not enviar_sempre and not falhou_tudo:
        print("Sem novidades: e-mail não enviado.")
        return
    remetente = os.environ.get("EMAIL_REMETENTE")
    senha = os.environ.get("EMAIL_SENHA_APP")
    destino = os.environ.get("EMAIL_DESTINO") or remetente
    assunto, corpo = montar(novos, ativos, status, cfg, agora)
    if teste:
        assunto = "[TESTE] " + assunto
        corpo = corpo.replace("<h2", '<p style="background:#e8f0fe;padding:10px;border-radius:8px">Este é um e-mail de teste: a lista abaixo é tudo o que está no painel agora, não só as novidades.</p><h2', 1)
    if not remetente or not senha:
        print("E-mail não configurado (faltam EMAIL_REMETENTE / EMAIL_SENHA_APP). Prévia salva em previa_email.html")
        open("previa_email.html", "w", encoding="utf-8").write(corpo)
        return
    msg = MIMEMultipart("alternative")
    msg["Subject"] = assunto
    msg["From"] = f"Alerta de Leilões <{remetente}>"
    msg["To"] = destino
    msg.attach(MIMEText(corpo, "html", "utf-8"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
        s.login(remetente, senha.replace(" ", ""))
        s.sendmail(remetente, [d.strip() for d in destino.split(",")], msg.as_string())
    print(f"E-mail enviado para {destino}.")
