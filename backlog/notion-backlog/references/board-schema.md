# Board Schema

One Notion database per board, with a Board view grouped by `Status`. Registered in `~/.config/notion-backlog/config.json`.

## Properties

| Propriedade | Tipo | Valores / uso |
| --- | --- | --- |
| Nome | Title | |
| Status | Status (native) | Backlog · Aguardando implementação · Em implementação · Em revisão · Bloqueada · Concluída |
| Tipo | Select | Funcionalidade · Melhoria · Correção · Hotfix · Decomposição |
| Prioridade | Select | Baixa · Normal · Alta · Urgente |
| Repositório | Texto | GitLab project path `group/subgroup/project` (no host, `@`, or scheme). Empty for `Decomposição`. |
| Tarefa pai / Subtarefas | Relação (self, dual) | Parent and child cards |
| Depende de | Relação (self) | Merge order and stacking |
| Jira | Texto | Optional issue key (e.g. `PROJ-123`): used in branch name, MR title, and `Refs :#KEY` |
| Agente | Texto | `<claude\|codex>-<short-session-id>` |
| Branch | Texto | Filled by parent |
| Worktree | Texto | Worktree path, filled by parent |
| MR | URL | Filled by parent |
| Entrega | Select | Draft MR (padrão) · Só commit · Só local |
| Revisor | Texto | GitLab username (optional in `/notion-next-task`) |
| Atualizada em | Last edited time | Changes on property/content edits (not comments) |

## Native Status groups

- `to_do`: `Backlog`, `Aguardando implementação`
- `in_progress`: `Em implementação`, `Em revisão`, `Bloqueada`
- `complete`: `Concluída`

If a workspace refuses native `STATUS`, use a `Select` with the exact same option names.

## Transitions

| From → To | Who | Condition |
| --- | --- | --- |
| `Backlog` → `Aguardando implementação` | agent (if authorized) or user | Complete description, repo set, dependencies linked |
| `Aguardando implementação` → `Em implementação` | parent | Claim protocol (`claim-and-flows.md`), before editing code |
| `Em implementação` → `Em revisão` | parent | Gates green and `Entrega` policy completed (`delivery.md`) |
| Any open status → `Bloqueada` | agent | Comment with blocker reason and return status |
| `Bloqueada` → recorded status | owning agent (after checking blocker cleared) or user | Comment explaining verification |
| `Em revisão` → `Em implementação` | owner or `/notion-review` session | Fixes needed in same worktree |
| `Em revisão` → `Concluída` | agent (only after verified merged MR) or user | `glab mr list --merged` confirms merge |
| Takeover / abandon / reopen / back to Backlog | user only | |

## Create a board (Notion MCP)

1. Search existing boards (`notion-search` + `config.json`) first to avoid duplicates.
2. `notion-create-database` with:
```sql
CREATE TABLE (
  "Nome" TITLE,
  "Status" STATUS('Backlog':gray:to_do, 'Aguardando implementação':yellow:to_do, 'Em implementação':blue:in_progress, 'Em revisão':purple:in_progress, 'Bloqueada':red:in_progress, 'Concluída':green:complete),
  "Tipo" SELECT('Funcionalidade':blue, 'Melhoria':green, 'Correção':orange, 'Hotfix':red, 'Decomposição':gray),
  "Prioridade" SELECT('Baixa':gray, 'Normal':blue, 'Alta':orange, 'Urgente':red),
  "Repositório" RICH_TEXT, "Jira" RICH_TEXT, "Agente" RICH_TEXT, "Branch" RICH_TEXT, "Worktree" RICH_TEXT,
  "MR" URL,
  "Entrega" SELECT('Draft MR':green, 'Só commit':yellow, 'Só local':gray),
  "Revisor" RICH_TEXT,
  "Atualizada em" LAST_EDITED_TIME
)
```
3. `notion-update-data-source`: `ADD COLUMN "Tarefa pai" RELATION('<data_source_id>', DUAL 'Subtarefas' 'subtarefas'); ADD COLUMN "Depende de" RELATION('<data_source_id>')`.
4. `notion-create-view` (`type: board`, `name: "Board"`): `GROUP BY "Status" BY OPTION SHOW EMPTY; SHOW "Nome", "Tipo", "Prioridade", "Repositório", "Agente", "Branch"; SORT BY "Prioridade" DESC`.
5. `notion-fetch` the database to verify every column, relation, and view before registering in `config.json`.

## `~/.config/notion-backlog/config.json`

Holds no secrets. Optional `issueTracker` lets `/divide-and-conquer` integrate with any tracker without hardcoding company domains in skills:

```json
{
  "default": "<alias>",
  "boards": {
    "<alias>": {
      "url": "<notion-url>",
      "database_id": "<id>",
      "data_source_id": "<id>"
    }
  },
  "repositories": {
    "<group/subgroup/project>": "<absolute-path-to-local-clone>"
  },
  "issueTracker": {
    "type": "jira",
    "baseUrl": "https://jira.example.com/browse/",
    "mcpTool": "get_issue",
    "skill": ""
  }
}
```
