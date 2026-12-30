import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  // Local development only. Pin the upstream to the configured API stage.
  const url = loadEnv(mode, ".", "VITE_").VITE_API_BASE_URL?.replace(
    /\/+$/,
    "",
  );
  const proxy = url?.startsWith("https://")
    ? {
        "/portfolio-api/": {
          target: url,
          changeOrigin: true,
          rewrite: (path: string) => path.slice("/portfolio-api".length),
        },
      }
    : undefined;
  return { plugins: [react()], server: { proxy } };
});
