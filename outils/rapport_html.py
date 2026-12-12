#!/usr/bin/env python3
"""Convertit le rapport de veille numéroté (.md produit par biblio) en HTML d'email.

Mise en forme calquée sur les notes de connaissances ANRS MIE : titre bleu centré,
ligne de date bleue alignée à droite, lien d'archive discret sous les sources,
titres de section rouges, sous-titres bleus
(l'italique qu'ils portent dans le .md est retiré : la couleur suffit ici),
en-têtes de tableau en bleu sur fond blanc (un fond coloré est retiré par Gmail
et rendrait un texte blanc illisible),
texte Calibri justifié, appels de référence en exposant, bibliographie numérotée.
Aucune image ; tous les styles sont en ligne (les clients mail ignorent souvent <style>).

Usage : python3 rapport_html.py rapport.md -o rapport.html
"""
import argparse
import html
import re
import sys

try:
    from markdown_it import MarkdownIt
except ImportError:  # dépendance absente de l'environnement
    sys.exit("Module markdown-it-py absent : pip install --break-system-packages markdown-it-py")

# Couleurs et polices du gabarit ANRS MIE
BLEU_TITRE = "#3172CF"   # titre, date de mise à jour, « Références »
ROUGE = "#E30A1A"        # titres de section
BLEU = "#0070C0"         # sous-titres
POLICE = "Calibri, Carlito, 'Segoe UI', Arial, sans-serif"
POLICE_REF = "'Times New Roman', Times, serif"

TEXTE = f"font-family:{POLICE};font-size:15px;line-height:1.4;color:#000000;"
STYLES = {
    "h1": f"font-family:{POLICE};font-size:24px;font-weight:bold;color:{BLEU_TITRE};text-align:center;margin:10px 0 14px;",
    "h2": f"font-family:{POLICE};font-size:21px;font-weight:bold;color:{ROUGE};margin:24px 0 8px;",
    "h2_ref": f"font-family:{POLICE};font-size:19px;font-weight:normal;color:{BLEU_TITRE};margin:24px 0 8px;",
    "h3": f"font-family:{POLICE};font-size:16px;font-weight:bold;color:{BLEU};margin:16px 0 6px;",
    "h4": f"font-family:{POLICE};font-size:15px;font-weight:bold;color:{BLEU};margin:12px 0 4px;",
    "h5": f"font-family:{POLICE};font-size:15px;font-weight:bold;color:#000000;margin:10px 0 4px;",
    "h6": f"font-family:{POLICE};font-size:15px;font-style:italic;color:#000000;margin:10px 0 4px;",
    "p": TEXTE + "text-align:justify;margin:0 0 10px;",
    "ul": "margin:0 0 10px;padding-left:24px;",
    "ol": "margin:0 0 10px;padding-left:24px;",
    "li": TEXTE + "text-align:justify;margin:0 0 5px;",
    # Tableaux : même police et même taille que le texte ; toutes les bordures identiques
    # (1 px gris) pour que la ligne d'en-tête ne paraisse pas soulignée plus épais ;
    # cellules resserrées (padding et interligne réduits) pour gagner de la place.
    "table": f"border-collapse:collapse;width:100%;margin:6px 0 16px;font-family:{POLICE};font-size:15px;",
    "th": f"background-color:#FFFFFF;color:{BLEU_TITRE};font-family:{POLICE};font-size:15px;line-height:1.25;font-weight:bold;text-align:left;padding:2px 6px;border:1px solid #BFBFBF;vertical-align:bottom;",
    "td": f"color:#000000;font-family:{POLICE};font-size:15px;line-height:1.25;padding:2px 6px;border:1px solid #BFBFBF;vertical-align:top;",
    "blockquote": f"margin:8px 0 12px;padding:2px 0 2px 12px;border-left:3px solid {BLEU_TITRE};",
    "hr": "border:none;border-top:1px solid #BFBFBF;margin:20px 0 12px;",
    "a": f"color:{BLEU};",
    "code": "font-family:Consolas,'Courier New',monospace;font-size:13px;",
    "meta_date": f"font-family:{POLICE};font-size:16px;font-weight:bold;color:{BLEU_TITRE};text-align:right;margin:0 0 4px;",
    "meta": f"font-family:{POLICE};font-size:15px;color:#000000;text-align:right;margin:0 0 4px;",
    "ref": f"font-family:{POLICE_REF};font-size:14px;line-height:1.35;color:#000000;text-align:left;margin:0 0 6px;padding-left:28px;text-indent:-28px;",
    # Agents N = 1 : nom en bleu gras en tête de paragraphe, comme les sous-titres
    "agent_n1": f"font-weight:bold;color:{BLEU};",
}

LIEN_REF = r"\[\d+\]\(#ref-\d+\)"
CITATION = re.compile(r"[  ]?\[(" + LIEN_REF + r"(?:(?:, ?|-)" + LIEN_REF + r")*)\]")
ANCRE = re.compile(r'^<a id="ref-(\d+)"></a>\[(\d+)\] ?(.*)$')
URL = re.compile(r"(https?://[^\s<>\"]+)")
# Agents N = 1 : le rapport les présente en paragraphes « **Agent — zone (E = x)** : texte »
# dans « Détail par pathogène » ; le nom en tête de paragraphe est affiché en bleu gras.
# Ancien format (rapports antérieurs au 04/11/2026) : sous-titre « N = 1 — version resserrée »
# suivi de puces ; le sous-titre est retiré et chaque puce devient un tel paragraphe.
SECTION_DETAIL = "détail par pathogène"
# Sections à puces où le nom de l'agent est écrit en gras (« **Agent**, zone : … ») :
# tout gras d'une puce y est affiché en bleu gras, où qu'il soit dans la ligne
# (dans « Évolutions », le nom suit un libellé : « Agents qui ne sont plus prioritaires : **X** »).
SECTIONS_NOMS = ("évolutions par rapport à la veille précédente", "points suivis sans priorité",
                 "sources à vérifier")
TITRE_N1 = re.compile(r"^\s*\*\*N\s*=\s*1\s*[—–-]+\s*version resserrée\*\*\s*$", re.I)
PUCE_AGENT = re.compile(r"^[-*+] \*\*(.+?)\*\*(.*)$")


def exposant(m):
    """[[1](#ref-1), [3](#ref-3)] -> <sup>1,3</sup> ; [[1](#ref-1)-[4](#ref-4)] -> <sup>1-4</sup>.

    Balise <sup> standard, sans style en ligne : une taille réduite forcée (70 %) et
    line-height:0 rendaient les appels trop petits et mal placés selon les clients mail.
    """
    nums = re.sub(r"\[(\d+)\]\(#ref-\d+\)", r"\1", m.group(1)).replace(", ", ",")
    return f"<sup>{nums}</sup>"


def lier_urls(fragment):
    def remplace(m):
        url = m.group(1)
        fin = ""
        while url and url[-1] in ".,;:)":
            fin = url[-1] + fin
            url = url[:-1]
        return f'<a href="{url}" style="{STYLES["a"]}">{url}</a>{fin}'
    return URL.sub(remplace, fragment)


def styler_liens(fragment):
    """Applique le style des liens aux <a> d'un fragment rendu hors arbre de tokens.

    Le bloc de titre est rendu par renderInline, donc sans passer par styler() :
    ses liens arriveraient sans couleur et le client mail leur appliquerait son
    bleu souligné par défaut, qui jure avec le reste.
    """
    return re.sub(r'<a (?![^>]*style=)', f'<a style="{STYLES["a"]}" ', fragment)


def denuder(inline):
    """Retire l'italique qui enveloppe tout le texte d'un sous-titre.

    Les .md déposés dans Dropbox écrivent les sous-titres en italique, faute d'y
    disposer de couleurs ; dans l'email la couleur distingue déjà les niveaux et
    l'italique ne ferait qu'alourdir la lecture.
    """
    enfants = inline.children or []
    if len(enfants) >= 2 and enfants[0].type == "em_open" and enfants[-1].type == "em_close":
        inline.children = enfants[1:-1]


def styler(tokens):
    for i, t in enumerate(tokens):
        cle = None
        if t.type == "heading_open":
            cle = t.tag
            suivant = tokens[i + 1] if i + 1 < len(tokens) else None
            if suivant is not None:
                denuder(suivant)
                if t.tag == "h2" and suivant.content.strip().strip("*_").lower() == "références":
                    cle = "h2_ref"
        elif t.type in ("paragraph_open", "bullet_list_open", "ordered_list_open", "list_item_open",
                        "table_open", "th_open", "td_open", "blockquote_open", "hr", "link_open", "code_inline"):
            cle = {"paragraph_open": "p", "bullet_list_open": "ul", "ordered_list_open": "ol",
                   "list_item_open": "li", "table_open": "table", "th_open": "th", "td_open": "td",
                   "blockquote_open": "blockquote", "hr": "hr", "link_open": "a", "code_inline": "code"}[t.type]
        if cle:
            existant = t.attrGet("style") or ""
            t.attrSet("style", STYLES[cle] + existant)
        if t.children:
            styler(t.children)


def convertir(md_text):
    md = MarkdownIt("commonmark", {"html": True}).enable("table").disable("image")
    md_text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md_text)  # aucune image dans l'email
    lignes = md_text.splitlines()

    # Bloc de titre : « # Titre » puis les lignes jusqu'à la première ligne vide
    entete, titre, i = [], "", 0
    while i < len(lignes) and not lignes[i].strip():
        i += 1
    if i < len(lignes) and lignes[i].startswith("# "):
        titre = lignes[i][2:].strip()
        i += 1
        while i < len(lignes) and not lignes[i].strip():
            i += 1
        meta = []
        while i < len(lignes) and lignes[i].strip():
            meta.append(lignes[i].strip())
            i += 1
        entete.append(f'<h1 style="{STYLES["h1"]}">{md.renderInline(titre)}</h1>')
        for k, ligne in enumerate(meta):
            rendu = styler_liens(md.renderInline(ligne))
            entete.append(f'<p style="{STYLES["meta_date" if k == 0 else "meta"]}">{rendu}</p>')
        entete.append('<div style="height:12px;line-height:12px;"> </div>')
    reste = lignes[i:]

    # Références : une ligne <a id="ref-n"></a>[n] … devient un bloc HTML stylé
    sortie = []
    bloc_n1 = False
    for ligne in reste:
        if TITRE_N1.match(ligne):
            bloc_n1 = True
            continue
        if bloc_n1:
            if not ligne.strip():
                continue
            p = PUCE_AGENT.match(ligne)
            if p:
                nom = md.renderInline(CITATION.sub(exposant, p.group(1)))
                suite = md.renderInline(CITATION.sub(exposant, p.group(2)))
                sortie.append(f'<p style="{STYLES["p"]}"><strong style="{STYLES["agent_n1"]}">{nom}</strong>{suite}</p>')
                sortie.append("")
                continue
            bloc_n1 = False
        m = ANCRE.match(ligne)
        if m:
            contenu = lier_urls(md.renderInline(m.group(3)))
            sortie.append(f'<p style="{STYLES["ref"]}">{m.group(2)}.  {contenu}</p>')
            sortie.append("")
        else:
            sortie.append(CITATION.sub(exposant, ligne))
    corps_md = "\n".join(sortie)

    tokens = md.parse(corps_md)
    styler(tokens)
    # Paragraphes d'agents N = 1 (hors listes) : nom en gras en tête -> bleu gras
    section = ""
    for k, t in enumerate(tokens):
        if t.type == "heading_open" and t.tag == "h2" and k + 1 < len(tokens):
            section = tokens[k + 1].content.strip().lower()
        elif t.type == "paragraph_open" and t.level == 0 and section == SECTION_DETAIL and k + 1 < len(tokens):
            enfants = [c for c in (tokens[k + 1].children or []) if not (c.type == "text" and not c.content)]
            if enfants and enfants[0].type == "strong_open":
                enfants[0].attrSet("style", STYLES["agent_n1"])
        elif t.type == "inline" and section.startswith(SECTIONS_NOMS):
            # Noms d'agents des sections à puces -> bleu gras
            for c in t.children or []:
                if c.type == "strong_open":
                    c.attrSet("style", STYLES["agent_n1"])
    corps = md.renderer.render(tokens, md.options, {})

    page = (
        '<!DOCTYPE html>\n<html lang="fr">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(titre)}</title>\n</head>\n"
        '<body style="margin:0;padding:0;background:#FFFFFF;">\n'
        f'<div style="max-width:820px;margin:0 auto;padding:16px 20px;{TEXTE}">\n'
        + "\n".join(entete) + "\n" + corps +
        "</div>\n</body>\n</html>\n"
    )
    if "<img" in page.lower():
        sys.exit("Erreur : une image subsiste dans le HTML.")
    return page


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rapport", help="rapport numéroté (.md)")
    ap.add_argument("-o", "--sortie", required=True, help="fichier HTML à écrire")
    a = ap.parse_args()
    with open(a.rapport, encoding="utf-8") as f:
        page = convertir(f.read())
    with open(a.sortie, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"HTML écrit : {a.sortie} ({len(page.encode('utf-8'))} octets)")


if __name__ == "__main__":
    main()
