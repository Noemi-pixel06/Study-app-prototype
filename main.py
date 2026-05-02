import pyttsx3
import random
import tkinter as tk

# ---------------- VOZ ----------------
engine = pyttsx3.init()
engine.setProperty('rate', 130)
engine.setProperty('volume', 1.0)

voices = engine.getProperty('voices')
engine.setProperty('voice', voices[0].id)

def hablar(texto):
    print("Voz:", texto)
    engine.say(texto)
    engine.runAndWait()

# ---------------- DATOS ----------------
flashcards = [
    ("¿Capital de Francia?", "París"),
    ("¿2 + 2?", "4"),
    ("¿Color del cielo?", "azul"),
    ("¿Capital de México?", "Ciudad de mexico")
]

random.shuffle(flashcards)

index = 0
puntos = 0

# ---------------- FUNCIONES ----------------
def mostrar_pregunta():
    global index

    if index < len(flashcards):
        pregunta, _ = flashcards[index]

        lbl_pregunta.config(text=pregunta)

        hablar("Pregunta")
        hablar(pregunta)

    else:
        finalizar()

def verificar():
    global index, puntos

    if index >= len(flashcards):
        return

    user = entry.get().lower().strip()
    _, respuesta = flashcards[index]

    if user == respuesta:
        puntos += 1
        hablar("Correcto")
        lbl_resultado.config(text="✔ Correcto")
    else:
        hablar("Incorrecto")
        hablar("La respuesta correcta es " + respuesta)
        lbl_resultado.config(text=f"✘ Era: {respuesta}")

    index += 1
    entry.delete(0, tk.END)

    mostrar_pregunta()

def finalizar():
    lbl_pregunta.config(text="Fin del test")
    lbl_resultado.config(text=f"Puntaje: {puntos}/{len(flashcards)}")

    hablar(f"Terminaste el test. Tu puntaje es {puntos} de {len(flashcards)}")

# ---------------- INTERFAZ ----------------
root = tk.Tk()
root.title("App de Estudio con Voz")
root.geometry("450x300")

lbl_titulo = tk.Label(root, text="📚 App de Estudio", font=("Arial", 16))
lbl_titulo.pack(pady=10)

lbl_pregunta = tk.Label(root, text="Presiona comenzar", wraplength=400)
lbl_pregunta.pack(pady=10)

entry = tk.Entry(root, width=40)
entry.pack(pady=5)

btn_responder = tk.Button(root, text="Responder", command=verificar)
btn_responder.pack(pady=5)

btn_siguiente = tk.Button(root, text="Siguiente", command=mostrar_pregunta)
btn_siguiente.pack(pady=5)

lbl_resultado = tk.Label(root, text="")
lbl_resultado.pack(pady=10)

btn_inicio = tk.Button(root, text="Comenzar", command=mostrar_pregunta)
btn_inicio.pack(pady=5)

root.mainloop()
