// Vite ke env variables ki types (sirf wohi jo hum use karte hain).
interface ImportMetaEnv {
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

// CSS files side-effect import ke liye.
declare module "*.css";
