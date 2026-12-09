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
import os
import ipaddress
import shutil
import tempfile
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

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
        if not self.caminho.exists():
            self.ops = []
            return
        try:
            dados = json.loads(self.caminho.read_text(encoding="utf-8"))
            if not isinstance(dados, list):
                raise ValueError("A raiz da fila deve ser uma lista.")
            for indice, op in enumerate(dados):
                if not isinstance(op, dict):
                    raise ValueError(f"Operação {indice} inválida.")
                if not isinstance(op.get("uuid"), str) or not op["uuid"].strip():
                    raise ValueError(f"Operação {indice} sem UUID válido.")
                if not isinstance(op.get("tipo"), str) or not isinstance(op.get("dados"), dict):
                    raise ValueError(f"Operação {indice} com estrutura inválida.")
            self.ops = dados
        except (json.JSONDecodeError, UnicodeDecodeError, OSError, ValueError) as exc:
            # Nunca transformar uma fila ilegível em fila vazia: isso apagaria
            # silenciosamente pedidos que ainda não foram confirmados pelo servidor.
            carimbo = datetime.now().strftime("%Y%m%d-%H%M%S")
            preservado = self.caminho.with_name(
                f"{self.caminho.name}.corrompido-{carimbo}-{uuid.uuid4().hex[:8]}"
            )
            try:
                shutil.copy2(self.caminho, preservado)
            except OSError as copia_exc:
                raise RuntimeError(
                    f"Fila offline ilegível e não foi possível preservar o original: {self.caminho}"
                ) from copia_exc
            raise RuntimeError(
                f"Fila offline ilegível. O arquivo original foi preservado em {preservado}; "
                "não continue lançando pedidos até recuperar a fila."
            ) from exc

    def _salvar(self) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        conteudo = json.dumps(self.ops, ensure_ascii=False, indent=1).encode("utf-8")
        temporario = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=self.caminho.parent,
                prefix=f".{self.caminho.name}.", suffix=".tmp", delete=False
            ) as arquivo:
                temporario = Path(arquivo.name)
                arquivo.write(conteudo)
                arquivo.flush()
                os.fsync(arquivo.fileno())
            os.replace(temporario, self.caminho)
            try:
                os.chmod(self.caminho, 0o600)
            except OSError:
                pass
        finally:
            if temporario is not None and temporario.exists():
                temporario.unlink()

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
        partes_url = urlsplit(self.base_url)
        if (
            partes_url.scheme not in ("http", "https")
            or not partes_url.hostname
            or partes_url.username is not None
            or partes_url.password is not None
            or partes_url.query
            or partes_url.fragment
        ):
            raise ValueError("URL do SaborOS inválida; informe uma origem HTTP(S) sem credenciais.")
        if partes_url.scheme == "http":
            host = partes_url.hostname.lower()
            try:
                loopback = ipaddress.ip_address(host).is_loopback
            except ValueError:
                loopback = host == "localhost"
            if not loopback:
                raise ValueError(
                    "HTTP sem TLS só é permitido para loopback. Use HTTPS para servidores remotos."
                )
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
