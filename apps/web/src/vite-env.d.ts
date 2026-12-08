/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_MAP_STYLE_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
