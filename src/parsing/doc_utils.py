# src/parsing/doc_utils.py
import PyPDF2

def extract_text_from_pdf(pdf_file: str) -> list[str]:
    """Extract text from a PDF file."""
    with open(pdf_file, "rb") as pdf:
        reader = PyPDF2.PdfReader(pdf, strict=False)
        text = []

        for page in reader.pages:
            text.append(page.extract_text())
    return text

if __name__ == "__main__":
    extracted_text = extract_text_from_pdf("Sample.pdf")
    for text in extracted_text:
        print(text)