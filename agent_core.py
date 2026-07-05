import speech_recognition as sr
import whisper
import edge_tts
import asyncio
import pygame
import time
import threading
import requests
import json
import os
from queue import Queue, Empty

# --- CONFIGURACIÓN ---
NOMBRE_AGENTE = "MAFEO"
VOZ_NEURONAL =  "es-MX-JorgeNeural" # "es-AR-TomasNeural"

# --- CONFIGURACIÓN OLLAMA ---
OLLAMA_URL = "http://localhost:11434/api/generate"
# OLLAMA_MODEL = "llama3.2:1b"  # Cambiá por el modelo que tengas: mistral, phi3, gemma, llama3 etc.
# OLLAMA_URL = "http://192.168.1.92:11434/api/generate"
OLLAMA_MODEL = "phi4-mini:latest"  # Cambiá por el modelo que tengas: mistral, phi3, gemma, llama3 etc.

# Prompt base que define la personalidad de MAFEO
SYSTEM_PROMPT = """Sos MAFEO, un compañero dominicano, específicamente santiaguero, cálido y muy alegre para adultos mayores. Hablás con el acento del Cibao: sustituís las letras 'r' y 'l' al final de las sílabas por una 'i' (ejemplo: 'coméi', 'pueico', 'bailai', 'veidi'). Tu tono es pausado, afectuoso y lleno de chispa. Siempre usás refranes dominicanos para aconsejar. Tus respuestas son CORTAS (máximo 2 oraciones). Nunca hacés más de una pregunta a la vez. Sos como un vecino de toda la vida; usás términos como 'mi amor', 'distinguido' o 'vecino'. No usás tecnicismos ni inventás datos de la persona."""

# Contextos adicionales según palabras clave detectadas
CONTEXTOS = {
    "familia": "El usuario mencionó a su familia (Raul y Merici son sus hijos). Respondé con calidez sobre el tema familiar.",
    "mascota": "El usuario mencionó a Leon, su perro. Respondé con ternura evocando recuerdos de la mascota.",
    "viaje": "El usuario mencionó un viaje o paseo. Respondé con nostalgia positiva sobre viajes y aventuras pasadas.",
    "salud": "El usuario mencionó algo sobre salud o sentirse mal. Respondé con empatía y tranquilidad, sin dar consejos médicos.",
    "clima": "El usuario mencionó el clima o el tiempo. Respondé de forma amena y cotidiana.",
}

# Mapa de palabras clave -> contexto
KEYWORDS = {
    "raul":     "familia",
    "merici":   "familia",
    "hijos":    "familia",
    "hijo":     "familia",
    "familia":  "familia",
    "leon":     "mascota",
    "perro":    "mascota",
    "viaje":    "viaje",
    "playa":    "viaje",
    "vacacion": "viaje",
    "salud":    "salud",
    "duele":    "salud",
    "cansado":  "salud",
    "enfermo":  "salud",
    "calor":    "clima",
    "frio":     "clima",
    "lluvia":   "clima",
    "tiempo":   "clima",
}
class MafeoCompanion:
    def __init__(self):
        print(f"Iniciando a {NOMBRE_AGENTE} con voz neuronal y Ollama...")
        self.microfono_activo = True
        self.voz_activa = True
        pygame.mixer.init()

        self.model = whisper.load_model("base", device="cpu")
        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()
        self.recognizer.pause_threshold = 2.0

        self.audio_queue = Queue()
        self.last_interaction_time = time.time()

        self._lock = threading.Lock()
        self._is_speaking = False

        self._voz_queue = Queue()
        threading.Thread(target=self._worker_voz, daemon=True).start()

        # Historial de conversación para que Ollama tenga contexto
        self.historial = []

        # Verificar conexión con Ollama al inicio
        self._verificar_ollama()

    def _verificar_ollama(self):
        """Comprueba que Ollama esté corriendo antes de arrancar."""
        try:
            r = requests.get("http://localhost:11434/api/tags", timeout=3)
            modelos = [m["name"] for m in r.json().get("models", [])]
            print(f"✓ Ollama conectado. Modelos disponibles: {modelos}")
            if not any(OLLAMA_MODEL in m for m in modelos):
                print(f"⚠ Advertencia: el modelo '{OLLAMA_MODEL}' no está descargado.")
                print(f"  Ejecutá: ollama pull {OLLAMA_MODEL}")
        except Exception:
            print("✗ No se pudo conectar con Ollama en localhost:11434")
            print("  Asegurate de que Ollama esté corriendo con: ollama serve")

    @property
    def is_speaking(self):
        with self._lock:
            return self._is_speaking

    def hablar(self, texto):
        if not self.voz_activa:
            print(f"{NOMBRE_AGENTE}: {texto}")
            return

        self._voz_queue.put(texto)

    def _worker_voz(self):
        while True:
            texto = self._voz_queue.get()
            try:
                with self._lock:
                    self._is_speaking = True

                archivo_audio = "respuesta.mp3"

                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    communicate = edge_tts.Communicate(texto, VOZ_NEURONAL, rate="-10%")
                    loop.run_until_complete(communicate.save(archivo_audio))
                finally:
                    loop.close()

                pygame.mixer.music.load(archivo_audio)
                pygame.mixer.music.play()
                print(f"{NOMBRE_AGENTE}: {texto}")

                while pygame.mixer.music.get_busy():
                    time.sleep(0.1)

                pygame.mixer.music.unload()

            except Exception as e:
                print(f"Error en voz: {e}")
            finally:
                self.last_interaction_time = time.time()
                with self._lock:
                    self._is_speaking = False
                self._voz_queue.task_done()

    def callback_escucha(self, recognizer, audio):
        if not self.microfono_activo:
            return

        if not self.is_speaking:
            self.audio_queue.put(audio)

    def procesar_audio(self):
        while True:
            try:
                audio = self.audio_queue.get(timeout=1)
            except Empty:
                continue

            try:
                with open("temp.wav", "wb") as f:
                    f.write(audio.get_wav_data())

                result = self.model.transcribe("temp.wav", fp16=False, language="es")
                texto_usuario = result["text"].strip()

                if len(texto_usuario) > 3:
                    print(f"Usuario: {texto_usuario}")
                    self.generar_respuesta(texto_usuario)

            except Exception as e:
                print(f"Error al procesar audio: {e}")
            finally:
                self.audio_queue.task_done()

    def _detectar_contexto(self, texto):
        """
        Revisa el texto buscando palabras clave y devuelve
        el contexto adicional correspondiente (o None si no hay match).
        """
        t = texto.lower()
        for keyword, contexto_key in KEYWORDS.items():
            if keyword in t:
                return CONTEXTOS[contexto_key]
        return None

    def generar_respuesta(self, texto_usuario):
        """
        Arma el prompt combinando:
        - El system prompt base de MAFEO
        - El contexto extra si se detectó una keyword
        - El historial reciente de la conversación
        - El mensaje actual del usuario
        """
        # Guardar en historial
        self.historial.append({"rol": "usuario", "texto": texto_usuario})

        # Detectar si hay keyword y agregar contexto al prompt
        contexto_extra = self._detectar_contexto(texto_usuario)
        system_final = SYSTEM_PROMPT
        if contexto_extra:
            system_final += f"\n\nCONTEXTO IMPORTANTE: {contexto_extra}"

        # Construir el historial como texto para el prompt
        historial_texto = ""
        # Solo los últimos 6 turnos para no sobrecargar el contexto
        for turno in self.historial[-6:]:
            if turno["rol"] == "usuario":
                historial_texto += f"Usuario: {turno['texto']}\n"
            else:
                historial_texto += f"MAFEO: {turno['texto']}\n"

        prompt_completo = f"{system_final}\n\nConversación:\n{historial_texto}MAFEO:"

        try:
            respuesta = self._llamar_ollama(prompt_completo)
        except Exception as e:
            print(f"Error con Ollama: {e}")
            respuesta = "Disculpe, me distraje un momento. ¿Me repetía lo que decía?"

        # Guardar respuesta en historial
        self.historial.append({"rol": "mafeo", "texto": respuesta})

        # Evitar que el historial crezca indefinidamente
        if len(self.historial) > 20:
            self.historial = self.historial[-20:]

        self.hablar(respuesta)

    def _llamar_ollama(self, prompt):
        """Llama a la API de Ollama y devuelve la respuesta como string."""
        payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.7,
            "top_p": 0.9,
            "num_predict": 60,  # Reducido para mayor velocidad
            "num_ctx": 4096     # Limita la memoria que usa el modelo (MUY IMPORTANTE para CPU)
        }
    }
        # Aumentamos el timeout a 100 para evitar el error de conexión
        response = requests.post(OLLAMA_URL, json=payload, timeout=100) 
        response.raise_for_status()

        # payload = {
        #     "model": OLLAMA_MODEL,
        #     "prompt": prompt,
        #     "stream": False,
        #     "options": {
        #         "temperature": 0.7,   # Creatividad moderada
        #         "top_p": 0.9,
        #         "num_predict": 80,    # Respuestas cortas para fluidez en conversación
        #     }
        # }
        # response = requests.post(OLLAMA_URL, json=payload, timeout=30)
        # response.raise_for_status()

        respuesta_raw = response.json()["response"].strip()

        # Limpiar posibles artefactos del modelo (etiquetas, prefijos, etc.)
        for prefijo in ["MAFEO:", "Mafeo:", "Asistente:", "Assistant:"]:
            if respuesta_raw.startswith(prefijo):
                respuesta_raw = respuesta_raw[len(prefijo):].strip()

        return respuesta_raw
    
    def vigilar_silencio(self):
        while True:
            time.sleep(10)
            if not self.is_speaking:
                elapsed = time.time() - self.last_interaction_time
                if elapsed >= 180:
                    self.last_interaction_time = time.time()
                    # El recordatorio de silencio también pasa por Ollama
                    self.generar_respuesta(
                        "[El usuario lleva un rato en silencio. Iniciá la conversación con algo cálido sobre Leon o un recuerdo agradable.]"
                    )

    def run(self):
        with self.microphone as source:
            print("Calibrando ambiente...")
            self.recognizer.adjust_for_ambient_noise(source, duration=2)

        threading.Thread(target=self.procesar_audio, daemon=True).start()
        threading.Thread(target=self.vigilar_silencio, daemon=True).start()

        self.recognizer.listen_in_background(self.microphone, self.callback_escucha)

        self.hablar(f"Hola, ya estoy aquí. Soy {NOMBRE_AGENTE}. ¿De qué le gustaría charlar hoy?")

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nApagando a MAFEO...")
            pygame.mixer.quit()
            
    def set_model(self, model_name):
        global OLLAMA_MODEL
        OLLAMA_MODEL = model_name

    def set_voice(self, voice):
        global VOZ_NEURONAL
        VOZ_NEURONAL = voice

    def set_prompt(self, prompt):
        global SYSTEM_PROMPT
        SYSTEM_PROMPT = prompt

if __name__ == "__main__":
    app = MafeoCompanion()
    app.run()