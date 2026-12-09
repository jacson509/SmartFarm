from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont

import guide
import manuel

BASE = Path(__file__).resolve().parents[1]
SCHEMAS = BASE / "schemas"
CAPTURES = BASE / "captures"
FONTS = Path("C:/Windows/Fonts")
GREEN = "#193f35"
MINT = "#e8f3eb"
PAPER = "#f8faf8"
GRAY = "#52625c"


def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ("segoeuib.ttf" if bold else "segoeui.ttf")), size)


def make_diagram(name, steps):
    image = Image.new("RGB", (1260, 286), PAPER)
    draw = ImageDraw.Draw(image)
    for index, (title, lines) in enumerate(steps):
        x = 20 + index * 420
        draw.rounded_rectangle((x, 37, x+382, 247), radius=26, fill=MINT, outline="#b5cec1", width=2)
        draw.text((x+24, 60), title, font=font(32, True), fill=GREEN)
        for row, line in enumerate(lines):
            draw.text((x+24, 118+40*row), line, font=font(25), fill=GRAY)
        if index < len(steps)-1:
            draw.line((x+389, 145, x+412, 145), fill=GREEN, width=4)
            draw.polygon([(x+410, 136), (x+419, 145), (x+410, 154)], fill=GREEN)
    image.save(SCHEMAS / (name + ".png"), optimize=True)


def annotate(source, name, marks, height):
    path = CAPTURES / source
    if not path.exists():
        return
    photo = Image.open(path).convert("RGB")
    photo = photo.crop((0, 0, photo.width, min(height, photo.height)))
    canvas = Image.new("RGB", (photo.width, photo.height+84), PAPER)
    canvas.paste(photo, (0, 0))
    draw = ImageDraw.Draw(canvas)
    for index, (x, y, label) in enumerate(marks, start=1):
        draw.ellipse((x-18,y-18,x+18,y+18), fill=GREEN, outline="white", width=3)
        draw.text((x,y), str(index), font=font(19, True), fill="white", anchor="mm")
        draw.text((25+(index-1)*420, photo.height+33), f"{index}  {label}", font=font(21, True), fill=GREEN)
    canvas.save(CAPTURES / name, optimize=True)


def visuals():
    make_diagram("architecture", [
        ("Interface web", ["Compte et bâtiments", "Code et commandes"]),
        ("Django + SQLite", ["API JSON sur HTTPS", "Mesures et historique"]),
        ("Station ESP32", ["SEN66 I²C", "Sortie relais et heartbeat"]),
    ])
    make_diagram("branchements", [
        ("SEN66", ["SDA → GPIO21", "SCL → GPIO22"]),
        ("ESP32", ["GPIO27 → bouton → GND", "Câblage hors tension"]),
        ("Relais", ["IN ← GPIO26", "Contacts de puissance libres"]),
    ])
    make_diagram("parcours", [
        ("Préparez", ["Étiquette et compte", "Wi-Fi et certificat"]),
        ("Connectez", ["Portail SmartFarm", "Choix du réseau"]),
        ("Vérifiez", ["Premier contact", "Mes appareils IoT"]),
    ])
    make_diagram("portail", [
        ("Réseau", ["Rechercher les réseaux", "Nom et mot de passe"]),
        ("Association", ["Code à dix minutes", "Adresse et certificat"]),
        ("Validation", ["Tester et enregistrer", "Résultat du test"]),
    ])
    make_diagram("connexion", [
        ("Réglages", ["Maintenez le bouton", "Ouvrez 192.168.4.1"]),
        ("Nouveau Wi-Fi", ["Saisissez son mot de passe", "Testez et enregistrez"]),
        ("SmartFarm", ["Revenez à votre compte", "Confirmez l’état en ligne"]),
    ])
    make_diagram("bouton", [
        ("5 secondes", ["Appui en fonctionnement", "Ouvre la configuration"]),
        ("Oublier le Wi-Fi", ["Action confirmée au portail", "Garde l’association"]),
        ("15 secondes", ["Maintien à la mise sous tension", "Remise à zéro au relâchement"]),
    ])
    annotate("assistant-ajout.png", "assistant-ajout-annote.png", [
        (307,264,"Identifiant de la station"), (308,430,"Bâtiment et espace"),
    ], 555)
    annotate("appareils-bureau.png", "appareils-bureau-annote.png", [
        (218,472,"Menu SmartFarm"), (530,166,"Compteurs"), (618,333,"Fiches de stations"),
    ], 655)


def fill(cell, color):
    properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), color)
    properties.append(shading)


def table_layout(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    widths = (2.25, 4.55) if len(headers) == 2 else (1.45, 1.35, 4)
    for column, width in zip(table.columns, widths):
        column.width = Inches(width)
    borders = OxmlElement("w:tblBorders")
    for side in ("top","left","bottom","right","insideH","insideV"):
        line = OxmlElement("w:"+side)
        line.set(qn("w:val"), "single")
        line.set(qn("w:sz"), "5")
        line.set(qn("w:color"), "D9D9D9")
        borders.append(line)
    table._tbl.tblPr.append(borders)
    for index, row in enumerate([headers,*rows]):
        cells = table.rows[0].cells if index == 0 else table.add_row().cells
        for col, text in enumerate(row):
            cell = cells[col]
            cell.width = table.columns[col].width
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(2.5)
            paragraph.paragraph_format.space_before = Pt(2.5)
            run = paragraph.add_run(text)
            run.font.size = Pt(9.25)
            if index == 0:
                fill(cell, "1B463A")
                run.bold = True
                run.font.color.rgb = RGBColor.from_string("FFFFFF")
            elif index % 2 == 0:
                fill(cell, "F0F5F2")


def number_field(paragraph):
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    paragraph._p.append(field)


def render(content, output):
    doc = Document()
    doc.core_properties.title = content.TITLE
    doc.core_properties.author = "SmartFarm"
    doc.core_properties.subject = content.SUBTITLE
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.63)
    section.bottom_margin = Inches(0.70)
    section.left_margin = section.right_margin = Inches(0.76)
    section.footer_distance = Inches(0.30)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run("SmartFarm  ·  v1.0  ·  ").font.size = Pt(8)
    number_field(footer)
    styles = doc.styles
    for name, size in (("Normal",11.5),("Title",34),("Heading 1",24),("Heading 2",13),("Caption",8.5)):
        style = styles[name]
        style.font.name = "Segoe UI"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string("000000")
    base = styles["Normal"].paragraph_format
    base.space_after = Pt(6)
    base.line_spacing = 1.11
    styles["Heading 1"].paragraph_format.space_after = Pt(10)
    styles["Heading 2"].paragraph_format.space_before = Pt(9)
    styles["Heading 2"].paragraph_format.space_after = Pt(4)
    title_style = styles["Title"]._element.get_or_add_pPr()
    border = title_style.find(qn("w:pBdr"))
    if border is not None:
        title_style.remove(border)
    brand = doc.add_paragraph()
    brand.paragraph_format.space_before = Pt(80)
    main = brand.add_run("SMARTFARM")
    main.bold = True
    main.font.size = Pt(18)
    main.font.color.rgb = RGBColor.from_string("1B463A")
    title = doc.add_paragraph(style="Title")
    title.paragraph_format.space_before = Pt(22)
    title.add_run(content.TITLE)
    tag = doc.add_paragraph(content.SUBTITLE)
    tag.runs[0].font.size = Pt(15)
    tag.runs[0].font.color.rgb = RGBColor.from_string("1B463A")
    doc.add_paragraph("Version 1.0 · 26 novembre 2026")
    doc.add_page_break()
    doc.add_heading("Table des matières", level=1)
    for index,(section_title,_) in enumerate(content.SECTIONS, start=3):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.tab_stops.add_tab_stop(Inches(6.55), WD_TAB_ALIGNMENT.RIGHT)
        paragraph.add_run(f"{section_title}\t{index}")
    for title, items in content.SECTIONS:
        doc.add_page_break()
        doc.add_heading(title, level=1)
        for item in items:
            kind, value, *rest = item
            if kind == "p":
                doc.add_paragraph(value)
            elif kind == "h":
                doc.add_heading(value, level=2)
            elif kind == "steps":
                for number, step in enumerate(value, start=1):
                    paragraph = doc.add_paragraph()
                    paragraph.paragraph_format.left_indent = Inches(0.29)
                    paragraph.paragraph_format.first_line_indent = Inches(-0.29)
                    paragraph.add_run(f"{number}.  ").bold = True
                    paragraph.add_run(step)
            elif kind == "code":
                block = doc.add_paragraph()
                block.paragraph_format.left_indent = Inches(0.19)
                block.paragraph_format.right_indent = Inches(0.15)
                run = block.add_run(value.replace("\\n", "\n"))
                run.font.name = "Consolas"
                run.font.size = Pt(8.5)
            elif kind == "table":
                table_layout(doc, value, rest[0])
            elif kind == "img":
                file, caption = value.split("|")
                image = SCHEMAS / file
                if not image.exists():
                    image = CAPTURES / file
                if image.exists():
                    width = 5.25 if image.parent == CAPTURES else 6.65
                    pic = doc.add_picture(str(image), width=Inches(width))
                    pic._inline.docPr.set("descr", caption)
                    doc.paragraphs[-1].paragraph_format.keep_with_next = True
                    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    doc.add_paragraph(caption, style="Caption")
    doc.save(output)


if __name__ == "__main__":
    visuals()
    render(manuel, BASE/"technicien"/"SmartFarm_Manuel_Technique.docx")
    render(guide, BASE/"utilisateur"/"SmartFarm_Guide_Utilisateur.docx")
