"""
Protótipo - Assistente virtual de ligação Bellinati Perez
Rodar: python amostra_completa.py

Banco de dados:
  - MongoDB: pip install pymongo  e defina a variável MONGO_URI
      (Windows:   set MONGO_URI=mongodb://localhost:27017
       Linux/Mac: export MONGO_URI=mongodb://localhost:27017)
  - Sem MONGO_URI (ou sem conexão): grava em 'ligacoes.jsonl' (modo teste local)

Transcrição de áudio (opcional): pip install faster-whisper
"""
import json
import os
import random
import re
import unicodedata
from collections import Counter
from datetime import datetime

NOME_ASSISTENTE = "Luna"   # nome da assistente virtual (troque aqui se quiser)
TELEFONE_COMPROVANTE = "0800 723 9204"
SITE = "bellinatiperez.com.br"
MSG_PAGAMENTO_APP = "O pagamento é feito diretamente pelo app, nas formas PIX ou boleto."


# ======================================================================
# Banco de dados (MongoDB com fallback local)
# ======================================================================
class Banco:
    ARQUIVO = "ligacoes.jsonl"

    def __init__(self):
        self.col = None
        uri = os.getenv("MONGO_URI")
        if uri:
            try:
                from pymongo import MongoClient
                cli = MongoClient(uri, serverSelectionTimeoutMS=2000)
                cli.admin.command("ping")
                self.col = cli["bellinati"]["ligacoes"]
                print("[Banco] Conectado ao MongoDB.")
            except Exception as e:
                print(f"[Banco] MongoDB indisponível ({e.__class__.__name__}). Usando arquivo local.")
        else:
            print("[Banco] MONGO_URI não definida. Usando arquivo local.")

    def salvar(self, doc: dict):
        if self.col is not None:
            self.col.insert_one(dict(doc))
        else:
            with open(self.ARQUIVO, "a", encoding="utf-8") as f:
                f.write(json.dumps(doc, ensure_ascii=False) + "\n")

    def todos(self) -> list:
        if self.col is not None:
            return list(self.col.find({}, {"_id": 0}))
        if not os.path.exists(self.ARQUIVO):
            return []
        with open(self.ARQUIVO, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]


# ======================================================================
# Utilidades de entrada
# ======================================================================
def normalizar(txt: str) -> str:
    txt = unicodedata.normalize("NFD", txt.lower())
    return "".join(c for c in txt if unicodedata.category(c) != "Mn")


EMAIL_RE = r"[\w.+-]+@[\w-]+\.[\w.-]+"


def _digitos_telefone(txt: str) -> str:
    d = re.sub(r"\D", "", txt)
    if d.startswith("55") and len(d) in (12, 13):   # remove o +55
        d = d[2:]
    return d


def contato_valido(txt: str) -> bool:
    """Aceita e-mail válido ou telefone completo com DDD (10 ou 11 dígitos)."""
    if re.fullmatch(EMAIL_RE, txt):
        return True
    return len(_digitos_telefone(txt)) in (10, 11)


def contato_normalizado(txt: str) -> str:
    return txt.lower() if re.fullmatch(EMAIL_RE, txt) else _digitos_telefone(txt)


def perguntar(texto: str, validos: list) -> str:
    while True:
        r = input(texto).strip().lower()
        if r in validos:
            return r
        print(f"  Opção inválida. Use: {', '.join(validos)}")


def escolher_pagamento() -> str:
    print("  Formas de pagamento: 1 - PIX | 2 - Boleto")
    return {"1": "pix", "2": "boleto"}[perguntar("  Forma escolhida pelo cliente: ", ["1", "2"])]


def encerrar_ligacao() -> bool:
    """Pergunta no final: encerrar a ligação? sim/não."""
    while True:
        r = normalizar(input("\nEncerrar a ligação? (sim/não): ").strip())
        if r in ("s", "sim"):
            return True
        if r in ("n", "nao"):
            return False
        print("  Responda sim ou não.")


# ======================================================================
# Algoritmo de análise: sugere a opção a partir da fala do cliente
# (a fala pode vir de transcrição de áudio - ver transcrever_audio)
# ======================================================================
PALAVRAS = {
    "1": ["parcel", "dividir"],
    "2": ["ja paguei", "quitei", "paguei", "ja foi pago"],
    "3": ["nao quero", "sem interesse", "nao vou pagar", "nao tenho interesse"],
    "4": ["desempreg", "sem emprego", "perdi o emprego", "sem trabalho"],
    "5": ["a vista", "avista", "tudo de uma vez"],
    "7": ["suporte", "o app nao", "site", "erro", "nao consigo acessar"],
}


def sugerir_opcao(frase: str):
    f = normalizar(frase)
    for opcao, termos in PALAVRAS.items():
        if any(t in f for t in termos):
            return opcao
    return None


def transcrever_audio(caminho: str) -> str:
    """OPCIONAL (pip install faster-whisper): transcreve o áudio da ligação."""
    from faster_whisper import WhisperModel
    segs, _ = WhisperModel("small", compute_type="int8").transcribe(caminho, language="pt")
    return " ".join(s.text for s in segs)


# ======================================================================
# Abertura da ligação (aprende com o banco - Thompson Sampling)
# Obs.: a abertura NÃO cita dívida antes de o cliente confirmar os dados.
# ======================================================================
ABERTURAS = {
    "direta": "Tem um minuto para conversarmos?",
    "empatica": "Tudo bem? Quero ajudar a encontrar uma solução que caiba no seu orçamento.",
}
BASE = {"direta": [18, 82], "empatica": [34, 66]}  # histórico inicial [sucessos, falhas]


def escolher_abertura(registros: list) -> str:
    h = {a: list(v) for a, v in BASE.items()}
    for r in registros:
        if r.get("abertura") in h:
            h[r["abertura"]][0 if r.get("resultado") == "acordo" else 1] += 1
    return max(h, key=lambda a: random.betavariate(h[a][0] + 1, h[a][1] + 1))


# ======================================================================
# Tratativas das 7 opções  (voc = vocativo; vazio, pois não coletamos o nome)
# ======================================================================
def op_parcelamento(voc):
    v = perguntar("  Em quantas vezes o cliente quer parcelar? (2/4/6/8/10): ",
                  ["2", "4", "6", "8", "10"])
    print(f"\n>> Perfeito{voc}, parcelamento em {v}x. {MSG_PAGAMENTO_APP}")
    forma = escolher_pagamento()
    return {"parcelas": int(v), "forma_pagamento": forma}


def op_ja_paguei(voc):
    print(f"\n>> Obrigada por avisar{voc}. Se a fatura já está paga, por gentileza encaminhe "
          f"o comprovante pelo número {TELEFONE_COMPROVANTE} para darmos a baixa.")
    return {}


def op_sem_interesse(voc):
    print("  Motivo: 1 - Valor alto | 2 - Não reconhece a dívida | 3 - Outro")
    m = perguntar("  Por qual motivo o cliente está sem interesse? ", ["1", "2", "3"])
    motivo = {"1": "valor_alto", "2": "nao_reconhece", "3": "outro"}[m]
    if m == "3":
        motivo = "outro: " + input("  Descreva o motivo: ").strip()
    elif m == "2":
        print(f"\n>> Entendo{voc}. Posso informar a origem do débito e registrar sua contestação.")
    else:
        print(f"\n>> Entendo{voc}. Possuímos descontos no contrato que podem reduzir esse valor. "
              "Vamos ver a melhor condição?")
    recusou = perguntar("  O cliente continua recusando? (s/n): ", ["s", "n"]) == "s"
    if recusou:
        print("\n>> Preciso te informar que, enquanto o contrato não for regularizado, juros e multas "
              "contratuais continuam sendo aplicados diariamente e novos contatos de cobrança "
              "poderão ocorrer. Prefiro que a gente resolva agora de forma vantajosa para você.")
    return {"motivo": motivo, "manteve_recusa": recusou}


def op_desemprego(voc):
    print(f"\n>> Entendo{voc}. Vou te fazer algumas perguntas para encontrar a melhor saída.")
    return {
        "situacao_atual": input("  Qual a situação atual do cliente? ").strip(),
        "renda_extra": input("  Está com alguma renda extra? ").strip(),
        "ajuda_de_terceiros": input("  Tem alguém que possa ajudar no momento? ").strip(),
        "previsao_pagamento": input("  Qual a previsão para pagar a fatura? ").strip(),
    }


def op_a_vista(voc):
    print("\n>> O pagamento à vista é feito diretamente pelo app, nas formas PIX ou boleto.")
    pediu = perguntar("  O cliente pediu desconto? (s/n): ", ["s", "n"]) == "s"
    if pediu:
        print(">> Verifique no sistema o desconto disponível no contrato e apresente ao cliente.")
    else:
        print(">> Não ofereça desconto (só se o cliente pedir).")
    print(">> Benefícios: desconto no contrato e bom relacionamento com o banco.\n"
          ">> Consequências de não pagar: juros e multas diários.")
    forma = escolher_pagamento()
    return {"pediu_desconto": pediu, "forma_pagamento": forma}


def op_outros(voc):
    return {"descricao": input("  Descreva a solicitação do cliente: ").strip()}


def op_suporte(voc):
    print(f"\n>> Para suporte técnico, oriente o cliente a entrar em contato diretamente "
          f"pelo site {SITE}.")
    return {}


OPCOES = {
    "1": ("parcelamento", "Parcelamento", op_parcelamento),
    "2": ("ja_paguei", "Já paguei a fatura", op_ja_paguei),
    "3": ("sem_interesse", "Sem interesse", op_sem_interesse),
    "4": ("desemprego", "Desemprego", op_desemprego),
    "5": ("a_vista", "À vista", op_a_vista),
    "6": ("outros", "Outros", op_outros),
    "7": ("suporte_tecnico", "Suporte técnico", op_suporte),
}


# ======================================================================
# Ligação e relatório
# ======================================================================
def identificar_cliente():
    """Pede e-mail ou telefone UMA vez na ligação. Retorna None se o cliente recusar."""
    print("\n>> Para prosseguir com o atendimento, preciso confirmar seus dados. "
          "Pode me informar seu e-mail ou número de telefone completo, com DDD?")
    print("   (Digite a resposta do cliente. Enter vazio = cliente não quer informar)")
    while True:
        txt = input("Resposta do cliente: ").strip()
        if not txt:
            return None
        if contato_valido(txt):
            return contato_normalizado(txt)
        # Só corrige a digitação do operador; não é um novo pedido ao cliente.
        print("  Dado incompleto: digite e-mail válido ou telefone completo com DDD "
              "(Enter se o cliente recusar).")


def ligacao(banco: Banco):
    hora = datetime.now().hour
    saudacao = "Bom dia" if hora < 12 else "Boa tarde" if hora < 18 else "Boa noite"
    ab = escolher_abertura(banco.todos())
    data = datetime.now().strftime("%Y-%m-%d %H:%M")

    # ---- 1. Apresentação da assistente ----
    print(f"\n[Abertura sugerida: {ab}]")
    print(f"{saudacao}! Me chamo {NOME_ASSISTENTE}, assistente virtual da Bellinati Perez.")
    print(ABERTURAS[ab])
    print("(Aviso: esta ligação pode ser gravada.)")

    # ---- 2. Identificação: uma única vez por ligação ----
    cliente = identificar_cliente()
    if cliente is None:
        print("\n>> Sem a confirmação dos dados não podemos prosseguir com o atendimento. "
              "Agradeço o contato e tenha um bom dia.")
        banco.salvar({"data": data, "operador": NOME_ASSISTENTE, "cliente": "nao_informado",
                      "abertura": ab, "opcoes": [], "resultado": "sem_identificacao"})
        print("Ligação encerrada e registrada (sem_identificacao).")
        return

    print("\n>> Obrigada, dados confirmados.")

    # ---- 3. Atendimento ----
    registradas = []
    while True:
        print("\nO que o cliente respondeu?")
        for k, (_, titulo, _) in OPCOES.items():
            print(f"  {k} - {titulo}")
        print("  8 - Encerrar ligação")
        esc = input("Escolha (ou frase do cliente, ou audio:arquivo.wav): ").strip()

        if esc in OPCOES:
            chave, _, funcao = OPCOES[esc]
            registradas.append({"opcao": chave, "detalhes": funcao("")})
            if encerrar_ligacao():
                break
        elif esc == "8":
            if encerrar_ligacao():
                break
        elif esc.lower().startswith("audio:"):
            caminho = esc[6:].strip().strip('"')
            try:
                frase = transcrever_audio(caminho)
                print(f"  Transcrição: {frase}")
                sug = sugerir_opcao(frase)
                print(f"  Sugestão: opção {sug} - {OPCOES[sug][1]}" if sug
                      else "  Não identifiquei a opção. Escolha manualmente.")
            except ImportError:
                print("  faster-whisper não instalado. Rode: pip install faster-whisper")
            except Exception as e:
                print(f"  Não consegui transcrever ({e.__class__.__name__}). "
                      "Verifique o caminho do arquivo de áudio.")
        elif esc:
            sug = sugerir_opcao(esc)
            print(f"  Sugestão: opção {sug} - {OPCOES[sug][1]}" if sug
                  else "  Não identifiquei a opção. Escolha manualmente.")

    # ---- 4. Resultado e registro ----
    print("\nResultado: 1 - Acordo | 2 - Sem acordo | 3 - Retorno")
    res = {"1": "acordo", "2": "sem_acordo", "3": "retorno"}[perguntar("Escolha: ", ["1", "2", "3"])]
    banco.salvar({"data": data, "operador": NOME_ASSISTENTE, "cliente": cliente,
                  "abertura": ab, "opcoes": registradas, "resultado": res})
    print(f"Ligação encerrada e registrada ({res}).")


def relatorio(banco: Banco):
    regs = banco.todos()
    print("\n===== RELATÓRIO =====")
    if not regs:
        print("Nenhuma ligação registrada ainda.")
        return
    print(f"Total de ligações: {len(regs)}")
    sem_id = sum(r["resultado"] == "sem_identificacao" for r in regs)
    print(f"Ligações sem identificação do cliente: {sem_id}")
    print("\nTaxa de acordo por abertura:")
    for chave in sorted({r["abertura"] for r in regs}):
        g = [r for r in regs if r["abertura"] == chave]
        ok = sum(r["resultado"] == "acordo" for r in g)
        print(f"  {chave}: {ok}/{len(g)} ({ok / len(g):.0%})")
    cont = Counter(o["opcao"] for r in regs for o in r["opcoes"])
    print("\nOpções mais frequentes:", dict(cont.most_common()) or "nenhuma")


def main():
    banco = Banco()
    print("\n=== Bellinati Perez - Assistente virtual ===")
    ligacao(banco)
    relatorio(banco)


if __name__ == "__main__":
    main()