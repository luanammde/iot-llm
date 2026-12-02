import json
import os
import random
import time
import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv("../.env")

cenario = "normal"
estado = {"ventilador": "OFF", "lampada": "OFF", "bomba": "OFF"}
temp, umid = 26.0, 55.0
DEV = {"identifiers": ["casa_sim"], "name": "Casa Simulada"}

def on_connect(c, u, f, rc, p):
    cfg = lambda t, d: c.publish(f"homeassistant/{t}/config", json.dumps(d), retain=True)
    av = {"availability_topic": "casa/sensor/status", "device": DEV}

    cfg("sensor/casa_temp", {
        "name": "Temperatura Sala",
        "unique_id": "casa_temp",
        "state_topic": "casa/sala/temperatura",
        "unit_of_measurement": "°C",
        "device_class": "temperature",
        "state_class": "measurement",
        **av
    })

    cfg("sensor/casa_umid", {
        "name": "Umidade Sala",
        "unique_id": "casa_umid",
        "state_topic": "casa/sala/umidade",
        "unit_of_measurement": "%",
        "device_class": "humidity",
        "state_class": "measurement",
        **av
    })

    for d in estado:
        cfg(f"switch/casa_{d}", {
            "name": d.capitalize(),
            "unique_id": f"casa_{d}",
            "command_topic": f"casa/{d}/set",
            "state_topic": f"casa/{d}/state",
            "device": DEV
        })
        c.publish(f"casa/{d}/state", estado[d], retain=True)

    cfg("select/casa_cenario", {
        "name": "Cenário Simulador",
        "unique_id": "casa_cenario",
        "command_topic": "casa/simulador/cenario/set",
        "state_topic": "casa/simulador/cenario",
        "options": ["normal", "onda_calor", "queda_umidade", "falha_sensor"],
        "device": DEV
    })
    c.publish("casa/simulador/cenario", cenario, retain=True)

    c.subscribe([("casa/+/set", 0), ("casa/simulador/cenario/set", 0)])

def on_message(c, u, m):
    global cenario
    p = m.payload.decode()
    if m.topic == "casa/simulador/cenario/set":
        cenario = p
        c.publish("casa/simulador/cenario", p, retain=True)
    else:
        d = m.topic.split("/")[1]
        if d in estado and p in ("ON", "OFF"):
            estado[d] = p
            c.publish(f"casa/{d}/state", p, retain=True)

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
c.username_pw_set(os.getenv("MQTT_USER"), os.getenv("MQTT_PASS"))
c.will_set("casa/sensor/status", "offline", retain=True)
c.on_connect, c.on_message = on_connect, on_message
c.connect(os.getenv("MQTT_HOST"), int(os.getenv("MQTT_PORT", 1883)))
c.loop_start()

print("Simulador rodando! Pressione Control + C para parar.")

while True:
    if cenario == "falha_sensor":
        c.publish("casa/sensor/status", "offline", retain=True)
    else:
        c.publish("casa/sensor/status", "online", retain=True)
        alvo_t = 35 if cenario == "onda_calor" else 26
        alvo_u = 30 if cenario == "queda_umidade" else 55
        if estado["ventilador"] == "ON":
            alvo_t -= 4
        temp += (alvo_t - temp) * 0.1 + random.uniform(-0.2, 0.2)
        umid += (alvo_u - umid) * 0.1 + random.uniform(-0.5, 0.5)
        c.publish("casa/sala/temperatura", round(temp, 1))
        c.publish("casa/sala/umidade", round(umid, 1))
    time.sleep(5)
