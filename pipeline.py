"""
Pipeline de scraping: integra o módulo de transporte (scraper.py)
com o módulo de extração (parser.py).

Fluxo:
  URLs definidas
      │
      ▼  Proxy.get()  (scraper.py)
  HTML bruto via Tor
      │
      ▼  extract_from_pages()  (parser.py)
  Filtragem por keyword → extração estruturada
      │
      ▼
  JSON com os resultados
"""

import json
import re
from datetime import datetime
from pathlib import Path

from bs4 import BeautifulSoup

# Importa os módulos criados anteriormente como bibliotecas reutilizáveis.
# O bloco `if __name__ == "__main__"` em cada um garante que o código de
# teste deles não seja executado ao importar.
from scraper import Proxy
from parser import extract_from_pages

# ---------------------------------------------------------------------------
# Configuração do alvo
# ---------------------------------------------------------------------------

# scrapethissite.com/pages/simple/ → uma página única com todos os países.
# Para demonstrar o filtro, vamos passar DUAS "páginas" fictícias além dela:
# uma que passa e uma que não passa — igual ao exercício anterior, mas agora
# o HTML real vem da internet via Tor.
TARGET_URLS = [
   "http://g7ejphhubv5idbbu3hb3wawrs5adw7tkx7yjabnf65xtzztgg4hcsqqd.onion",
   "http://archiveiya74codqgiixo33q62qlrqtkgmcitqx5u2oeqnmn5bpcbiyd.onion/",
]

# Filtro e tipos de extração adaptados à estrutura real do site.
# - filter: "United" aparece em "United States", "United Kingdom", etc.
# - data_types: além dos padrões do parser.py, adicionamos "countries"
#   que é resolvido pela função local _extract_countries() abaixo.
PIPELINE_CONFIG = {
   "data_types": ["emails", "usernames", "phone_numbers"],
    "filter": ["NV ", "702"],
}


# ---------------------------------------------------------------------------
# Extrator específico do site — complementa o parser.py genérico
# ---------------------------------------------------------------------------

def _extract_countries(soup: BeautifulSoup) -> list[dict]:
    """
    Extrai países de <div class="country"> no formato do scrapethissite.com.

    Estrutura esperada:
        <div class="col-md-4 country">
            <h3 class="country-name">Andorra</h3>
            <div class="country-info">
                <span class="country-capital">Andorra la Vella</span>
                <span class="country-population">84000</span>
                <span class="country-area">468.0</span>
            </div>
        </div>

    Retorna apenas países cujo nome contém "United" para ilustrar filtragem
    a nível de item — diferente do filtro de página que já foi feito antes.
    """
    countries = []
    for div in soup.find_all("div", class_="country"):
        name_tag = div.find("h3", class_="country-name")
        capital_tag = div.find("span", class_="country-capital")
        population_tag = div.find("span", class_="country-population")
        area_tag = div.find("span", class_="country-area")

        name = name_tag.get_text(strip=True) if name_tag else "N/A"

        # Filtra apenas países com "United" no nome para manter o output
        # curto e demonstrar filtragem a nível de registro (não só de página).
        if "United" not in name:
            continue

        countries.append({
            "name": name,
            "capital": capital_tag.get_text(strip=True) if capital_tag else "N/A",
            "population": int(population_tag.get_text(strip=True)) if population_tag else 0,
            "area_km2": float(area_tag.get_text(strip=True)) if area_tag else 0.0,
        })

    return countries


# ---------------------------------------------------------------------------
# Função de extração estendida — sobrescreve o comportamento de parser.py
# para suportar o tipo "countries" além dos genéricos
# ---------------------------------------------------------------------------

def extract_site_data(html_pages: list[str], config: dict) -> list[dict]:
    """
    Versão estendida de extract_from_pages() que adiciona suporte ao tipo
    'countries', delegando os outros tipos para o parser.py original.

    Segue o mesmo contrato de interface: recebe lista de HTML + config,
    retorna lista de dicionários.
    """
    filter_keywords: list[str] = config.get("filter", [])
    data_types: list[str] = config.get("data_types", [])

    # Tipos que o parser.py original já sabe lidar
    base_types = [t for t in data_types if t != "countries"]
    base_config = {**config, "data_types": base_types}

    # Processa os tipos genéricos com o módulo reutilizável
    base_results = extract_from_pages(html_pages, base_config)

    # Enriquece os resultados com o extrator específico do site
    for i, html in enumerate(html_pages, start=1):
        page_label = f"pagina_{i}"

        soup = BeautifulSoup(html, "html.parser")
        page_text = soup.get_text()

        if not any(kw in page_text for kw in filter_keywords):
            continue

        if "countries" in data_types:
            # Localiza o resultado correspondente já processado pelo parser
            entry = next((r for r in base_results if r["page"] == page_label), None)
            if entry:
                entry["countries"] = _extract_countries(soup)

    return base_results


# ---------------------------------------------------------------------------
# Persistência
# ---------------------------------------------------------------------------

def _save_results(data: list[dict]) -> None:
    """Persiste os resultados em output/results_<timestamp>.json."""
    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = output_dir / f"results_{timestamp}.json"

    output_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\n[Pipeline] Resultados salvos em: {output_path}")


# ---------------------------------------------------------------------------
# Ponto de entrada
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if TARGET_URLS:
        proxy = Proxy(
            socks_port=9050,
            tor_control_port=9051,
            tor_control_password="password",
        )
        print(f"[Pipeline] Buscando {len(TARGET_URLS)} URL(s) via Tor...\n")

        html_pages: list[str] = []
        for url in TARGET_URLS:
            response = proxy.get(url, retries=3, timeout=45, rotate_on_fail=False)
            if response:
                html_pages.append(response.text)
                print(f"[Pipeline] OK: {url} ({len(response.text):,} bytes)\n")
            else:
                html_pages.append("<html></html>")
                print(f"[Pipeline] FALHA: {url} — inserindo placeholder vazio.\n")
    else:
        # Modo offline: usa as páginas mock do parser.py para demonstrar
        # a estrutura do output sem precisar do Tor ou de URLs reais.
        print("[Pipeline] Modo offline — usando mock data do parser.py\n")
        html_pages = [pagina_1, pagina_2]

    print("[Pipeline] Iniciando extração...\n")
    results = extract_site_data(html_pages, PIPELINE_CONFIG)

    print("\n--- Resultado Final ---")
    print(json.dumps(results, indent=2, ensure_ascii=False))

    _save_results(results)
