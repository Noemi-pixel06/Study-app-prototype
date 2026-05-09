import tkinter as tk
from tkinter import messagebox, font as tkfont, simpledialog
import threading
import time
import json
import os
import subprocess
import sys
from datetime import datetime
from typing import List, Tuple, Dict

# ═══════════════════════════════════════════════════════════════
#  GESTOR DE VOZ - TIEMPO REAL CON INTERRUPCIÓN INSTANTÁNEA
# ═══════════════════════════════════════════════════════════════

class GestorVozAvanzado:
    """
    Síntesis de voz en tiempo real con interrupción instantánea.

    Estrategia:
      - Cada llamada a hablar() corre pyttsx3 en un SUBPROCESO separado.
      - detener() mata ese subproceso con .terminate() → interrupción real.
      - Si pyttsx3 no está instalado, cae a espeak → festival → texto.
    
    Esto garantiza:
      ✅ La voz empieza de inmediato (tiempo real)
      ✅ El botón Repetir interrumpe y relanza al instante
      ✅ La UI nunca se congela
    """

    # Script mínimo que corre en el subproceso hijo
    _SCRIPT_PYTTSX3 = """
import sys
import pyttsx3

texto = sys.argv[1]
rate  = int(sys.argv[2]) if len(sys.argv) > 2 else 130

engine = pyttsx3.init()
engine.setProperty('rate', rate)
engine.setProperty('volume', 1.0)

voices = engine.getProperty('voices')
for v in voices:
    if 'es' in str(v.id).lower() or 'spanish' in str(v.name).lower():
        engine.setProperty('voice', v.id)
        break

engine.say(texto)
engine.runAndWait()
"""

    def __init__(self):
        self.tipo_engine  = None
        self.hablando     = False
        self._proc        = None          # subproceso activo
        self._lock        = threading.Lock()
        self._script_path = None          # archivo temporal del script

        self._detectar_engine()
        print(f"🔊 Motor de voz seleccionado: {self.tipo_engine}")

    # ── detección ──────────────────────────────────────────────

    def _detectar_engine(self):
        """Detecta qué motor de síntesis está disponible."""
        # 1. pyttsx3
        try:
            import pyttsx3
            # Verificar que realmente funciona
            e = pyttsx3.init()
            e.stop()
            self.tipo_engine = 'pyttsx3'
            self._preparar_script_pyttsx3()
            return
        except Exception:
            pass

        # 2. espeak
        try:
            r = subprocess.run(['espeak', '--version'],
                               capture_output=True, timeout=3)
            if r.returncode == 0:
                self.tipo_engine = 'espeak'
                return
        except Exception:
            pass

        # 3. espeak-ng  (nombre alternativo en algunos sistemas)
        try:
            r = subprocess.run(['espeak-ng', '--version'],
                               capture_output=True, timeout=3)
            if r.returncode == 0:
                self.tipo_engine = 'espeak-ng'
                return
        except Exception:
            pass

        # 4. festival
        try:
            r = subprocess.run(['festival', '--version'],
                               capture_output=True, timeout=3)
            if r.returncode == 0:
                self.tipo_engine = 'festival'
                return
        except Exception:
            pass

        # 5. macOS say
        if sys.platform == 'darwin':
            try:
                r = subprocess.run(['say', '--version'],
                                   capture_output=True, timeout=3)
                self.tipo_engine = 'say_macos'
                return
            except Exception:
                pass

        # 6. PowerShell TTS (Windows sin pyttsx3)
        if sys.platform == 'win32':
            self.tipo_engine = 'powershell'
            return

        self.tipo_engine = 'texto_solamente'
        print("⚠️  Sin motor de voz disponible. Instala pyttsx3:  pip install pyttsx3")

    def _preparar_script_pyttsx3(self):
        """Escribe el script hijo en un archivo temporal reutilizable."""
        import tempfile
        tmp = tempfile.NamedTemporaryFile(
            mode='w', suffix='.py', delete=False, encoding='utf-8'
        )
        tmp.write(self._SCRIPT_PYTTSX3)
        tmp.close()
        self._script_path = tmp.name

    # ── API pública ────────────────────────────────────────────

    def hablar(self, texto: str, velocidad: int = 130):
        """
        Inicia la síntesis de voz del texto dado.
        Si ya hay algo reproduciéndose, lo interrumpe primero.
        No bloquea el hilo principal.
        """
        self.detener()                          # interrumpir lo que suene
        threading.Thread(
            target=self._lanzar_proceso,
            args=(texto, velocidad),
            daemon=True
        ).start()

    def detener(self):
        """Termina la síntesis activa de forma instantánea."""
        with self._lock:
            if self._proc and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                    self._proc.wait(timeout=1)
                except Exception:
                    try:
                        self._proc.kill()
                    except Exception:
                        pass
            self._proc    = None
            self.hablando = False

    def esta_hablando(self) -> bool:
        return self.hablando

    # ── internos ───────────────────────────────────────────────

    def _lanzar_proceso(self, texto: str, velocidad: int):
        """Lanza el subproceso de síntesis y monitorea su estado."""
        proc = self._construir_proceso(texto, velocidad)
        if proc is None:
            return

        with self._lock:
            self._proc    = proc
            self.hablando = True

        try:
            proc.wait()
        except Exception:
            pass
        finally:
            with self._lock:
                if self._proc is proc:   # no limpiar si ya fue reemplazado
                    self.hablando = False
                    self._proc    = None

    def _construir_proceso(self, texto: str, velocidad: int):
        """Devuelve el Popen correcto según el motor disponible."""
        texto_seguro = texto.replace('"', "'")

        try:
            if self.tipo_engine == 'pyttsx3' and self._script_path:
                return subprocess.Popen(
                    [sys.executable, self._script_path, texto, str(velocidad)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

            elif self.tipo_engine in ('espeak', 'espeak-ng'):
                cmd = self.tipo_engine  # 'espeak' o 'espeak-ng'
                return subprocess.Popen(
                    [cmd, '-v', 'es', '-s', str(velocidad), texto],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

            elif self.tipo_engine == 'festival':
                return subprocess.Popen(
                    f'echo "{texto_seguro}" | festival --tts',
                    shell=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

            elif self.tipo_engine == 'say_macos':
                return subprocess.Popen(
                    ['say', '-r', str(velocidad), texto],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

            elif self.tipo_engine == 'powershell':
                ps_cmd = (
                    f"Add-Type -AssemblyName System.Speech; "
                    f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    f"$s.Rate = 2; $s.Speak('{texto_seguro}');"
                )
                return subprocess.Popen(
                    ['powershell', '-Command', ps_cmd],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

            else:
                # texto_solamente: simulación sin audio
                print(f"[LECTOR]: {texto}")
                return None

        except Exception as e:
            print(f"⚠️  Error lanzando síntesis de voz: {e}")
            return None

    def __del__(self):
        """Limpieza al cerrar: eliminar script temporal."""
        self.detener()
        if self._script_path and os.path.exists(self._script_path):
            try:
                os.remove(self._script_path)
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════
#  FILTRO DE CONTENIDO
# ═══════════════════════════════════════════════════════════════
PALABRAS_PROHIBIDAS = ["mierda"]

def validar_contenido(texto: str) -> bool:
    texto_limpio = texto.lower()
    return not any(p in texto_limpio for p in PALABRAS_PROHIBIDAS)


# ═══════════════════════════════════════════════════════════════
#  BASE DE DATOS DE FLASHCARDS
# ═══════════════════════════════════════════════════════════════
CATEGORIAS_FLASHCARDS = {
    "Geografía": [
        ("¿Capital de Francia?", "paris"),
        ("¿Capital de México?", "ciudad de mexico"),
        ("¿Capital de Japón?", "tokio"),
        ("¿En qué continente está Brasil?", "america"),
        ("¿Cuál es el país más grande del mundo?", "rusia"),
        ("¿Capital de Alemania?", "berlin"),
        ("¿Capital de España?", "madrid"),
        ("¿Capital de Italia?", "roma"),
    ],
    "Matemáticas": [
        ("¿Cuánto es dos más dos?", "4"),
        ("¿Cuántos lados tiene un triángulo?", "3"),
        ("¿Cuál es el resultado de cinco por seis?", "30"),
        ("¿Cuánto es cien dividido entre cuatro?", "25"),
        ("¿Cuál es el doble de quince?", "30"),
        ("¿Cuánto es siete al cuadrado?", "49"),
        ("¿Cuál es la raíz cuadrada de ciento cuarenta y cuatro?", "12"),
        ("¿Cuánto es tres por tres por tres?", "27"),
    ],
    "Ciencia": [
        ("¿De qué color es el cielo?", "azul"),
        ("¿Cuál es el planeta más grande del sistema solar?", "jupiter"),
        ("¿Cuántos huesos tiene el cuerpo humano adulto?", "206"),
        ("¿Cuál es el gas más abundante en la atmósfera?", "nitrogeno"),
        ("¿A qué temperatura hierve el agua?", "cien grados"),
        ("¿Cuál es el elemento más ligero?", "hidrogeno"),
        ("¿Cuántos continentes hay?", "7"),
        ("¿Cuál es la velocidad aproximada de la luz?", "trescientos mil kilometros"),
    ],
    "Historia": [
        ("¿En qué año se descubrió América?", "mil cuatrocientos noventa y dos"),
        ("¿Quién fue el primer presidente de México?", "guadalupe victoria"),
        ("¿En qué siglo ocurrió la Revolución Francesa?", "dieciocho"),
        ("¿Quién pintó la Mona Lisa?", "leonardo da vinci"),
        ("¿En qué año terminó la Segunda Guerra Mundial?", "mil novecientos cuarenta y cinco"),
        ("¿Cuál fue la antigua capital del Perú prehispánico?", "cuzco"),
        ("¿Quién escribió el Quijote?", "miguel de cervantes"),
        ("¿En qué año cayó el Muro de Berlín?", "mil novecientos ochenta y nueve"),
    ],
    "Literatura": [
        ("¿Quién escribió Cien años de soledad?", "gabriel garcia marquez"),
        ("¿Quién es el autor de Don Quijote?", "miguel de cervantes"),
        ("¿Quién escribió El príncipe feliz?", "oscar wilde"),
        ("¿Cuál es el libro más vendido de todos los tiempos?", "la biblia"),
        ("¿Quién escribió Orgullo y prejuicio?", "jane austen"),
        ("¿Quién es autor de mil novecientos ochenta y cuatro?", "george orwell"),
        ("¿Quién escribió El retrato de Dorian Gray?", "oscar wilde"),
        ("¿Cuál es la novela más famosa de Julio Verne?", "viaje al centro de la tierra"),
    ],
}


# ═══════════════════════════════════════════════════════════════
#  GESTOR DE ESTADÍSTICAS
# ═══════════════════════════════════════════════════════════════
class EstadisticasManager:
    """Gestiona y almacena las estadísticas del usuario"""
    def __init__(self, archivo: str = "estadisticas.json"):
        self.archivo = archivo
        self.datos = self._cargar()
    
    def _cargar(self) -> Dict:
        if os.path.exists(self.archivo):
            try:
                with open(self.archivo, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return {"sesiones": [], "puntos_totales": 0}
        return {"sesiones": [], "puntos_totales": 0}
    
    def _guardar(self):
        with open(self.archivo, 'w', encoding='utf-8') as f:
            json.dump(self.datos, f, ensure_ascii=False, indent=2)
    
    def agregar_sesion(self, categoria: str, puntos: int, total: int, usuario: str = "Anónimo"):
        sesion = {
            "fecha": datetime.now().isoformat(),
            "usuario": usuario,
            "categoria": categoria,
            "puntos": puntos,
            "total": total,
            "porcentaje": int((puntos / total) * 100) if total > 0 else 0
        }
        self.datos["sesiones"].append(sesion)
        self.datos["puntos_totales"] += puntos
        self._guardar()
    
    def obtener_resumen(self) -> Dict:
        if not self.datos["sesiones"]:
            return {
                "sesiones_totales": 0,
                "promedio": 0,
                "mejor_puntuacion": 0,
                "puntos_totales": 0
            }
        
        sesiones = self.datos["sesiones"]
        porcentajes = [s["porcentaje"] for s in sesiones]
        
        return {
            "sesiones_totales": len(sesiones),
            "promedio": sum(porcentajes) // len(porcentajes),
            "mejor_puntuacion": max(porcentajes),
            "puntos_totales": self.datos["puntos_totales"]
        }


# ═══════════════════════════════════════════════════════════════
#  GESTOR DE USUARIOS  ← NUEVO
# ═══════════════════════════════════════════════════════════════
class UsuariosManager:
    """Gestiona el registro y progreso de múltiples usuarios"""
    def __init__(self, archivo: str = "usuarios.json"):
        self.archivo = archivo
        self.usuarios = self._cargar()
        self.usuario_actual = None

    def _cargar(self) -> Dict:
        if os.path.exists(self.archivo):
            try:
                with open(self.archivo, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                return {"usuarios": []}
        return {"usuarios": []}

    def _guardar(self):
        with open(self.archivo, "w", encoding="utf-8") as f:
            json.dump(self.usuarios, f, indent=2, ensure_ascii=False)

    def buscar_usuario(self, nombre: str) -> Dict | None:
        """Busca un usuario por nombre (sin distinguir mayúsculas)"""
        for u in self.usuarios["usuarios"]:
            if u["nombre"].lower() == nombre.lower():
                return u
        return None

    def agregar_usuario(self, nombre: str) -> Dict:
        """Crea un nuevo usuario o devuelve el existente"""
        existente = self.buscar_usuario(nombre)
        if existente:
            self.usuario_actual = existente
            return existente

        nuevo = {
            "nombre": nombre,
            "puntos": 0,
            "sesiones": 0,
            "fecha_registro": datetime.now().isoformat()
        }
        self.usuarios["usuarios"].append(nuevo)
        self._guardar()
        self.usuario_actual = nuevo
        return nuevo

    def actualizar_puntos(self, nombre: str, puntos_nuevos: int):
        """Suma puntos al usuario y actualiza sesiones"""
        for u in self.usuarios["usuarios"]:
            if u["nombre"].lower() == nombre.lower():
                u["puntos"] += puntos_nuevos
                u["sesiones"] += 1
                break
        self._guardar()

    def obtener_nombre_actual(self) -> str:
        if self.usuario_actual:
            return self.usuario_actual["nombre"]
        return "Anónimo"

    def obtener_puntos_actuales(self) -> int:
        if self.usuario_actual:
            return self.usuario_actual.get("puntos", 0)
        return 0


# ═══════════════════════════════════════════════════════════════
#  GENERADOR DE PREGUNTAS CON IA (GEMINI)  ← NUEVO
# ═══════════════════════════════════════════════════════════════
class GeneradorIA:
    """
    Genera preguntas educativas dinámicas usando Gemini API (gratis).
    Si la API no está configurada o falla, simplemente no agrega preguntas IA.
    Instala: pip install google-generativeai
    Obtén tu API KEY gratis: https://aistudio.google.com/app/apikey
    """
    API_KEY = "TU_API_KEY_AQUI"  # ← Reemplaza con tu API key de Google AI Studio

    def __init__(self):
        self.disponible = False
        self.modelo = None
        self._inicializar()

    def _inicializar(self):
        """Intenta conectar con Gemini, falla silenciosamente si no está disponible"""
        if self.API_KEY == "AIzaSyCw-P9denVgmF6zoWWloDn3CGl8OrL0cBI":
            print("⚠️  IA: Configura tu API key de Gemini en GeneradorIA.API_KEY para activar preguntas dinámicas.")
            return

        try:
            import google.generativeai as genai
            genai.configure(api_key=self.API_KEY)
            self.modelo = genai.GenerativeModel("gemini-1.5-flash")
            self.disponible = True
            print("✅ Gemini AI conectado correctamente")
        except ImportError:
            print("⚠️  IA: instala google-generativeai  →  pip install google-generativeai")
        except Exception as e:
            print(f"⚠️  IA: No se pudo conectar con Gemini: {e}")

    def generar_flashcard(self, categoria: str) -> Tuple[str, str] | None:
        """
        Genera una flashcard (pregunta, respuesta) usando IA.
        Devuelve None si la IA no está disponible o falla.
        """
        if not self.disponible or not self.modelo:
            return None

        prompt = f"""
Genera una pregunta educativa corta sobre {categoria} y su respuesta corta.

Reglas:
- La pregunta debe ser clara y concisa
- La respuesta debe ser una o pocas palabras
- Responde ÚNICAMENTE en este formato exacto (sin nada más):
pregunta|respuesta

Ejemplo:
¿Cuál es la capital de Argentina?|buenos aires
"""
        try:
            respuesta = self.modelo.generate_content(prompt)
            texto = respuesta.text.strip()

            if "|" not in texto:
                return None

            partes = texto.split("|", 1)
            if len(partes) != 2:
                return None

            pregunta = partes[0].strip()
            respuesta_correcta = partes[1].strip().lower()

            if pregunta and respuesta_correcta:
                print(f"🤖 IA generó: {pregunta} → {respuesta_correcta}")
                return (pregunta, respuesta_correcta)

        except Exception as e:
            print(f"⚠️  Error generando pregunta IA: {e}")

        return None

    def generar_varias(self, categoria: str, cantidad: int = 3) -> List[Tuple[str, str]]:
        """Genera múltiples flashcards de IA para una categoría"""
        if not self.disponible:
            return []

        generadas = []
        for i in range(cantidad):
            flashcard = self.generar_flashcard(categoria)
            if flashcard:
                generadas.append(flashcard)
        
        return generadas


# ═══════════════════════════════════════════════════════════════
#  PALETA DE COLORES Y CONSTANTES DE DISEÑO
# ═══════════════════════════════════════════════════════════════
BG_PRINCIPAL   = "#0F0E17"
BG_CARD        = "#1A1927"
BG_CARD_ALT    = "#232130"
ACCENT_MORADO  = "#9D4EDD"
ACCENT_ROSA    = "#FF006E"
ACCENT_CIAN    = "#00D9FF"
ACCENT_VERDE   = "#3A86FF"
TEXT_PRIMARY   = "#F5F5F5"
TEXT_SECONDARY = "#A0A0B0"
SUCCESS_GREEN  = "#06FFA5"
ERROR_RED      = "#FF6B6B"
WARNING_GOLD   = "#FFD60A"


# ═══════════════════════════════════════════════════════════════
#  COMPONENTES UI PERSONALIZADOS
# ═══════════════════════════════════════════════════════════════
class BotonesModernos:
    @staticmethod
    def primario(parent, text: str, command, ancho=16):
        btn = tk.Button(
            parent, text=text, command=command,
            bg=ACCENT_MORADO, fg=TEXT_PRIMARY,
            activebackground=ACCENT_ROSA, activeforeground=TEXT_PRIMARY,
            font=("Courier New", 11, "bold"),
            width=ancho, relief="flat", cursor="hand2",
            bd=0, padx=10, pady=8,
            highlightthickness=0,
        )
        btn.bind("<Enter>", lambda e: btn.config(bg=ACCENT_ROSA))
        btn.bind("<Leave>", lambda e: btn.config(bg=ACCENT_MORADO))
        return btn
    
    @staticmethod
    def secundario(parent, text: str, command, ancho=16):
        btn = tk.Button(
            parent, text=text, command=command,
            bg=BG_CARD_ALT, fg=ACCENT_CIAN,
            activebackground=BG_CARD, activeforeground=ACCENT_CIAN,
            font=("Courier New", 10),
            width=ancho, relief="solid", cursor="hand2",
            bd=2, padx=10, pady=6,
            highlightthickness=0,
        )
        return btn
    
    @staticmethod
    def exito(parent, text: str, command, ancho=16):
        btn = tk.Button(
            parent, text=text, command=command,
            bg=SUCCESS_GREEN, fg="#000000",
            activebackground=ACCENT_CIAN, activeforeground="#000000",
            font=("Courier New", 11, "bold"),
            width=ancho, relief="flat", cursor="hand2",
            bd=0, padx=10, pady=8,
            highlightthickness=0,
        )
        return btn


class BarraProgresoModerna(tk.Canvas):
    def __init__(self, parent, ancho=450, alto=6, **kw):
        super().__init__(
            parent, width=ancho, height=alto,
            bg=BG_CARD_ALT, highlightthickness=0, **kw
        )
        self.ancho = ancho
        self.alto = alto
        self.fondo = self.create_rectangle(0, 0, ancho, alto, fill=BG_CARD, outline="")
        self.barra = self.create_rectangle(0, 0, 0, alto, fill=ACCENT_MORADO, outline="")
    
    def establecer(self, fraccion: float):
        ancho_relleno = max(0, int(self.ancho * fraccion))
        self.coords(self.barra, 0, 0, ancho_relleno, self.alto)


# ═══════════════════════════════════════════════════════════════
#  LÓGICA PRINCIPAL DEL JUEGO
# ═══════════════════════════════════════════════════════════════
class AplicacionEstudio:
    def __init__(self, ventana_principal):
        self.root = ventana_principal
        self.voz = GestorVozAvanzado()
        self.estadisticas = EstadisticasManager()
        self.usuarios = UsuariosManager()        # ← NUEVO
        self.ia = GeneradorIA()                  # ← NUEVO
        
        # Estado del juego
        self.flashcards = []
        self.categoria_actual = None
        self.indice = 0
        self.puntos = 0
        self.activo = False
        
        self._construir_ui()
    
    def _construir_ui(self):
        self.root.title("📚 Estudio Inteligente con Voz")
        self.root.geometry("620x780")
        self.root.configure(bg=BG_PRINCIPAL)
        self.root.resizable(False, False)
        
        self._crear_encabezado()
        tk.Frame(self.root, height=1, bg=ACCENT_MORADO).pack(fill="x", padx=0, pady=10)
        
        self.frame_seleccion = tk.Frame(self.root, bg=BG_PRINCIPAL)
        self.frame_seleccion.pack(fill="both", expand=True, padx=20, pady=10)
        self._crear_pantalla_seleccion()
        
        self.frame_juego = tk.Frame(self.root, bg=BG_PRINCIPAL)
        self._crear_pantalla_juego()
    
    def _crear_encabezado(self):
        frame_header = tk.Frame(self.root, bg=BG_PRINCIPAL)
        frame_header.pack(fill="x", padx=20, pady=(15, 5))
        
        tk.Label(
            frame_header,
            text="📚  ESTUDIO INTELIGENTE",
            font=("Courier New", 20, "bold"),
            bg=BG_PRINCIPAL,
            fg=ACCENT_MORADO
        ).pack(anchor="w")
        
        # Muestra el usuario activo en el encabezado ← NUEVO
        self.lbl_usuario_header = tk.Label(
            frame_header,
            text="Aprende con voz, responde y mejora tu puntaje",
            font=("Courier New", 10),
            bg=BG_PRINCIPAL,
            fg=TEXT_SECONDARY
        )
        self.lbl_usuario_header.pack(anchor="w", pady=(2, 0))
    
    def _crear_pantalla_seleccion(self):
        # Saludo al usuario si ya está registrado ← NUEVO
        nombre = self.usuarios.obtener_nombre_actual()
        if nombre != "Anónimo":
            saludo = f"👋  Hola, {nombre}  |  Puntos acumulados: {self.usuarios.obtener_puntos_actuales()}"
            self.lbl_usuario_header.config(text=saludo)

        tk.Label(
            self.frame_seleccion,
            text="Elige una categoría para comenzar:",
            font=("Courier New", 12, "bold"),
            bg=BG_PRINCIPAL,
            fg=TEXT_PRIMARY
        ).pack(pady=(10, 20), anchor="w")
        
        frame_categorias = tk.Frame(self.frame_seleccion, bg=BG_PRINCIPAL)
        frame_categorias.pack(fill="both", expand=True)
        
        for i, categoria in enumerate(CATEGORIAS_FLASHCARDS.keys()):
            fila = i // 2
            columna = i % 2
            
            btn = tk.Button(
                frame_categorias,
                text=f"📖  {categoria}",
                command=lambda c=categoria: self._pedir_usuario_e_iniciar(c),  # ← MODIFICADO
                bg=BG_CARD_ALT,
                fg=ACCENT_CIAN,
                activebackground=ACCENT_MORADO,
                activeforeground=TEXT_PRIMARY,
                font=("Courier New", 12, "bold"),
                relief="solid",
                bd=2,
                padx=20,
                pady=15,
                cursor="hand2",
                highlightthickness=0,
            )
            btn.grid(row=fila, column=columna, padx=10, pady=10, sticky="nsew")
        
        for i in range(3):
            frame_categorias.grid_rowconfigure(i, weight=1)
        for i in range(2):
            frame_categorias.grid_columnconfigure(i, weight=1)
        
        tk.Frame(self.frame_seleccion, height=1, bg=TEXT_SECONDARY).pack(fill="x", pady=15)
        self._crear_panel_estadisticas()
    
    def _crear_panel_estadisticas(self):
        stats = self.estadisticas.obtener_resumen()
        
        frame_stats = tk.Frame(self.frame_seleccion, bg=BG_CARD)
        frame_stats.pack(fill="x")
        
        tk.Label(
            frame_stats,
            text="📊  Tus Estadísticas",
            font=("Courier New", 11, "bold"),
            bg=BG_CARD,
            fg=ACCENT_VERDE
        ).pack(anchor="w", padx=15, pady=(10, 5))
        
        info_text = (
            f"Sesiones: {stats['sesiones_totales']} | "
            f"Promedio: {stats['promedio']}% | "
            f"Mejor: {stats['mejor_puntuacion']}% | "
            f"Puntos: {stats['puntos_totales']}"
        )
        
        tk.Label(
            frame_stats,
            text=info_text,
            font=("Courier New", 9),
            bg=BG_CARD,
            fg=TEXT_SECONDARY,
            wraplength=550
        ).pack(anchor="w", padx=15, pady=(0, 10))
    
    def _crear_pantalla_juego(self):
        # Barra de progreso
        frame_progreso = tk.Frame(self.frame_juego, bg=BG_PRINCIPAL)
        frame_progreso.pack(fill="x", pady=(5, 10))
        
        self.lbl_progreso = tk.Label(
            frame_progreso,
            text="",
            font=("Courier New", 10),
            bg=BG_PRINCIPAL,
            fg=TEXT_SECONDARY
        )
        self.lbl_progreso.pack(side="left", anchor="w")
        
        self.lbl_puntos = tk.Label(
            frame_progreso,
            text="⭐  0 pts",
            font=("Courier New", 10, "bold"),
            bg=BG_PRINCIPAL,
            fg=ACCENT_ROSA
        )
        self.lbl_puntos.pack(side="right", anchor="e")
        
        self.barra_progreso = BarraProgresoModerna(self.frame_juego, ancho=580)
        self.barra_progreso.pack(pady=(0, 15))
        
        # Indicador de pregunta IA ← NUEVO
        self.lbl_ia_badge = tk.Label(
            self.frame_juego,
            text="",
            font=("Courier New", 9),
            bg=BG_PRINCIPAL,
            fg=ACCENT_MORADO
        )
        self.lbl_ia_badge.pack(anchor="e", padx=5)
        
        # Tarjeta de pregunta
        frame_pregunta = tk.Frame(self.frame_juego, bg=BG_CARD)
        frame_pregunta.pack(fill="x", pady=5, padx=0, ipady=25)
        
        tk.Frame(frame_pregunta, height=3, bg=ACCENT_MORADO).pack(fill="x")
        
        self.lbl_pregunta = tk.Label(
            frame_pregunta,
            text="",
            wraplength=500,
            font=("Courier New", 14, "bold"),
            bg=BG_CARD,
            fg=TEXT_PRIMARY,
            justify="center"
        )
        self.lbl_pregunta.pack(padx=20, pady=20)
        
        # Campo de respuesta
        self.entry_respuesta = tk.Entry(
            self.frame_juego,
            font=("Courier New", 12),
            width=35,
            justify="center",
            bg=BG_CARD_ALT,
            fg=TEXT_PRIMARY,
            insertbackground=ACCENT_CIAN,
            relief="flat",
            bd=6,
            highlightthickness=0,
        )
        self.entry_respuesta.pack(pady=10)
        self.entry_respuesta.bind("<Return>", lambda e: self.verificar_respuesta())
        
        # Mensaje de resultado
        self.lbl_resultado = tk.Label(
            self.frame_juego,
            text="",
            font=("Courier New", 11, "bold"),
            bg=BG_PRINCIPAL,
            fg=TEXT_PRIMARY
        )
        self.lbl_resultado.pack(pady=5)
        
        # Botones de acción
        frame_botones = tk.Frame(self.frame_juego, bg=BG_PRINCIPAL)
        frame_botones.pack(pady=12)
        
        self.btn_responder = BotonesModernos.exito(
            frame_botones, "✔  Responder", self.verificar_respuesta, ancho=12
        )
        self.btn_responder.pack(side="left", padx=5)
        
        self.btn_repetir = BotonesModernos.secundario(
            frame_botones, "🔊  Repetir", self.repetir_pregunta, ancho=12
        )
        self.btn_repetir.pack(side="left", padx=5)
        
        self.btn_salir = BotonesModernos.secundario(
            frame_botones, "❌  Salir", self.salir_a_inicio, ancho=12
        )
        self.btn_salir.pack(side="left", padx=5)
        
        # Botón de reinicio
        self.btn_reinicio = BotonesModernos.primario(
            self.frame_juego, "🔄  Jugar de nuevo", self.reiniciar, ancho=14
        )

    # ─────────────────────────────────────────────────────────
    #  MÉTODOS NUEVOS: USUARIO + IA
    # ─────────────────────────────────────────────────────────

    def _pedir_usuario_e_iniciar(self, categoria: str):
        """Pide el nombre del usuario antes de iniciar la categoría"""
        nombre = simpledialog.askstring(
            "¿Quién juega?",
            "Ingresa tu nombre:",
            parent=self.root
        )

        if not nombre or not nombre.strip():
            nombre = "Anónimo"
        
        nombre = nombre.strip()
        self.usuarios.agregar_usuario(nombre)
        print(f"👤 Usuario: {nombre}")

        # Actualizar encabezado con nombre ← NUEVO
        self.lbl_usuario_header.config(
            text=f"👋  Hola, {nombre}  |  Puntos acumulados: {self.usuarios.obtener_puntos_actuales()}"
        )

        self.iniciar_con_categoria(categoria)

    def _agregar_preguntas_ia(self, categoria: str):
        """Agrega preguntas generadas por IA al set actual (en hilo separado)"""
        def generar_en_hilo():
            nuevas = self.ia.generar_varias(categoria, cantidad=3)
            if nuevas:
                self.flashcards.extend(nuevas)
                print(f"✅ Se agregaron {len(nuevas)} preguntas de IA al set")

        if self.ia.disponible:
            hilo = threading.Thread(target=generar_en_hilo, daemon=True)
            hilo.start()

    # ─────────────────────────────────────────────────────────
    #  MÉTODOS EXISTENTES (modificados donde aplica)
    # ─────────────────────────────────────────────────────────

    def iniciar_con_categoria(self, categoria: str):
        self.categoria_actual = categoria
        self.flashcards = list(CATEGORIAS_FLASHCARDS[categoria])
        self.indice = 0
        self.puntos = 0
        self.activo = True
        
        # ← NUEVO: Agregar preguntas de IA en segundo plano
        self._agregar_preguntas_ia(categoria)
        
        self.frame_seleccion.pack_forget()
        self.frame_juego.pack(fill="both", expand=True, padx=15, pady=10)
        
        print(f"\n🎮 Iniciando: {categoria}")
        print(f"   Usuario: {self.usuarios.obtener_nombre_actual()}")
        print(f"   Preguntas base: {len(self.flashcards)}\n")
        
        mensaje_inicio = f"Hola {self.usuarios.obtener_nombre_actual()}. Iniciando test de {categoria}. Tienes {len(self.flashcards)} preguntas. Buena suerte."
        self.voz.hablar(mensaje_inicio)
        
        self.root.after(2000, self.mostrar_pregunta)
    
    def mostrar_pregunta(self):
        if not self.activo or self.indice >= len(self.flashcards):
            self.finalizar()
            return
        
        pregunta, respuesta_correcta = self.flashcards[self.indice]
        
        # ← NUEVO: marcar si la pregunta fue generada por IA
        # Las preguntas IA se agregan al final del set base
        total_base = len(CATEGORIAS_FLASHCARDS.get(self.categoria_actual, []))
        es_pregunta_ia = self.indice >= total_base

        self.lbl_ia_badge.config(
            text="🤖 Pregunta generada por IA" if es_pregunta_ia else ""
        )

        self.lbl_pregunta.config(text=pregunta)
        self.lbl_progreso.config(
            text=f"Pregunta {self.indice + 1} de {len(self.flashcards)}"
        )
        self.barra_progreso.establecer(self.indice / len(self.flashcards))
        self.lbl_resultado.config(text="")
        self.entry_respuesta.config(state="normal")
        self.entry_respuesta.delete(0, tk.END)
        self.entry_respuesta.focus_set()
        
        numero_pregunta = self.indice + 1
        texto_voz = f"Pregunta número {numero_pregunta}. {pregunta}"
        
        print(f"\n📝 Pregunta {numero_pregunta}{'  [IA]' if es_pregunta_ia else ''}:")
        print(f"   {pregunta}")
        print(f"   Respuesta esperada: {respuesta_correcta}")
        
        self.voz.hablar(texto_voz)
    
    def repetir_pregunta(self):
        """Interrumpe lo que suena y repite la pregunta actual de inmediato."""
        if self.activo and self.indice < len(self.flashcards):
            pregunta, _ = self.flashcards[self.indice]
            numero_pregunta = self.indice + 1
            texto_voz = f"Pregunta número {numero_pregunta}. {pregunta}"

            print(f"🔁 Repitiendo pregunta {numero_pregunta}: {pregunta}")
            # hablar() ya llama a detener() internamente → interrupción inmediata
            self.voz.hablar(texto_voz)

            # Feedback visual momentáneo en el botón
            self.btn_repetir.config(fg=SUCCESS_GREEN)
            self.root.after(600, lambda: self.btn_repetir.config(fg=ACCENT_CIAN))
    
    def verificar_respuesta(self):
        if not self.activo or self.indice >= len(self.flashcards):
            return
        
        usuario = self.entry_respuesta.get().lower().strip()
        _, respuesta_correcta = self.flashcards[self.indice]
        
        if not usuario:
            self.lbl_resultado.config(
                text="✏  Por favor escribe una respuesta",
                fg=WARNING_GOLD
            )
            self.voz.hablar("Por favor escribe una respuesta")
            return
        
        usuario_normalizado = self._normalizar_respuesta(usuario)
        respuesta_normalizada = self._normalizar_respuesta(respuesta_correcta)
        
        es_correcto = usuario_normalizado == respuesta_normalizada
        
        print(f"Respuesta del usuario: '{usuario}'")
        print(f"Respuesta correcta: '{respuesta_correcta}'")
        print(f"¿Correcto?: {es_correcto}\n")
        
        if es_correcto:
            self.puntos += 1
            self.lbl_resultado.config(text="✔  ¡Correcto!", fg=SUCCESS_GREEN)
            self.voz.hablar("Correcto. Excelente.")
        else:
            self.lbl_resultado.config(
                text=f"✘  Respuesta correcta: {respuesta_correcta}",
                fg=ERROR_RED
            )
            self.voz.hablar(f"Incorrecto. La respuesta correcta es {respuesta_correcta}.")
        
        self.lbl_puntos.config(text=f"⭐  {self.puntos} pts")
        self.entry_respuesta.config(state="disabled")
        self.indice += 1
        
        self.root.after(2000, self.mostrar_pregunta)
    
    def finalizar(self):
        self.activo = False
        
        total = len(self.flashcards)
        porcentaje = int((self.puntos / total) * 100) if total > 0 else 0
        nombre = self.usuarios.obtener_nombre_actual()
        
        # ← Guardar estadísticas con nombre de usuario
        self.estadisticas.agregar_sesion(self.categoria_actual, self.puntos, total, nombre)
        
        # ← Actualizar puntos del usuario
        self.usuarios.actualizar_puntos(nombre, self.puntos)
        
        self.lbl_pregunta.config(text="🏆  ¡Test completado!", fg=ACCENT_VERDE)
        self.lbl_resultado.config(
            text=f"{nombre}: {self.puntos} de {total} ({porcentaje}%)",
            fg=ACCENT_ROSA
        )
        self.barra_progreso.establecer(1.0)
        self.entry_respuesta.config(state="disabled")
        self.btn_responder.config(state="disabled")
        self.btn_repetir.config(state="disabled")
        self.lbl_ia_badge.config(text="")
        
        self.btn_reinicio.pack(pady=10)
        
        print(f"\n{'='*50}")
        print(f"✅ TEST COMPLETADO")
        print(f"   Usuario: {nombre}")
        print(f"   Categoría: {self.categoria_actual}")
        print(f"   Puntuación: {self.puntos} de {total} ({porcentaje}%)")
        print(f"   Puntos totales acumulados: {self.usuarios.obtener_puntos_actuales()}")
        print(f"{'='*50}\n")
        
        mensaje = f"Excelente {nombre}. Completaste el test con {porcentaje} por ciento de aciertos."
        self.voz.hablar(mensaje)
    
    def salir_a_inicio(self):
        self.activo = False
        self.voz.detener()
        self.frame_juego.pack_forget()
        self.btn_reinicio.pack_forget()
        
        self.frame_seleccion.destroy()
        self.frame_seleccion = tk.Frame(self.root, bg=BG_PRINCIPAL)
        self.frame_seleccion.pack(fill="both", expand=True, padx=20, pady=10)
        self._crear_pantalla_seleccion()
    
    def reiniciar(self):
        self.indice = 0
        self.puntos = 0
        self.activo = True
        
        self.btn_reinicio.pack_forget()
        self.btn_responder.config(state="normal")
        self.btn_repetir.config(state="normal")
        self.lbl_resultado.config(text="")
        
        print(f"\n🔄 Reiniciando {self.categoria_actual}...\n")
        self.root.after(500, self.mostrar_pregunta)
    
    @staticmethod
    def _normalizar_respuesta(texto: str) -> str:
        texto = " ".join(texto.split())
        acentos = {
            'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ú': 'u',
            'à': 'a', 'è': 'e', 'ì': 'i', 'ò': 'o', 'ù': 'u',
        }
        for acentuada, normal in acentos.items():
            texto = texto.replace(acentuada, normal)
        return texto


# ═══════════════════════════════════════════════════════════════
#  PUNTO DE ENTRADA
# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("\n" + "="*60)
    print("📚 APLICACIÓN DE ESTUDIO CON VOZ v2.0 - INICIANDO")
    print("="*60)
    print("\nVerificando disponibilidad de síntesis de voz...")
    
    root = tk.Tk()
    app = AplicacionEstudio(root)
    
    print("\n✅ Interfaz gráfica lista")
    print("   Elige una categoría y comienza a aprender!\n")
    
    root.mainloop()
    print("\n👋 Aplicación cerrada.")

