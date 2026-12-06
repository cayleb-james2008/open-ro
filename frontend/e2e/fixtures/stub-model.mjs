// node stub-model.mjs <port> <replies.json>   — OpenAI-compatible chat/completions stub.
// replies.json = ["{\"done\":true,\"summary\":\"ok\"}", ...] ; each call returns the next, the last repeats.
// replies.json may instead be {agent: [{ms, reply}]}.
// Every request body is appended to <replies.json>.requests.jsonl so you can see what the app sent.
import http from 'node:http'
import fs from 'node:fs'
const [port, file] = [Number(process.argv[2]), process.argv[3]]
let replies = JSON.parse(fs.readFileSync(file, 'utf8')), i = 0
http.createServer((req, res) => {
  let body = ''
  req.on('data', d => body += d)
  req.on('end', () => {
    fs.appendFileSync(file + '.requests.jsonl', JSON.stringify({ url: req.url, auth: req.headers.authorization ? 'present' : 'none', session: req.headers['x-opencode-session'] || null, body: (() => { try { return JSON.parse(body) } catch { return body.slice(0, 500) } })() }) + '\n')
    if (!/chat\/completions/.test(req.url)) { res.writeHead(404); return res.end('{}') }
    const need = process.env.STUB_REQUIRE_KEY
    if (need && req.headers.authorization !== `Bearer ${need}`) { res.writeHead(401, { 'content-type': 'application/json' }); return res.end(JSON.stringify({ error: { message: 'Incorrect API key provided', type: 'invalid_request_error', code: 'invalid_api_key' } })) }
    // An object keyed by agent name scripts a whole team: each agent takes its own turns, each with its own thinking time.
    let content, delay = Number(process.env.STUB_DELAY_MS || 0)
    if (Array.isArray(replies)) content = replies[Math.min(i++, replies.length - 1)]
    else {
      const who = body.match(/\[Agent: ([a-z_0-9]+)\]/)?.[1]
      const turn = replies[who]?.shift() ?? { reply: { done: true, summary: 'Done.' } }
      content = JSON.stringify(turn.reply); delay = turn.ms ?? delay
    }
    setTimeout(() => { res.writeHead(200, { 'content-type': 'application/json' })
    res.end(JSON.stringify({ id: 'stub', object: 'chat.completion', choices: [{ index: 0, finish_reason: 'stop', message: { role: 'assistant', content } }], usage: { prompt_tokens: 1, completion_tokens: 1, total_tokens: 2 } })) }, delay)
  })
}).listen(port, '127.0.0.1', () => console.log('stub model on', port))
