// Tiny static server for the voxel viewer (localhost only, no dependencies).
// Serves this folder, plus model.vox.json files under the projects root
// (../../.. from here, i.e. /home/cayleb/Work/projects) so a model elsewhere
// in Work can be previewed with ?model=<absolute or relative path>.
// Usage: node serve.mjs [--port 18791] [--model /path/to/model.vox.json]
// (also usable as a module: createServer({root, projectsRoot, defaultModel}))
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.json': 'application/json', '.png': 'image/png', '.css': 'text/css; charset=utf-8' };

export function createServer(opts = {}) {
  const root = opts.root || path.dirname(fileURLToPath(import.meta.url));
  const projectsRoot = opts.projectsRoot || path.resolve(root, '..', '..', '..');
  const defaultModel = opts.defaultModel || null;
  const server = http.createServer((req, res) => {
    try {
      const u = new URL(req.url, 'http://127.0.0.1');
      if (u.pathname === '/model.json') {
        const p = u.searchParams.get('path');
        let file = null;
        if (p) {
          file = path.resolve(path.isAbsolute(p) ? p : path.join(root, p));
          const inside = file === projectsRoot || file.startsWith(projectsRoot + path.sep);
          if (!inside || !file.endsWith('.json')) { res.writeHead(403).end('model path outside projects root'); return; }
        } else if (defaultModel) {
          file = defaultModel;
        } else {
          res.writeHead(400).end('no model: pass --model or ?model='); return;
        }
        fs.readFile(file, (err, data) => {
          if (err) { res.writeHead(404).end('model not found: ' + file); return; }
          res.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store' }).end(data);
        });
        return;
      }
      let pathname = decodeURIComponent(u.pathname);
      if (pathname === '/') pathname = '/index.html';
      const file = path.resolve(root, '.' + pathname);
      if (!(file === root || file.startsWith(root + path.sep))) { res.writeHead(403).end('forbidden'); return; }
      // node_modules/three is served too (the importmap points there) -- that is
      // intended: the page must work with no network access.
      fs.readFile(file, (err, data) => {
        if (err) { res.writeHead(404).end('not found: ' + pathname); return; }
        res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream', 'cache-control': 'no-store' }).end(data);
      });
    } catch (e) {
      res.writeHead(500).end(String(e));
    }
  });
  return server;
}

export function parseArgs(argv) {
  const out = { port: 18791, model: null };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--port') out.port = parseInt(argv[++i], 10);
    else if (argv[i] === '--model') out.model = argv[++i];
    else if (argv[i].startsWith('--model=')) out.model = argv[i].slice(8);
    else if (argv[i].startsWith('--port=')) out.port = parseInt(argv[i].slice(7), 10);
  }
  return out;
}

if (import.meta.url === 'file://' + process.argv[1]) {
  const a = parseArgs(process.argv.slice(2));
  const server = createServer({ defaultModel: a.model ? path.resolve(a.model) : null });
  server.listen(a.port, '127.0.0.1', () => {
    const q = a.model ? '?model=' + encodeURIComponent(path.resolve(a.model)) : '';
    console.log('voxel-viewer http://127.0.0.1:' + a.port + '/' + q + '  (views: front side back turntable game scope phone sheet)');
  });
}