from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from src.database.models import Examination


def generate_exam_pdf(exam: Examination, include_answer_key: bool = False) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ExamTitle", parent=styles["Heading1"], alignment=1, fontSize=16, textColor=colors.HexColor("#102A43")
    )
    sub_style = ParagraphStyle(
        "ExamSub", parent=styles["Normal"], alignment=1, fontSize=11, textColor=colors.HexColor("#334E68")
    )
    sec_style = ParagraphStyle(
        "SecHead", parent=styles["Heading2"], fontSize=12, spaceBefore=12, spaceAfter=6, textColor=colors.HexColor("#1E3A8A")
    )
    q_style = ParagraphStyle("QText", parent=styles["Normal"], fontSize=10, leading=14, spaceAfter=4)
    opt_style = ParagraphStyle("OptText", parent=styles["Normal"], fontSize=9.5, leftIndent=18, leading=13)

    story = [
        Paragraph(exam.institution_name or "ExamCraft Institute", title_style),
        Paragraph(f"<b>{exam.title}</b>", sub_style),
        Paragraph(f"Subject: {exam.subject.name if exam.subject else ''}", sub_style),
        Spacer(1, 10),
    ]

    meta_table = Table(
        [[f"Duration: {exam.duration_minutes} Minutes", f"Maximum Marks: {exam.total_marks}"]],
        colWidths=[250, 250],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("LINEBELOW", (0, 0), (-1, 0), 1, colors.HexColor("#102A43")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.extend([meta_table, Spacer(1, 8)])
    if exam.instructions:
        story.append(Paragraph(f"<b>Instructions:</b> {exam.instructions}", q_style))
        story.append(Spacer(1, 8))

    ordered = sorted(exam.exam_questions, key=lambda eq: eq.question_order)
    current_section = None
    for idx, eq in enumerate(ordered, start=1):
        if eq.section_name != current_section:
            current_section = eq.section_name
            story.append(Paragraph(current_section, sec_style))
        q = eq.question
        story.append(
            Paragraph(f"<b>Q{idx}.</b> {q.question_text} <i>[{eq.marks} Marks]</i>", q_style)
        )
        if q.question_type == "MCQ":
            for opt in sorted(q.options, key=lambda o: o.option_label):
                story.append(Paragraph(f"({opt.option_label}) {opt.option_text}", opt_style))
        story.append(Spacer(1, 6))

    if include_answer_key:
        story.append(Spacer(1, 14))
        story.append(Paragraph("Answer Key & Reference Solutions (Educator Copy)", sec_style))
        for idx, eq in enumerate(ordered, start=1):
            q = eq.question
            story.append(
                Paragraph(
                    f"<b>Q{idx} ({q.difficulty} | {q.bloom_level}):</b> {q.reference_answer}",
                    q_style,
                )
            )

    doc.build(story)
    return buffer.getvalue()