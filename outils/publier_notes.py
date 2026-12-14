#!/usr/bin/env python3
"""Publie des notes de connaissances en pages web (GitHub Pages) et refait leur index.

Pour chaque note .md donnée (le fichier final, numéroté par biblio) :
  notes/<slug>.html   la note, mise en forme comme le rapport de veille envoyé par email
puis, toujours :
  notes/index.html    la page qui référence toutes les notes publiées (notes/*.html)

Le slug est le nom du fichier .md sans extension (virus-chapare.md -> virus-chapare).
La mise en forme vient de outils/rapport_html.py, copie exacte du script de l'annexe
du skill veille-scientifique : les notes et la veille partagent la même charte.
Les anciens fichiers notes/*.md du dépôt ne sont ni lus ni modifiés.

Usage :
  python3 outils/publier_notes.py [note.md ...] [--date JJ/MM/AAAA]
Sans note en argument, seul l'index est refait. Commit et push restent à l'appelant.
"""
import argparse
import datetime as dt
import html
import pathlib
import re
import sys

DEPOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(DEPOT / "outils"))
from rapport_html import convertir  # noqa: E402

NOTES = DEPOT / "notes"
BASE = "https://gdebissc.github.io/veille"
META = re.compile(r'<meta name="note-([a-z]+)" content="([^"]*)">')
DATE = re.compile(r"\d{2}/\d{2}/\d{4}")


def entete_note(md):
    """Titre, date de création, de dernière mise à jour et niveau N, lus dans la note."""
    lignes = md.splitlines()
    titre = next((l[2:].strip() for l in lignes if l.startswith("# ")), "")
    creee = maj = niveau = ""
    for i, l in enumerate(lignes):
        if l.startswith("|") and "Dernière mise à jour" in l and i + 2 < len(lignes):
            noms = [c.strip() for c in l.strip().strip("|").split("|")]
            vals = [c.strip() for c in lignes[i + 2].strip().strip("|").split("|")]
            champs = dict(zip(noms, vals))
            creee = champs.get("Créée le", "")
            maj = champs.get("Dernière mise à jour", "")
            n = re.match(r"\s*(?:N\s*=\s*)?(\d)\b", champs.get("Niveau N associé", ""))
            niveau = f"N = {n.group(1)}" if n else ""
            break
    return titre, creee, maj, niveau


def publier_note(chemin):
    md = pathlib.Path(chemin).read_text(encoding="utf-8")
    slug = pathlib.Path(chemin).stem
    titre, creee, maj, niveau = entete_note(md)
    if not titre:
        sys.exit(f"ERREUR : {chemin} n'a pas de titre « # ».")
    if not DATE.fullmatch(maj or ""):
        sys.exit(f"ERREUR : {chemin} : date de dernière mise à jour introuvable dans le tableau d'en-tête.")
    lignes = md.splitlines()
    i_titre = next(i for i, l in enumerate(lignes) if l.startswith("# "))
    corps = "\n".join(lignes[i_titre + 1:])
    page_md = (
        f"# {titre}\n\n"
        f"Note de connaissance ANRS MIE · Dernière mise à jour : {maj}\n"
        f"[Toutes les notes de connaissances]({BASE}/notes/) · [Dernière veille épidémiologique]({BASE}/)\n\n"
        + corps.lstrip("\n")
    )
    page = convertir(page_md)
    metas = "".join(
        f'<meta name="note-{k}" content="{html.escape(v, quote=True)}">\n'
        for k, v in (("slug", slug), ("titre", titre), ("creee", creee), ("maj", maj), ("niveau", niveau))
    )
    page = page.replace("</title>\n", "</title>\n" + metas, 1)
    NOTES.mkdir(exist_ok=True)
    (NOTES / f"{slug}.html").write_text(page, encoding="utf-8")
    print(f"Note publiée : notes/{slug}.html ({titre}, mise à jour du {maj})")


def cle_date(d):
    try:
        return dt.datetime.strptime(d, "%d/%m/%Y")
    except ValueError:
        return dt.datetime.min


def refaire_index(date):
    notes = []
    for f in sorted(NOTES.glob("*.html")):
        if f.name == "index.html":
            continue
        meta = dict(META.findall(f.read_text(encoding="utf-8")))
        if meta.get("slug"):
            notes.append({k: html.unescape(v) for k, v in meta.items()})
    notes.sort(key=lambda n: n.get("titre", "").lower())
    lignes = [
        "# Notes de connaissances",
        "",
        f"ANRS MIE · {len(notes)} note{'s' if len(notes) > 1 else ''} · index mis à jour le {date}",
        f"[Dernière veille épidémiologique]({BASE}/)",
        "",
        "Une note par pathogène : connaissances établies, état de la recherche et priorités de recherche. "
        "Les espèces distinctes ont des notes distinctes ; les formes cliniques et les clades d'un même "
        "pathogène sont des sections d'une seule note.",
        "",
    ]
    if notes:
        lignes += ["| Pathogène | Dernière mise à jour | Créée le | Niveau N associé |", "|---|---|---|---|"]
        for n in notes:
            titre = n["titre"].replace("|", "\\|")
            lignes.append(f"| [{titre}]({BASE}/notes/{n['slug']}.html) | {n.get('maj', '')} | "
                          f"{n.get('creee', '')} | {n.get('niveau', '')} |")
        recente = max(notes, key=lambda n: cle_date(n.get("maj", "")))
        lignes += ["", f"Dernière note mise à jour : [{recente['titre']}]({BASE}/notes/{recente['slug']}.html), "
                       f"le {recente.get('maj', '')}."]
    else:
        lignes.append("Aucune note publiée pour l'instant.")
    lignes += ["", "---", "Contenu généré par IA"]
    page = convertir("\n".join(lignes) + "\n")
    (NOTES / "index.html").write_text(page, encoding="utf-8")
    print(f"Index refait : notes/index.html ({len(notes)} note(s))")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("notes", nargs="*", help="notes .md finales (numérotées par biblio)")
    ap.add_argument("--date", default=dt.date.today().strftime("%d/%m/%Y"), help="date du jour JJ/MM/AAAA")
    a = ap.parse_args()
    for chemin in a.notes:
        publier_note(chemin)
    refaire_index(a.date)
    if not (DEPOT / ".nojekyll").exists():
        (DEPOT / ".nojekyll").write_text("", encoding="utf-8")


if __name__ == "__main__":
    main()
