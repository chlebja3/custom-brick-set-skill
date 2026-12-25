// After `vite build`: write studio/build.json with a hash of the sources, so a test can tell when web/ changed
// but the committed page was not rebuilt. Keep in step with tests/test_studio_build.py::source_hash.
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const web = fileURLToPath(new URL('..', import.meta.url));
const out = fileURLToPath(new URL('../../skills/custom-brick-set/studio/build.json', import.meta.url));

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : [path];
  });
}

const inputs = [
  ...files(join(web, 'src')).filter((path) => !path.endsWith('.test.js')),
  ...files(join(web, 'public')),
  join(web, 'index.html'),
  join(web, 'vite.config.js'),
  join(web, 'package-lock.json'),
].map((path) => relative(web, path).split(sep).join('/')).sort();

// Text files count with LF line ends (a Windows checkout may have CRLF); files with a zero byte (fonts) as they are.
function normalised(data) {
  return data.includes(0) ? data : Buffer.from(data.toString('latin1').replaceAll('\r\n', '\n'), 'latin1');
}

const hash = createHash('sha256');
for (const rel of inputs) {
  hash.update(Buffer.from(`${rel}\0`, 'utf8'));
  hash.update(Buffer.concat([normalised(readFileSync(join(web, rel))), Buffer.from([0])]));
}
writeFileSync(out, `${JSON.stringify({ source_hash: hash.digest('hex') }, null, 2)}\n`);
console.log(`build.json: ${inputs.length} source files hashed`);
