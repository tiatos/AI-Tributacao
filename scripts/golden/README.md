# Corpus de testes-ouro

Pares **entrada → resposta da API oficial**, que o motor Swift deverá reproduzir exatamente. O corpus fica em [`tests/GoldenTests/regime-geral/`](../../tests/GoldenTests/regime-geral/), e o `manifest.json` de lá registra o commit oficial, as versões da API e da base e o hash de conteúdo das regras.

## Como regenerar

Pré-requisitos: banco gerado por [`scripts/data_import/build_official_db.py`](../data_import/) e JDK 25.

1. Compilar a API oficial (no commit fixado, em `.cache/`):

   ```powershell
   cd .cache\calculadora-rtc-regime-regular
   .\mvnw.cmd clean package -DskipTests --batch-mode
   ```

2. Subir a API **apenas em 127.0.0.1**:

   ```powershell
   java -Dspring.profiles.active=offline -Dserver.address=127.0.0.1 -Dserver.port=18080 -Dmanagement.server.address=127.0.0.1 -Dmanagement.server.port=18081 -jar target\api-regime-geral.jar
   ```

3. Gerar o corpus e verificar:

   ```powershell
   python -I scripts/golden/generate_golden.py
   python -I scripts/golden/check_identities.py
   ```

O gerador recusa rodar se a versão da base na API (`versaoDb`) for diferente da registrada em `data/manifest.json`.

## Conteúdo

| Pasta | Origem | O que testa |
|---|---|---|
| `oficiais/` | Entradas dos testes de cálculo oficiais | Cálculos corretos, compras governamentais, vários itens, arredondamento |
| `validacoes/` | Entradas dos testes oficiais de validação | Recusas (NCM inexistente, cClassTrib incompatível etc.) e a mensagem de erro oficial |
| `variantes/` | Casos oficiais com outras bases e quantidades (semente fixa) | Arredondamento HALF_EVEN, centavos mínimos, valores grandes |

As entradas oficiais de outros endpoints (base unificada, pedágio, observabilidade, XML) não foram incluídas. A lista está no `manifest.json`.

## Verificação independente (`check_identities.py`)

Confere, só com os números publicados, as identidades que a política numérica oficial promete:
valor = arred2(base × alíquota publicada ÷ 100) − diferimento; vIBS = vIBSUF + vIBSMun; totais = soma dos itens. É o primeiro protótipo da auditoria do app.

## Reprodutibilidade e particularidades da API oficial

- Duas gerações seguidas produzem arquivos idênticos, exceto `gerado_em_utc` no manifesto. O campo `timestamp` das respostas de erro é substituído por um marcador, e nenhum outro campo é alterado.
- **Erros não determinísticos:** com vários itens inválidos, a API oficial processa os itens em paralelo e informa um dos erros possíveis. O gerador repete cada caso de erro 10 vezes. Se a mensagem variar, grava `resposta.nao_deterministico` com todas as mensagens observadas, e o motor Swift deve igualar o status HTTP e produzir uma delas. Hoje há 1 caso assim (`oficiais/calculoscorretos_totais_Teste_totais_1`).
- **Testes oficiais desativados:** 7 entradas pertencem a testes marcados com `@Disabled` no repositório da Receita. O corpus grava o comportamento real da API, mas esses casos ficam listados em `casos_de_testes_oficiais_desativados`. Neles, o resultado gravado não tem garantia oficial de ser o pretendido.
- No commit fixado, a suíte oficial completa passou com a base gerada pelo nosso script: 1.314 testes, 0 falhas, 10 ignorados.

## Regra de uso

Se o motor Swift divergir de um caso do corpus, a versão fica **bloqueada** até a divergência ser explicada e documentada (Documento Mestre, seção 13). O corpus não é editado à mão; só é regenerado pelo script.
