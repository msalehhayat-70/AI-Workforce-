import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Dev mein browser sirf localhost:5173 se baat karta hai; /api ki requests Vite backend (port 8000) ko forward karta hai.
// Is tarah refresh cookie same-origin rehti hai aur CORS ka masla nahi aata.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://localhost:8000" },
  },
});
