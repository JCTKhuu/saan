import { defineConfig } from 'vitest/config';
import type { Plugin } from 'vite';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';

/** Lists pdf.js files so the service worker can skip them when precaching. */
function precacheExclude(): Plugin {
	return {
		name: 'saan:precache-exclude',
		generateBundle(_, bundle) {
			const files = Object.values(bundle)
				.filter((o) =>
					o.type === 'chunk'
						? Object.keys(o.modules).some((m) => m.includes('node_modules/pdfjs-dist/build/'))
						: /pdf\.worker|pdfjs/.test(o.fileName)
				)
				.map((o) => `/${o.fileName}`);
			if (files.length) {
				this.emitFile({
					type: 'asset',
					fileName: '_app/precache-exclude.json',
					source: JSON.stringify(files)
				});
			}
		}
	};
}

export default defineConfig({
	server: {
		proxy: { '/api': 'http://localhost:8000' }
	},
	plugins: [
		precacheExclude(),
		sveltekit({
			compilerOptions: {
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},

			adapter: adapter({ fallback: 'index.html' })
		})
	],
	test: {
		expect: { requireAssertions: true },
		projects: [
			{
				extends: './vite.config.ts',
				test: {
					name: 'server',
					environment: 'node',
					include: ['src/**/*.{test,spec}.{js,ts}'],
					exclude: ['src/**/*.svelte.{test,spec}.{js,ts}']
				}
			}
		]
	}
});
