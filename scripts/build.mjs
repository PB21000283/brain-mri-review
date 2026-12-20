import { build } from 'esbuild';
import { mkdir, readFile, writeFile, cp, rm } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import { createHash } from 'node:crypto';

const local = process.env.PORTAL_CONFIG || 'config.local.json';
const config = JSON.parse(await readFile(existsSync(local) ? local : 'config.example.json', 'utf8'));
if (process.env.PORTAL_SUPABASE_URL) {
  config.supabaseUrl = process.env.PORTAL_SUPABASE_URL;
  config.supabasePublishableKey = process.env.PORTAL_SUPABASE_PUBLISHABLE_KEY || '';
  config.demo = false;
}
if (process.env.PORTAL_DATASET_ID) config.datasetId = process.env.PORTAL_DATASET_ID;
if (!config.demo && (!/^https:\/\//.test(config.supabaseUrl) || !config.supabasePublishableKey)) {
  throw new Error('正式构建缺少 Supabase HTTPS URL 或 publishable/anon key');
}
const key = config.supabasePublishableKey || '';
if (key.startsWith('sb_secret_')) throw new Error('禁止把服务端 secret key 放到前端');
if (key.split('.').length === 3) {
  const role = JSON.parse(Buffer.from(key.split('.')[1], 'base64url')).role;
  if (role !== 'anon') throw new Error('前端只允许 anon JWT，禁止 service_role');
}
await rm('dist', { recursive: true, force: true });
await mkdir('dist', { recursive: true });
const configJSON = JSON.stringify(config, null, 2);
const configVersion = createHash('sha256').update(configJSON).digest('hex').slice(0,12);
await build({entryPoints: ['src/app.js'], bundle: true, format: 'esm', target: ['es2022'], outfile: 'dist/app.js', minify: true,
  define: { '__PORTAL_CONFIG_URL__': JSON.stringify('./config.json?v='+configVersion) }});
for (const file of ['index.html', 'styles.css']) await cp(`src/${file}`, `dist/${file}`);
let html=await readFile('dist/index.html','utf8');
for(const name of ['app.js','styles.css']){
  const version=createHash('sha256').update(await readFile(`dist/${name}`)).digest('hex').slice(0,12);
  html=html.replace(`./${name}`,`./${name}?v=${version}`);
}
await writeFile('dist/index.html',html);
await cp('assets', 'dist/assets', {recursive:true});
await writeFile('dist/config.json', configJSON);
await writeFile('dist/.nojekyll', '');
if (config.demo) await cp('demo', 'dist/demo', { recursive: true });
console.log(`构建完成：${config.demo ? '本地演示（不保存到服务器）' : '正式后端'} → dist/`);
