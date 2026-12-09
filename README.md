# ServeJá — Atendimento de salão offline-first

O ServeJá é o aplicativo de atendimento que trabalha junto do SaborOS. Foi pensado para celulares e tablets: mapa de mesas, cardápio com busca, lançamento de itens, observações, pedido de conta e sincronização offline-first.

## Experiência do garçom

- Interface responsiva, com foco em uso rápido durante o atendimento.
- Mapa de mesas com estados visuais claros.
- Busca de cardápio e lançamento de itens com observações.
- Comanda atual com total parcial.
- Divisão de conta e cálculo de gorjeta.
- Indicador de conexão e operações pendentes.
- Fila local com UUID e confirmação do servidor antes de remover operações.
- Fila Python com gravação atômica e preservação de arquivos corrompidos para recuperação.

## Como funciona a sincronização

1. A operação é registrada localmente com UUID.
2. O ServeJá envia operações pendentes ao endpoint POST /sync.
3. O SaborOS confirma cada operação e usa idempotência para evitar duplicações.
4. A fila remove apenas operações confirmadas.
5. Se a conexão cair, a fila permanece no dispositivo para nova tentativa.

A interface web usa armazenamento local do navegador; o núcleo Python usa arquivo JSON. A fila do navegador não deve ser considerada armazenamento inviolável nem backup. A autenticação atual com códigos é apenas demonstrativa e precisa ser substituída por identidade de equipe validada no servidor antes de uso real.

## Como executar

Com o SaborOS ao lado:

~~~bash
cd ../saboros
python3 api.py
~~~

A interface do garçom fica em http://127.0.0.1:8765/serveja (nesta etapa, apenas no próprio computador, pois a API ainda não está exposta na rede). O cliente Python bloqueia HTTP sem TLS para hosts remotos; integrações remotas devem usar HTTPS.

A página de apresentação do produto pode ser aberta separadamente com `python3 -m http.server 8080 --directory site` em outro terminal e acessada em `http://127.0.0.1:8080`.

Para executar os testes:

~~~bash
python3 -m unittest discover -s tests -v
~~~

## Segurança e implantação

- Não exponha a API publicamente nem altere o bind para 0.0.0.0 antes de autenticação, autorização, TLS e rate limiting.
- Não use os códigos demonstrativos em operação real.
- Faça backup e teste recuperação da fila antes de cada atualização.
- Consulte SECURITY.md para limitações conhecidas e requisitos de implantação.

---

**NEXUS DIGITAL SYSTEMS** — atendimento simples, operação conectada.

## Identidade visual

A landing page e o app usam ilustrações SVG originais em `site/assets/`. Na integração local com o SaborOS, os mesmos nomes de recursos são servidos pela rota local `/assets/`. As imagens são ilustrações demonstrativas, não fotografias de produtos reais.

O login permanece demonstrativo; não utilize o app para pedidos reais até que a identidade de equipe seja validada no servidor e o fluxo de sincronização seja protegido por credenciais e autorização.
