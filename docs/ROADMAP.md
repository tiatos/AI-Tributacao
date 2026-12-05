# Roadmap

Cada item só é concluído com testes e com a aprovação do usuário.

## Fase 1 — Pesquisa e preparação

- [x] Análise dos repositórios oficiais ([RELATORIO_FASE1.md](RELATORIO_FASE1.md))
- [x] Decisões de arquitetura, build, distribuição e IA ([DECISOES.md](DECISOES.md))
- [x] Repositório local, licença e avisos
- [x] Repositório publicado no GitHub
- [x] Banco de referência reproduzível: script, hash de conteúdo e manifesto (`scripts/data_import/`)
- [x] Corpus de testes-ouro gerado com a API oficial: 277 casos, identidades verificadas (`scripts/golden/`)

## Fase 2 — Motor matemático (Swift Package, testado no Windows)

- [ ] Toolchain Swift no Windows e CI (Linux/Windows)
- [ ] `TaxDecimal` e política de arredondamento (porte de `ArredondamentoUtils`)
- [ ] Avaliador de expressões com gramática fechada
- [ ] Primeiro cálculo: cClassTrib 000001 (tributação integral), idêntico ao corpus-ouro

## Fase 3 — Banco e regras

- [ ] Leitura somente leitura com controle de vigência
- [ ] Manifesto de procedência dos dados

## Fase 4 — Auditoria

- [ ] Relatório de auditoria, identidades independentes e reprodução

## Fase 5 — IA local

- [ ] Esquema JSON v1 do pedido
- [ ] Avaliação de modelos no Ollama (Windows) com frases de teste em pt-BR
- [ ] Integração MLX ou llama.cpp e modo de contingência por formulário

## Fase 6 — App iOS

- [ ] Projeto gerado por XcodeGen ou Tuist; CI macOS gerando `.ipa` sem assinatura
- [ ] Telas: conversa, resultado, auditoria e histórico
- [ ] Capturas de tela do simulador publicadas pelo CI

## Fase 7 — Validação e distribuição

- [ ] Instalação via SideStore no iPhone 15; medição de memória, bateria e funcionamento offline
