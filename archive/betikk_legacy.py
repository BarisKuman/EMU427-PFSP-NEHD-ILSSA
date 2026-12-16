import re
from docx import Document
from docx.shared import Pt, Inches
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

# Dosya yollarını kendi dosya adınıza göre güncelleyin
INPUT_DOCX = "EMU427_Kuman_Ciftci_Sen_Can_Sonmez_REVIZE.docx"
OUTPUT_DOCX = "EMU427_Kuman_Ciftci_Sen_Can_Sonmez_FINAL.docx"


def remove_page_breaks_in_paragraph(paragraph):
    """Paragraf içindeki manuel sayfa sonlarını (w:br type='page') ve page_break_before ayarını temizler."""
    removed = 0
    if paragraph.paragraph_format.page_break_before:
        paragraph.paragraph_format.page_break_before = False
        removed += 1

    # XML içinde hem run içi hem paragraf içi page break'leri kontrol et
    for br in list(paragraph._element.iter(qn("w:br"))):
        if br.get(qn("w:type")) == "page":
            br.getparent().remove(br)
            removed += 1
    return removed


def delete_paragraph(paragraph):
    """Boş veya gereksiz bir paragrafı XML'den tamamen siler."""
    p = paragraph._element
    p.getparent().remove(p)


def set_cell_margins(cell, top=40, bottom=40, left=55, right=55):
    """Hücre iç boşluklarını (dxa cinsinden; 20 dxa = 1 pt) daraltır."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = tcPr.find(qn("w:tcMar"))
    if tcMar is None:
        tcMar = OxmlElement("w:tcMar")
        tcPr.append(tcMar)
    for side, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = tcMar.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            tcMar.append(node)
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")


def set_table_fixed_layout(table, col_widths_inches):
    """Tabloyu sabit genişlik düzenine alır ve her sütun/hücre genişliğini kesin olarak atar."""
    table.autofit = False
    tblPr = table._tbl.tblPr
    tblLayout = tblPr.find(qn("w:tblLayout"))
    if tblLayout is None:
        tblLayout = OxmlElement("w:tblLayout")
        tblPr.append(tblLayout)
    tblLayout.set(qn("w:type"), "fixed")

    # Toplam tablo genişliği
    total_dxa = int(sum(col_widths_inches) * 1440)
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(total_dxa))
    tblW.set(qn("w:type"), "dxa")

    # tblGrid güncelle
    tblGrid = table._tbl.tblGrid
    if tblGrid is not None:
        for gridCol, w_in in zip(tblGrid.findall(qn("w:gridCol")), col_widths_inches):
            gridCol.set(qn("w:w"), str(int(w_in * 1440)))

    # Satır ve hücre ayarları
    for row_idx, row in enumerate(table.rows):
        trPr = row._tr.get_or_add_trPr()
        if trPr.find(qn("w:cantSplit")) is None:
            trPr.append(OxmlElement("w:cantSplit"))

        # Başlık satırı işaretle (tek sayfaya sığacak ama güvenlik için)
        if row_idx == 0 and trPr.find(qn("w:tblHeader")) is None:
            trPr.append(OxmlElement("w:tblHeader"))

        for col_idx, (cell, w_in) in enumerate(zip(row.cells, col_widths_inches)):
            cell.width = Inches(w_in)
            tcPr = cell._tc.get_or_add_tcPr()
            tcW = tcPr.find(qn("w:tcW"))
            if tcW is None:
                tcW = OxmlElement("w:tcW")
                tcPr.append(tcW)
            tcW.set(qn("w:w"), str(int(w_in * 1440)))
            tcW.set(qn("w:type"), "dxa")

            set_cell_margins(cell, top=35, bottom=35, left=45, right=45)

            # Tablonun bölünmemesi için son satır hariç keep_with_next
            for p in cell.paragraphs:
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(1)
                p.paragraph_format.keep_together = True
                p.paragraph_format.keep_with_next = (row_idx < len(table.rows) - 1)
                for run in p.runs:
                    run.font.size = Pt(8)


def fix_table_6(doc):
    """Tablo 6'yı bulur, başlıklarını kısaltır, 8 pt sabit genişliğe alır ve tek sayfaya yerleştirir."""
    section = doc.sections[0]
    usable_width_in = (section.page_width - section.left_margin - section.right_margin) / 914400.0

    # 1) Table 6 başlık paragrafını bul ve önüne temiz bir sayfa sonu koy
    caption_found = False
    for p in doc.paragraphs:
        if p.text.strip().startswith("Table 6:"):
            p.paragraph_format.page_break_before = True
            p.paragraph_format.keep_with_next = True
            caption_found = True
            print("[OK] 'Table 6:' başlığına page_break_before ve keep_with_next eklendi.")
            break

    if not caption_found:
        print("[UYARI] 'Table 6:' başlık paragrafı bulunamadı.")

    # 2) Table 6'yı içeriğinden tanı (Wilcoxon & Holm sütunları olan 8 sütunlu tablo)
    table6 = None
    for t in doc.tables:
        if len(t.columns) == 8:
            header_text = " ".join(c.text for c in t.rows[0].cells)
            if "Wilcoxon" in header_text or "Holm" in header_text:
                table6 = t
                break

    if table6 is None:
        print("[UYARI] Tablo 6 bulunamadı (8 sütunlu Wilcoxon/Holm tablosu yok).")
        return

    # Sütun başlıklarını taşmayacak şekilde sadeleştir
    new_headers = [
        "Size",
        "vs same_d\n(W/T/L)",
        "SA Adv.\n(same_d)",
        "vs tuned\n(W/T/L)",
        "SA Adv.\n(tuned)",
        "95% CI (same_d)",
        "Wilcoxon\np",
        "Holm-adj.\np",
    ]
    for cell, text in zip(table6.rows[0].cells, new_headers):
        # Mevcut kalın (bold) biçimlendirmeyi koruyarak metni güncelle
        p = cell.paragraphs[0]
        p.clear()
        run = p.add_run(text)
        run.bold = True
        run.font.size = Pt(8)

    # Kullanılabilir sayfa genişliğine göre orantılı sütun genişlikleri
    # Toplam oran = 1.00
    ratios = [0.085, 0.135, 0.115, 0.135, 0.110, 0.220, 0.100, 0.100]
    col_widths = [usable_width_in * r for r in ratios]

    set_table_fixed_layout(table6, col_widths)
    print(f"[OK] Tablo 6 düzeltildi (toplam genişlik: {usable_width_in:.2f} in, font: 8 pt).")


def fix_sparse_pages(doc):
    """Sayfa 5 (Decision Variables), Sayfa 21 (Section 5.8) ve Sayfa 24 (References) kırılmalarını temizler."""
    paragraphs = list(doc.paragraphs)

    # --- A) Sayfa 5 düzeltmesi: 'Sets and Parameters' ile '2.4.' arası ---
    in_milp_block = False
    milp_breaks = 0
    for p in paragraphs:
        txt = p.text.strip()
        if "Sets and Parameters" in txt:
            in_milp_block = True
        elif txt.startswith("2.4."):
            in_milp_block = False

        if in_milp_block:
            milp_breaks += remove_page_breaks_in_paragraph(p)
            # 'Decision Variables' veya 'Objective Function' üzerindeki gereksiz keep_with_next / break'leri gevşet
            if txt.startswith("Decision Variables") or txt.startswith("Objective Function"):
                p.paragraph_format.page_break_before = False
    print(f"[OK] Bölüm 2.3 (Sayfa 4-6) içinde {milp_breaks} sayfa kırılması temizlendi.")

    # --- B) Sayfa 21 düzeltmesi: '5.8.' ile '6. Contribution' arası ---
    in_58_block = False
    sec58_breaks = 0
    for p in paragraphs:
        txt = p.text.strip()
        if txt.startswith("5.8."):
            in_58_block = True
            # 5.8 başlığı Tablo 7'nin hemen altında sıkışmasın diye gerekirse tek başına yeni sayfadan başlayabilir
            # Ama içindeki maddelerde bölünme/page break olmamalı
        elif txt.startswith("6.") and "Sustainable" in txt:
            in_58_block = False

        if in_58_block:
            sec58_breaks += remove_page_breaks_in_paragraph(p)
            p.paragraph_format.keep_together = False
            if not txt.startswith("5.8."):
                p.paragraph_format.keep_with_next = False
    print(f"[OK] Bölüm 5.8 (Sayfa 20-22) içinde {sec58_breaks} sayfa kırılması temizlendi.")

    # --- C) Sayfa 24 düzeltmesi: 'References' ile 'Use of AI Tools' arası ---
    in_refs = False
    ref_breaks = 0
    for p in paragraphs:
        txt = p.text.strip()
        if txt == "References":
            in_refs = True
            continue
        elif txt.startswith("Use of AI Tools"):
            in_refs = False

        if in_refs:
            ref_breaks += remove_page_breaks_in_paragraph(p)
            p.paragraph_format.keep_together = False
            p.paragraph_format.keep_with_next = False
            # Kaynakça satır aralıklarını hafifçe sıkılaştırarak 2 satırlık taşmayı önle
            if re.match(r"^\[\d+\]", txt):
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(2)
    print(f"[OK] References (Sayfa 23-25) içinde {ref_breaks} sayfa kırılması temizlendi.")

    # --- D) Ardışık boş paragrafları temizle (boş sayfa/aşırı boşluk sebebi) ---
    empty_deleted = 0
    prev_empty = False
    for p in list(doc.paragraphs):
        is_empty = (p.text.strip() == "") and (len(p._element.findall(".//" + qn("w:drawing"))) == 0)
        if is_empty and prev_empty:
            delete_paragraph(p)
            empty_deleted += 1
        else:
            prev_empty = is_empty
    print(f"[OK] {empty_deleted} adet ardışık boş paragraf silindi.")


def main():
    doc = Document(INPUT_DOCX)
    fix_table_6(doc)
    fix_sparse_pages(doc)
    doc.save(OUTPUT_DOCX)
    print(f"\nTamamlandı! Çıktı kaydedildi: {OUTPUT_DOCX}")


if __name__ == "__main__":
    main()