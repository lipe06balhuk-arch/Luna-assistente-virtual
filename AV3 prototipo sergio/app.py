import csv
import os
import random
from collections import Counter
from datetime import datetime

ARQ = "registros.csv"
CAMPOS = ["data", "operador", "cliente", "abertura", "objecoes", "resultado"]

ABERTURAS = {
    "direta": "{s}, {nome}. Aqui é {op}, da Bellinati Perez. Tem um minuto?",
    "empatica": "{s}, {nome}, tudo bem? Sou {op}, da Bellinati Perez. "
                "Quero ajudar a achar uma solução que caiba no seu orçamento.",
}
BASE = {"direta": [18, 82], "empatica": [34, 66]}  # histórico inicial [sucessos, falhas]

OBJECOES = {
    "1": ("sem_condicoes", "Entendo, {nome}. Qual valor de entrada ficaria confortável? "
                           "Posso parcelar o restante."),
    "2": ("sem_tempo", "Sem problema, {nome}! Qual o melhor dia e horário para eu retornar?"),
    "3": ("ja_paguei", "Obrigada por avisar, {nome}. Pode me informar a data e a forma do "
                       "pagamento? Vou verificar a baixa."),
}
RESULTADOS = {"1": "acordo", "2": "sem_acordo", "3": "retorno"}


# ---------- dados ----------
def ler_registros():
    if not os.path.exists(ARQ):
        return []
    with open(ARQ, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def salvar(registro):
    novo = not os.path.exists(ARQ)
    with open(ARQ, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS)
        if novo:
            w.writeheader()
        w.writerow(registro)


# ---------- algoritmo: aprende com os registros ----------
def escolher_abertura():
    h = {a: list(v) for a, v in BASE.items()}
    for r in ler_registros():
        if r["abertura"] in h:
            h[r["abertura"]][0 if r["resultado"] == "acordo" else 1] += 1
    return max(h, key=lambda a: random.betavariate(h[a][0] + 1, h[a][1] + 1))


def relatorio():
    regs = ler_registros()
    print("\n===== RELATÓRIO =====")
    if not regs:
        print("Nenhuma ligação registrada ainda.")
        return
    print(f"Total de ligações: {len(regs)}")
    for campo in ("abertura", "operador"):
        print(f"\nTaxa de acordo por {campo}:")
        for chave in sorted({r[campo] for r in regs}):
            grupo = [r for r in regs if r[campo] == chave]
            ok = sum(r["resultado"] == "acordo" for r in grupo)
            print(f"  {chave}: {ok}/{len(grupo)} ({ok / len(grupo):.0%})")
    cont = Counter(o for r in regs for o in r["objecoes"].split("|") if o)
    print("\nObjeções mais frequentes:", dict(cont.most_common()) or "nenhuma")


# ---------- ligação ----------
def ligacao(operador, cliente):
    hora = datetime.now().hour
    saudacao = "Bom dia" if hora < 12 else "Boa tarde" if hora < 18 else "Boa noite"
    ab = escolher_abertura()
    print(f"\n[Abertura sugerida: {ab}]")
    print(ABERTURAS[ab].format(s=saudacao, nome=cliente, op=operador))

    objecoes = []
    while True:
        print("\nO que o cliente respondeu?")
        for k, (nome, _) in OBJECOES.items():
            print(f"  {k} - {nome}")
        print("  4 - Finalizar ligação")
        op = input("Escolha: ").strip()
        if op in OBJECOES:
            nome, resp = OBJECOES[op]
            objecoes.append(nome)
            print(f"\n>> {resp.format(nome=cliente)}")
        elif op == "4":
            break
        else:
            print("Opção inválida.")

    print("\nResultado: 1 - Acordo | 2 - Sem acordo | 3 - Retorno")
    res = RESULTADOS.get(input("Escolha: ").strip(), "sem_acordo")
    salvar({"data": datetime.now().strftime("%Y-%m-%d %H:%M"), "operador": operador,
            "cliente": cliente, "abertura": ab, "objecoes": "|".join(objecoes),
            "resultado": res})
    print(f"Ligação registrada ({res}).")


def main():
    operador = input("Nome do operador: ").strip() or "Operador"
    while True:
        cliente = input("\nNome do cliente (Enter para sair): ").strip()
        if not cliente:
            break
        ligacao(operador, cliente)
    relatorio()


if __name__ == "__main__":
    main()