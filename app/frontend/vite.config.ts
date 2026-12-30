import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Relative asset addresses: under Ingress the app does not live at "/".
  base: "./",
  test: { environment: "jsdom", restoreMocks: true, unstubGlobals: true },
});
