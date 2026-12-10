// Public frontend code is readable. Prevent accidental server details or secrets in it.
import { readdir, readFile } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
const forbidden = [
  /sourceMappingURL=/,
  /sudo\s+docker|compose\.cloud\.yml|--device-auth/,
  /sk-[A-Za-z0-9_-]{20,}/,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/,
  /pbkdf2:600000:[a-f0-9]{32}:/,
  /["'](?:access_token|refresh_token)["']\s*:/,
];
let files = 0;
async function check(dir) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const file = join(dir, entry.name);
    if (entry.isDirectory()) { await check(file); continue; }
    if (/\.(?:map|tsx?|py|pem|key)$/.test(entry.name) || entry.name.startsWith('.env'))
      throw new Error(`Non-public file in build: ${file}`);
    if (!/\.(?:js|css|html)$/.test(entry.name)) continue;
    const source = await readFile(file, 'utf8');
    for (const pattern of forbidden) {
      if (pattern.test(source)) throw new Error(`Sensitive/internal pattern in ${file}; contents suppressed`);
    }
    files++;
  }
}
await check(fileURLToPath(new URL('../dist/', import.meta.url)));
for (const name of ['login.html', 'login.js', 'login.css']) {
  const source = await readFile(new URL(`../dist/${name}`, import.meta.url), 'utf8');
  if (/\/assets\/|\/src\/|import\s*\(|import\s.+from/.test(source))
    throw new Error(`Public login resource imports internal application code: ${name}`);
}
console.log(`Public build audit passed (${files} assets).`);
