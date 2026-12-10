export default {
  build: { sourcemap: false, minify: 'esbuild' },
  server: { proxy: { '/api': process.env.BACKEND_URL || 'http://127.0.0.1:8000' } },
}
