# Task Template

Every Notion task page uses this pt-BR template as the `content` of `notion-create-pages`. Keep headings verbatim. Never write secrets, credentials, or customer data into Notion.

## Create or refine

1. Resolve board via request URL or `default` alias in `~/.config/notion-backlog/config.json`.
2. Ground details in the repository first (existing Graphify graph or `scout`). Never invent requirements; put unknowns under `Restrições e decisões`.
3. Create with `Status = Aguardando implementação` only when description, `Repositório`, dependencies, and validation are complete and authorized; otherwise `Backlog`.
4. On refine, fetch first and update only weak/missing sections while preserving user wording.

## Skeleton

```markdown
## Objetivo e contexto
<por que existe, problema, resultado esperado (2–5 linhas)>

## Repositório e referências
- Repositório: <grupo/subgrupo/projeto>
- Branch alvo: <padrão ou branch da tarefa pai>
- Referências: <issue, docs, MRs relacionadas>

## Escopo / fora de escopo
- Dentro: <...>
- Fora: <...>

## Passos de implementação
<!-- Usado quando um card consolida múltiplos passos verticais no mesmo repositório -->
1. <passo, arquivos/símbolos, critérios cobertos, validação>

## Critérios de aceite
1. <critério observável e verificável>

## Reprodução
<apenas em Correção: passos, esperado vs. obtido, ambiente>

## Restrições e decisões
- <restrição, decisão confirmada ou dúvida aberta>

## Validação
- `<comando de build>`
- `<comando de teste>`

## Decomposição e dependências
- Tarefa pai: <link ou "nenhuma">
- Depende de: <links ou "nenhuma">

## Entrega
- Política: Draft MR (padrão)
- Revisor: <usuário GitLab ou vazio>

## Riscos e rollback
- <risco> / <como reverter>

## Execução
- Agente: <claude ou codex + id curto>
- Branch: <preenchido pelo pai>
- Worktree: <preenchido pelo pai>
- Progresso: <entradas, mais recente primeiro>

## Resultado e Como Testar
Preenchido na entrega.
```

## Example (multi-repo flow)

| Card | Tipo | Repositório | Depende de | Branch |
| --- | --- | --- | --- | --- |
| Mostrar consumo do plano no painel | Decomposição | (vazio) | | (nenhuma) |
| 01 · Biblioteca: expor consumo | Funcionalidade | `<org/lib>` | | `feature-PROJ-123-consumo-lib-a1b2c3` |
| 02 · Serviço: expor consumo na API | Funcionalidade | `<org/api>` | 01 | `feature-PROJ-123-consumo-api-d4e5f6` |
| 03 · Painel: exibir consumo | Funcionalidade | `<org/web>` | 02 | `feature-PROJ-123-consumo-web-0a9b8c` |
