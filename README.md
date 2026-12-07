# ServeJá — App do Garçom (offline-first)

App do garçom companheiro do **SaborOS**: mapa de mesas, abertura de comanda, lançamento de itens com observações, pedido de conta, divisão da conta e gorjeta — feito para **não perder pedido nunca**, nem quando o Wi-Fi cai no meio do pico.

Desenvolvido pela **NEXUS DIGITAL SYSTEMS** em Python puro (biblioteca padrão), com núcleo testável (`serveja/core.py`) e uma interface web de arquivo único (`serveja/app.html`) servida pelo próprio SaborOS em `http://<servidor>:8765/serveja`.

## A melhoria central: offline-first de verdade

A reclamação mais comum de apps de garçom é a sincronização: cai o Wi-Fi, o pedido some — ou pior, chega **duplicado** no caixa. O ServeJá inverte a lógica:

1. **Toda operação entra primeiro numa fila local** persistida no aparelho (JSON), com um **UUID próprio**: abrir comanda, lançar item, pedir a conta.
2. A operação **só sai da fila quando o SaborOS confirma** o recebimento.
3. Sem conexão, o garçom **continua lançando normalmente** — a fila guarda tudo, inclusive se o aparelho reiniciar.
4. Quando a conexão volta, a fila sobe em lote; como o servidor é **idempotente por UUID**, reenviar **nunca duplica item** na comanda.

Resultado: no pico, com a rede oscilando, pedido lançado é pedido garantido — uma vez só.

## Funcionalidades

- **Login do garçom por código simples** (ex.: 1001, 1002, 1003 — configurável).
- **Mapa de mesas** com status: livre, ocupada, conta pedida.
- **Abrir comanda** e **lançar itens** do cardápio com busca rápida.
- **Observação por item**: ponto da carne, sem cebola, gelo e limão etc.
- **Enviar para a cozinha**: o item entra na fila de produção do SaborOS com status "recebido".
- **Pedir a conta** direto do salão.
- **Divisão da conta** igual ou por pessoa, com ajuste exato de centavos, e **gorjeta opcional** (percentual configurável).
- **Fila offline** com confirmação por operação e sincronização automática quando a rede volta.

## Como rodar

```bash
# 1) Suba o SaborOS (o ServeJá conversa com ele)
cd ../saboros && python3 api.py          # porta 8765

# 2a) Interface web do garçom (celular/tablet do salão)
#     abra no navegador:  http://<IP-do-servidor>:8765/serveja

# 2b) Ou use o núcleo em Python (testes, integrações, terminal)
python3 -m unittest discover -s tests -v
```

Exemplo com o núcleo Python:

```python
from serveja import ServeJa

app = ServeJa("fila-do-aparelho.json", base_url="http://192.168.0.10:8765")
app.login("1002")                      # Ana
ref = app.abrir_comanda(8)             # mesa 8 (funciona offline)
app.adicionar_item(ref, 12, 2, "sem cebola")
app.pedir_conta(ref)
print(app.comanda_id(ref))             # número da comanda no SaborOS, após sincronizar
```

## Estrutura

```
serveja/
├── serveja/
│   ├── __init__.py
│   ├── core.py        # fila offline + cliente de sincronização + conta/gorjeta
│   └── app.html       # interface web do garçom (arquivo único, mesma lógica)
└── tests/
    └── test_serveja.py
```

## Testes

12 testes cobrindo: login, persistência da fila em JSON, acúmulo offline e sincronização posterior, falha no meio da sincronização sem perda, **idempotência no reenvio** (sem duplicar itens), divisão de conta com centavos, gorjeta e o fluxo online completo contra um servidor simulado com a mesma semântica do SaborOS. A integração real ServeJá → SaborOS via HTTP também foi verificada ponta a ponta.

---

**NEXUS DIGITAL SYSTEMS** — automação, sistemas e integrações sob medida.
Contato: WhatsApp **+55 61 99552-3093** — Marcelo Sampaio Rego
