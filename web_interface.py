from flask import Flask, render_template, request, redirect
from mafeo_core import MafeoCompanion
import threading

app = Flask(__name__)

mafeo = MafeoCompanion()

threading.Thread(target=mafeo.run, daemon=True).start()

@app.route("/")
def control():
    return render_template("control.html", mafeo=mafeo)

@app.route("/toggle_microphone")
def toggle_microphone():
    mafeo.microfono_activo = not mafeo.microfono_activo
    return redirect("/")

@app.route("/toggle_voice")
def toggle_voice():
    mafeo.voz_activa = not mafeo.voz_activa
    return redirect("/")

@app.route("/config", methods=["GET", "POST"])
def config():

    if request.method == "POST":

        modelo = request.form.get("model")
        voz = request.form.get("voice")
        prompt = request.form.get("prompt")

        if modelo:
            mafeo.set_model(modelo)

        if voz:
            mafeo.set_voice(voz)

        if prompt:
            mafeo.set_prompt(prompt)

        return redirect("/")

    return render_template("config.html")
    

if __name__ == "__main__":
    app.run(port=5000)