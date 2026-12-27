// Reads Mermaid code on stdin and prints {"ok":true,"type":"..."} or {"ok":false,"error":"..."}.
import mermaid from 'mermaid'

let code = ''
for await (const chunk of process.stdin.setEncoding('utf8')) code += chunk
let result
try {
  const { diagramType } = await mermaid.parse(code)
  result = { ok: true, type: diagramType }
} catch (error) {
  result = { ok: false, error: String(error?.message ?? error).slice(0, 600) }
}
process.stdout.write(JSON.stringify(result), () => process.exit(0))
