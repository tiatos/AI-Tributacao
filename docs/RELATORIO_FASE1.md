# Relatório Técnico — Fase 1: Análise dos Repositórios Oficiais

**Projeto:** Tax Assistant Local
**Data da análise:** 04/12/2026
**Escopo:** atividades 1 a 10 da seção 18 do Documento Mestre. Nenhuma funcionalidade tributária foi implementada.

---

## 1. Acesso aos repositórios

Os três repositórios são públicos e foram clonados sem autenticação. Commits analisados:

| Repositório | Commit | Data do commit | Linguagem |
|---|---|---|---|
| calculadora-rtc-regime-regular | `0d4b073da96db8d015e50736d1552bbc7623224e` | 26/11/2026 | Java 25 / Spring Boot 4.1.2 (v1.7.3) |
| calculadora-rtc-simples-nacional | `a926d5a76095ac0295a6612a9a54db7ffead2396` | 19/11/2026 | Java 25 / Spring Boot 4.1.2 (v1.0.2) |
| calculadora-rtc-gerador-danfse | `8d79e6b2f7fad6375340afcb51c85ed370c64a14` | 22/10/2026 | Go 1.27 |

Toda referência futura a "código oficial" neste projeto deve citar o commit, conforme [references/OFFICIAL_REPOSITORIES.md](../references/OFFICIAL_REPOSITORIES.md).

---

## 2. Regime Regular: estrutura do projeto

API REST (Spring Boot) que calcula CBS, IBS (UF e Município) e Imposto Seletivo segundo a LC 214/2025, consulta as tabelas oficiais e gera ou valida grupos XML de DF-e.

- 654 arquivos Java, cerca de 32.800 linhas.
- 129 XSDs de leiautes fiscais (NF-e, NFC-e, CT-e, BP-e, NF3e, NFS-e).
- 76 scripts SQL de migração (Flyway).
- 11 ADRs em `docs/adr`, de boa qualidade e úteis como referência de decisões.

### 2.1 Módulos de cálculo (núcleo a estudar e portar)

| Arquivo | Linhas | Função |
|---|---|---|
| `domain/service/calculotributo/CalculoCbsIbsService.java` | 728 | Cálculo por tributo (CBS, IBS-UF, IBS-Mun): busca a alíquota, avalia as expressões, aplica a redução, o diferimento e a monofasia. |
| `domain/service/calculotributo/CalculoTributoService.java` | 577 | Orquestra a operação: itens, totais, compra governamental, transferência de crédito, crédito presumido. |
| `domain/service/ProcessamentoItemService.java` | 621 | Validação e processamento de cada item. |
| `domain/service/calculotributo/CalculoImpostoSeletivoService.java` | 227 | Imposto Seletivo. |
| `domain/service/calculotributo/AvaliadorExpressaoAritmetica.java` | ~160 | Avaliador de fórmulas (JEXL3 com BigDecimal e sandbox). |
| `shared/util/ArredondamentoUtils.java` | 274 | Política numérica única. É compartilhada, byte a byte, com o Simples Nacional. |
| `domain/service/MemoriaCalculoService.java` | — | Memória de cálculo (entregue na Release 15). |

### 2.2 Achado central: as fórmulas estão no banco, não no código

ADR001: as fórmulas ficam na tabela `TRATAMENTO_TRIBUTARIO`, como expressões aritméticas em texto. Exemplos reais extraídos do banco:

| Tratamento | Base de cálculo | Tributo calculado |
|---|---|---|
| Tributação integral | `baseCalculoInformada-impostoSeletivoInformado+impostoSeletivoCalculado` | `baseCalculo*aliquotaEfetiva` |
| Redução de base de cálculo | `baseCalculoInformada*0.5` | `baseCalculo*aliquotaEfetiva` |
| IS com cálculo | `baseCalculoInformada` | `baseCalculo*aliquotaAdValorem+quantidade*aliquotaAdRem` |
| Monofasia (combustíveis) | `quantidade` | `quantidade*aliquotaAdRemPrincipal` |

A gramática usada é pequena: números, cerca de 21 variáveis nomeadas (enum `VariavelExpressao`), `+ - * /` e parênteses.

**Consequência para nós:** não precisamos de JEXL nem de qualquer interpretador genérico. Um avaliador próprio em Swift, com gramática fechada e lista de variáveis permitidas, cobre as fórmulas. Ele é mais seguro, porque não executa código arbitrário (princípio 9). Como as fórmulas vêm dos dados, a mesma base de regras serve ao motor oficial e ao nosso.

### 2.3 Política numérica (ADR003, revisada em 17/11/2026)

Esta política deve ser reproduzida exatamente:

- `RoundingMode.HALF_EVEN`, ou seja, arredondamento bancário (ABNT NBR 5891). O projeto oficial declara que é **convenção sua, sem dispositivo legal**. Isso precisa constar na nossa auditoria como "critério adotado por convenção da calculadora oficial".
- Soma, subtração e multiplicação são exatas. Só a divisão arredonda, com 34 dígitos significativos (decimal128).
- Cada número publicado é arredondado uma única vez: valores com 2 casas e alíquotas com 4 casas.
- **O número publicado é o que entra na conta seguinte:** `valor = arred2(arred2(vBC) × arred4(alíquota) ÷ 100)`.
- Os totais são somas dos valores publicados dos itens.
- O rateio de pedágio usa a regra de maior resto.

O projeto oficial protege essa política com testes de arquitetura e de lote com semente fixa. Devemos portar essas verificações para a nossa auditoria.

### 2.4 Banco de dados e atualização

- SQLite **somente leitura** (`mode=ro`), gerado por Flyway em etapa separada (ADR004 e ADR009).
- Gerado a partir de `B0001` (baseline de 2,3 MB), `V0002` a `V0074` e dos callbacks `beforeMigrate`/`afterMigrate`.
- A tabela `VERSAO_BASE_DADO` registra cada migração, com 74 versões. A mais recente é a V0074, e a V0073 contém a tabela cClassTrib IT 2025.002 v1.71, publicada em 30/10/2026.
- Todas as tabelas de regra têm `INICIO_VIGENCIA`/`FIM_VIGENCIA`. Isso atende diretamente aos princípios 4 e 10.
- O mecanismo de atualização substitui o arquivo `.db` inteiro. O Simples Nacional baixa o banco de uma URL configurável e compara versões com o endpoint `/versao` do ambiente online (`piloto-cbs.tributos.gov.br`).

Reconstruí o banco localmente com um script Python, como teste de viabilidade:

| Tabela | Registros |
|---|---|
| CLASSIFICACAO_TRIBUTARIA (cClassTrib) | 202 |
| TRATAMENTO_TRIBUTARIO (fórmulas) | 43 |
| FUNDAMENTACAO_LEGAL | 169 |
| PERCENTUAL_REDUCAO | 420 |
| NCM / NBS | 15.162 / 1.237 |
| MUNICIPIO | 5.573 |
| ALIQUOTA_REFERENCIA | 3 |
| **Tamanho do arquivo** | **~5,5 MB** |

O tamanho é trivial para o iPhone. Uma migração (V0044) falhou no meu script por diferença de comportamento do SQLite do Python. Para o banco canônico devemos usar o processo oficial (`mvnw flyway:migrate`, com JDK 25) e registrar o SHA-256 do arquivo gerado.

> ⚠️ **Achado importante:** a tabela `ALIQUOTA_REFERENCIA` contém apenas as alíquotas de teste de 2026 (CBS 0,9%, IBS-UF 0,1%, IBS-Mun 0%), com vigência de 01/01/2026 a 31/12/2026. **Na versão analisada não há alíquota de referência para 2027.** O nosso motor deve **recusar** cálculos com data fora de vigência em vez de reaproveitar a última alíquota conhecida (princípio 5).

> ⚠️ **Tipo `REAL` nas alíquotas:** colunas como `ALRE_VALOR` e `AADV_VALOR` são `REAL` (ponto flutuante) no SQLite, lidas como `BigDecimal` no Java. A conversão de `REAL` para decimal precisa ser idêntica no Swift (representação decimal mais curta do double). Os testes diferenciais devem validar isso explicitamente.

### 2.5 Testes automatizados

- Testes de integração por cClassTrib (`calculoscorretos/cbsibs/cclasstrib_000001`, `200002`, `200032` etc.), compras governamentais, arredondamento, pedágio, validações de negócio (28 classes), DF-e e dados abertos.
- **O formato é aproveitável como teste-ouro:** a entrada fica em JSON (`src/test/resources/entradas/...`) e os valores esperados ficam em asserts Java. Exemplo `Teste_000001_1`: base 200,00, CBS 0,90% = 1,80, IBS-UF 0,10% = 0,20, IBS-Mun 0 = 0.
- Os testes exigem o banco gerado, porque são de integração com o perfil `testes`.

### 2.6 Funcionalidades declaradas como não implementadas no próprio código oficial

- Tratamentos com `TRTR_IN_POSSUI_AJUSTE` geram `ErroFaltaImplementacaoException`.
- O roadmap da Release 16 lista como pendentes: regras do IS previstas para a release, ZFM, cashback, integração com o PGDAS-D.
- Todos os arquivos-fonte trazem o cabeçalho **"Versão de Homologação/Testes"** (255 arquivos).

Não podemos declarar suporte a nada disso (seção 15 do Documento Mestre).

---

## 3. Simples Nacional

- A mesma arquitetura (Spring Boot, SQLite somente leitura e Flyway) e **a mesma `ArredondamentoUtils`**, com verificação de igualdade por SHA-256.
- As tabelas do Simples (`ATIVIDADE_SIMPLES_NACIONAL`, `ENQUADRAMENTO_REGIME_SIMPLES_NACIONAL`, `TIPO_RECEITA_BRUTA_SIMPLES_NACIONAL` etc.) **já estão nas migrações do regime regular** (V0047 a V0051, V0071). Há um banco único.
- Há ADR específica para o **Fator R** (ADR011), que exige estado (receitas e folha de 12 meses), mais complexo que o regime regular.
- **Recomendação:** fica fora da v1. Depois que o regime regular estiver validado, o reaproveitamento é alto, porque o banco e a política numérica são os mesmos.

## 4. Gerador DANFSe

- Serviço Go que gera o PDF do DANFSe a partir do XML da NFS-e. Tem um alvo `cmd/danfse-wasm` (WebAssembly).
- Depende de `github.com/carlos7ags/folio` para gerar o PDF, cuja licença ainda não foi verificada.
- Inclui `logo-nfse.png`, marca oficial que **não deve ser reutilizada** sem verificação de direito de uso.
- **Recomendação:** sem relevância para a v1. Fica como referência futura para documentos fiscais.

---

## 5. Licenças e dependências

Detalhes em [references/LICENSES.md](../references/LICENSES.md). Resumo:

- Os três repositórios usam **MIT**, com "Copyright (c) 2026 Receita Federal do Brasil". É preciso manter o aviso em todo código derivado.
- As dependências Java (Spring, JEXL, Caffeine, sqlite-jdbc, Lombok, ModelMapper) **não serão distribuídas** no app, porque vamos portar a lógica, não embarcar o JAR. Elas não criam obrigação para o app iOS.
- **Os dados** (tabela cClassTrib, NCM, NBS, municípios, fundamentações legais) têm origem em publicações oficiais (Portal NF-e, IBGE, legislação). O MIT do repositório cobre os scripts SQL, mas a procedência de cada tabela deve ser registrada no nosso manifesto de dados. **Pendente:** confirmar se há restrição de redistribuição para algum conjunto de dados. Não presumi que há nem que não há.
- XSDs dos leiautes fiscais (portalfiscal.inf.br): fora do escopo da v1.

---

## 6. O que reutilizar, adaptar e desenvolver do zero

### Reutilizar (praticamente sem mudança)
1. **O banco SQLite oficial**, gerado pelo processo Flyway oficial e embarcado no app em modo somente leitura. Ele já contém regras, fórmulas, vigências e fundamentações.
2. **As fórmulas** de `TRATAMENTO_TRIBUTARIO`, que são dados e não código.
3. **As entradas JSON dos testes oficiais**, como base do corpus de testes-ouro.
4. **As ADRs** como referência de decisões (política numérica, vigência, erros).

### Adaptar (portar de Java para Swift, preservando a semântica)
1. `ArredondamentoUtils`: política HALF_EVEN, divisão com 34 dígitos, arredondamento único e rateio.
2. `CalculoCbsIbsService` e `CalculoTributoService`: **apenas o caminho dos tratamentos suportados na v1**.
3. As validações de entrada (`ProcessamentoItemService` e as regras de negócio), com os mesmos códigos de erro quando possível.
4. `MemoriaCalculoService`: a estrutura da memória de cálculo, ampliada para o nosso relatório de auditoria.
5. O mecanismo de versão e atualização: substituir o `.db` inteiro, com verificação de integridade e preservação das versões anteriores.

### Desenvolver do zero
1. **Avaliador de expressões em Swift** com gramática fechada, no lugar do JEXL.
2. **Tipo decimal** do projeto (ver decisão D3).
3. **Protocolo IA → motor** (JSON versionado, esquema validado).
4. **Sistema de auditoria independente**: recalcula as identidades (valor = base × alíquota, total = soma dos itens, vIBS = vIBSUF + vIBSMun), verifica a vigência e compara com os testes-ouro.
5. **Camada de IA local** (interpretação, extração de parâmetros e perguntas de esclarecimento).
6. **Aplicativo SwiftUI**: conversa, resultado, auditoria e histórico.
7. **Histórico persistente** que grava a versão do banco (hash) usada em cada cálculo.
8. **Pipeline de testes diferenciais**: rodar a API Java oficial localmente para gerar os resultados esperados, e o motor Swift deve reproduzi-los exatamente.

---

## 7. Decisões técnicas importantes

### D1. Como reaproveitar o motor oficial

| Alternativa | Vantagens | Desvantagens | Veredito |
|---|---|---|---|
| **A. Portar a lógica para Swift e embarcar o banco oficial** | Offline, privado, nativo; fórmulas continuam vindo dos dados oficiais | Esforço de portabilidade; risco de divergência, mitigado pelos testes diferenciais | ✅ **Recomendada** |
| B. Chamar a API oficial (online ou servidor próprio) | Zero portabilidade | Viola os princípios 1 e 8 (privacidade e offline) | ❌ |
| C. Executar a JVM no iOS (GraalVM e similares) | Reuso total | Inviável ou sem suporte no iOS; app pesado; risco na App Store | ❌ |

### D2. Ambiente de compilação iOS (o desenvolvimento é no Windows)

**Restrição confirmada:** compilar, assinar e instalar apps iOS exige Xcode, que só roda em macOS.

**Achado favorável:** a Swift tem toolchain oficial para Windows. O **motor tributário, o avaliador, a auditoria e os testes** podem ficar num *Swift Package* puro (sem UIKit/SwiftUI) e ser compilados e testados **no próprio Windows**. Só a camada de app precisa de Mac.

| Alternativa | Custo (estimado, conferir preços atuais) | Vantagens | Desvantagens |
|---|---|---|---|
| Mac próprio (ex.: Mac mini) | compra única | Ciclo rápido; depuração no iPhone por cabo | Investimento inicial |
| Mac na nuvem (MacinCloud, AWS EC2 Mac etc.) | aluguel por hora ou mês; o EC2 Mac tem alocação mínima de 24 h | Sem compra | Latência; custo recorrente |
| GitHub Actions com runner macOS | minutos gratuitos em repositório público; em privado, os minutos de macOS são cobrados com multiplicador alto | Automatiza build e TestFlight | Sem depuração interativa; ciclo lento para a interface |
| Apple Developer Program | ~US$ 99/ano | Necessário para TestFlight e para instalação que não expira em 7 dias | — |

**Recomendação:** desenvolver e testar o núcleo no Windows (Swift for Windows + VS Code), com CI em runner Linux ou Windows (barato). Para a interface e o iPhone, usar **GitHub Actions macOS + TestFlight** no início e avaliar um Mac próprio ou alugado quando a Fase 6 começar. A decisão de custo é sua.

### D3. Representação decimal

| Alternativa | Vantagens | Desvantagens |
|---|---|---|
| `Foundation.Decimal` | Nativo; 38 dígitos de mantissa; tem `.bankers` (HALF_EVEN) | Semântica diferente do `BigDecimal` (escala, limites); precisamos emular a divisão com 34 dígitos significativos |
| Biblioteca BigDecimal em Swift (ou implementação própria sobre inteiro grande) | Semântica igual à do Java | Dependência extra ou mais código |

**Recomendação:** criar um tipo próprio `TaxDecimal` que encapsula a implementação. Começar com `Foundation.Decimal` e deixar os **testes diferenciais contra o Java** decidirem: se houver qualquer divergência, troca-se a implementação interna sem afetar o resto do código. `Double` fica proibido (verificação por teste de arquitetura, como faz o projeto oficial).

### D4. Modelo de IA local (depende do modelo do seu iPhone)

| Alternativa | Requisito | Vantagens | Desvantagens |
|---|---|---|---|
| **Apple Foundation Models** (modelo do sistema, ~3B) | iOS 26 + aparelho compatível com Apple Intelligence (iPhone 15 Pro ou mais novo) | Nenhum download; saída estruturada nativa (`@Generable`); *tool calling*; otimizado para bateria; suporta pt-BR | Só funciona em aparelhos compatíveis; modelo fechado; versão muda com o iOS (afeta a reprodutibilidade da interpretação, **não** a do cálculo) |
| MLX Swift + modelo aberto quantizado (ex.: Qwen 1,5B a 3B, 4 bits) | ~1 a 3 GB de RAM livre | Modelo e versão fixados; funciona em mais aparelhos | Download de 1 a 2 GB; mais trabalho para gerar JSON confiável |
| llama.cpp (GGUF) com gramática JSON | idem | Gramática que garante JSON válido | Integração em C; ajuste fino de desempenho |

**Recomendação provisória:** Foundation Models, se o seu iPhone for compatível, com MLX como alternativa. A IA só preenche um esquema; o motor valida tudo, então o modelo pode ser pequeno. Você tem o **Ollama** instalado no Windows: dá para prototipar o prompt e o esquema JSON com modelos pequenos antes de chegar ao iPhone.

### D5. Acesso ao SQLite no iOS

Usar a biblioteca **GRDB.swift** (MIT, madura) ou a API C `SQLite3` nativa, abrindo o banco somente leitura dentro do bundle. O histórico de operações fica num **banco separado e gravável**, porque o banco de regras nunca é alterado pelo app (assim uma atualização não altera o passado).

---

## 8. Principais riscos técnicos

| # | Risco | Impacto | Mitigação |
|---|---|---|---|
| R1 | Divergência numérica Swift × Java (Decimal vs BigDecimal, conversão REAL→decimal) | Alto | `TaxDecimal` encapsulado; testes diferenciais de lote com semente fixa; uma divergência bloqueia a versão |
| R2 | Base oficial sem alíquota vigente para a data pedida (ex.: 2027) | Alto | Recusar o cálculo com mensagem explícita; nunca usar alíquota fora da vigência |
| R3 | O código oficial é "versão de homologação/testes" e muda com frequência (74 migrações em ~14 meses) | Médio/alto | Fixar o commit; manifesto de versão; testes de regressão a cada atualização da base |
| R4 | Lógica relevante fora do banco (no Java), como compra governamental, monofasia e diferimento | Médio | Portar só os caminhos da v1; o que não foi portado vira "tratamento não suportado" |
| R5 | Compilação iOS exige Mac | Médio | Núcleo em Swift Package testável no Windows; CI macOS só para o app |
| R6 | A IA interpreta errado (cClassTrib, valores) | Alto | A IA nunca escolhe a alíquota; o cClassTrib é confirmado pelo usuário; o motor valida o JSON e a vigência; a auditoria mostra os "dados presumidos" |
| R7 | Restrições de redistribuição de dados ou marcas | Baixo/médio | Manifesto de procedência; não usar logotipos oficiais |
| R8 | Reprodutibilidade da IA (modelo do sistema muda com o iOS) | Baixo | A reprodutibilidade exigida é a do cálculo: o JSON confirmado é gravado e recalculado sem a IA |
| R9 | O processo oficial de geração do banco exige JDK 25 (há JDK 21 instalado) | Baixo | Instalar o JDK 25 ou gerar o banco no CI |

---

## 9. Arquitetura recomendada

```
┌──────────────────────── App iOS (SwiftUI) ────────────────────────┐
│ Conversa · Resultado · Auditoria · Histórico                       │
└───────┬───────────────────────────────────────────────▲──────────┘
        │ texto do usuário                               │ resultado + relatório
┌───────▼──────────┐   JSON (esquema v1)   ┌─────────────┴──────────┐
│ AI (Foundation   │──────────────────────▶│ RequestValidator        │
│ Models / MLX)    │◀── perguntas faltantes│ (esquema, vigência,     │
│ só interpreta    │                        │  cClassTrib existe?)    │
└──────────────────┘                        └─────────────┬──────────┘
                                                          │ operação validada
        ┌───────────────── Swift Package (testável no Windows) ──────────────┐
        │  TaxRules (leitura do SQLite oficial, somente leitura)             │
        │  ExpressionEvaluator (gramática fechada, sem execução arbitrária)  │
        │  TaxEngine (porte da lógica oficial, TaxDecimal, HALF_EVEN)        │
        │  Audit (identidades, vigência, reprodução, comparação com golden)  │
        └──────────────────────────────────┬─────────────────────────────────┘
                                           │
                        History (SQLite gravável, separado; grava o hash da base)
```

Regras de fronteira:
- A IA **não importa** `TaxEngine`. Ela só produz `CalculationRequest` (JSON), e isso é verificado por teste de dependência.
- `Audit` recalcula tudo de forma independente, a partir dos números publicados, e não confia em valores intermediários do motor.
- Toda operação grava: o JSON confirmado, o hash SHA-256 do banco de regras, a versão do motor, o commit oficial de referência e o resultado.

---

## 10. Primeiro conjunto de tarefas de implementação

Proposta de ordem; cada item termina com testes e aprovação sua.

1. **Repositório GitHub:** criar o repositório, licença, `.gitignore` e esta documentação. Registrar as ADRs D1 a D5.
2. **Banco de referência reproduzível:** script que gera o banco pelo Flyway oficial (JDK 25), calcula o SHA-256 e produz `data/manifest.json` (commit, versão `VRBD`, data, procedência das tabelas).
3. **Corpus de testes-ouro:** subir a API oficial localmente, rodar as entradas de teste oficiais e variações geradas com semente fixa, e gravar `entrada → saída oficial` em `tests/GoldenTests/` com o commit e a versão do motor oficial.
4. **`TaxDecimal` e política de arredondamento:** porte de `ArredondamentoUtils` com testes, incluindo identidades de lote e casos-limite de HALF_EVEN.
5. **Avaliador de expressões:** parser seguro, com teste que garante que **todas** as expressões presentes no banco são aceitas e que qualquer coisa fora da gramática é rejeitada.
6. **Leitura de regras com vigência:** repositório somente leitura que nunca devolve regra fora da data.
7. **Primeiro cálculo:** CBS/IBS para o tratamento "Tributação integral" (cClassTrib 000001), com resultado **idêntico** ao do corpus-ouro.
8. **Relatório de auditoria** (modelo de dados) para esse caso.
9. **CI:** testes do Swift Package em runner Linux ou Windows a cada push.
10. **(Paralelo, sem código de produção):** protótipo de prompt e esquema JSON no Ollama, para medir a qualidade de extração em pt-BR com modelos pequenos.

---

## 11. Restrições confirmadas pelo usuário (04/12/2026)

- Dispositivo mínimo e recomendado: **iPhone 15** (não Pro; chip A16, 6 GB de RAM).
- **Sem Mac** e **sem conta no Apple Developer Program**.
- Distribuição pelo **GitHub**, sem App Store.
- Repositório **público**.

As decisões D2 e D4 foram revisadas em [DECISOES.md](DECISOES.md) (ADR-0002 e ADR-0003), e as seções 7 e 10 devem ser lidas junto com elas.
