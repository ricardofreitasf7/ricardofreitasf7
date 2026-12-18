#!/usr/bin/env python3
"""Gera os SVGs do README do perfil a partir de data/perfil.json.

Tema: painel de monitoramento (estilo NOC/Grafana). Cada projeto é um
"serviço" com status. Só usa a biblioteca padrão do Python.

Uso:
    python scripts/gerar_svgs.py            # usa só o perfil.json
    python scripts/gerar_svgs.py --github   # consulta a API pública do GitHub
                                            # e marca como "no ar" os repositórios
                                            # que já existem e são públicos
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data" / "perfil.json"
SAIDA = RAIZ / "profile"

# Paleta inspirada em painéis de observabilidade (não é a marca de ninguém).
C = {
    "fundo": "#0f1115",
    "painel": "#171a20",
    "borda": "#2a2f38",
    "texto": "#d8dbe2",
    "suave": "#8b93a3",
    "verde": "#5ed37a",
    "amarelo": "#f2c94c",
    "azul": "#5b9cf5",
    "laranja": "#f29b4c",
    "cinza": "#5a6170",
}
FONTE = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"
FONTE_TITULO = "'Segoe UI', Inter, Helvetica, Arial, sans-serif"
LARGURA = 880

STATUS = {
    "no_ar": ("NO AR", "verde"),
    "construcao": ("EM CONSTRUÇÃO", "amarelo"),
    "planejado": ("PLANEJADO", "cinza"),
}


def e(texto: str) -> str:
    return escape(str(texto), {'"': "&quot;"})


def svg(largura: int, altura: int, corpo: str, titulo: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="{altura}" '
        f'viewBox="0 0 {largura} {altura}" role="img" aria-label="{e(titulo)}">\n'
        f"<title>{e(titulo)}</title>\n{corpo}\n</svg>\n"
    )


def painel(x, y, w, h, raio=10):
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{raio}" '
        f'fill="{C["painel"]}" stroke="{C["borda"]}"/>'
    )


def ponto(x, y, cor, pulso=True):
    anim = (
        f'<animate attributeName="opacity" values="1;0.35;1" dur="2s" repeatCount="indefinite"/>'
        if pulso
        else ""
    )
    return f'<circle cx="{x}" cy="{y}" r="5" fill="{C[cor]}">{anim}</circle>'


def verificar_github(perfil: dict) -> None:
    """Marca como no ar os repositórios públicos que já existem."""
    token = os.environ.get("GITHUB_TOKEN")
    for p in perfil["projetos"]:
        url = f"https://api.github.com/repos/{perfil['usuario']}/{p['repo']}"
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                info = json.load(r)
            if not info.get("private") and not info.get("archived"):
                p["status"] = "no_ar"
                p["atualizado"] = info.get("pushed_at", "")[:10]
        except urllib.error.HTTPError as err:
            if err.code != 404:
                print(f"aviso: {p['repo']}: HTTP {err.code}")
        except urllib.error.URLError as err:
            print(f"aviso: {p['repo']}: {err.reason}")


def contar(perfil: dict, status: str) -> int:
    return sum(1 for p in perfil["projetos"] if p["status"] == status)


def gerar_cabecalho(perfil: dict) -> str:
    h = 250
    partes = [
        f'<rect width="{LARGURA}" height="{h}" rx="14" fill="{C["fundo"]}" stroke="{C["borda"]}"/>',
        # barra superior estilo painel
        f'<rect x="0" y="0" width="{LARGURA}" height="34" rx="14" fill="{C["painel"]}"/>',
        f'<rect x="0" y="20" width="{LARGURA}" height="14" fill="{C["painel"]}"/>',
        f'<line x1="0" y1="34" x2="{LARGURA}" y2="34" stroke="{C["borda"]}"/>',
        ponto(22, 17, "verde"),
        f'<text x="36" y="22" font-family="{FONTE}" font-size="12" fill="{C["suave"]}">'
        f'painel / {e(perfil["usuario"])} / visão geral</text>',
        f'<text x="{LARGURA - 20}" y="22" text-anchor="end" font-family="{FONTE}" font-size="12" '
        f'fill="{C["suave"]}">atualizado {datetime.now(timezone.utc):%d/%m/%Y}</text>',
        f'<text x="32" y="86" font-family="{FONTE_TITULO}" font-size="40" font-weight="700" '
        f'fill="{C["texto"]}">{e(perfil["nome"])}</text>',
        f'<text x="32" y="116" font-family="{FONTE}" font-size="17" fill="{C["verde"]}">'
        f'{e(perfil["titulo"])}</text>',
        f'<text x="32" y="140" font-family="{FONTE}" font-size="13" fill="{C["suave"]}">'
        f'{e(perfil["subtitulo"])}</text>',
    ]
    # blocos de indicadores (stat panels)
    n = len(perfil["indicadores"])
    margem, gap = 32, 14
    w = (LARGURA - 2 * margem - gap * (n - 1)) / n
    for i, ind in enumerate(perfil["indicadores"]):
        x = margem + i * (w + gap)
        valor = ind["valor"]
        if valor == "auto:no_ar":
            valor = str(contar(perfil, "no_ar"))
        elif valor == "auto:construcao":
            valor = str(contar(perfil, "construcao"))
        tam = 30 if len(valor) <= 4 else 20
        partes += [
            painel(x, 162, w, 70, 8),
            f'<text x="{x + 14}" y="182" font-family="{FONTE}" font-size="11" '
            f'fill="{C["suave"]}">{e(ind["rotulo"])}</text>',
            f'<text x="{x + 14}" y="{218 if tam == 30 else 214}" font-family="{FONTE_TITULO}" '
            f'font-size="{tam}" font-weight="700" fill="{C[ind["cor"]]}">{e(valor)}</text>',
        ]
    return svg(LARGURA, h, "\n".join(partes), f'{perfil["nome"]}: {perfil["titulo"]}')


def gerar_titulo(numero: str, comando: str, rotulo: str) -> str:
    h = 40
    partes = [
        f'<rect width="{LARGURA}" height="{h}" rx="8" fill="{C["painel"]}" stroke="{C["borda"]}"/>',
        f'<rect x="0" y="0" width="5" height="{h}" rx="2" fill="{C["verde"]}"/>',
        f'<text x="20" y="25" font-family="{FONTE}" font-size="13" fill="{C["suave"]}">{e(numero)}</text>',
        f'<text x="50" y="25" font-family="{FONTE}" font-size="14" fill="{C["texto"]}">{e(comando)}</text>',
        f'<text x="{LARGURA - 20}" y="25" text-anchor="end" font-family="{FONTE}" font-size="11" '
        f'fill="{C["suave"]}">{e(rotulo.upper())}</text>',
    ]
    return svg(LARGURA, h, "\n".join(partes), f"{numero} {rotulo}")


def gerar_sobre(perfil: dict) -> str:
    linhas = perfil["sobre"]
    h = 40 + 24 * len(linhas)
    partes = [painel(0.5, 0.5, LARGURA - 1, h - 1, 10)]
    for i, linha in enumerate(linhas):
        y = 34 + i * 24
        partes += [
            f'<text x="24" y="{y}" font-family="{FONTE}" font-size="12" fill="{C["cinza"]}">'
            f"{i + 1:02d}</text>",
            f'<text x="56" y="{y}" font-family="{FONTE_TITULO}" font-size="15" fill="{C["texto"]}">'
            f"{e(linha)}</text>",
        ]
    return svg(LARGURA, h, "\n".join(partes), " ".join(linhas))


def gerar_card(p: dict) -> str:
    w, h = 430, 170
    rotulo, cor = STATUS[p["status"]]
    largura_selo = 14 + 7.4 * len(rotulo)
    partes = [
        painel(0.5, 0.5, w - 1, h - 1, 10),
        f'<rect x="0.5" y="0.5" width="{w - 1}" height="4" rx="2" fill="{C[cor]}"/>',
        f'<text x="18" y="30" font-family="{FONTE}" font-size="11" fill="{C["suave"]}">'
        f'{e(p["categoria"])}</text>',
        f'<rect x="{w - 18 - largura_selo}" y="16" width="{largura_selo}" height="20" rx="10" '
        f'fill="none" stroke="{C[cor]}"/>',
        ponto(w - 18 - largura_selo + 10, 26, cor, p["status"] == "no_ar"),
        f'<text x="{w - 18 - largura_selo + 19}" y="30" font-family="{FONTE}" font-size="10" '
        f'fill="{C[cor]}">{e(rotulo)}</text>',
        f'<text x="18" y="62" font-family="{FONTE_TITULO}" font-size="21" font-weight="700" '
        f'fill="{C["texto"]}">{e(p["nome"])}</text>',
    ]
    for i, linha in enumerate(p["descricao"]):
        partes.append(
            f'<text x="18" y="{88 + i * 19}" font-family="{FONTE_TITULO}" font-size="13" '
            f'fill="{C["suave"]}">{e(linha)}</text>'
        )
    x = 18
    for tag in p["tags"]:
        tw = 16 + 7 * len(tag)
        partes += [
            f'<rect x="{x}" y="134" width="{tw}" height="22" rx="11" fill="{C["fundo"]}" '
            f'stroke="{C["borda"]}"/>',
            f'<text x="{x + tw / 2}" y="149" text-anchor="middle" font-family="{FONTE}" '
            f'font-size="11" fill="{C["texto"]}">{e(tag)}</text>',
        ]
        x += tw + 8
    return svg(w, h, "\n".join(partes), f'{p["nome"]}: {" ".join(p["descricao"])}')


def gerar_stack(perfil: dict) -> str:
    grupos = perfil["stack"]
    h = 30 + 62 * len(grupos)
    partes = [painel(0.5, 0.5, LARGURA - 1, h - 1, 10)]
    for gi, (grupo, itens) in enumerate(grupos.items()):
        y = 34 + gi * 62
        partes.append(
            f'<text x="24" y="{y}" font-family="{FONTE}" font-size="11" fill="{C["verde"]}">'
            f"◆ {e(grupo)}</text>"
        )
        x = 24
        for item in itens:
            tw = 18 + 7.2 * len(item)
            partes += [
                f'<rect x="{x}" y="{y + 10}" width="{tw}" height="26" rx="6" fill="{C["fundo"]}" '
                f'stroke="{C["borda"]}"/>',
                f'<text x="{x + tw / 2}" y="{y + 27}" text-anchor="middle" font-family="{FONTE}" '
                f'font-size="12" fill="{C["texto"]}">{e(item)}</text>',
            ]
            x += tw + 8
    todos = ", ".join(i for itens in grupos.values() for i in itens)
    return svg(LARGURA, h, "\n".join(partes), f"Tecnologias: {todos}")


def gerar_rodape() -> str:
    h = 60
    partes = [
        f'<rect width="{LARGURA}" height="{h}" rx="10" fill="{C["painel"]}" stroke="{C["borda"]}"/>',
        ponto(28, 30, "verde"),
        f'<text x="44" y="35" font-family="{FONTE}" font-size="13" fill="{C["texto"]}">'
        f"todos os serviços operacionais · obrigado pela visita</text>",
        f'<text x="{LARGURA - 20}" y="35" text-anchor="end" font-family="{FONTE}" font-size="11" '
        f'fill="{C["suave"]}">gerado por scripts/gerar_svgs.py</text>',
    ]
    return svg(LARGURA, h, "\n".join(partes), "Obrigado pela visita")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--github", action="store_true", help="consulta a API do GitHub")
    args = ap.parse_args()

    perfil = json.loads(DADOS.read_text(encoding="utf-8"))
    if args.github:
        verificar_github(perfil)

    SAIDA.mkdir(exist_ok=True)
    arquivos = {
        "header.svg": gerar_cabecalho(perfil),
        "titulo-sobre.svg": gerar_titulo("01", "cat sobre.md", "Sobre"),
        "titulo-no-ar.svg": gerar_titulo("02", "systemctl list-units --state=running", "Serviços no ar"),
        "titulo-construcao.svg": gerar_titulo("03", "systemctl list-units --state=activating", "Em construção"),
        "titulo-stack.svg": gerar_titulo("04", "cat stack.json", "Tecnologias"),
        "titulo-contato.svg": gerar_titulo("05", "ping ricardo", "Contato"),
        "sobre.svg": gerar_sobre(perfil),
        "stack.svg": gerar_stack(perfil),
        "footer.svg": gerar_rodape(),
    }
    for p in perfil["projetos"]:
        arquivos[f"projeto-{p['id']}.svg"] = gerar_card(p)
    for nome, conteudo in arquivos.items():
        (SAIDA / nome).write_text(conteudo, encoding="utf-8")

    # README: só entram cartões de projetos no ar ou em construção.
    (RAIZ / "README.md").write_text(gerar_readme(perfil), encoding="utf-8")
    print(f"{len(arquivos)} SVGs gerados em {SAIDA}")


def bloco_cards(perfil: dict, status: str) -> str:
    itens = [p for p in perfil["projetos"] if p["status"] == status]
    if not itens:
        return '<p align="center"><sub>Nada por aqui ainda.</sub></p>'
    links = []
    for p in itens:
        img = f'<img src="profile/projeto-{p["id"]}.svg" width="49%" alt="{e(p["nome"])}" />'
        if status == "no_ar":
            img = f'<a href="https://github.com/{perfil["usuario"]}/{p["repo"]}">{img}</a>'
        links.append("  " + img)
    return '<p align="center">\n' + "\n".join(links) + "\n</p>"


def gerar_readme(perfil: dict) -> str:
    u = perfil["usuario"]
    return f"""<div align="center">

<img src="profile/header.svg" width="100%" alt="{e(perfil['nome'])}: {e(perfil['titulo'])}" />

<br/>

<a href="{perfil['linkedin']}"><img src="https://img.shields.io/badge/LINKEDIN-171a20?style=for-the-badge&logo=linkedin&logoColor=5b9cf5" alt="LinkedIn" /></a>
<a href="https://github.com/{u}/{u}/raw/main/{perfil['curriculo_pdf']}"><img src="https://img.shields.io/badge/BAIXAR%20CURR%C3%8DCULO-5ed37a?style=for-the-badge&logo=readdotcv&logoColor=0f1115" alt="Baixar currículo em PDF" /></a>

</div>

## <img src="profile/titulo-sobre.svg" width="880" alt="01 / Sobre" />

<p align="center"><img src="profile/sobre.svg" width="880" alt="{e(' '.join(perfil['sobre']))}" /></p>

## <img src="profile/titulo-no-ar.svg" width="880" alt="02 / Serviços no ar" />

{bloco_cards(perfil, 'no_ar')}

## <img src="profile/titulo-construcao.svg" width="880" alt="03 / Em construção" />

{bloco_cards(perfil, 'construcao')}

<p align="center"><sub>A Vastera Distribuição é uma empresa fictícia. Todos os dados dos projetos são inventados ou vêm de datasets públicos citados em cada repositório.</sub></p>

## <img src="profile/titulo-stack.svg" width="880" alt="04 / Tecnologias" />

<p align="center"><img src="profile/stack.svg" width="880" alt="Tecnologias" /></p>

## <img src="profile/titulo-contato.svg" width="880" alt="05 / Contato" />

<div align="center">

<p><em>Aberto a oportunidades em IA aplicada, automação e Forward Deployed Engineering.</em></p>

<a href="{perfil['linkedin']}">LinkedIn</a> ·
<a href="https://github.com/{u}/{u}/raw/main/{perfil['curriculo_pdf']}">Currículo (PDF)</a> ·
<a href="https://github.com/{u}?tab=repositories">Repositórios</a>

<br/><br/>

<img src="profile/footer.svg" width="100%" alt="Obrigado pela visita" />

</div>
"""


if __name__ == "__main__":
    main()
