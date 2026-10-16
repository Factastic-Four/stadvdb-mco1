const KEYWORDS = new Set(
  (
    'select from join left inner on where and or not group by order having with as case when then ' +
    'else end rollup cube grouping sets over partition filter distinct limit desc asc in is null ' +
    'count sum avg round nullif coalesce lpad'
  ).split(' '),
)

export type SqlToken = { text: string; kind: 'keyword' | 'parameter' | 'string' | 'number' | 'comment' | 'plain' }

const PATTERN =
  /(--[^\n]*)|('(?:[^']|'')*')|(%\(\w+\)s|%s)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)|(\s+|[^\sA-Za-z0-9_'%-]+|[%'-])/g

export function tokenizeSql(sql: string): SqlToken[] {
  const tokens: SqlToken[] = []
  for (const match of sql.matchAll(PATTERN)) {
    const [text, comment, string, parameter, number, word] = match
    if (comment) tokens.push({ text, kind: 'comment' })
    else if (string) tokens.push({ text, kind: 'string' })
    else if (parameter) tokens.push({ text, kind: 'parameter' })
    else if (number) tokens.push({ text, kind: 'number' })
    else if (word && KEYWORDS.has(word.toLowerCase())) tokens.push({ text, kind: 'keyword' })
    else tokens.push({ text, kind: 'plain' })
  }
  return tokens
}
