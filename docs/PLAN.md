# good-help — plano da skill

## Objetivo

Uma skill de agente (Claude Code / Agent Skills) que acompanha o ciclo de vida de uma aplicação nova ou existente:

1. **Construir** — orientar o desenvolvimento de back, front e features com IA seguindo boas práticas atuais, respeitando a arquitetura que o projeto já usa.
2. **Commitar** — configurar e rodar pre-commit (lint, format, type-check, secrets) e um detector de "AI slop" antes de cada commit.
3. **Abrir PR** — PRs pequenos, Conventional Commits, template de PR com checklist de verificação.
4. **Integrar** — gerar workflows de CI no GitHub Actions para testes guiados por specs e para benchmarks com detecção de regressão.

## Princípios de design

- **Carregamento progressivo e economia de tokens**: `SKILL.md` curto aponta para `INDEX.md`, um mapa central gerado por script que liga cada tarefa às linhas exatas das referências. O agente lê só as 1 a 3 seções necessárias (300 a 900 tokens) em vez dos ~11k tokens de referências.
- **Detectar antes de prescrever**: `scripts/detect_stack.py` identifica linguagens, frameworks, gerenciadores de pacote, ferramentas de teste e o estilo de arquitetura. Toda recomendação parte do que já existe.
- **Determinístico onde dá**: checagens que podem ser script (slop, scaffolding) viram script em Python, só com stdlib, para rodar em qualquer máquina e em CI sem instalar nada.
- **Templates, não mágica**: os assets são arquivos legíveis que o agente copia e adapta; nada é gerado às cegas.
- **Sem lock-in**: funciona com Python, JS/TS, Go, Rust e Java/Kotlin; os workflows usam actions mantidas pela comunidade.

## Estrutura

```
.claude-plugin/            manifesto de plugin + marketplace (instalação com um comando)
skills/good-help/
  SKILL.md                 regras essenciais e fases (~900 tokens)
  INDEX.md                 gerado: tarefa -> seções exatas (arquivo:linhas), scripts e assets
  references/
    architecture.md        detectar/respeitar arquitetura, ADRs, limites de módulo
    backend.md             APIs, validação, erros, dados, segurança, observabilidade
    frontend.md            componentes, estado, acessibilidade, performance, testes
    ai-engineering.md      apps com LLM: evals, saída estruturada, guardrails, custo
    ai-assisted-dev.md     como trabalhar com agentes de código sem gerar slop
    ai-slop.md             catálogo de padrões de slop e como corrigir
    pre-commit.md          hooks por stack, ordem, velocidade
    pull-requests.md       commits, tamanho de PR, descrição, review
    ci-specs.md            spec-driven testing, pirâmide, contratos, CI de testes
    ci-benchmarks.md       benchmarks estáveis, baseline, gate de regressão
  scripts/
    detect_stack.py        detecção de stack e arquitetura (JSON)
    slop_check.py          detector de slop no diff staged / arquivos
    scaffold.py            gera pre-commit, template de PR, specs, dependabot e workflows
    spec_coverage.py       garante que cada critério de aceite (AC-*) tem teste
    bench_compare.py       compara benchmarks base vs PR e falha em regressão
    build_index.py         gera/valida o INDEX.md (CI falha se estiver desatualizado)
  assets/                  templates copiados pelo scaffold
  evals/evals.json         prompts de teste da skill
tests/                     testes unitários (unittest) dos scripts
```

## Fases de implementação (um commit por fase)

1. Esqueleto open source: README, LICENSE (MIT), CONTRIBUTING, manifesto de plugin, CI do próprio repo.
2. `SKILL.md` + referências de boas práticas.
3. `detect_stack.py`, `slop_check.py`, configs de pre-commit e hook de slop.
4. Templates de PR, workflows de testes/specs e benchmarks, `scaffold.py`.
5. Testes dos scripts, evals e validação final.
