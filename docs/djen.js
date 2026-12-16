// Busca no Diário de Justiça Eletrônico Nacional (DJEN), feita pelo SEU navegador.
// O DJEN não aceita acessos dos computadores do GitHub, mas aceita do navegador de quem
// abre o painel. Por isso esta parte roda aqui, quando você abre a página.
// É a mesma lógica do arquivo robo/fontes/djen.py.
(function () {
  const API = "https://comunicaapi.pje.jus.br/api/v1/comunicacao";
  const NOME = "Diário da Justiça (DJEN)";
  const TERMOS = ["leiloeiro oficial", "leiloeira oficial", "leilão eletrônico"];
  const DIAS_PADRAO = 7, POR_PAGINA = 100, MAX_PAGINAS = 15, PARALELO = 4;
  const LOCAIS = { MG: ["TJMG", "TJMMG", "TRT3", "TRF6", "TRF1"], GO: ["TJGO", "TRT18", "TRF1"] };
  const MESES = { JANEIRO: 1, FEVEREIRO: 2, MARCO: 3, ABRIL: 4, MAIO: 5, JUNHO: 6, JULHO: 7, AGOSTO: 8, SETEMBRO: 9, OUTUBRO: 10, NOVEMBRO: 11, DEZEMBRO: 12 };
  const SA = s => String(s ?? "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toUpperCase();
  const reEsc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  const EDITAL_LEILAO = /EDITAL DE (1\S* E 2\S* )?(LEIL|PRACA|HASTA|ALIENACAO)|LEILAO (JUDICIAL|ELETRONICO|PUBLICO)|HASTA PUBLICA|PRIMEIRO LEILAO|1\S? LEILAO/;
  const PERTO_IMOVEL = /IMOVE(L|IS)|MATRICULA|TERRENO|\bLOTE\b|GLEBA|FAZENDA|CHACARA|\bSITIO|\bCASA\b|APARTAMENTO|SITUAD|LOCALIZAD|HECTARE|AREA DE|\bCRI\b|REGISTRO DE IMOVEIS/;
  const IMOVEL = /IMOVEL|APART|APTO|CASA|TERRENO|LOTE URBANO|LOTE DE TERRENO|GLEBA|FAZENDA|SITIO|CHACARA|MATRICULA|SALA COMERCIAL|LOJA|GALPAO|PREDIO|EDIFICACAO|SOBRADO|BARRACAO|HECTARE/;
  const NAO_IMOVEL = /VEICULO|MOTOCICLETA|\bMOTO\b|AUTOMOVEL|CAMINHAO|PLACA [A-Z]{3}|CHASSI|RENAVAM/;
  const TIPOS = [["Apartamento", /APART|APTO|\bAP\b|COBERTURA|FLAT|KITNET|LOFT/], ["Casa", /\bCASA|SOBRADO|RESIDENCIA/],
    ["Rural", /RURAL|FAZENDA|SITIO|CHACARA|GLEBA|HECTARE|\bHA\b|ALQUEIRE/],
    ["Comercial", /COMERCIAL|LOJA|SALA|GALPAO|PREDIO|EDIFICACAO|BARRACAO|ARMAZEM|INDUSTRIAL/], ["Terreno", /TERRENO|\bLOTE\b|AREA DE TERRA/]];

  const pareceImovel = t => !(NAO_IMOVEL.test(t) && !/MATRICULA/.test(t)) && IMOVEL.test(t);
  // o tipo é o que aparece PRIMEIRO na descrição ("gleba ... com duas casas" = Rural)
  const tipo = t => { let melhor = ["Outro", Infinity]; for (const [nome, r] of TIPOS) { const m = r.exec(t); if (m && m.index < melhor[1]) melhor = [nome, m.index]; } return melhor[0]; };
  const valor = s => s ? parseFloat(s.replace(/\./g, "").replace(",", ".")) : null;

  function limpa(html) {
    const d = document.createElement("div");
    d.innerHTML = String(html || "").replace(/<br\s*\/?>|<\/p>|<\/div>|<\/li>/gi, "\n");
    return d.textContent.replace(/[ \t\r\f\v]+/g, " ");
  }

  function achaCidade(t, cidades) {
    for (const [cidade, uf] of cidades) {
      const c = reEsc(SA(cidade)).replace(/ /g, "\\s+");
      const re = new RegExp(`(MUNICIPIO|COMARCA|CIDADE|DISTRITO) DE ${c}\\b(?!\\s*[\\-/–]\\s*(?!${uf})[A-Z]{2}\\b)|\\b${c}\\s*[\\-/–,]\\s*${uf}\\b|\\b${c}\\s*\\(\\s*${uf}\\s*\\)`, "g");
      let m;
      while ((m = re.exec(t))) {
        if (PERTO_IMOVEL.test(t.slice(Math.max(0, m.index - 350), m.index + m[0].length + 350))) return [cidade, uf, m.index];
      }
    }
    return null;
  }

  function dataDe(trecho) {
    const m = /(\d{1,2})\/(\d{1,2})\/(\d{4})/.exec(trecho), m2 = /(\d{1,2})\s*(?:º|°|O)?\s*DE\s+([A-Z]+)\s+DE\s+(\d{4})/.exec(trecho);
    let d, mes, a, fim;
    if (m && (!m2 || m.index <= m2.index)) { d = +m[1]; mes = +m[2]; a = +m[3]; fim = m.index + m[0].length; }
    else if (m2 && MESES[m2[2]]) { d = +m2[1]; mes = MESES[m2[2]]; a = +m2[3]; fim = m2.index + m2[0].length; }
    else return null;
    if (mes < 1 || mes > 12 || d < 1 || d > 31) return null;
    let hh = 0, mm = 0;
    const h = /(\d{1,2})\s*(?:H|:)\s*(\d{2})?/.exec(trecho.slice(fim, fim + 60));
    if (h && +h[1] < 24) { hh = +h[1]; mm = +(h[2] || 0); }
    const p = n => String(n).padStart(2, "0");
    return `${a}-${p(mes)}-${p(d)}T${p(hh)}:${p(mm)}`;
  }

  function datas(t) {
    const r1 = "(PRIMEIR[OA]|\\b1\\s*[ºª°OA]?)\\s*(LEILAO|PRACA|HASTA)", r2 = "(SEGUND[OA]|\\b2\\s*[ºª°OA]?)\\s*(LEILAO|PRACA|HASTA)";
    const qualquer = new RegExp(r1 + "|" + r2);
    const procura = rot => {
      const re = new RegExp(rot, "g"); let m;
      while ((m = re.exec(t))) {
        let tr = t.slice(m.index + m[0].length, m.index + m[0].length + 160);
        const o = qualquer.exec(tr); if (o) tr = tr.slice(0, o.index);
        const d = dataDe(tr); if (d) return d;
      }
      return null;
    };
    return [procura(r1), procura(r2)];
  }

  function valores(t) {
    const prim = rot => { const m = new RegExp(rot + "[^R]{0,80}R\\$\\s*(?:R\\$\\s*)?([\\d.]+,\\d{2})").exec(t); return m ? valor(m[m.length - 1]) : null; };
    const aval = prim("(AVALIAD[OA] EM|AVALIACAO|VALOR DA AVALIACAO)");
    let l2 = prim("(LANCE MINIMO (NO |DO |PARA O )?(2|SEGUNDO)\\S*\\s*(LEILAO|PRACA)|(2|SEGUND)\\S*\\s*(LEILAO|PRACA)[^R]{0,60}MINIMO)");
    const l1 = prim("(LANCE MINIMO (NO |DO |PARA O )?(1|PRIMEIRO)\\S*\\s*(LEILAO|PRACA)|LANCE INICIAL)");
    if (!l2 && aval) { const p = /(NAO INFERIOR A|MINIMO DE|INFERIOR A)\s*(\d{2})\s*%/.exec(t); if (p) l2 = Math.round(aval * +p[2]) / 100; }
    return [aval, l1, l2];
  }

  function site(texto) {
    const re = /(?:https?:\/\/)?(?:www\.)?([a-z0-9\-]+(?:\.[a-z0-9\-]+)*\.(?:com|net|org|leilao)(?:\.br)?)/gi; let m;
    while ((m = re.exec(texto))) { const s = m[1].toLowerCase(); if (/leil|lance|hasta|praca/.test(s) && !s.endsWith("jus.br")) return s; }
    return null;
  }

  function converter(item, cidades) {
    const texto = limpa(item.texto), t = SA(texto);
    if (!SA(item.tipoDocumento).includes("EDITAL") && !/EDITAL DE (1\S* E 2\S* )?(LEIL|PRACA|HASTA)/.test(t)) return null;
    if (!EDITAL_LEILAO.test(t)) return null;
    const achou = achaCidade(t, cidades); if (!achou) return null;
    const [cidade, uf, pos] = achou;
    const md = /DESCRICAO DO\(?S?\)? BE(M|NS)|BEM\(?NS\)? PENHORADO|DO\(?S\)? BE(M|NS)\s*:|LOTE\s*0?1\s*[:\-]/.exec(t);
    const ini = md && Math.abs(md.index - pos) < 2500 ? md.index : Math.max(0, pos - 250);
    const descricao = texto.slice(ini, ini + 700).replace(/\s+/g, " ").trim();
    if (!pareceImovel(SA(descricao)) && !pareceImovel(t.slice(Math.max(0, pos - 400), pos + 400))) return null;
    const sigla = String(item.siglaTribunal || "").toUpperCase(), orgao = item.nomeOrgao || "";
    const processo = item.numeroprocessocommascara || item.numero_processo || "";
    const [d1, d2] = datas(t), [aval, l1, l2] = valores(t), s = site(texto);
    const fora = !!sigla && !(LOCAIS[uf] || []).includes(sigla);
    const preco = l1 || aval;
    return {
      id: "djen-" + ((processo.replace(/\D/g, "") || item.id) + "-" + SA(cidade).replace(/\W/g, "")),
      fonte: NOME, leiloeiro: s || "ver edital", cidade, uf, tipo: tipo(SA(descricao)),
      titulo: (fora ? `⭐ Processo de outro estado (${sigla}) · ` : `Edital ${sigla} · `) + orgao,
      preco, avaliacao: aval, preco_2: l2, data_leilao: d1, data_leilao_2: d2,
      desconto: preco && aval && aval > preco ? Math.round((1 - preco / aval) * 1000) / 10 : null,
      financiamento: "Não informado",
      modalidade: `Leilão judicial · ${sigla} · ${orgao} · processo ${processo}`,
      link: s ? "https://" + s : (item.link || "https://comunica.pje.jus.br/"),
      edital: item.link || "https://comunica.pje.jus.br/",
      descricao, fora_do_estado: fora, publicado_em: item.data_disponibilizacao,
    };
  }

  async function pagina(termo, dia, n) {
    const q = new URLSearchParams({ texto: termo, dataDisponibilizacaoInicio: dia, dataDisponibilizacaoFim: dia, itensPorPagina: POR_PAGINA, pagina: n });
    for (let tentativa = 0; tentativa < 3; tentativa++) {
      try { const r = await fetch(`${API}?${q}`); if (r.ok) return (await r.json()).items || []; } catch (e) { /* tenta de novo */ }
      await new Promise(ok => setTimeout(ok, 2000 * (tentativa + 1)));
    }
    throw new Error("o Diário da Justiça não respondeu");
  }

  async function lerDia(termo, dia) {
    const todos = [];
    for (let n = 1; n <= MAX_PAGINAS; n++) { const it = await pagina(termo, dia, n); todos.push(...it); if (it.length < POR_PAGINA) break; }
    return todos;
  }

  const hojeBR = () => new Date(Date.now() - 3 * 3600e3).toISOString().slice(0, 10);
  const menosDias = (iso, n) => { const d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() - n); return d.toISOString().slice(0, 10); };

  // Busca os dias que ainda não foram lidos neste navegador. Os resultados ficam guardados,
  // então nas próximas visitas só os dias novos são lidos (bem mais rápido).
  window.buscarDJEN = async function (cidades, dias, progresso) {
    const guard = JSON.parse(localStorage.getItem("djen") || '{"itens":{},"dias":[]}');
    const hoje = hojeBR(), lidos = new Set(guard.dias);
    const tarefas = [];
    for (let n = 0; n <= (dias || DIAS_PADRAO); n++) {
      const dia = menosDias(hoje, n);
      if (n <= 1 || !lidos.has(dia)) TERMOS.forEach(t => tarefas.push([t, dia]));  // hoje e ontem sempre relê
    }
    let feitas = 0, lidas = 0, erros = 0;
    const vistos = new Set(), okPorDia = {};
    const fila = tarefas.slice();
    async function trabalhador() {
      while (fila.length) {
        const [termo, dia] = fila.shift();
        try {
          for (const item of await lerDia(termo, dia)) {
            if (vistos.has(item.id)) continue; vistos.add(item.id); lidas++;
            const reg = converter(item, cidades);
            if (reg && !guard.itens[reg.id]) guard.itens[reg.id] = Object.assign(reg, { primeira_vez: hoje });
          }
          okPorDia[dia] = (okPorDia[dia] || 0) + 1;
        } catch (e) { erros++; }
        feitas++; progresso && progresso(feitas, tarefas.length, lidas);
      }
    }
    await Promise.all(Array.from({ length: PARALELO }, trabalhador));
    Object.entries(okPorDia).forEach(([dia, n]) => { if (n === TERMOS.length && dia < menosDias(hoje, 1)) lidos.add(dia); });
    // tira editais cujo leilão já passou e os sem data com mais de 60 dias
    const agora = new Date(Date.now() - 3 * 3600e3).toISOString().slice(0, 16), limite = menosDias(hoje, 60);
    for (const [id, it] of Object.entries(guard.itens)) {
      const ds = [it.data_leilao, it.data_leilao_2].filter(Boolean);
      if ((ds.length && ds.sort().pop() < agora) || (!ds.length && it.primeira_vez < limite)) delete guard.itens[id];
    }
    guard.dias = [...lidos].filter(d => d >= menosDias(hoje, 90)).sort();
    guard.atualizado = new Date().toLocaleString("pt-BR");
    localStorage.setItem("djen", JSON.stringify(guard));
    return { itens: Object.values(guard.itens), lidas, erros, tarefas: tarefas.length };
  };
  window.converterDJEN = converter;  // usado nos testes
})();
