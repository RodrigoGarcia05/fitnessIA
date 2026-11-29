from typing import List
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle, Spacer
from reportlab.lib.units import cm
from reportlab.lib import colors
from urllib.parse import quote
import io
import re

def create_exercise_link(exercise_name: str) -> str:
    """Crea un enlace a YouTube para buscar videos del ejercicio especificado."""
    encoded_name = quote(exercise_name + " ejercicio técnica")
    return f"https://www.youtube.com/results?search_query={encoded_name}"

def create_equipment_link(equipment_name: str) -> str:
    """Crea un enlace a Google Videos para buscar videos del equipo especificado."""
    encoded_name = quote(equipment_name + " uso tutorial")
    return f"https://www.google.com/search?q={encoded_name}&tbm=vid"

def parse_markdown_table(markdown_text: str) -> List[List[str]]:
    """Parsea una tabla markdown y la convierte en lista de listas."""
    lines = markdown_text.strip().split('\n')
    table_data = []
    
    for line in lines:
        if line.startswith('|') and line.endswith('|'):
            cells = [cell.strip() for cell in line[1:-1].split('|')]
            
            is_separator_line = True
            for cell in cells:
                if cell and not re.match(r'^[- ]+$', cell):
                    is_separator_line = False
                    break
            
            if not is_separator_line:
                table_data.append(cells)
    
    return table_data

def create_pdf_from_markdown(content: str, title: str, doc_type: str = 'workout') -> bytes:
    """
    Convierte texto markdown a PDF.
    
    Args:
        content: Contenido markdown
        title: Título del documento
        doc_type: Tipo de documento ('workout' o 'food')
    """
    buffer = io.BytesIO()
    
    # Configurar documento PDF
    doc = SimpleDocTemplate(buffer, pagesize=A4, 
                           rightMargin=1*cm, leftMargin=1*cm,
                           topMargin=2*cm, bottomMargin=2*cm)
    
    styles = getSampleStyleSheet()
    
    # Estilos base
    monospace_style = ParagraphStyle(
        'Monospace',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=9,
        leading=11
    )
    
    header_style = ParagraphStyle(
        'Header',
        parent=styles['Heading1'],
        fontName='Courier-Bold',
        fontSize=14,
        spaceAfter=12,
        alignment=1
    )
    
    story = []
    
    # Agregar título
    story.append(Paragraph(title, header_style))
    story.append(Spacer(1, 20))
    
    # Procesamiento específico por tipo de documento
    if doc_type == 'workout':
        story.extend(process_workout_content(content))
    elif doc_type == 'food':
        story.extend(process_food_content(content))
    
    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()

def process_workout_content(content: str) -> List:
    """Procesa contenido de plan de entrenamiento."""
    elements = []
    styles = getSampleStyleSheet()
    
    # Estilos para workout
    subheader_style = ParagraphStyle(
        'Subheader',
        parent=styles['Heading2'],
        fontName='Courier-Bold',
        fontSize=11,
        spaceAfter=8,
        spaceBefore=12
    )
    
    monospace_style = ParagraphStyle(
        'Monospace',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=8,
        leading=10
    )
    
    exercise_link_style = ParagraphStyle(
        'ExerciseLinkStyle',
        parent=monospace_style,
        textColor=colors.HexColor('#1a73e8'),
        underline=1
    )
    
    equipment_link_style = ParagraphStyle(
        'EquipmentLinkStyle',
        parent=monospace_style,
        textColor=colors.HexColor('#0d652d'),
        underline=1
    )
    
    # Procesar contenido línea por línea
    lines = content.split('\n')
    i = 0
    
    while i < len(lines):
        line = lines[i].strip()
        
        if not line:
            i += 1
            continue
        
        # Detectar encabezados principales
        if line.startswith('# '):
            style = ParagraphStyle(
                'MainHeader',
                parent=styles['Heading1'],
                fontName='Courier-Bold',
                fontSize=12,
                spaceAfter=8,
                spaceBefore=12
            )
            elements.append(Paragraph(line[2:], style))
        
        # Detectar encabezados secundarios
        elif line.startswith('## '):
            elements.append(Paragraph(line[3:], subheader_style))
        
        # Detectar días de entrenamiento
        elif re.match(r'^Día \d+:', line):
            elements.append(Paragraph(line, subheader_style))
            elements.append(Spacer(1, 5))
        
        # Detectar tablas
        elif line.startswith('|') and '|' in line[1:]:
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                table_lines.append(lines[i])
                i += 1
            i -= 1
            
            table_data = parse_markdown_table('\n'.join(table_lines))
            
            if table_data and len(table_data) > 0:
                processed_table_data = []
                
                # Encabezado
                header_row = table_data[0]
                processed_header = [Paragraph(cell, monospace_style) for cell in header_row]
                processed_table_data.append(processed_header)
                
                # Filas de datos
                for row_idx in range(1, len(table_data)):
                    row = table_data[row_idx]
                    processed_row = []
                    
                    for col_idx, cell in enumerate(row):
                        if cell and cell.strip() and not re.match(r'^[- ]+$', cell.strip()):
                            if col_idx == 0:  # Ejercicio
                                youtube_url = create_exercise_link(cell)
                                cell_text = f'<a href="{youtube_url}" color="#1a73e8">{cell}</a>'
                                processed_cell = Paragraph(cell_text, exercise_link_style)
                            elif col_idx == 6:  # EQUIPO RECOMENDADO
                                google_url = create_equipment_link(cell)
                                cell_text = f'<a href="{google_url}" color="#0d652d">{cell}</a>'
                                processed_cell = Paragraph(cell_text, equipment_link_style)
                            elif col_idx == 5 and cell.strip():  # Alternativa
                                youtube_url = create_exercise_link(cell)
                                cell_text = f'<a href="{youtube_url}" color="#1a73e8">{cell}</a>'
                                processed_cell = Paragraph(cell_text, exercise_link_style)
                            else:
                                processed_cell = Paragraph(cell, monospace_style)
                        else:
                            processed_cell = Paragraph(cell, monospace_style)
                        
                        processed_row.append(processed_cell)
                    
                    processed_table_data.append(processed_row)
                
                # Anchos de columna
                col_widths = [
                    2.5*cm,  # Ejercicio
                    1.8*cm,  # Series x Reps
                    1.5*cm,  # Descanso
                    1.8*cm,  # Peso sugerido
                    3.5*cm,  # Técnica
                    2.5*cm,  # Alternativa
                    3.0*cm   # EQUIPO RECOMENDADO
                ]
                
                table = Table(processed_table_data, colWidths=col_widths, repeatRows=1)
                
                table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4a4a4a')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Courier-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 7),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
                    ('TOPPADDING', (0, 0), (-1, 0), 6),
                    
                    ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                    ('ALIGN', (0, 1), (0, -1), 'LEFT'),
                    ('ALIGN', (1, 1), (1, -1), 'CENTER'),
                    ('ALIGN', (2, 1), (2, -1), 'CENTER'),
                    ('ALIGN', (3, 1), (3, -1), 'CENTER'),
                    ('ALIGN', (4, 1), (4, -1), 'LEFT'),
                    ('ALIGN', (5, 1), (5, -1), 'LEFT'),
                    ('ALIGN', (6, 1), (6, -1), 'LEFT'),
                    
                    ('FONTNAME', (0, 1), (-1, -1), 'Courier'),
                    ('FONTSIZE', (0, 1), (-1, -1), 7),
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
                    ('BOTTOMPADDING', (0, 1), (-1, -1), 4),
                    ('TOPPADDING', (0, 1), (-1, -1), 4),
                    ('LEFTPADDING', (0, 0), (-1, -1), 4),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                    ('WORDWRAP', (0, 0), (-1, -1), True),
                    ('ROWBACKGROUNDS', (0, 1), (-1, -1), 
                     [colors.HexColor('#f8f8f8'), colors.HexColor('#f0f0f0')]),
                ]))
                
                elements.append(table)
                elements.append(Spacer(1, 15))
        
        # Listas
        elif line.startswith('- ') or line.startswith('* '):
            bullet_text = f"• {line[2:]}"
            elements.append(Paragraph(bullet_text, monospace_style))
            elements.append(Spacer(1, 4))
        
        # Texto normal
        else:
            elements.append(Paragraph(line, monospace_style))
            elements.append(Spacer(1, 6))
        
        i += 1
    
    # Nota solo para workout
    note_style = ParagraphStyle(
        'NoteStyle',
        parent=monospace_style,
        fontName='Courier-Oblique',
        fontSize=7,
        textColor=colors.grey
    )
    
    note_text = "Nota: Los ejercicios y equipos en color son enlaces a videos tutoriales. " \
                "Haz clic para ver demostraciones en YouTube/Google Videos."
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(note_text, note_style))
    
    return elements

def process_food_content(content: str) -> List:
    """Procesa contenido de plan alimenticio con formato especial."""
    elements = []
    styles = getSampleStyleSheet()
    
    # Estilos específicos para food
    meal_header_style = ParagraphStyle(
        'MealHeader',
        parent=styles['Heading2'],
        fontName='Courier-Bold',
        fontSize=11,
        spaceAfter=6,
        spaceBefore=12,
        textColor=colors.HexColor('#2c3e50'),
        borderPadding=5,
        borderColor=colors.HexColor('#95a5a6'),
        borderWidth=1,
        backColor=colors.HexColor('#ecf0f1')
    )
    
    meal_item_style = ParagraphStyle(
        'MealItem',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=9,
        leftIndent=20,
        spaceAfter=4,
        leading=12
    )
    
    section_style = ParagraphStyle(
        'Section',
        parent=styles['Heading3'],
        fontName='Courier-Bold',
        fontSize=10,
        spaceAfter=8,
        spaceBefore=15,
        textColor=colors.HexColor('#34495e')
    )
    
    normal_style = ParagraphStyle(
        'NormalFood',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=9,
        leading=12,
        spaceAfter=6
    )
    
    # Palabras clave para comidas
    meal_keywords = ["Desayuno", "Colación", "Comida", "Merienda", "Cena", "Almuerzo", "Snack"]
    section_keywords = ["Macronutrientes", "Calorías", "Distribución", "Estimación", "Recomendaciones"]
    
    # Procesar contenido línea por línea
    lines = content.split('\n')
    i = 0
    
    while i < len(lines):
        line = lines[i].strip()
        
        if not line:
            i += 1
            continue
        
        # Detectar encabezados principales
        if line.startswith('# '):
            style = ParagraphStyle(
                'FoodMainHeader',
                parent=styles['Heading1'],
                fontName='Courier-Bold',
                fontSize=13,
                spaceAfter=8,
                spaceBefore=10,
                textColor=colors.HexColor('#2c3e50'),
                alignment=1
            )
            elements.append(Paragraph(line[2:], style))
        
        # Detectar secciones de macronutrientes/calorías
        elif any(section in line for section in section_keywords):
            elements.append(Paragraph(line, section_style))
        
        # Detectar comidas principales
        elif any(meal in line for meal in meal_keywords):
            # Limpiar y formatear el encabezado de comida
            meal_line = line.replace(':', '').replace('-', '').strip()
            elements.append(Paragraph(meal_line, meal_header_style))
            elements.append(Spacer(1, 5))
            
            # Buscar descripción o items de la comida
            j = i + 1
            while j < len(lines) and lines[j].strip() and not any(meal in lines[j] for meal in meal_keywords):
                item_line = lines[j].strip()
                if item_line and not item_line.startswith('#'):
                    # Formatear items de comida
                    if item_line.startswith('-') or item_line.startswith('•') or item_line.startswith('*'):
                        item_text = item_line[1:].strip()
                        elements.append(Paragraph(f"• {item_text}", meal_item_style))
                    elif ':' in item_line:
                        parts = item_line.split(':', 1)
                        elements.append(Paragraph(f"<b>{parts[0]}:</b> {parts[1].strip()}", meal_item_style))
                    else:
                        elements.append(Paragraph(item_line, meal_item_style))
                j += 1
            
            i = j - 1
            elements.append(Spacer(1, 10))
        
        # Listas
        elif line.startswith('- ') or line.startswith('• ') or line.startswith('* '):
            bullet_text = f"• {line[2:]}"
            elements.append(Paragraph(bullet_text, normal_style))
        
        # Texto con dos puntos (formato clave: valor)
        elif ':' in line and len(line.split(':', 1)[0].strip()) < 30:
            parts = line.split(':', 1)
            key = parts[0].strip()
            value = parts[1].strip()
            elements.append(Paragraph(f"<b>{key}:</b> {value}", normal_style))
        
        # Texto normal
        else:
            elements.append(Paragraph(line, normal_style))
        
        i += 1
    
    return elements
