import os
import sys
import glob
from bs4 import BeautifulSoup

# --- CONFIGURE AQUI SE QUISER ---
SRC_DIR = r"C:\Users\andre\OneDrive\Desktop\Python\output_html"
DEST_DIR = os.path.join(os.path.dirname(SRC_DIR), "output_pdf")
# -------------------------------

# Detecta backends de PDF
PDFKIT = None
WEASYPRINT_HTML = None
try:
    import pdfkit  # type: ignore
    PDFKIT = pdfkit
except Exception:
    PDFKIT = None

try:
    from weasyprint import HTML  # type: ignore
    WEASYPRINT_HTML = HTML
except Exception:
    WEASYPRINT_HTML = None


def ensure_dirs():
    if not os.path.isdir(SRC_DIR):
        print(f"[ERRO] Pasta de origem não existe: {SRC_DIR}")
        sys.exit(1)
    os.makedirs(DEST_DIR, exist_ok=True)


def html_to_pdf_pdfkit(html_path: str, pdf_path: str) -> bool:
    """Tenta converter usando pdfkit/wkhtmltopdf. Retorna True em caso de sucesso."""
    if PDFKIT is None:
        return False

    wkhtml = r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"  # caminho fixo
    config = PDFKIT.configuration(wkhtmltopdf=wkhtml)

    try:
        with open(html_path, "r", encoding="utf-8", errors="ignore") as f:
            html_str = f.read()
        PDFKIT.from_string(html_str, pdf_path, configuration=config)
        return True
    except Exception as e:
        print(f"[aviso] pdfkit falhou para '{html_path}': {e}")
        return False

def html_to_pdf_weasyprint(html_path: str, pdf_path: str) -> bool:
    """Tenta converter usando WeasyPrint. Retorna True em caso de sucesso."""
    if WEASYPRINT_HTML is None:
        return False
    try:
        WEASYPRINT_HTML(filename=html_path).write_pdf(pdf_path)
        return True
    except Exception as e:
        print(f"[aviso] WeasyPrint falhou para '{html_path}': {e}")
        return False


def convert_all():
    ensure_dirs()
    html_files = glob.glob(os.path.join(SRC_DIR, "*.html"))
    if not html_files:
        print(f"[INFO] Nenhum .html encontrado em {SRC_DIR}")
        return

    ok, fail = 0, 0
    print(f"[INFO] Convertendo {len(html_files)} arquivo(s) HTML...")
    for html_path in html_files:
        base = os.path.splitext(os.path.basename(html_path))[0]
        pdf_path = os.path.join(DEST_DIR, base + ".pdf")

        # Tenta pdfkit -> fallback WeasyPrint
        if html_to_pdf_pdfkit(html_path, pdf_path):
            print(f"[OK] {pdf_path}")
            ok += 1
            continue

        if html_to_pdf_weasyprint(html_path, pdf_path):
            print(f"[OK] {pdf_path} (WeasyPrint)")
            ok += 1
            continue

        print(f"[ERRO] Não foi possível converter: {html_path}")
        fail += 1

    print("\n===== RESUMO =====")
    print(f"Sucesso: {ok}")
    print(f"Falhas : {fail}")
    print(f"Destino: {DEST_DIR}")


if __name__ == "__main__":
    convert_all()
