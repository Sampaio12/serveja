"""Testes do ServeJá — rode com:  python3 -m unittest discover -s tests -v

O servidor é SIMULADO com a mesma semântica do SaborOS: guarda os UUIDs
já aplicados e ignora repetições (idempotência), registra itens lançados.
"""
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from serveja import FilaOffline, ServeJa, calcular_gorjeta, dividir_conta  # noqa: E402


class ServidorSimulado:
    """Imita o POST /sync do SaborOS, com idempotência por UUID."""

    def __init__(self):
        self.aplicados = {}       # uuid -> resultado
        self.comandas = {}        # comanda_id -> {"mesa":..., "itens":[...]}
        self.contas_pedidas = []
        self._prox = 1
        self.no_ar = True

    def __call__(self, ops):
        if not self.no_ar:
            raise ConnectionError("Wi-Fi caiu")
        resultados = []
        refs = {}
        for op in ops:
            uuid = op["uuid"]
            if uuid in self.aplicados:  # reenvio: confirma sem reaplicar
                resultados.append(self.aplicados[uuid])
                continue
            dados = op["dados"]
            r = {"uuid": uuid, "ok": True}
            if op["tipo"] == "abrir_comanda":
                cid = self._prox
                self._prox += 1
                self.comandas[cid] = {"mesa": dados["mesa"], "itens": []}
                refs[uuid] = cid
                r["comanda_id"] = cid
            elif op["tipo"] == "adicionar_item":
                ref = dados["comanda_ref"]
                cid = int(ref) if str(ref).isdigit() else refs.get(ref)
                if cid is None:  # tenta nos resultados já aplicados
                    cid = self.aplicados.get(ref, {}).get("comanda_id")
                self.comandas[cid]["itens"].append(dados)
                r["comanda_id"] = cid
            elif op["tipo"] == "pedir_conta":
                ref = dados["comanda_ref"]
                cid = int(ref) if str(ref).isdigit() else refs.get(ref)
                if cid is None:
                    cid = self.aplicados.get(ref, {}).get("comanda_id")
                self.contas_pedidas.append(cid)
                r["comanda_id"] = cid
            self.aplicados[uuid] = r
            resultados.append(r)
        return resultados


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.arquivo = Path(self.tmp.name) / "fila.json"
        self.servidor = ServidorSimulado()
        self.app = ServeJa(self.arquivo, transport=self.servidor)
        self.app.login("1001")

    def tearDown(self):
        self.tmp.cleanup()


class TestaLogin(Base):
    def test_http_remoto_sem_tls_e_bloqueado(self):
        with self.assertRaisesRegex(ValueError, "Use HTTPS"):
            ServeJa(self.arquivo, base_url="http://saboros.exemplo")

    def test_https_remoto_e_aceito(self):
        app = ServeJa(self.arquivo, base_url="https://saboros.exemplo")
        self.assertEqual(app.base_url, "https://saboros.exemplo")

    def test_http_loopback_e_aceito(self):
        app = ServeJa(self.arquivo, base_url="http://127.0.0.1:8765")
        self.assertEqual(app.base_url, "http://127.0.0.1:8765")

    def test_url_com_credenciais_e_rejeitada(self):
        with self.assertRaisesRegex(ValueError, "URL do SaborOS inválida"):
            ServeJa(self.arquivo, base_url="https://usuario:senha@saboros.exemplo")

    def test_login_valido(self):
        self.assertEqual(self.app.garcom, "Carlos")

    def test_login_invalido(self):
        app = ServeJa(self.arquivo, transport=self.servidor)
        with self.assertRaises(ValueError):
            app.login("9999")

    def test_sem_login_nao_opera(self):
        app = ServeJa(self.arquivo, transport=self.servidor)
        with self.assertRaises(ValueError):
            app.abrir_comanda(1)


class TestaFilaOffline(Base):
    def test_fila_persiste_em_json(self):
        self.servidor.no_ar = False  # offline: nada sincroniza
        ref = self.app.abrir_comanda(5)
        self.app.adicionar_item(ref, 10, 2, "sem cebola")
        self.assertEqual(len(self.app.fila), 2)
        # novo objeto sobre o mesmo arquivo enxerga a fila (aparelho reiniciou)
        fila2 = FilaOffline(self.arquivo)
        self.assertEqual(len(fila2), 2)
        self.assertEqual(fila2.pendentes()[0]["tipo"], "abrir_comanda")

    def test_offline_acumula_e_depois_sincroniza_tudo(self):
        self.servidor.no_ar = False
        ref = self.app.abrir_comanda(7)
        self.app.adicionar_item(ref, 10, 1)
        self.app.adicionar_item(ref, 11, 3, "ponto da carne: ao ponto")
        self.app.pedir_conta(ref)
        self.assertEqual(len(self.app.fila), 4)  # tudo guardado no aparelho
        self.servidor.no_ar = True  # Wi-Fi voltou
        confirmados = self.app.sincronizar()
        self.assertEqual(confirmados, 4)
        self.assertEqual(len(self.app.fila), 0)
        cid = self.app.comanda_id(ref)
        self.assertIsNotNone(cid)
        self.assertEqual(len(self.servidor.comandas[cid]["itens"]), 2)
        self.assertIn(cid, self.servidor.contas_pedidas)

    def test_falha_no_meio_mantem_o_que_falta(self):
        self.servidor.no_ar = False
        ref = self.app.abrir_comanda(2)
        self.app.adicionar_item(ref, 10, 1)
        self.assertEqual(len(self.app.fila), 2)
        self.assertEqual(self.app.sincronizar(), 0)  # continua offline
        self.assertEqual(len(self.app.fila), 2)      # nada se perdeu

    def test_fila_corrompida_nao_e_descartada_silenciosamente(self):
        self.arquivo.write_text("{json quebrado", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "foi preservado"):
            FilaOffline(self.arquivo)
        preservados = list(self.arquivo.parent.glob("fila.json.corrompido-*"))
        self.assertEqual(len(preservados), 1)
        self.assertEqual(preservados[0].read_text(encoding="utf-8"), "{json quebrado")

    def test_fila_com_estrutura_invalida_falha_fechado(self):
        self.arquivo.write_text('[{"tipo":"adicionar_item","dados":{}}]', encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "Fila offline ilegível"):
            FilaOffline(self.arquivo)
        self.assertEqual(len(list(self.arquivo.parent.glob("fila.json.corrompido-*"))), 1)


class TestaIdempotencia(Base):
    def test_reenvio_da_fila_nao_duplica_itens(self):
        ref = self.app.abrir_comanda(3)
        self.app.adicionar_item(ref, 10, 1, "sem cebola")
        cid = self.app.comanda_id(ref)
        self.assertEqual(len(self.servidor.comandas[cid]["itens"]), 1)
        # simula o pior caso: a MESMA fila é reenviada (resposta se perdeu)
        ops = [
            {"uuid": ref, "tipo": "abrir_comanda", "dados": {"mesa": 3, "garcom": "Carlos"}},
        ]
        # pega o uuid real do item a partir do histórico do servidor
        uuid_item = [u for u, r in self.servidor.aplicados.items()
                     if r.get("comanda_id") == cid and u != ref][0]
        ops.append({"uuid": uuid_item, "tipo": "adicionar_item",
                    "dados": {"comanda_ref": ref, "produto_id": 10, "qtd": 1,
                              "observacao": "sem cebola"}})
        self.servidor(ops)  # reenvio direto
        self.assertEqual(len(self.servidor.comandas[cid]["itens"]), 1)  # continua 1


class TestaConta(Base):
    def test_divisao_igual_com_centavos(self):
        partes = dividir_conta(100.0, 3)
        self.assertEqual(partes, [33.34, 33.33, 33.33])
        self.assertAlmostEqual(sum(partes), 100.0)

    def test_divisao_exata(self):
        self.assertEqual(dividir_conta(90.0, 3), [30.0, 30.0, 30.0])

    def test_divisao_invalida(self):
        with self.assertRaises(ValueError):
            dividir_conta(50.0, 0)

    def test_gorjeta(self):
        r = calcular_gorjeta(80.0, 10)
        self.assertEqual(r["gorjeta"], 8.0)
        self.assertEqual(r["total_com_gorjeta"], 88.0)


class TestaFluxoOnline(Base):
    def test_fluxo_direto_quando_online(self):
        ref = self.app.abrir_comanda(12)
        self.assertEqual(len(self.app.fila), 0)  # sincronizou na hora
        self.app.adicionar_item(ref, 20, 2, "bem passado")
        cid = self.app.comanda_id(ref)
        itens = self.servidor.comandas[cid]["itens"]
        self.assertEqual(itens[0]["observacao"], "bem passado")
        self.assertEqual(itens[0]["qtd"], 2)


class TestaAtivosVisuais(unittest.TestCase):
    def test_ilustracoes_svg_sao_validas(self):
        assets = Path(__file__).parent.parent / "site" / "assets"
        for nome in ("restaurant-hero.svg", "serveja-operations.svg", "brand-mark.svg"):
            with self.subTest(nome=nome):
                self.assertTrue((assets / nome).is_file())
                self.assertTrue(ET.parse(assets / nome).getroot().tag.endswith("svg"))

    def test_landing_e_app_referenciam_ativos_locais(self):
        root = Path(__file__).parent.parent
        landing = (root / "site" / "index.html").read_text(encoding="utf-8")
        app = (root / "serveja" / "app.html").read_text(encoding="utf-8")
        self.assertIn("/assets/restaurant-hero.svg", landing)
        self.assertIn("/assets/restaurant-hero.svg", app)
        self.assertIn("/assets/brand-mark.svg", app)


if __name__ == "__main__":
    unittest.main()
