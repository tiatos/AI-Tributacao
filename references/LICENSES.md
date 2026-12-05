# Licenças

## Repositórios oficiais

Os três repositórios (regime regular, Simples Nacional, DANFSe) usam licença **MIT**:

```
MIT License
Copyright (c) 2026 Receita Federal do Brasil
```

Obrigação: incluir o aviso de copyright e o texto da licença em toda cópia ou porção substancial. Todo arquivo Swift portado de código oficial deve referenciar o aviso acima.

## Dependências dos projetos oficiais

Não serão distribuídas: o projeto porta a lógica e não embarca os JARs ou binários.

| Projeto | Dependências principais | Situação |
|---|---|---|
| Regime Regular / Simples Nacional | Spring Boot, Hibernate, sqlite-jdbc, Apache Commons JEXL3, Caffeine, Lombok, ModelMapper, OpenTelemetry | Não incorporadas |
| DANFSe | Echo, `github.com/carlos7ags/folio` (PDF), OpenTelemetry | Não incorporadas. **Licença do folio não verificada** |

## Dados

| Conjunto | Origem provável | Licença ou restrição | Status |
|---|---|---|---|
| Scripts SQL (Flyway) | Repositório oficial | MIT | ✅ |
| Tabela cClassTrib / CST | Portal NF-e (Informe Técnico 2025.002) | A confirmar | ⏳ Pendente |
| NCM / NBS | Publicações oficiais (Receita/MDIC) | A confirmar | ⏳ Pendente |
| Municípios / UF | IBGE | A confirmar | ⏳ Pendente |
| Fundamentações legais | LC 214/2025 e normas (textos legais) | Textos legais são de domínio público (Lei 9.610/98, art. 8º, IV); confirmar | ⏳ Pendente |
| XSDs de DF-e | portalfiscal.inf.br | Fora do escopo da v1 | — |
| `logo-nfse.png` (DANFSe) | Marca oficial | **Não usar** | ❌ |

## Dependências deste projeto

| Dependência | Licença | Uso | Status |
|---|---|---|---|
| (nenhuma ainda) | | | |
