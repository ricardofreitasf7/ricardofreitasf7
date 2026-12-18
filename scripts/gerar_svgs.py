#!/usr/bin/env python3
"""Gera os SVGs e o README do perfil a partir de data/perfil.json.

Tema: painel de observabilidade (estilo NOC/Grafana). Cada projeto é um
"serviço" com status. Só usa a biblioteca padrão do Python.

Uso:
    python scripts/gerar_svgs.py            # só com o perfil.json
    python scripts/gerar_svgs.py --github   # consulta a API pública do GitHub:
                                            # marca projetos publicados como "no ar"
                                            # e monta o painel de atividade
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data" / "perfil.json"
SAIDA = RAIZ / "profile"
W = 880

C = {
    "fundo": "#0a0d13", "fundo2": "#101623", "painel": "#121826", "painel2": "#0e131e",
    "borda": "#243042", "texto": "#e6e9ef", "suave": "#8f9bb0", "apagado": "#566174",
    "verde": "#3fe08a", "azul": "#4aa8ff", "amarelo": "#fbbf24", "violeta": "#a78bfa",
    "rosa": "#f472b6", "ciano": "#22d3ee", "cinza": "#5a6170",
}
MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SANS = "Inter, 'Segoe UI', Helvetica, Arial, sans-serif"
STATUS = {"no_ar": ("NO AR", "verde"), "construcao": ("EM CONSTRUÇÃO", "amarelo"), "planejado": ("PLANEJADO", "cinza")}
COR_PROJETO = {"radar": "ciano", "conhecimento": "verde", "comercial": "violeta", "noc": "azul"}


def e(t) -> str:
    return escape(str(t), {'"': "&quot;"})


def svg(w, h, corpo, titulo, defs=""):
    estilo = (
        "<style>.mono{font-family:" + MONO + "}.sans{font-family:" + SANS + "}"
        "@keyframes pisca{0%,49%{opacity:1}50%,100%{opacity:0}}.cursor{animation:pisca 1s infinite}"
        "@keyframes pulso{0%,100%{opacity:1}50%{opacity:.3}}.pulso{animation:pulso 2s infinite}"
        "@keyframes sobe{from{transform:scaleY(0)}to{transform:scaleY(1)}}"
        ".barra{transform-box:fill-box;transform-origin:bottom;animation:sobe .9s ease-out both}"
        "@keyframes entra{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}"
        ".entra{animation:entra .6s ease-out both}</style>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{e(titulo)}"><title>{e(titulo)}</title><defs>{defs}</defs>{estilo}\n{corpo}\n</svg>\n'
    )


def grade(id_, passo=22, cor="#1a2333"):
    return (f'<pattern id="{id_}" width="{passo}" height="{passo}" patternUnits="userSpaceOnUse">'
            f'<path d="M {passo} 0 L 0 0 0 {passo}" fill="none" stroke="{cor}" stroke-width="1"/></pattern>')


def gradiente(id_, c1, c2, x2="1", y2="1"):
    return (f'<linearGradient id="{id_}" x1="0" y1="0" x2="{x2}" y2="{y2}">'
            f'<stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>')


def brilho(id_, cor):
    return (f'<radialGradient id="{id_}" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="{cor}" stop-opacity=".35"/>'
            f'<stop offset="1" stop-color="{cor}" stop-opacity="0"/></radialGradient>')


def texto(x, y, t, tam=13, cor="texto", cls="sans", peso=400, ancora="start", extra=""):
    return (f'<text x="{x}" y="{y}" class="{cls}" font-size="{tam}" font-weight="{peso}" '
            f'fill="{C.get(cor, cor)}" text-anchor="{ancora}" {extra}>{e(t)}</text>')


# ---------------------------------------------------------------- GitHub
def api(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def consultar_github(perfil):
    u = perfil["usuario"]
    for p in perfil["projetos"]:
        try:
            info = api(f"https://api.github.com/repos/{u}/{p['repo']}")
            if not info.get("private") and not info.get("archived"):
                p["status"] = "no_ar"
        except urllib.error.HTTPError as err:
            if err.code != 404:
                print(f"aviso: {p['repo']}: HTTP {err.code}")
        except urllib.error.URLError as err:
            print(f"aviso: {p['repo']}: {err.reason}")
    atividade = {"repos": 0, "commits_90d": 0, "semanas": [0] * 12, "linguagens": Counter()}
    try:
        repos = api(f"https://api.github.com/users/{u}/repos?per_page=100&type=owner")
        publicos = [r for r in repos if not r.get("fork")]
        atividade["repos"] = len(publicos)
        for r in publicos:
            if r.get("language"):
                atividade["linguagens"][r["language"]] += 1
        hoje = date.today()
        for pagina in (1, 2, 3):
            eventos = api(f"https://api.github.com/users/{u}/events/public?per_page=100&page={pagina}")
            if not eventos:
                break
            for ev in eventos:
                if ev.get("type") != "PushEvent":
                    continue
                n = ev.get("payload", {}).get("size") or len(ev.get("payload", {}).get("commits", [])) or 1
                d = datetime.fromisoformat(ev["created_at"].replace("Z", "+00:00")).date()
                semanas_atras = (hoje - d).days // 7
                if semanas_atras < 12:
                    atividade["semanas"][11 - semanas_atras] += n
                if (hoje - d).days <= 90:
                    atividade["commits_90d"] += n
    except (urllib.error.HTTPError, urllib.error.URLError) as err:
        print(f"aviso: atividade: {err}")
    perfil["_atividade"] = atividade


def contar(perfil, status):
    return sum(1 for p in perfil["projetos"] if p["status"] == status)


# ---------------------------------------------------------------- cabeçalho
def gerar_cabecalho(perfil):
    h = 330
    defs = (gradiente("gFundo", C["fundo"], C["fundo2"]) + grade("gGrade") + brilho("gBrilho", C["verde"])
            + brilho("gBrilho2", C["azul"]) + gradiente("gNome", "#ffffff", "#b8f5d2", "1", "0"))
    p = [
        f'<rect width="{W}" height="{h}" rx="16" fill="url(#gFundo)"/>',
        f'<rect width="{W}" height="{h}" rx="16" fill="url(#gGrade)" opacity=".55"/>',
        f'<circle cx="150" cy="90" r="220" fill="url(#gBrilho)"/>',
        f'<circle cx="760" cy="300" r="200" fill="url(#gBrilho2)"/>',
        f'<rect x=".5" y=".5" width="{W-1}" height="{h-1}" rx="16" fill="none" stroke="{C["borda"]}"/>',
        # barra do painel
        f'<circle cx="24" cy="24" r="5" fill="#ff5f57"/><circle cx="42" cy="24" r="5" fill="#febc2e"/><circle cx="60" cy="24" r="5" fill="#28c840"/>',
        texto(80, 28, f'grafana://{perfil["usuario"]}/visao-geral', 11, "apagado", "mono"),
        f'<circle class="pulso" cx="{W-140}" cy="24" r="4" fill="{C["verde"]}"/>',
        texto(W - 24, 28, "ONLINE · BRASIL", 11, "verde", "mono", 600, "end"),
        # nome
        texto(36, 112, perfil["nome"], 54, "url(#gNome)", "sans", 800, extra='letter-spacing="-1.5"'),
        texto(38, 146, perfil["titulo"].upper(), 14, "verde", "mono", 600, extra='letter-spacing="2"'),
        texto(38, 172, perfil["subtitulo"], 14, "suave", "sans"),
        texto(38, 206, perfil["digitando"], 14, "texto", "mono"),
        f'<rect class="cursor" x="{38 + 8.45 * len(perfil["digitando"]) + 4}" y="194" width="9" height="16" fill="{C["verde"]}"/>',
    ]
    # cartão de código à direita
    x0, y0, cw, ch = 530, 60, 326, 160
    p += [f'<rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" rx="12" fill="{C["painel2"]}" fill-opacity=".92" stroke="{C["borda"]}"/>',
          texto(x0 + 16, y0 + 24, "perfil.json", 11, "apagado", "mono"),
          texto(x0 + 16, y0 + 50, "{", 13, "suave", "mono")]
    for i, (k, v) in enumerate(perfil["status_json"]):
        y = y0 + 72 + i * 20
        p.append(f'<text x="{x0 + 30}" y="{y}" class="mono" font-size="12.5">'
                 f'<tspan fill="{C["azul"]}">"{e(k)}"</tspan><tspan fill="{C["suave"]}">: </tspan>'
                 f'<tspan fill="{C["amarelo"] if v.startswith("[") else C["verde"]}">{e(v)}</tspan></text>')
    p.append(texto(x0 + 16, y0 + 72 + len(perfil["status_json"]) * 20, "}", 13, "suave", "mono"))
    # indicadores
    inds = []
    for ind in perfil["indicadores"]:
        v = ind["valor"]
        v = str(contar(perfil, "no_ar")) if v == "auto:no_ar" else str(contar(perfil, "construcao")) if v == "auto:construcao" else v
        inds.append((ind["rotulo"], v, ind["cor"]))
    n, m, gap = len(inds), 36, 14
    iw = (W - 2 * m - gap * (n - 1)) / n
    for i, (rot, v, cor) in enumerate(inds):
        x = m + i * (iw + gap)
        tam = 30 if len(v) <= 4 else 21
        p += [f'<g class="entra" style="animation-delay:{0.1 * i:.1f}s">',
              f'<rect x="{x}" y="238" width="{iw}" height="70" rx="10" fill="{C["painel"]}" fill-opacity=".9" stroke="{C["borda"]}"/>',
              f'<rect x="{x}" y="238" width="3" height="70" rx="1.5" fill="{C[cor]}"/>',
              texto(x + 16, 258, rot, 10.5, "suave", "mono", 600, extra='letter-spacing="1"'),
              texto(x + 16, 294 if tam == 30 else 290, v, tam, cor, "sans", 800),
              "</g>"]
    return svg(W, h, "\n".join(p), f'{perfil["nome"]}: {perfil["titulo"]}', defs)


# ---------------------------------------------------------------- títulos de seção
def gerar_titulo(numero, comando, rotulo, cor="verde"):
    h = 46
    defs = gradiente("gT", C["painel"], C["fundo"], "1", "0")
    p = [f'<rect width="{W}" height="{h}" rx="10" fill="url(#gT)" stroke="{C["borda"]}"/>',
         f'<rect x="0" y="0" width="4" height="{h}" rx="2" fill="{C[cor]}"/>',
         texto(22, 28, numero, 12, cor, "mono", 700),
         f'<text x="52" y="28" class="mono" font-size="14"><tspan fill="{C["verde"]}">ricardo@github</tspan>'
         f'<tspan fill="{C["suave"]}">:~$ </tspan><tspan fill="{C["texto"]}">{e(comando)}</tspan></text>',
         f'<rect class="cursor" x="{52 + 8.45 * (len("ricardo@github:~$ ") + len(comando)) + 4}" y="16" width="8" height="15" fill="{C[cor]}"/>',
         texto(W - 22, 28, rotulo.upper(), 10.5, "apagado", "mono", 600, "end", 'letter-spacing="1.5"')]
    return svg(W, h, "\n".join(p), f"{numero} {rotulo}", defs)


# ---------------------------------------------------------------- sobre
def gerar_sobre(perfil):
    h = 272
    defs = gradiente("gS", C["painel"], C["painel2"])
    p = [f'<rect x=".5" y=".5" width="{W-1}" height="{h-1}" rx="14" fill="url(#gS)" stroke="{C["borda"]}"/>']
    for i, linha in enumerate(perfil["sobre"]):
        p.append(texto(30, 46 + i * 24, linha, 15.5, "texto", "sans"))
    p.append(f'<line x1="30" y1="{46 + len(perfil["sobre"]) * 24}" x2="{W-30}" y2="{46 + len(perfil["sobre"]) * 24}" stroke="{C["borda"]}"/>')
    y0 = 46 + len(perfil["sobre"]) * 24 + 30
    for i, (rot, val, cor) in enumerate(perfil["destaques"]):
        y = y0 + i * 26
        p += [f'<rect x="30" y="{y - 9}" width="8" height="8" transform="rotate(45 34 {y - 5})" fill="{C[cor]}"/>',
              texto(52, y, rot, 11, cor, "mono", 700, extra='letter-spacing="1.2"'),
              texto(180, y, val, 14, "texto", "sans")]
    return svg(W, h, "\n".join(p), " ".join(perfil["sobre"]), defs)


# ---------------------------------------------------------------- jornada
def gerar_jornada(perfil):
    etapas = perfil["jornada"]
    h, n = 200, len(etapas)
    defs = gradiente("gJ", C["painel"], C["painel2"]) + gradiente("gLinha", C["azul"], C["verde"], "1", "0")
    p = [f'<rect x=".5" y=".5" width="{W-1}" height="{h-1}" rx="14" fill="url(#gJ)" stroke="{C["borda"]}"/>']
    m = 120
    passo = (W - 2 * m) / (n - 1)
    p.append(f'<line x1="{m}" y1="62" x2="{W - m}" y2="62" stroke="url(#gLinha)" stroke-width="3" stroke-linecap="round"/>')
    cores = ["azul", "ciano", "violeta", "verde"]
    for i, (quando, titulo, l1, l2) in enumerate(etapas):
        x, cor = m + i * passo, cores[i % len(cores)]
        atual = i == n - 1
        p += [f'<g class="entra" style="animation-delay:{0.15 * i:.2f}s">',
              texto(x, 40, quando, 11, cor, "mono", 700, "middle", 'letter-spacing="1"'),
              f'<circle cx="{x}" cy="62" r="11" fill="{C["fundo"]}" stroke="{C[cor]}" stroke-width="3"/>',
              f'<circle {"class=\"pulso\" " if atual else ""}cx="{x}" cy="62" r="5" fill="{C[cor]}"/>',
              texto(x, 104, titulo, 16, "texto", "sans", 700, "middle"),
              texto(x, 130, l1, 12, "suave", "sans", 400, "middle"),
              texto(x, 148, l2, 12, "suave", "sans", 400, "middle"),
              "</g>"]
    p.append(texto(W / 2, 182, "de quem sustentava a operação para quem constrói a solução", 11, "apagado", "mono", 400, "middle"))
    return svg(W, h, "\n".join(p), "Jornada: " + "; ".join(f"{a} {b}" for a, b, *_ in etapas), defs)


# ---------------------------------------------------------------- cartões de projeto
ICONES = {
    "radar": lambda x, y, c: (f'<circle cx="{x}" cy="{y}" r="15" fill="none" stroke="{c}" stroke-width="1.6" opacity=".5"/>'
                              f'<circle cx="{x}" cy="{y}" r="9" fill="none" stroke="{c}" stroke-width="1.6" opacity=".8"/>'
                              f'<circle cx="{x}" cy="{y}" r="3" fill="{c}"/>'
                              f'<line x1="{x}" y1="{y}" x2="{x + 13}" y2="{y - 8}" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'),
    "conhecimento": lambda x, y, c: (f'<rect x="{x - 13}" y="{y - 11}" width="12" height="22" rx="2" fill="none" stroke="{c}" stroke-width="1.6"/>'
                                     f'<rect x="{x + 1}" y="{y - 11}" width="12" height="22" rx="2" fill="none" stroke="{c}" stroke-width="1.6"/>'
                                     f'<line x1="{x - 10}" y1="{y - 4}" x2="{x - 4}" y2="{y - 4}" stroke="{c}" stroke-width="1.6"/>'
                                     f'<line x1="{x + 4}" y1="{y - 4}" x2="{x + 10}" y2="{y - 4}" stroke="{c}" stroke-width="1.6"/>'),
    "comercial": lambda x, y, c: (f'<polyline points="{x - 14},{y + 9} {x - 5},{y} {x + 2},{y + 5} {x + 14},{y - 9}" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
                                  f'<circle cx="{x + 14}" cy="{y - 9}" r="3" fill="{c}"/>'),
    "noc": lambda x, y, c: f'<polyline points="{x - 14},{y} {x - 6},{y} {x - 2},{y - 10} {x + 3},{y + 10} {x + 7},{y} {x + 14},{y}" fill="none" stroke="{c}" stroke-width="2"/>',
}


def gerar_card(p_):
    w, h = 432, 196
    rot, cor_st = STATUS[p_["status"]]
    cor = COR_PROJETO.get(p_["id"], "verde")
    defs = gradiente("gC", C["painel"], C["painel2"]) + brilho("gCB", C[cor])
    sw = 22 + 7.2 * len(rot)
    p = [f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="14" fill="url(#gC)" stroke="{C["borda"]}"/>',
         f'<circle cx="{w - 40}" cy="40" r="120" fill="url(#gCB)"/>',
         f'<rect x="1" y="1" width="{w-2}" height="3" rx="1.5" fill="{C[cor]}"/>',
         f'<rect x="20" y="22" width="44" height="44" rx="12" fill="{C["fundo"]}" stroke="{C["borda"]}"/>',
         ICONES.get(p_["id"], ICONES["radar"])(42, 44, C[cor]),
         texto(78, 38, p_["categoria"], 10.5, cor, "mono", 700, extra='letter-spacing="1.2"'),
         texto(78, 62, p_["nome"], 20, "texto", "sans", 800),
         f'<rect x="{w - 20 - sw}" y="24" width="{sw}" height="22" rx="11" fill="{C["fundo"]}" stroke="{C[cor_st]}"/>',
         f'<circle {"class=\"pulso\" " if p_["status"] == "no_ar" else ""}cx="{w - 20 - sw + 12}" cy="35" r="3.5" fill="{C[cor_st]}"/>',
         texto(w - 20 - sw + 21, 39, rot, 10, cor_st, "mono", 700)]
    for i, l in enumerate(p_["descricao"]):
        p.append(texto(20, 100 + i * 20, l, 13.5, "suave", "sans"))
    x = 20
    for tag in p_["tags"]:
        tw = 20 + 7.2 * len(tag)
        p += [f'<rect x="{x}" y="152" width="{tw}" height="24" rx="12" fill="{C["fundo"]}" stroke="{C[cor]}" stroke-opacity=".45"/>',
              texto(x + tw / 2, 168, tag, 11, "texto", "mono", 500, "middle")]
        x += tw + 8
    return svg(w, h, "\n".join(p), f'{p_["nome"]}: {" ".join(p_["descricao"])}', defs)


# ---------------------------------------------------------------- stack
def gerar_stack(perfil):
    grupos = perfil["stack"]
    cores = ["verde", "azul", "violeta", "ciano"]
    h = 40 + 70 * len(grupos)
    defs = gradiente("gSt", C["painel"], C["painel2"])
    p = [f'<rect x=".5" y=".5" width="{W-1}" height="{h-1}" rx="14" fill="url(#gSt)" stroke="{C["borda"]}"/>']
    for gi, (grupo, itens) in enumerate(grupos.items()):
        y, cor = 40 + gi * 70, cores[gi % len(cores)]
        p += [f'<rect x="28" y="{y - 9}" width="8" height="8" transform="rotate(45 32 {y - 5})" fill="{C[cor]}"/>',
              texto(48, y, grupo, 11, cor, "mono", 700, extra='letter-spacing="1.2"')]
        x = 28
        for item in itens:
            tw = 26 + 7.8 * len(item)
            p += [f'<rect x="{x}" y="{y + 12}" width="{tw}" height="30" rx="8" fill="{C["fundo"]}" stroke="{C["borda"]}"/>',
                  f'<circle cx="{x + 12}" cy="{y + 27}" r="3" fill="{C[cor]}"/>',
                  texto(x + 20, y + 32, item, 12.5, "texto", "mono")]
            x += tw + 10
    todos = ", ".join(i for v in grupos.values() for i in v)
    return svg(W, h, "\n".join(p), f"Tecnologias: {todos}", defs)


# ---------------------------------------------------------------- atividade
def gerar_atividade(perfil):
    a = perfil.get("_atividade") or {"repos": 0, "commits_90d": 0, "semanas": [0] * 12, "linguagens": Counter()}
    h = 230
    defs = gradiente("gA", C["painel"], C["painel2"]) + gradiente("gBar", C["verde"], "#1f7a4d", "0", "1")
    p = [f'<rect x=".5" y=".5" width="{W-1}" height="{h-1}" rx="14" fill="url(#gA)" stroke="{C["borda"]}"/>',
         texto(28, 36, "COMMITS POR SEMANA · ÚLTIMAS 12 SEMANAS", 11, "suave", "mono", 700, extra='letter-spacing="1"')]
    # gráfico de barras
    gx, gy, gw, gh = 28, 56, 540, 130
    mx = max(a["semanas"]) or 1
    for i in range(4):
        y = gy + gh - gh * i / 3
        p.append(f'<line x1="{gx}" y1="{y}" x2="{gx + gw}" y2="{y}" stroke="{C["borda"]}" stroke-dasharray="3 4"/>')
    bw = gw / 12 - 10
    for i, v in enumerate(a["semanas"]):
        bh = max(3, gh * v / mx) if v else 3
        x = gx + i * (gw / 12) + 5
        p.append(f'<rect class="barra" style="animation-delay:{0.05 * i:.2f}s" x="{x}" y="{gy + gh - bh}" width="{bw}" height="{bh}" rx="3" fill="{"url(#gBar)" if v else C["borda"]}"/>')
    p.append(texto(gx, gy + gh + 22, "-12 sem", 10, "apagado", "mono"))
    p.append(texto(gx + gw, gy + gh + 22, "hoje", 10, "apagado", "mono", 400, "end"))
    # painéis de estatística
    stats = [("REPOSITÓRIOS", str(a["repos"]), "azul"), ("COMMITS EM 90 DIAS", str(a["commits_90d"]), "verde")]
    langs = ", ".join(l for l, _ in a["linguagens"].most_common(3)) or "—"
    for i, (rot, val, cor) in enumerate(stats):
        y = 30 + i * 70
        p += [f'<rect x="600" y="{y}" width="252" height="58" rx="10" fill="{C["fundo"]}" stroke="{C["borda"]}"/>',
              f'<rect x="600" y="{y}" width="3" height="58" rx="1.5" fill="{C[cor]}"/>',
              texto(616, y + 20, rot, 10, "suave", "mono", 700, extra='letter-spacing="1"'),
              texto(616, y + 47, val, 24, cor, "sans", 800)]
    p += [f'<rect x="600" y="170" width="252" height="40" rx="10" fill="{C["fundo"]}" stroke="{C["borda"]}"/>',
          texto(616, 194, "LINGUAGENS", 10, "suave", "mono", 700),
          texto(700, 194, langs, 12, "texto", "mono")]
    return svg(W, h, "\n".join(p), f'Atividade: {a["repos"]} repositórios, {a["commits_90d"]} commits em 90 dias', defs)


def gerar_rodape():
    h = 64
    defs = gradiente("gR", C["painel"], C["fundo"], "1", "0")
    p = [f'<rect width="{W}" height="{h}" rx="12" fill="url(#gR)" stroke="{C["borda"]}"/>',
         f'<circle class="pulso" cx="28" cy="32" r="5" fill="{C["verde"]}"/>',
         texto(44, 37, "todos os serviços operacionais · obrigado pela visita", 13, "texto", "mono"),
         texto(W - 22, 37, f'atualizado em {datetime.now(timezone.utc):%d/%m/%Y}', 11, "apagado", "mono", 400, "end")]
    return svg(W, h, "\n".join(p), "Obrigado pela visita", defs)


# ---------------------------------------------------------------- README
def bloco_cards(perfil, status):
    itens = [p for p in perfil["projetos"] if p["status"] == status]
    if not itens:
        return '<p align="center"><sub>Nada por aqui ainda.</sub></p>'
    linhas = []
    for p in itens:
        img = f'<img src="profile/projeto-{p["id"]}.svg" width="49%" alt="{e(p["nome"])}" />'
        if status == "no_ar":
            img = f'<a href="https://github.com/{perfil["usuario"]}/{p["repo"]}">{img}</a>'
        linhas.append("  " + img)
    return '<p align="center">\n' + "\n".join(linhas) + "\n</p>"


def gerar_readme(perfil):
    u = perfil["usuario"]
    cv = f"https://github.com/{u}/{u}/raw/main/{perfil['curriculo_pdf']}"
    icones = "py,fastapi,postgres,supabase,docker,linux,azure,git,github,githubactions,js,nodejs,grafana,prometheus,vscode"
    return f"""<div align="center">

<img src="profile/header.svg" width="100%" alt="{e(perfil['nome'])}: {e(perfil['titulo'])}" />

<br/>

<a href="{perfil['linkedin']}"><img src="https://img.shields.io/badge/LINKEDIN-121826?style=for-the-badge&logo=linkedin&logoColor=4aa8ff" alt="LinkedIn" /></a>
<a href="{cv}"><img src="https://img.shields.io/badge/BAIXAR%20CURR%C3%8DCULO-3fe08a?style=for-the-badge&logo=readdotcv&logoColor=0a0d13" alt="Baixar currículo em PDF" /></a>
<a href="https://github.com/{u}/radar-de-vagas"><img src="https://img.shields.io/badge/RADAR%20DE%20VAGAS-121826?style=for-the-badge&logo=github&logoColor=22d3ee" alt="Projeto Radar de Vagas" /></a>

</div>

## <img src="profile/titulo-sobre.svg" width="880" alt="01 / Sobre" />

<p align="center"><img src="profile/sobre.svg" width="880" alt="{e(' '.join(perfil['sobre']))}" /></p>

## <img src="profile/titulo-jornada.svg" width="880" alt="02 / Jornada" />

<p align="center"><img src="profile/jornada.svg" width="880" alt="Jornada profissional" /></p>

## <img src="profile/titulo-no-ar.svg" width="880" alt="03 / Serviços no ar" />

{bloco_cards(perfil, 'no_ar')}

## <img src="profile/titulo-construcao.svg" width="880" alt="04 / Em construção" />

{bloco_cards(perfil, 'construcao')}

<p align="center"><sub>A Vastera Distribuição é uma empresa fictícia. Os dados dos projetos são inventados ou vêm de datasets públicos citados em cada repositório.</sub></p>

## <img src="profile/titulo-stack.svg" width="880" alt="05 / Tecnologias" />

<p align="center">
  <img src="https://skillicons.dev/icons?i={icones}&theme=dark&perline=15" alt="Python, FastAPI, PostgreSQL, Supabase, Docker, Linux, Azure, Git, GitHub, GitHub Actions, JavaScript, Node.js, Grafana, Prometheus, VS Code" />
</p>

<p align="center"><img src="profile/stack.svg" width="880" alt="Tecnologias" /></p>

## <img src="profile/titulo-atividade.svg" width="880" alt="06 / Atividade" />

<p align="center"><img src="profile/atividade.svg" width="880" alt="Atividade no GitHub" /></p>

## <img src="profile/titulo-contato.svg" width="880" alt="07 / Contato" />

<div align="center">

<p><em>Aberto a oportunidades em IA aplicada, automação e Forward Deployed Engineering.</em></p>

<a href="{perfil['linkedin']}">LinkedIn</a> ·
<a href="{cv}">Currículo (PDF)</a> ·
<a href="https://github.com/{u}?tab=repositories">Repositórios</a>

<br/><br/>

<img src="profile/footer.svg" width="100%" alt="Obrigado pela visita" />

</div>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--github", action="store_true")
    args = ap.parse_args()
    perfil = json.loads(DADOS.read_text(encoding="utf-8"))
    if args.github:
        consultar_github(perfil)
    SAIDA.mkdir(exist_ok=True)
    for f in SAIDA.glob("*.svg"):
        f.unlink()
    arquivos = {
        "header.svg": gerar_cabecalho(perfil),
        "titulo-sobre.svg": gerar_titulo("01", "whoami", "Sobre"),
        "titulo-jornada.svg": gerar_titulo("02", "git log --oneline carreira", "Jornada", "azul"),
        "titulo-no-ar.svg": gerar_titulo("03", "systemctl list-units --state=running", "Serviços no ar"),
        "titulo-construcao.svg": gerar_titulo("04", "git checkout em-construcao", "Em construção", "amarelo"),
        "titulo-stack.svg": gerar_titulo("05", "cat stack.json", "Tecnologias", "violeta"),
        "titulo-atividade.svg": gerar_titulo("06", "tail -f atividade.log", "Atividade", "ciano"),
        "titulo-contato.svg": gerar_titulo("07", "ping ricardo", "Contato"),
        "sobre.svg": gerar_sobre(perfil),
        "jornada.svg": gerar_jornada(perfil),
        "stack.svg": gerar_stack(perfil),
        "atividade.svg": gerar_atividade(perfil),
        "footer.svg": gerar_rodape(),
    }
    for p in perfil["projetos"]:
        if p["status"] in ("no_ar", "construcao"):
            arquivos[f"projeto-{p['id']}.svg"] = gerar_card(p)
    for nome, conteudo in arquivos.items():
        (SAIDA / nome).write_text(conteudo, encoding="utf-8")
    (RAIZ / "README.md").write_text(gerar_readme(perfil), encoding="utf-8")
    print(f"{len(arquivos)} SVGs gerados em {SAIDA}")


if __name__ == "__main__":
    main()
