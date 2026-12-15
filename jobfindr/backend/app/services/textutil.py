import re
from bs4 import BeautifulSoup

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

def html_to_text(html: str) -> str:
    """Readable plain text from HTML (scripts, styles removed; list items become '- ' lines)."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "template", "iframe"]):
        tag.decompose()
    for li in soup.find_all("li"):
        li.insert_before("\n- ")
    for br in soup.find_all(["br", "p", "div", "h1", "h2", "h3", "h4", "tr"]):
        br.insert_after("\n")
    return clean_text(soup.get_text())

def clean_text(text: str) -> str:
    text = CONTROL.sub("", text.replace("\r", "\n").replace("\xa0", " "))
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()

def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9+#.]{2,}", (text or "").lower()) if t not in {"and", "the", "for", "with", "of", "to", "in", "at", "a"}}
