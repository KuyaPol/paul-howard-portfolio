import { cpSync, mkdirSync, rmSync } from 'node:fs';
import { relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';

const root = fileURLToPath(new URL('.', import.meta.url));
const output = resolve(root, 'public');

// Rebuild the deployable site from the unchanged GitHub Pages source files.
rmSync(output, { recursive: true, force: true });
mkdirSync(output, { recursive: true });
mkdirSync(resolve(output, 'js'), { recursive: true });

// Phase 4.4: documentation publication boundary. Only these approved-public
// documents are copied; all originals stay in docs/, while private, temporary,
// and internal planning files are excluded from the build output.
const APPROVED_PUBLIC_DOCS = [
  'ASSET_LICENSE_REGISTER.md',
  'browser-tracker.md',
  'generative-studies.md',
  'interaction-sketches.md',
  'interactive-experiments.md',
  'live-voice-to-text.md',
  'local-tools-notes.md',
  'serein.md',
];
// Documentary assets have a separate publication gate from the Markdown docs.
// Keep only the public case study; résumé, proposals, results, and review files
// remain local unless an Owner explicitly approves them.
const APPROVED_PUBLIC_DOCUMENT_ASSETS = new Set([
  'SEREIN_Project_Case_Study.pdf',
]);
mkdirSync(resolve(output, 'docs'), { recursive: true });
for (const name of APPROVED_PUBLIC_DOCS) {
  cpSync(resolve(root, 'docs', name), resolve(output, 'docs', name));
}

// Phase 14 publishes the approved prototype at the portfolio's root routes.
// Keep this list explicit so review captures, logs, and local tooling stay out.
for (const entry of [
  'index.html',
  'about',
  'journal',
  'work',
  'beyond-the-portfolio',
  'privacy',
  'terms',
  'projects',
  'data',
  'css',
  'fonts',
  'favicon.svg',
  'assets',
  'js/nav.js',
  'js/prototype.js',
  'js/prototype-scene.js',
  'js/project-orbs.js',
  'js/visitor-tour.js',
  'js/journal-timeline.js',
  'js/site-fade.js',
  'js/site-reload.js',
  'js/project.js',
  'js/experiments.js',
  'js/vendor'
]) {
  if (entry === 'assets') {
    const assetsRoot = resolve(root, 'assets');
    cpSync(assetsRoot, resolve(output, entry), {
      recursive: true,
      filter(source) {
        const assetPath = relative(assetsRoot, source).replaceAll('\\', '/');
        if (assetPath === '' || assetPath === 'docs') return true;
        if (assetPath.startsWith('docs/')) {
          return APPROVED_PUBLIC_DOCUMENT_ASSETS.has(assetPath.slice('docs/'.length));
        }
        return true;
      },
    });
  } else {
    cpSync(resolve(root, entry), resolve(output, entry), { recursive: true });
  }
}

await build({
  entryPoints: [resolve(root, 'js/journal-timeline.js')],
  outdir: resolve(output, 'js'),
  bundle: true,
  format: 'esm',
  splitting: true,
  target: ['es2020'],
  minify: true,
  entryNames: 'journal-timeline',
  chunkNames: 'journal-[name]-[hash]',
});

await build({
  entryPoints: [resolve(root, 'js/app.js')],
  outdir: resolve(output, 'js'),
  bundle: true,
  format: 'esm',
  splitting: true,
  target: ['es2020'],
  minify: true,
  entryNames: 'app',
  chunkNames: 'chunk-[name]-[hash]',
});

console.log('Built static site into public/');
