"""Render a basic, self-contained PDF view of a four-part score."""

import math
import re
from pathlib import Path

from music21 import meter, note, pitch


PAGE_WIDTH = 612
PAGE_HEIGHT = 792
LEFT = 76
RIGHT = 552
MEASURE_WIDTH = (RIGHT - LEFT) / 4
STAFF_GAP = 7
SYSTEM_HEIGHT = 80
SYSTEMS_PER_PAGE = 2
LETTERS = ("C", "D", "E", "F", "G", "A", "B")


def _safe_text(value):
    value = str(value)
    replacements = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}
    for source, replacement in replacements.items():
        value = value.replace(source, replacement)
    return re.sub(r"[^\x20-\x7e]", "?", str(value))


def _pdf_string(value):
    return "(" + _safe_text(value).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _note_y(item, clef_name, bottom):
    base = pitch.Pitch("E4" if clef_name == "treble" else "G2")
    current = item.pitch
    step = (current.octave * 7 + LETTERS.index(current.step)) - (
        base.octave * 7 + LETTERS.index(base.step)
    )
    return bottom + step * STAFF_GAP / 2


def _draw_note(item, x, bottom, clef_name):
    y = _note_y(item, clef_name, bottom)
    commands = []
    staff_top = bottom + 4 * STAFF_GAP
    if y > staff_top:
        for ledger in range(int(staff_top + STAFF_GAP), int(y) + 1, STAFF_GAP * 2):
            commands.append(f"0 0 0 RG 0.5 w {x - 5:.2f} {ledger:.2f} m {x + 7:.2f} {ledger:.2f} l S")
    elif y < bottom:
        for ledger in range(int(bottom - STAFF_GAP), int(y) - 1, -STAFF_GAP * 2):
            commands.append(f"0 0 0 RG 0.5 w {x - 5:.2f} {ledger:.2f} m {x + 7:.2f} {ledger:.2f} l S")
    commands.append("q 0 0 0 rg 0 0 0 RG")
    # A rotated ellipse makes a compact notehead with PDF path primitives.
    commands.append(f"{x - 3:.2f} {y - 1:.2f} m {x - 1:.2f} {y - 4:.2f} {x + 5:.2f} {y - 3:.2f} {x + 4:.2f} {y:.2f} c")
    commands.append(f"{x + 3:.2f} {y + 3:.2f} {x - 2:.2f} {y + 2:.2f} {x - 3:.2f} {y - 1:.2f} c")
    if item.duration.quarterLength >= 2:
        commands.append("S")
    else:
        commands.append("f")
    if item.duration.quarterLength < 4:
        stem_x = x + 3.5
        commands.append(f"0 0 0 RG 0.8 w {stem_x:.2f} {y:.2f} m {stem_x:.2f} {y + 30:.2f} l S")
    accidental = item.pitch.accidental
    if accidental:
        sign = "#" if accidental.alter > 0 else "b" if accidental.alter < 0 else "n"
        commands.append(f"BT /F1 9 Tf {x - 12:.2f} {y - 3:.2f} Td {_pdf_string(sign)} Tj ET")
    commands.append("Q")
    return "\n".join(commands)


def _time_signature_length(score):
    signature = score.recurse().getElementsByClass(meter.TimeSignature).first()
    return float(signature.barDuration.quarterLength) if signature else 4.0


def _systems(score):
    measure_length = _time_signature_length(score)
    all_notes = [
        (float(item.getOffsetInHierarchy(part)), part, item)
        for part in score.parts
        for item in part.recurse().notes
        if isinstance(item, note.Note)
    ]
    if not all_notes:
        raise ValueError("The score contains no notes to export")
    duration = max(offset + float(item.duration.quarterLength) for offset, _, item in all_notes)
    measures_per_system = 4
    system_length = measure_length * measures_per_system
    systems = []
    for start in range(max(1, math.ceil(duration / system_length))):
        begin = start * system_length
        systems.append((begin, begin + system_length))
    return systems, all_notes, measure_length


def _draw_system(score, start, end, all_notes, measure_length, top):
    commands = []
    for index, part in enumerate(score.parts[:4]):
        staff_top = top - index * SYSTEM_HEIGHT
        bottom = staff_top - 4 * STAFF_GAP
        clef_name = "treble" if (part.partName or "").startswith(("Soprano", "Alto")) else "bass"
        commands.append(f"BT /F1 10 Tf 28 {bottom + 10:.2f} Td {_pdf_string(part.partName or f'Part {index + 1}')} Tj ET")
        for line in range(5):
            y = bottom + line * STAFF_GAP
            commands.append(f"0 0 0 RG 0.5 w {LEFT} {y:.2f} m {RIGHT} {y:.2f} l S")
        commands.append(f"0 0 0 RG 0.6 w {LEFT} {bottom:.2f} m {LEFT} {bottom + 4 * STAFF_GAP:.2f} l S")
        for bar in range(1, 5):
            x = LEFT + bar * MEASURE_WIDTH
            commands.append(f"0 0 0 RG 0.5 w {x:.2f} {bottom:.2f} m {x:.2f} {bottom + 4 * STAFF_GAP:.2f} l S")
        commands.append(f"BT /F1 8 Tf 34 {bottom + 43:.2f} Td {_pdf_string('Treble' if clef_name == 'treble' else 'Bass')} Tj ET")
        for offset, note_part, item in all_notes:
            if note_part is not part or offset < start or offset >= end:
                continue
            x = LEFT + (offset - start) / measure_length * MEASURE_WIDTH
            commands.append(_draw_note(item, x, bottom, clef_name))
    return "\n".join(commands)


def export_pdf(score, destination):
    """Write a lightweight score PDF without invoking an engraving program."""
    systems, all_notes, measure_length = _systems(score)
    pages = []
    for page_start in range(0, len(systems), SYSTEMS_PER_PAGE):
        page_systems = systems[page_start:page_start + SYSTEMS_PER_PAGE]
        commands = ["0 0 0 rg"]
        title = score.metadata.title if score.metadata and score.metadata.title else "Choir arrangement"
        commands.extend([
            f"BT /F1 16 Tf {LEFT} 754 Td {_pdf_string(title)} Tj ET",
            "BT /F1 8 Tf 34 32 Td (Draft score - review pitches, rhythm and layout) Tj ET",
        ])
        for row, (start, end) in enumerate(page_systems):
            commands.append(_draw_system(score, start, end, all_notes, measure_length, 690 - row * 330))
        pages.append("\n".join(commands).encode("ascii", "replace"))

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    page_ids = []
    for content in pages:
        content_id = len(objects) + 1
        objects.append(b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream")
        page_id = len(objects) + 1
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents "
                       + str(content_id).encode() + b" 0 R >>")
        page_ids.append(page_id)
    objects[1] = b"<< /Type /Pages /Kids [" + b" ".join(f"{page_id} 0 R".encode() for page_id in page_ids) + b"] /Count " + str(len(page_ids)).encode() + b" >>"

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode())
        output.extend(body)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode())
    Path(destination).write_bytes(output)
