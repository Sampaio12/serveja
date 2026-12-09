# ServeJá — integração SaaS e critérios de produção

## Estado atual verificado

- Interface responsiva com mapa de mesas, busca de cardápio, comanda e ferramentas de conta.
- Fila de navegador local e fila Python em JSON; a fila Python preserva arquivo ilegível e falha fechado.
- Sincronização HTTP com o SaborOS e UUID por operação.
- Login/códigos de demonstração não autenticam funcionários no servidor.
- Armazenamento do navegador não é criptografado nem backup.
- O transporte HTTP atual não possui credencial de dispositivo nem política TLS obrigatória.
- O app depende do contrato de sincronização do SaborOS e não deve ser exposto em rede não confiável.

## Trabalho obrigatório antes de uso comercial

1. Remover códigos de demonstração e implementar login validado pelo servidor.
2. Vincular cada operação a funcionário, restaurante/tenant e dispositivo autenticados.
3. Emitir credenciais de dispositivo de curta duração, com rotação e revogação.
4. Usar HTTPS/TLS e validar origem/ambiente; nunca enviar credenciais em HTTP simples.
5. Persistir a fila com IndexedDB, versão de esquema, migrações locais e proteção contra corrupção; documentar que o browser pode apagar dados.
6. Implementar reconciliação da fila: UUID, estado enviado/confirmado/rejeitado, backoff, conflitos e tela de recuperação; não apagar operações sem recibo confirmado.
7. Garantir idempotência transacional no SaborOS e testar reenvio concorrente, timeout após commit, reinício e perda de rede.
8. Validar permissões no servidor para cada tipo de operação; o cliente não pode escolher livremente o tenant nem o garçom autenticado.
9. Criar testes de contrato compartilhados entre a UI JavaScript, o núcleo Python e a API.
10. Testar em dispositivos reais, navegadores móveis e rede instável.

## Critérios de liberação

- [ ] Login server-side e RBAC verificados com testes negativos.
- [ ] Token de dispositivo rotativo, revogável e limitado ao restaurante.
- [ ] TLS obrigatório em implantação de rede.
- [ ] Fila offline recuperável, com estados visíveis e sem descarte silencioso.
- [ ] Sincronização idempotente sob concorrência e falhas.
- [ ] Testes E2E de atendimento completo: abrir mesa, lançar itens, solicitar conta, reconectar e reconciliar.
- [ ] Testes de compatibilidade móvel e acessibilidade.
- [ ] Procedimento de atualização, backup e suporte operacional.

## Regra operacional

Até a conclusão desses itens, o ServeJá permanece uma demonstração local. Não inserir dados pessoais, dados de pagamento ou pedidos reais em ambientes expostos.

## Interface e ativos visuais

- Landing page e app mobile incluem ilustrações SVG originais locais.
- Os ativos são estáticos e não exigem chamadas a serviços de imagem de terceiros.
- A presença de imagens e o refinamento visual não alteram o status demonstrativo do login, da fila no navegador ou da API sem autenticação.
