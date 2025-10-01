from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import requests
from typing import Dict, Any, List # Importar List para la validación

# --- CONFIGURACIÓN DE CONEXIÓN CLAVE ---
# ⚠️ URL de Tailscale Funnel/Serve a tu PC local (el Servidor IA Local)
IA_LOCAL_URL = "http://pc-de-ian.tail466089.ts.net" 
# Aumentamos el tiempo de espera, pues la IA Local ahora genera 10 preguntas y lo devuelve SÍNCRONAMENTE.
TIMEOUT_SECONDS = 150 
MIN_QUESTIONS = 10 # Las 10 preguntas mínimas requeridas

app = FastAPI(title="Servidor Productor (Cliente IA Local)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class CourseData(BaseModel):
    # Usamos los campos originales, que serán combinados para formar el 'path'
    tema: str
    dificultad: str # Nota: Si esto es 'facil', 'medio', 'dificil', funcionará.
    curso: str

# --- ENDPOINT: GESTIONA LA GENERACIÓN, ESPERA Y VALIDA EL RESULTADO ---
@app.post("/generate-and-validate")
def generate_and_validate(data: CourseData):
    """
    1. Llama al Servidor IA Local, esperando la respuesta completa.
    2. Valida la cantidad de preguntas devueltas (mínimo 10).
    3. Devuelve las preguntas validadas al Consumidor.
    """
    # Construir la ruta que espera el Servidor IA Local
    path_curso = f"{data.tema}/{data.dificultad}/{data.curso}"
    print(f"🔔 Consumidor solicitó generación para: {path_curso}. Llamando a IA Local...")

    # 1. Llamar a la IA local y esperar la respuesta síncrona
    try:
        response = requests.post(
            f"{IA_LOCAL_URL}/regenerate-questions", # Endpoint de la IA Local
            json={"path": path_curso},
            timeout=TIMEOUT_SECONDS
        )
        # Lanza una excepción para errores 4xx o 5xx del Servidor IA Local
        response.raise_for_status() 
        
        ia_response = response.json()
        print(f"✅ IA Local respondió síncronamente para {path_curso}")
        
    except requests.exceptions.Timeout:
        print(f"❌ Error de Timeout: El Servidor IA Local tardó más de {TIMEOUT_SECONDS}s en responder.")
        raise HTTPException(
            status_code=504, 
            detail=f"Error 504: La generación en la IA Local superó el tiempo límite ({TIMEOUT_SECONDS}s). Revise la salud de Ollama y el modelo. "
        )
    except requests.exceptions.HTTPError as e:
        # Captura errores HTTP (como 500, 404) de la IA Local
        print(f"❌ Error HTTP de IA Local ({e.response.status_code}): {e}")
        error_detail = e.response.json().get('detail') if e.response.content else str(e)
        raise HTTPException(
            status_code=e.response.status_code, 
            detail=f"Error en el Servidor IA Local: {error_detail}"
        )
    except requests.exceptions.RequestException as e:
        # Captura errores de conexión (503)
        print(f"❌ Error de Conexión con IA Local ({IA_LOCAL_URL}): {e}")
        raise HTTPException(
            status_code=503, 
            detail=f"Error 503: Fallo de conexión con la IA Local a través de Tailscale. Error: {e}"
        )

    # 2. Validación de la Respuesta
    # La IA Local DEBE devolver el listado de preguntas bajo la clave 'questions' o 'current_questions'.
    # Usaremos 'questions' para ser claros.
    preguntas_generadas: List[Dict[str, Any]] = ia_response.get("questions", [])

    if not isinstance(preguntas_generadas, list) or len(preguntas_generadas) < MIN_QUESTIONS:
        count = len(preguntas_generadas) if isinstance(preguntas_generadas, list) else 0
        print(f"⚠️ Validación Fallida: IA Local devolvió solo {count} preguntas (Mínimo: {MIN_QUESTIONS}).")
        
        # Devolver 500 para indicar un fallo en el resultado de la IA
        raise HTTPException(
            status_code=500,
            detail=f"Error de generación: La IA no pudo generar el mínimo de {MIN_QUESTIONS} preguntas requeridas. Solo se obtuvieron {count}."
        )

    # 3. Devolver las preguntas validadas al Consumidor
    print(f"✅ Validación Exitosa. Devolviendo {len(preguntas_generadas)} preguntas al Consumidor.")
    
    return JSONResponse(content={
        "status": "success", 
        "message": "Preguntas generadas y validadas con éxito.",
        "course_path": path_curso,
        "questions": preguntas_generadas # El listado de preguntas validado
    })

@app.get("/")
def read_root():
    return {"message": "Servidor Productor activo. Conectado a IA Local vía Tailscale."}