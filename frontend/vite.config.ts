import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
	plugins: [react(), tailwindcss()],
	server: {
		port: 5173,
		proxy: { "/api": process.env.API_PROXY_TARGET ?? "http://localhost:8000" },
	},
	test: { environment: "jsdom" },
});
