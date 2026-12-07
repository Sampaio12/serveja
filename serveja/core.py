"""Núcleo do ServeJá — app do garçom OFFLINE-FIRST.

A reclamação nº 1 de quem usa app de garçom é a sincronização: o Wi-Fi cai
no meio do pico, o pedido some ou chega duplicado no caixa. O ServeJá foi
desenhado ao contrário:

1. TODA operação (abrir comanda, lançar item, pedir a conta) entra primeiro
   numa FILA LOCAL persistida em JSON, com um UUID próprio.
2. A fila tenta sincronizar com o SaborOS; cada operação só sai da fila
   quando o servidor CONFIRMA o recebimento.
3. Se a conexão cair, a fila fica guardada no aparelho e o garçom continua
   trabalhando. Quando o Wi-Fi volta, tudo sobe de uma vez.
4. Como cada operação tem UUID e o SaborOS é idempotente, reenviar a fila
   NUNCA duplica item na comanda.

Sem dependências externas: só a biblioteca padrão do Python.
"""
from __future__ import annotations

import json
import urllib.request
import uuid
from pathlib import Path

# Códigos simples de login dos garçons (troque pelos da sua equipe).
GARCONS_PADRAO = {"1001": "Carlos", "1002": "Ana", "1003": "Bruno"}


def _novo_uuid() -> str:
    return str(uuid.uuid4())


def dividir_conta(total: float, pessoas: int) -> list[float]:
    """Divide o total igualmente, ajustando os centavos.

    Ex.: R$ 100,00 entre 3 -> [33.34, 33.33, 33.33] (soma exata: 100.00).
    """
    if pessoas < 1:
        raise ValueError("É preciso pelo menos 1 pessoa.")
    centavos = round(total * 100)
    base, resto = divmod(centavos, pessoas)
    return [round((base + (1 if i < resto else 0)) / 100, 2) for i in range(pessoas)]


def calcular_gorjeta(total: float, percentual: float = 10.0) -> dict:
    gorjeta = round(total * percentual / 100, 2)
    return {"gorjeta": gorjeta, "total_com_gorjeta": round(total + gorjeta, 2)}


class FilaOffline:
    """Fila de operações persistida em JSON no aparelho do garçom."""

    def __init__(self, caminho: str | Path = "fila-serveja.json"):
        self.caminho = Path(caminho)
        self.ops: list[dict] = []
        self._carregar()

    def _carregar(self) -> None:
        if self.caminho.exists():
            try:
                self.ops = json.loads(self.caminho.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self.ops = []

    def _salvar(self) -> None:
        self.caminho.write_text(
            json.dumps(self.ops, ensure_ascii=False, indent=1), encoding="utf-8"
        )

    def adicionar(self, op: dict) -> dict:
        op.setdefault("uuid", _novo_uuid())
        self.ops.append(op)
        self._salvar()
        return op

    def pendentes(self) -> list[dict]:
        return list(self.ops)

    def confirmar(self, uuids) -> int:
        """Remove da fila as operações confirmadas pelo servidor."""
        confirmados = set(uuids)
        antes = len(self.ops)
        self.ops = [o for o in self.ops if o["uuid"] not in confirmados]
        self._salvar()
        return antes - len(self.ops)

    def __len__(self) -> int:
        return len(self.ops)


class ServeJa:
    """Sessão de um garçom: monta operações, enfileira e sincroniza."""

    def __init__(
        self,
        fila_caminho: str | Path = "fila-serveja.json",
        base_url: str | None = None,
        transport=None,
        garcons: dict | None = None,
    ):
        self.fila = FilaOffline(fila_caminho)
        self.base_url = (base_url or "http://localhost:8765").rstrip("/")
        # transport(ops) -> lista de resultados do servidor.
        # Injetável para testes; o padrão fala HTTP com o SaborOS.
        self.transport = transport or self._transport_http
        self.garcons = garcons or dict(GARCONS_PADRAO)
        self.garcom: str | None = None
        self.comandas: dict[str, int | None] = {}  # ref local -> comanda_id no SaborOS

    # ------------------------------------------------------------------
    # Login simples por código
    # ------------------------------------------------------------------
    def login(self, codigo: str) -> str:
        nome = self.garcons.get(str(codigo).strip())
        if not nome:
            raise ValueError("Código de garçom inválido.")
        self.garcom = nome
        return nome

    def _exigir_login(self) -> None:
        if not self.garcom:
            raise ValueError("Faça login com o código do garçom primeiro.")

    # ------------------------------------------------------------------
    # Operações do salão (sempre passam pela fila)
    # ------------------------------------------------------------------
    def abrir_comanda(self, mesa: int) -> str:
        """Abre a comanda e devolve a referência local (UUID da operação).

        A referência identifica a comanda no aparelho mesmo offline; depois
        da sincronização, `comanda_id(ref)` revela o número no SaborOS.
        """
        self._exigir_login()
        op = self.fila.adicionar(
            {"tipo": "abrir_comanda", "dados": {"mesa": mesa, "garcom": self.garcom}}
        )
        ref = op["uuid"]
        self.comandas[ref] = None
        self.sincronizar()
        return ref

    def adicionar_item(self, comanda_ref: str, produto_id: int, qtd: int = 1, observacao: str = "") -> str:
        self._exigir_login()
        op = self.fila.adicionar(
            {
                "tipo": "adicionar_item",
                "dados": {
                    "comanda_ref": comanda_ref,
                    "produto_id": produto_id,
                    "qtd": qtd,
                    "observacao": observacao,
                },
            }
        )
        self.sincronizar()
        return op["uuid"]

    def pedir_conta(self, comanda_ref: str) -> str:
        self._exigir_login()
        op = self.fila.adicionar(
            {"tipo": "pedir_conta", "dados": {"comanda_ref": comanda_ref}}
        )
        self.sincronizar()
        return op["uuid"]

    def comanda_id(self, comanda_ref: str) -> int | None:
        """Número da comanda no SaborOS (None enquanto não sincronizar)."""
        if comanda_ref.isdigit():
            return int(comanda_ref)
        return self.comandas.get(comanda_ref)

    # ------------------------------------------------------------------
    # Sincronização com confirmação
    # ------------------------------------------------------------------
    def sincronizar(self) -> int:
        """Envia as operações pendentes; retorna quantas foram confirmadas.

        Se o transporte falhar (Wi-Fi caiu, servidor fora do ar), nada é
        removido da fila e o garçom segue trabalhando offline.
        """
        pendentes = self.fila.pendentes()
        if not pendentes:
            return 0
        try:
            resultados = self.transport(pendentes)
        except Exception:
            return 0
        confirmados = []
        for resultado in resultados or []:
            if not resultado.get("ok"):
                continue
            confirmados.append(resultado["uuid"])
            if resultado.get("tipo") == "abrir_comanda" or (
                "comanda_id" in resultado and resultado["uuid"] in self.comandas
            ):
                self.comandas[resultado["uuid"]] = resultado.get("comanda_id")
            # abertura confirmada: guarda o mapeamento ref -> comanda_id
            if resultado["uuid"] in self.comandas and resultado.get("comanda_id"):
                self.comandas[resultado["uuid"]] = resultado["comanda_id"]
        return self.fila.confirmar(confirmados)

    def _transport_http(self, ops: list[dict]) -> list[dict]:
        corpo = json.dumps({"operacoes": ops}).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/sync",
            data=corpo,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read()).get("resultados", [])
