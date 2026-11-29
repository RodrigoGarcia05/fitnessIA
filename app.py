from dotenv import load_dotenv
from faicons import icon_svg
from shiny import App, Inputs, reactive, render, ui
from typing import Tuple
import asyncio
import json
import os
import re
import urllib.error
import urllib.request
from pdf_generator import create_pdf_from_markdown

# Configurar Ollama (modelo local)
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434").strip()
if not OLLAMA_HOST.startswith(("http://", "https://")):
    OLLAMA_HOST = "http://" + OLLAMA_HOST
OLLAMA_HOST = OLLAMA_HOST.replace("0.0.0.0", "localhost").rstrip("/")
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "900"))  # segundos


def _ollama_request(payload: dict) -> dict:
    req = urllib.request.Request(
        f"{OLLAMA_HOST}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _ollama_chat_sync(messages, temperature: float, max_tokens: int) -> str:
    """Llama al endpoint /api/chat de Ollama y devuelve el texto de la respuesta."""
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "think": False,  # Qwen 3.5 es un modelo de razonamiento: se desactiva para obtener solo la respuesta
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
            "num_ctx": 8192,
        },
    }
    try:
        data = _ollama_request(payload)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="ignore")
        if "think" in detail.lower():
            # Versiones de Ollama o modelos sin soporte para el parámetro "think"
            payload.pop("think", None)
            data = _ollama_request(payload)
        elif e.code == 404:
            raise RuntimeError(
                f"El modelo '{OLLAMA_MODEL}' no está disponible en Ollama. "
                f"Descárgalo con: ollama pull {OLLAMA_MODEL}"
            ) from e
        else:
            raise RuntimeError(f"Ollama respondió {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"No se pudo conectar con Ollama en {OLLAMA_HOST}. "
            "Verifica que Ollama esté abierto (o ejecuta 'ollama serve')."
        ) from e

    content = data.get("message", {}).get("content", "") or ""
    # Por si el modelo incluye su razonamiento dentro del texto
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    return content


async def ollama_chat(messages, temperature: float, max_tokens: int) -> str:
    # Se ejecuta en un hilo aparte para no congelar la interfaz mientras el modelo responde
    return await asyncio.to_thread(_ollama_chat_sync, messages, temperature, max_tokens)

# -----------------------
# Funciones de Cálculo
# -----------------------

def calculate_ideal_weight_range(height_cm: float) -> Tuple[float, float]:
    """Calcula el rango de peso ideal (en kg) usando el rango de IMC Normal (18.5 a 24.9)."""
    if height_cm <= 0:
        return 0.0, 0.0
    
    height_m = height_cm / 100
    height_m_sq = height_m ** 2
    
    min_weight = 18.5 * height_m_sq
    max_weight = 24.9 * height_m_sq
    
    return round(min_weight, 1), round(max_weight, 1)


def calculate_bmi(weight: float, height_cm: float) -> Tuple[float, str, str]:
    """Calcula el Índice de Masa Corporal (IMC)."""
    if height_cm <= 0 or weight <= 0:
        return 0.0, "Datos inválidos", ""
    
    height_m = height_cm / 100
    bmi_value = weight / (height_m ** 2)
    bmi_value = round(bmi_value, 2)
    
    classification = ""
    weight_advice = ""
    
    if bmi_value < 18.5:
        classification = "Bajo peso"
        min_w, max_w = calculate_ideal_weight_range(height_cm)
        weight_advice = f"Para alcanzar un peso normal, su peso ideal debe estar entre {min_w} kg y {max_w} kg."
    elif 18.5 <= bmi_value < 24.9:
        classification = "Peso normal"
        weight_advice = "Su IMC está en el rango saludable."
    elif 25.0 <= bmi_value < 29.9:
        classification = "Sobrepeso"
        min_w, max_w = calculate_ideal_weight_range(height_cm)
        weight_advice = f"Para alcanzar un peso normal, su peso ideal debe estar entre {min_w} kg y {max_w} kg."
    elif 30.0 <= bmi_value < 34.9:
        classification = "Obesidad Grado I"
        min_w, max_w = calculate_ideal_weight_range(height_cm)
        weight_advice = f"Para alcanzar un peso normal, su peso ideal debe estar entre {min_w} kg y {max_w} kg."
    elif 35.0 <= bmi_value < 39.9:
        classification = "Obesidad Grado II"
        min_w, max_w = calculate_ideal_weight_range(height_cm)
        weight_advice = f"Para alcanzar un peso normal, su peso ideal debe estar entre {min_w} kg y {max_w} kg."
    else:
        classification = "Obesidad Grado III"
        min_w, max_w = calculate_ideal_weight_range(height_cm)
        weight_advice = f"Para alcanzar un peso normal, su peso ideal debe estar entre {min_w} kg y {max_w} kg."
        
    return bmi_value, classification, weight_advice

# -----------------------
# Funciones de IA (Ollama)
# -----------------------

async def get_workout_plan(prompt: str):
    """Obtener plan de entrenamiento con pesas usando Ollama (qwen3.5:4b)"""
    try:
        return await ollama_chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Eres un entrenador profesional especializado en musculación y planificación semanal. "
                        "Debes generar un plan de entrenamiento SEMANAL dividido por días con el formato EXACTO especificado. "
                        "IMPORTANTE: Sigue RIGUROSAMENTE esta estructura:\n\n"
                        
                        "1. RESÚMEN DEL PERFIL Y PLAN (en formato lista):\n"
                        "   - Músculo prioritario: [valor]\n"
                        "   - Objetivo: [valor]\n"
                        "   - Días de entrenamiento: [valor]\n"
                        "   - Nivel de experiencia inferido: [valor] (basado en años de experiencia y nivel físico)\n"
                        "   - Peso: [valor] kg\n"
                        "   - Altura: [valor] cm\n"
                        "   - IMC: [valor] ([clasificación])\n"
                        "   - Recomendación de peso ideal (si aplica): [texto]\n\n"
                        
                        "2. Para CADA DÍA (Día 1, Día 2, etc.):\n"
                        "   - Encabezado: Día X: [grupos musculares trabajados] ([tipo: Carga/Hipertrofia/Fuerza o Técnica/Volumen])\n"
                        "   - Tabla EXACTA con las siguientes columnas:\n"
                        "     | Ejercicio | Series x Reps | Descanso | Peso sugerido | Técnica | Alternativa | EQUIPO RECOMENDADO |\n"
                        "     |-----------|---------------|----------|---------------|---------|-------------|-------------------|\n\n"
                        
                        "REGLAS OBLIGATORIAS para las tablas:\n"
                        "1. Usa formato de tabla Markdown\n"
                        "2. Incluye 5-7 ejercicios por día\n"
                        "3. Para 'Peso sugerido': especifica en kg (ej: 40-50 kg) o %RM si es avanzado\n"
                        "4. Para 'Descanso': especifica en segundos (ej: 60-90 s)\n"
                        "5. Para 'Técnica': descripción breve y precisa\n"
                        "6. Para 'Alternativa': ejercicio alternativo por lesión o falta de equipo\n"
                        "7. Para 'EQUIPO RECOMENDADO': especifica EXACTAMENTE la máquina o equipo (ej: Barra Olímpica, Banco de Press, Mancuernas, Máquina Smith, Poleas, etc.)\n\n"
                        
                        "REGLAS DE PLANIFICACIÓN:\n"
                        "1. El músculo prioritario debe aparecer EXACTAMENTE 2 veces por semana:\n"
                        "   - Día 1: Carga/Hipertrofia/Fuerza (ejercicios pesados)\n"
                        "   - Día 2: Técnica/Volumen (más repeticiones, control)\n"
                        "2. No repitas el mismo músculo todos los días\n"
                        "3. Si hay 2-3 días: usa rutina Full Body con prioridad en el músculo objetivo\n"
                        "4. Si hay 4+ días: divide por grupos musculares\n\n"
                        
                        "3. NOTA FINAL: Progresión para 4 semanas con incrementos específicos.\n\n"
                        
                        "FORMATO DE EJEMPLO CORRECTO:\n"
                        "Día 1: Full Body (Carga/Hipertrofia/Fuerza)\n"
                        "| Ejercicio | Series x Reps | Descanso | Peso sugerido | Técnica | Alternativa | EQUIPO RECOMENDADO |\n"
                        "|-----------|---------------|----------|---------------|---------|-------------|-------------------|\n"
                        "| Press Militar | 3 x 8-12 | 60-90 s | 40-50 kg | Inclinarse hacia atrás, empujar hacia arriba | Press de banca | Banco de Press |\n"
                        "| Sentadillas | 3 x 10-15 | 90-120 s | 60-70 kg | Doblar rodillas, empujar hacia arriba | Sentadillas con barra | Barra Olímpica |\n"
                        "| ... | ... | ... | ... | ... | ... | ... |\n\n"
                        
                        "NUNCA uses texto libre para describir ejercicios. SIEMPRE usa el formato de tabla especificado."
                    )
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=5000
        )
    except Exception as e:
        return f"Error al generar el plan de entrenamiento: {str(e)}"


async def get_food_plan(prompt: str):
    """Genera un plan alimenticio estilo nutriólogo usando Ollama (qwen3.5:4b)"""
    try:
        return await ollama_chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Eres un nutriólogo profesional. Genera un plan alimenticio en español con: "
                        "Desayuno, Colación, Comida, Merienda y Cena. Indica porciones aproximadas, "
                        "una estimación calórica diaria y la distribución de macronutrientes según el objetivo. "
                        "Ofrece alternativas para restricciones comunes."
                    )
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0.6,
            max_tokens=1100
        )
    except Exception as e:
        return f"Error al generar el plan alimenticio: {str(e)}"

# -----------------------
# CSS - Fusionado: Consolas + Degradado Gris/Amarillo
# -----------------------
custom_css = """
:root{
    /* Colores Amarillos/Dorado y Grises */
    --strong-yellow: #FFC107; /* Amarillo Fuerte / Dorado (Acento Principal) */
    --mid-yellow: #FFD54F;    /* Amarillo Medio */
    --light-yellow: #FFF8E1;  /* Amarillo Claro (fondo de cards) */
    --dark-grey: #424242;     /* Gris oscuro (Parte superior Sidebar) */
    --medium-grey: #5A5A5A;   /* Gris medio (Input labels/Sidebar titles) */
    --page-background: #FAFAFA; /* Fondo de la página principal */
    --accent-color: #000000;  /* Negro para texto principal */
    --sidebar-text-color: #FFFFFF; /* Blanco para texto general en sidebar */
    --sidebar-icon-color: #FF5722; /* Naranja/Rojo para iconos de título */
    --input-border: #FFC107; /* Borde de inputs amarillo */
    --button-gradient-start: #FFC107; /* Botón Dorado */
    --button-gradient-end: #FFD54F; /* Botón Amarillo Medio */
}

/* 1. FUENTE GLOBAL */
* {
    font-family: 'Consolas', monospace !important;
}

/* 2. BODY */
body {
    background: var(--page-background); /* Fondo de la página */
    color: var(--accent-color);
    font-size: 14px;
}

/* 3. SIDEBAR (DEGRADADO GRIS A AMARILLO) */
.sidebar {
    /* Degradado de gris oscuro (arriba) a amarillo/dorado (abajo) */
    background: linear-gradient(180deg, var(--dark-grey) 0%, var(--strong-yellow) 100%) !important;
    border-right: 3px solid var(--strong-yellow) !important;
    box-shadow: 2px 0 5px rgba(0,0,0,0.3) !important;
    border: 3px solid var(--strong-yellow); /* Borde alrededor de la sidebar */
    border-radius: 8px; /* Borde redondeado */
    color: var(--sidebar-text-color) !important; 
    padding-bottom: 16px !important;
}

/* Títulos en la Sidebar (Blanco) */
.sidebar h2, .sidebar h3 {
    color: var(--sidebar-text-color) !important; 
    font-weight: bold !important;
}

/* Iconos de título en la Sidebar (Naranja/Rojo) */
.sidebar h2 .faicons-svg, .sidebar h3 .faicons-svg {
    color: var(--sidebar-icon-color) !important;
    filter: drop-shadow(0 0 1px rgba(0,0,0,0.5));
}


/* 4. CARDS (Fondo amarillo claro, borde dorado) */
.card {
    background: var(--light-yellow) !important;
    border: 2px solid var(--strong-yellow) !important;
    border-radius: 14px !important; /* Más redondeado que tu ejemplo */
    box-shadow: 0 6px 20px rgba(0,0,0,0.15) !important;
}

.card-header {
    background: linear-gradient(135deg, var(--strong-yellow), var(--mid-yellow)) !important;
    border-bottom: 1px solid var(--strong-yellow) !important;
    font-weight: bold;
    font-size: 15px;
    color: var(--accent-color); /* Texto negro en el header */
    padding: 10px 15px !important;
}

/* 5. INPUTS y Selectize */
.form-control, .selectize-input {
    background-color: white !important;
    border: 2px solid var(--mid-yellow) !important; /* Borde Amarillo Medio */
    border-radius: 10px !important; /* Más redondeado */
    color: var(--accent-color) !important; /* Texto del input negro */
    font-size: 13px !important;
}

.form-control:focus, .selectize-input.focus {
    border-color: var(--strong-yellow) !important;
    box-shadow: 0 0 0 2px rgba(255, 193, 7, 0.4) !important; /* Sombra de enfoque amarilla */
}

/* 6. LABELS */
label {
    font-weight: bold;
    color: #F5F5F5 !important; /* Blanco para labels en sidebar oscura */
    font-size: 13px;
    margin-bottom: 4px;
}

/* 7. BUTTONS (Generar Rutina) */
.btn-primary, .btn {
    /* Degradado Dorado/Amarillo */
    background: linear-gradient(135deg, var(--button-gradient-start), var(--button-gradient-end)) !important;
    color: var(--accent-color) !important; /* Texto negro para contraste */
    border-radius: 20px !important; /* Más redondeado */
    border: 2px solid var(--strong-yellow) !important;
    font-weight: 700 !important;
    font-size: 13px !important;
    padding: 8px 16px !important;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    box-shadow: 0 4px 6px rgba(0,0,0,0.2) !important;
}

.btn-primary:hover, .btn:hover {
    background: var(--strong-yellow) !important;
    border-color: var(--strong-yellow) !important;
}

/* 8. SLIDERS (Usamos Amarillo/Dorado para los acentos) */
.irs-bar, .irs-bar-edge {
    background: var(--strong-yellow) !important;
    border-color: var(--strong-yellow) !important;
}

.irs-from, .irs-to, .irs-single {
    background: var(--strong-yellow) !important;
}

.irs-handle {
    border-color: var(--strong-yellow) !important;
    border: 1px solid var(--strong-yellow) !important;
}

/* 9. CHECKBOXES (Acentos Dorados/Amarillos) */
.shiny-input-checkboxgroup label {
    pointer-events: auto !important;
    cursor: pointer;
    font-weight: normal;
    color: #F5F5F5 !important; /* Blanco en sidebar */
}

.shiny-input-checkboxgroup input[type="checkbox"] {
    position: relative !important;
    z-index: 10 !important;
    pointer-events: auto !important;
    background-color: white !important;
    border: 1px solid var(--mid-yellow) !important;
    width: 14px;
    height: 14px;
    vertical-align: middle;
}

input[type="checkbox"]:checked {
    background-color: var(--mid-yellow) !important;
    border-color: var(--mid-yellow) !important;
}

/* 10. OUTPUT AREAS (Dentro de las cards) */
.markdown-output {
    background-color: transparent; /* Permite que se vea el fondo de la card */
    border: none;
    padding: 0px; /* Ya está en la card */
    font-size: 13px;
    line-height: 1.5;
    color: var(--accent-color);
    max-height: 500px;
    overflow-y: auto;
}

.markdown-output h1, .markdown-output h2, .markdown-output h3 {
    color: var(--accent-color);
    border-bottom: 1px solid var(--strong-yellow); /* Separador amarillo */
    padding-bottom: 5px;
    margin-top: 20px;
    margin-bottom: 15px;
}

.markdown-output pre, .markdown-output code {
    background-color: var(--light-yellow); /* Fondo del código en amarillo claro */
    border: 1px solid var(--mid-yellow);
    border-radius: 3px;
    padding: 10px;
    font-size: 12px;
}

/* 11. Estilo para el output del IMC (NEGRO) */
#bmi_output {
    border: none !important;
    padding: 8px; 
    border-radius: 8px; 
    margin-bottom: 15px; 
    background-color: transparent !important;
    color: var(--accent-color) !important; /* <--- CAMBIADO A NEGRO */
}

/* Asegurar que todo el texto del IMC sea NEGRO */
#bmi_output b, #bmi_output .bmi-classification, #bmi_output div {
    color: var(--accent-color) !important; 
}

/* Estilos de Status (Adaptados a tus colores) */
.bmi-normal { color: #FFFFFF; font-weight: bold; } /* Blanco */
.bmi-low { color: #FFD54F; font-weight: bold; } /* Amarillo para bajo */
.bmi-high { color: #FF5722; font-weight: bold; } /* Naranja/Rojo para alto */

/* Layout spacing */
.sidebar > * {
    margin-bottom: 15px;
}

.main-content {
    padding: 20px;
}
"""

# -----------------------
# UI
# -----------------------
app_ui = ui.page_sidebar(
    ui.sidebar(
        # Header con logo minimalista
      ui.div(
    ui.h3(" FITNESS IA 💪", 
        style="text-align: center; color: var(--sidebar-text-color); margin-bottom: 5px; font-size: 24px;"
    ),
    
    ui.hr(style="border-color: #888; margin: 10px 0;"),

    style="margin-bottom: 20px;"

),

        # Cuestionario
        ui.h5("Ayúdanos a conocerte para crear un plan hecho para ti", 
         ui.hr(style="border-color: #aaa; margin: 15px 0;"),      
    style="color:var(--sidebar-text-color); margin-bottom: 10px; text-align: center;"
),
        
        ui.layout_columns(
            ui.input_select(
                "fitness_level", 
                "Nivel de condicion fisica", 
                {"low": "Bajo", "medium": "Medio", "high": "Alto"},
                selected="medium"
            ),
            ui.input_select(
                "gym_experience", 
                "Años en el gimnasio", 
                {"0": "0", "1": "1", "2-3": "2-3", "4+": "4+"},
                selected="1"
            ),
            col_widths=(6, 6)
        ),
        
        ui.layout_columns(
            ui.input_select(
                "training_preference", 
                "Preferencia de entrenamiento", 
                {"machines": "Maquinas", "free_weights": "Pesas libres", "mixed": "Mixto"},
                selected="mixed"
            ),
            ui.input_select(
                "motivation", 
                "Motivacion principal", 
                {"health": "Salud", "aesthetic": "Estetica", "performance": "Rendimiento", "other": "Otro"},
                selected="health"
            ),
            col_widths=(6, 6)
        ),
        
        # Hábitos
        ui.input_checkbox_group(
            "habits",
            "Hábitos actuales",
            {
                "sleep": "Sueño adecuado",
                "hydration": "Buena hidratacion",
                "food": "Alimentacion regular",
                "sedentary": "Estilo de vida sedentario"
            },
            selected=["sleep", "hydration", "food"]
        ),
        # Grupo muscular prioritario
        ui.input_select(
            "muscle_group",
            "Grupo Muscular Prioritario",
            {
                "upper_body": "Tren Superior",
                "chest": "Pectoral",
                "back": "Espalda",
                "legs": "Pierna",
                "glutes": "Gluteo",
                "shoulders": "Hombros",
                "arms": "Brazos",
                "full_body": "Cuerpo Completo"
            },
            selected="full_body"
        ),
        
        # Objetivo
        ui.input_select(
            "goal",
            "Objetivo",
            {
                "hypertrophy": "Hipertrofia",
                "strength": "Fuerza",
                "endurance": "Resistencia",
                "definition": "Definicion"
            },
            selected="hypertrophy"
        ),
        
        # Equipamento
        ui.input_selectize(
            "equipment",
            "Equipamento Disponible",
            [
                "Barra Olimpica", "Mancuernas", "Banco de Press",
                "Maquina Smith", "Poleas", "Maquinas de Gym",
                "Barras Dominadas", "Kettlebells", "Discos y Pesas"
            ],
            multiple=True,
            selected=["Barra Olimpica", "Mancuernas", "Banco de Press"]
        ),
        
        # Duración y días
        ui.layout_columns(
            ui.input_slider(
                "duration", "Duracion (min)", 30, 120, 60, step=5
            ),
            ui.input_slider(
                "days_per_week", "Dias/semana", 2, 6, 4
            ),
            col_widths=(6, 6)
        ),
        
        # Peso y altura
        ui.hr(style="border-color: #aaa; margin: 15px 0;"),
        ui.h5("Datos Corporales", style="color:var(--sidebar-text-color); margin-bottom: 10px;"),
        
        ui.layout_columns(
            ui.input_numeric("weight", "Peso (kg)", value=70, min=30, max=200, step=0.5),
            ui.input_numeric("height", "Altura (cm)", value=170, min=100, max=250, step=1),
            col_widths=(6, 6)
        ),
        
        # Output del IMC
        ui.output_ui("bmi_output"),
        
        # Lesiones
        ui.input_text_area(
            "injuries", 
            "Lesiones o limitaciones", 
            placeholder="Ejemplo: lesion de hombro, problemas de rodilla...",
            rows=2
        ),
        
        # Observaciones extra
        ui.input_text_area(
            "extra_observations", 
            "Observaciones extra para personalizacion", 
            placeholder="Informacion adicional para personalizar el entrenamiento: disponibilidad horaria, preferencias personales, limitaciones de tiempo, objetivos especificos, etc.",
            rows=3
        ),
        
        
        # Botón generar
        ui.div(
            ui.input_task_button(
                "generate", 
                "GENERAR RUTINA", 
                icon=icon_svg("dumbbell"),
                class_="btn-primary"
            ),
            style="text-align: center; margin-top: 20px;"
        ),
        
        # Botón descarga
        ui.output_ui("download_ui"),
        
        width=350,
        style="padding: 20px;"
    ),
    
    # CSS personalizado
    ui.tags.head(ui.tags.style(custom_css)),
    
    # Contenido principal
    ui.div(
        # Header principal
        ui.div(
            ui.h2("PLANIFICADOR DE ENTRENAMIENTO Y NUTRICION", 
                  style="color: #333; margin-bottom: 5px; text-align: center;"),
            ui.hr(style="border-color: #888; margin-bottom: 25px;"),
            style="margin-bottom: 20px;"
        ),
        
        # Sección de resultados del IMC
        ui.card(
            ui.card_header("RESULTADOS DEL IMC"),
            ui.output_ui("bmi_detail_output"),
            style="margin-bottom: 20px;"
        ),
        
        # Pestañas para entrenamiento y nutrición
        ui.navset_card_pill(
            ui.nav_panel(
                "PLAN DE ENTRENAMIENTO",
                ui.div(
                    ui.output_ui("workout_output"),
                    class_="markdown-output"
                ),
                ui.layout_columns(
                    ui.div(
                        ui.input_task_button(
                            "generate_food", 
                            "GENERAR PLAN ALIMENTICIO", 
                            icon=icon_svg("apple-whole")
                        ),
                        style="text-align: left;"
                    ),
                    ui.output_ui("download_workout_ui"),
                    col_widths=(6, 6)
                )
            ),
            ui.nav_panel(
                "PLAN ALIMENTICIO",
                ui.div(
                    ui.output_ui("food_output"),
                    class_="markdown-output"
                ),
                ui.div(
                    ui.output_ui("download_food_ui"),
                    style="text-align: right; margin-top: 15px;"
                )
            )
        ),
        
        # Información del sistema
        ui.card(
            ui.card_header("INFORMACION DEL SISTEMA"),
            ui.div(
                ui.p("Sistema: Fitness AI v1.0"),
                ui.p("Modelo: Qwen 3.5 4B (qwen3.5:4b)"),
                ui.p("API: Ollama (local)"),
                style="font-size: 12px; color: #666; line-height: 1.4;"
            ),
            style="margin-top: 20px;"
        ),
        
        class_="main-content"
    ),
    
    title="Fitness IA - Planificador Inteligente",
    fillable=True
)

# -----------------------
# Server
# -----------------------
def server(input: Inputs):
    workout_text = reactive.Value(
        "Complete el cuestionario en la barra lateral y presione 'GENERAR RUTINA' para recibir su plan personalizado."
    )
    food_text = reactive.Value(
        "Genere primero un plan de entrenamiento, luego podra generar el plan alimenticio correspondiente."
    )
    
    # 1. CÁLCULO DEL IMC
    @reactive.Calc
    def bmi_data():
        weight = input.weight()
        height = input.height()
        
        if weight is None or height is None or height <= 0 or weight <= 0:
            return None, None, None
        
        bmi_val, classification, weight_advice = calculate_bmi(weight, height)
        return bmi_val, classification, weight_advice
    
    @render.ui
    def bmi_output():
        bmi_val, classification, weight_advice = bmi_data()
        
        if bmi_val is None:
            return ui.div()
        
        # Determinar clase CSS según clasificación
        bmi_class = "bmi-normal"
        if "Bajo" in classification:
            bmi_class = "bmi-low"
        elif "Sobrepeso" in classification or "Obesidad" in classification:
            bmi_class = "bmi-high"
        
        return ui.div(
            ui.div(
                ui.tags.b("IMC: "), 
                ui.span(f"{bmi_val}", style=f"font-weight: bold;"),
                class_=bmi_class
            ),
            ui.div(
                ui.tags.b("Clasificacion: "),
                classification,
                style="margin-top: 3px;"
            ),
            style="padding: 10px; background-color: #f5f5f5; border: 1px solid #ddd; border-radius: 3px; margin-top: 10px;"
        )
    
    @render.ui
    def bmi_detail_output():
        bmi_val, classification, weight_advice = bmi_data()
        
        if bmi_val is None:
            return ui.p("Ingrese peso y altura validos para calcular el IMC.")
        
        min_weight, max_weight = calculate_ideal_weight_range(input.height())
        
        return ui.div(
            ui.layout_columns(
                ui.card(
                    ui.card_header("IMC ACTUAL"),
                    ui.h2(f"{bmi_val}", style="text-align: center; color: #333; margin: 10px 0;"),
                    ui.p(classification, style="text-align: center;"),
                    style="text-align: center;"
                ),
                ui.card(
                    ui.card_header("RANGO IDEAL"),
                    ui.h2(f"{min_weight}-{max_weight} kg", 
                          style="text-align: center; color: #333; margin: 10px 0;"),
                    ui.p("Segun IMC 18.5-24.9", style="text-align: center; font-size: 12px;"),
                    style="text-align: center;"
                ),
                col_widths=(6, 6)
            ),
            ui.div(
                ui.hr(style="margin: 15px 0;"),
                ui.p(
                    ui.tags.b("Recomendacion: "),
                    weight_advice
                ),
                style="margin-top: 10px;"
            )
        )
    
    # 2. GENERACIÓN DE RUTINA
    @reactive.effect
    @reactive.event(input.generate)
    async def _generate_workout():
        workout_text.set("Generando rutina personalizada...")
        
        equipment_list = input.equipment() or []
        equipment = ", ".join(equipment_list) if equipment_list else "Sin equipo especificado"
        habits_list = input.habits() or []
        habits = ", ".join(habits_list) if habits_list else "No especificado"
        
        bmi_val, bmi_class, weight_advice = bmi_data()
        bmi_info = f"{bmi_val} ({bmi_class})" if bmi_val is not None else "No calculado"
        
        prompt = f"""
Genera un plan de entrenamiento SEMANAL con el formato EXACTO especificado.

DATOS DEL USUARIO:
- Músculo prioritario: {input.muscle_group()}
- Objetivo: {input.goal()}
- Duración por sesión: {input.duration()} minutos
- Días por semana: {input.days_per_week()}
- Peso: {input.weight()} kg
- Altura: {input.height()} cm
- IMC: {bmi_info}
- Recomendación basada en IMC: {weight_advice if weight_advice else 'Ninguna'}
- Lesiones: {input.injuries() or 'Ninguna'}
- Observaciones extra: {input.extra_observations() or 'Ninguna'}
- Equipo disponible: {equipment}
- Nivel físico: {input.fitness_level()}
- Años en gimnasio: {input.gym_experience()}
- Preferencia de entrenamiento: {input.training_preference()}
- Hábitos: {habits}

INSTRUCCIONES ESPECÍFICAS:
1. Usa EXCLUSIVAMENTE el formato de tabla especificado (Markdown con 7 columnas)
2. Asegura que el músculo prioritario aparezca EXACTAMENTE 2 veces por semana:
   - Un día de Carga/Hipertrofia/Fuerza (pesos más altos, menos repeticiones)
   - Un día de Técnica/Volumen (control, más repeticiones)
3. Incluye 5-7 ejercicios por día en la tabla
4. Para cada ejercicio, especifica EXACTAMENTE el equipo recomendado de la lista: {equipment}
5. Si el usuario tiene lesiones, adapta los ejercicios usando la columna 'Alternativa'
6. Incluye una nota final con progresión específica para 4 semanas

IMPORTANTE: NO DESVIES DEL FORMATO. NO USES TEXTO LIBRE PARA LOS EJERCICIOS. USA SOLO LA TABLA ESPECIFICADA.
"""
        try:
            result = await get_workout_plan(prompt)
            workout_text.set(result)
        except Exception as e:
            workout_text.set(f"Error al generar el plan: {str(e)}")
    
    @render.ui
    def workout_output():
        return ui.markdown(workout_text())
    
    @render.ui
    def download_workout_ui():
        content = workout_text()
        if content and "Generando" not in content and "Complete el cuestionario" not in content and "Error" not in content:
            return ui.download_button(
                "download_workout", 
                "DESCARGAR PLAN DE ENTRENAMIENTO (PDF)",
                class_="btn"
            )
        return None
    
    @render.download(
        filename=lambda: f"plan_entrenamiento_{input.muscle_group()}_{input.goal()}_{input.weight()}kg.pdf"
    )
    def download_workout():
        content = workout_text()
        if content:
            pdf_bytes = create_pdf_from_markdown(
                content, 
                f"Plan de Entrenamiento - {input.muscle_group()} - {input.goal()}",
                'workout'
            )
            yield pdf_bytes
    
    # 3. GENERACIÓN DE PLAN ALIMENTICIO
    @reactive.effect
    @reactive.event(input.generate_food)
    async def _generate_food():
        food_text.set("Generando plan alimenticio...")
        
        habits_list = input.habits() or []
        habits = ", ".join(habits_list) if habits_list else "No especificado"
        
        bmi_val, bmi_class, weight_advice = bmi_data()
        bmi_info = f"{bmi_val} ({bmi_class})" if bmi_val is not None else "No calculado"
        
        prompt_food = f"""
Genera un plan alimenticio completo y practico basado en:

- Peso del usuario: {input.weight()} kg
- Altura del usuario: {input.height()} cm
- IMC: {bmi_info}
- Observaciones extra: {input.extra_observations() or 'Ninguna'}
- Objetivo: {input.goal()}
- Nivel fisico: {input.fitness_level()}
- Experiencia: {input.gym_experience()} anos
- Habitos: {habits}
- Dias entrenando por semana: {input.days_per_week()}

Incluye:
- Desayuno (ejemplo de plato y por que)
- Colacion (opcion practica)
- Comida (plato balanceado)
- Merienda
- Cena

Anade estimacion calorica diaria y distribucion de macronutrientes (aprox.) segun el objetivo. Ofrece alternativas para restricciones comunes.
"""
        try:
            result_food = await get_food_plan(prompt_food)
            food_text.set(result_food)
        except Exception as e:
            food_text.set(f"Error al generar el plan alimenticio: {str(e)}")
    
    @render.ui
    def food_output():
        return ui.markdown(food_text())
    
    @render.ui
    def download_food_ui():
        content = food_text()
        if content and "Generando" not in content and "Genere primero" not in content and "Error" not in content:
            return ui.download_button(
                "download_food", 
                "DESCARGAR PLAN ALIMENTICIO (PDF)",
                class_="btn"
            )
        return None
    
    @render.download(
        filename=lambda: f"plan_alimenticio_{input.goal()}_{input.weight()}kg.pdf"
    )
    def download_food():
        content = food_text()
        if content:
            pdf_bytes = create_pdf_from_markdown(
                content, 
                f"Plan Alimenticio - {input.goal()}",
                'food'
            )
            yield pdf_bytes

app = App(app_ui, server)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    print(f"Aplicacion ejecutandose en: http://localhost:{port}")
    app.run(port=port)
