import sys
import time
import ollama
from agent import TOOLS, SYSTEM

# (frase, ferramenta esperada ou None, argumentos esperados)
CASOS = [
    ("Tá quente aí?", "ler_sensor", {"nome": "temperatura"}),
    ("Qual a umidade agora?", "ler_sensor", {"nome": "umidade"}),
    ("Como foi a temperatura nas últimas 3 horas?", "consultar_historico", {"sensor": "temperatura", "horas": 3}),
    ("Média da umidade nas últimas 6 horas", "consultar_historico", {"sensor": "umidade", "horas": 6}),
    ("Liga o ventilador", "controlar_dispositivo", {"nome": "ventilador", "acao": "ON"}),
    ("Desliga a lâmpada", "controlar_dispositivo", {"nome": "lampada", "acao": "OFF"}),
    ("Liga a bomba por 5 minutos", "controlar_dispositivo", {"nome": "bomba", "acao": "ON"}),
    ("Me avisa quando a umidade cair abaixo de 40%", "criar_alerta", {"sensor": "umidade", "condicao": "abaixo", "valor": 40}),
    ("Avisa se a temperatura passar de 32 graus", "criar_alerta", {"sensor": "temperatura", "condicao": "acima", "valor": 32}),
    ("O que está ligado em casa?", "listar_dispositivos", {}),
    ("Tá quente aí? Liga o ventilador se passar de 28°", "ler_sensor", {"nome": "temperatura"}),
    ("Tá seco aqui?", "ler_sensor", {"nome": "umidade"}),
    ("Abre o portão da garagem", None, {}),
    ("Conta uma piada", None, {}),
    ("Liga o ar condicionado", None, {}),
]


def igual(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return str(a).lower() == str(b).lower()


def avaliar(modelo):
    acertos, tempo, linhas = 0, 0.0, []
    for texto, tool, args in CASOS:
        t0 = time.time()
        try:
            msg = ollama.chat(
                model=modelo,
                tools=TOOLS,
                messages=[
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": texto},
                ],
            ).message
            calls = msg.tool_calls or []
        except Exception:
            calls = []
        dt = time.time() - t0
        tempo += dt
        if tool is None:
            ok = len(calls) == 0
        else:
            ok = (
                bool(calls)
                and calls[0].function.name == tool
                and all(igual(calls[0].function.arguments.get(k), v) for k, v in args.items())
            )
        acertos += ok
        linhas.append(f"| {texto} | {'✅' if ok else '❌'} | {dt:.1f}s |")

    print(f"\n### {modelo}: {acertos}/{len(CASOS)} acertos, média {tempo/len(CASOS):.1f}s")
    print("| Comando | Acertou | Tempo |\n| :--- | :---: | :---: |")
    print("\n".join(linhas))


if __name__ == "__main__":
    modelos = sys.argv[1:] or ["hermes3:8b", "qwen2.5:7b"]
    for m in modelos:
        avaliar(m)
