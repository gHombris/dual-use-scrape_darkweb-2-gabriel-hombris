"""
Módulo de extração e filtragem de dados a partir de HTML local.

Conceitos demonstrados:
- Parsing de HTML com BeautifulSoup
- Extração de padrões com expressões regulares (re)
- Filtragem de páginas por palavras-chave antes de processar
- Estruturação de resultados em formato JSON
"""

import json
import re
from bs4 import BeautifulSoup


# ---------------------------------------------------------------------------
# Mock data — HTML local, sem requisições HTTP
# ---------------------------------------------------------------------------

# Página que PASSA no filtro: contém "NV " (com espaço), username e contatos.
pagina_1 = """
<html>
  <body>
    <h1>Listing: Las Vegas, NV 89101</h1>
    <p>Contact our agent directly for more details about this property.</p>
    <p>Email: john.doe@example.com or support@realestate.nv.gov</p>
    <p>Phone: (702) 555-0198 | Fax: 702-555-0100</p>
    <span class="username">johndoe_nv</span>
    <p>Secondary contact: jane_smith@outlook.com — call (702) 555-9999</p>
  </body>
</html>
"""

# Página que FALHA no filtro: não contém "NV " nem "702" → deve ser ignorada.
pagina_2 = """
<html>
  <body>
    <h1>Listing: Miami, FL 33101</h1>
    <p>Reach us at contact@floridahomes.com or info@miamirealty.com</p>
    <p>Phone: (305) 555-4321</p>
    <span class="username">miami_agent</span>
  </body>
</html>
"""


# ---------------------------------------------------------------------------
# Configuração de extração (espelha o parâmetro recebido pela função)
# ---------------------------------------------------------------------------

EXTRACTION_CONFIG = {
    "data_types": ["emails", "usernames", "phone_numbers"],
    "filter": ["NV ", "702"],
}

# Padrões Regex compilados uma única vez (melhor performance em loops)
_RE_EMAIL = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")

# Cobre formatos: (702) 555-0000 | 702-555-0000 | 702.555.0000 | 7025550000
# O separador [\s.\-] é obrigatório entre os grupos de dígitos para evitar
# falsos positivos com números puros como populações (ex: 1330044000).
_RE_PHONE = re.compile(
    r"\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}"
)


# ---------------------------------------------------------------------------
# Funções de extração
# ---------------------------------------------------------------------------

def _extract_emails(text: str) -> list[str]:
    """Retorna todos os e-mails encontrados no texto, sem duplicatas."""
    return list(dict.fromkeys(_RE_EMAIL.findall(text)))


def _extract_phones(text: str) -> list[str]:
    """Retorna todos os telefones encontrados no texto, sem duplicatas."""
    return list(dict.fromkeys(_RE_PHONE.findall(text)))


def _extract_usernames(soup: BeautifulSoup) -> list[str]:
    """
    Extrai usernames de tags <span class="username">.

    BeautifulSoup é usado aqui porque a estrutura é semântica (DOM),
    não um padrão livre de texto — regex seria frágil para isso.
    """
    tags = soup.find_all("span", class_="username")
    return [tag.get_text(strip=True) for tag in tags if tag.get_text(strip=True)]


# ---------------------------------------------------------------------------
# Função principal
# ---------------------------------------------------------------------------

def extract_from_pages(
    html_pages: list[str],
    config: dict,
) -> list[dict]:
    """
    Processa uma lista de strings HTML aplicando filtragem e extração.

    Args:
        html_pages: Lista de documentos HTML como strings.
        config:     Dicionário com as chaves 'data_types' e 'filter'.

    Returns:
        Lista de dicionários com os dados extraídos das páginas que passaram
        no filtro. Páginas ignoradas não aparecem no resultado.
    """
    filter_keywords: list[str] = config.get("filter", [])
    data_types: list[str] = config.get("data_types", [])
    results = []

    for index, html in enumerate(html_pages, start=1):
        page_label = f"pagina_{index}"

        # --- Etapa 1: Parse do HTML e extração do texto puro ---
        soup = BeautifulSoup(html, "html.parser")
        page_text = soup.get_text()

        # --- Etapa 2: Filtragem por palavras-chave ---
        # any() percorre os keywords e para ao encontrar o primeiro match —
        # mais eficiente do que checar todos quando não é necessário.
        keyword_found = any(kw in page_text for kw in filter_keywords)

        if not keyword_found:
            print(f"[IGNORADA] {page_label}: nenhuma das palavras-chave {filter_keywords} encontrada.")
            continue

        matched = [kw for kw in filter_keywords if kw in page_text]
        print(f"[PROCESSANDO] {page_label}: filtro ativado por {matched}")

        # --- Etapa 3: Extração seletiva com base em data_types ---
        extracted: dict = {"page": page_label}

        if "emails" in data_types:
            extracted["emails"] = _extract_emails(page_text)

        if "phone_numbers" in data_types:
            extracted["phone_numbers"] = _extract_phones(page_text)

        if "usernames" in data_types:
            extracted["usernames"] = _extract_usernames(soup)

        results.append(extracted)

    return results


# ---------------------------------------------------------------------------
# Ponto de entrada
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    pages = [pagina_1, pagina_2]

    extracted_data = extract_from_pages(pages, EXTRACTION_CONFIG)

    print("\n--- Dados Extraídos ---")
    print(json.dumps(extracted_data, indent=2, ensure_ascii=False))
