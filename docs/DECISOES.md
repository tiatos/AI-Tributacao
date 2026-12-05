# Registro de Decisões Arquiteturais

Status possíveis: Proposta, Aceita, Substituída.

---

## ADR-0001 — Portar a lógica oficial para Swift e embarcar o banco oficial

**Status:** Aceita (aprovada pelo usuário em 04/12/2026)
**Data:** 04/12/2026

O motor de cálculo será um porte em Swift da lógica da Calculadora RTC (regime regular), na versão fixada em `references/OFFICIAL_REPOSITORIES.md`. Usará o banco SQLite oficial, somente leitura, que contém as fórmulas, as alíquotas, as vigências e as fundamentações. As alternativas e a justificativa estão no relatório da Fase 1, seção 7, D1.

---

## ADR-0002 — Compilação e distribuição sem Mac e sem conta paga da Apple

**Status:** Aceita (aprovada pelo usuário em 04/12/2026)
**Data:** 04/12/2026

### Contexto

- Não há Mac nem conta no Apple Developer Program. O desenvolvimento é feito no Windows.
- O iOS não instala `.ipa` baixado da internet sem assinatura.
- No Brasil, desde o iOS 26.5, a Apple permite **lojas alternativas** após o acordo com o CADE. Esse caminho exige conta de desenvolvedor e notarização pela Apple, e a instalação direta pela web continua proibida. **Não serve ao nosso caso.**

### Alternativas

| Alternativa | Vantagens | Desvantagens |
|---|---|---|
| **A. GitHub Actions (macOS) gera `.ipa` sem assinatura → instalação com Apple ID gratuito via SideStore** | Gratuito (os runners macOS são gratuitos em repositório público); app nativo em Swift; o `.ipa` fica nos *Releases* do GitHub; o SideStore pode renovar a assinatura no próprio iPhone | Assinatura gratuita **expira em 7 dias** e precisa de renovação; limite de **3 apps** por aparelho (o SideStore conta como 1) e 10 App IDs por semana; dependência de ferramentas de terceiros; sem depurador do Xcode |
| B. PWA (app web instalável) no GitHub Pages | Nada de assinatura nem expiração; ciclo de desenvolvimento rápido no Windows | Sai do Swift; a IA local no navegador depende de WebGPU, que segundo a imprensa especializada **exige iPhone 15 Pro ou mais novo**. A IA local provavelmente seria inviável no iPhone 15 |
| C. Comprar ou alugar Mac e conta paga | TestFlight; depuração completa | Custo; contraria as restrições atuais |

### Decisão proposta: alternativa A

1. **Núcleo** (motor, regras, avaliador, auditoria): Swift Package puro, compilado e testado **no Windows** (toolchain oficial do Swift para Windows) e em runner Linux no CI.
2. **App**: projeto Xcode gerado por definição em texto (XcodeGen ou Tuist), para não depender de editar `.xcodeproj` num Mac.
3. **CI no macOS** (GitHub Actions):
   - `xcodebuild` com `CODE_SIGNING_ALLOWED=NO`;
   - empacotamento em `Payload/App.app` e depois `.ipa`;
   - publicação nos *Releases* com SHA-256.
4. **Testes de interface sem Mac**: o CI roda XCUITest no Simulador iOS e publica **capturas de tela** como artefato. É a forma de "ver" a interface sem ter um Mac.
5. **Instalação**: na primeira vez, o SideStore é instalado a partir do Windows (ex.: IPAForge ou AltServer; ferramenta a escolher após avaliação). Depois, o app é instalado e renovado pelo SideStore. É recomendado **usar um Apple ID secundário**, porque essas ferramentas de terceiros recebem as credenciais da conta.
6. **Diagnóstico**: como não há console do Xcode, o app terá log interno exportável. O log não pode conter dados tributários sem consentimento.

### Riscos

- A Apple pode mudar as regras de assinatura gratuita. Mitigação: o núcleo é independente do app.
- Os *entitlements* disponíveis em conta gratuita são limitados. O de aumento de limite de memória não deve ser presumido (ver ADR-0003).

---

## ADR-0003 — IA local no iPhone 15

**Status:** Aceita (aprovada pelo usuário em 04/12/2026); a escolha entre MLX e llama.cpp e a do modelo dependem de medição
**Data:** 04/12/2026

### Contexto

- O iPhone 15 (A16, 6 GB) **não é compatível com Apple Intelligence**: a lista da Apple começa no iPhone 15 Pro. Portanto, o framework **Foundation Models não está disponível**, e a alternativa recomendada na D4 do relatório fica descartada.
- Sem conta paga, não se pode contar com o *entitlement* de aumento do limite de memória. O orçamento de memória do app é o padrão do sistema; o valor exato será **medido no aparelho**.

### Alternativas

| Alternativa | Vantagens | Desvantagens |
|---|---|---|
| **MLX Swift + modelo aberto de ~1 a 2 B parâmetros, quantizado em 4 bits** (~0,7 a 1,2 GB) | Framework da Apple, usa a GPU (Metal); modelo e versão fixados (reprodutível); exemplos oficiais para iOS | Download do modelo; qualidade limitada num modelo pequeno |
| llama.cpp (GGUF) com gramática JSON | Gramática **garante** JSON válido; muito portável | Integração em C/C++ |
| Sem LLM: extração por regras e formulário guiado | Mínimo de memória; determinístico | Menos natural |

### Decisão proposta

- Usar **llama.cpp ou MLX, a decidir por medição**. O critério principal é gerar JSON válido segundo o esquema. Se o MLX não oferecer geração com restrição de esquema confiável, prevalece o llama.cpp com gramática.
- Os candidatos a modelo são escolhidos e comparados **primeiro no Windows, com o Ollama já instalado**, usando um conjunto de frases de teste em pt-BR com resposta esperada. O tamanho máximo é cerca de 2 B parâmetros em 4 bits.
- O modelo é **baixado uma vez** (Releases do GitHub ou Hugging Face), com verificação de SHA-256, e depois funciona offline. Não vai dentro do `.ipa`, para manter o app pequeno.
- Haverá **modo de contingência sem LLM** (formulário guiado com os mesmos campos do JSON). Assim o app funciona mesmo se o modelo não couber ou não estiver baixado, e esse modo também serve para testar o motor isoladamente.
- Nada disso altera o princípio de que a IA só preenche o pedido: cálculo, alíquota e vigência vêm sempre do motor.

---

## ADR-0004 — Repositório público

**Status:** Aceita
**Data:** 04/12/2026

O repositório é público, o que torna os runners macOS do GitHub Actions gratuitos. Regras decorrentes:

- Nunca versionar dados de usuário, históricos, logs reais ou credenciais. O `.gitignore` e uma verificação no CI garantem isso.
- O Apple ID usado para assinar o app nunca entra no repositório nem nos *secrets* do CI. A assinatura é feita só no aparelho, pelo SideStore.
