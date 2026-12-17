export default {
  server: {
    port: 8080,
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
};
