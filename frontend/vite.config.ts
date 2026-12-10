import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

const target = process.env.BACKEND_PROXY || 'http://127.0.0.1:8000'
const proxy = { '/api': { target }, '/ws': { target, ws: true } }

export default defineConfig({ plugins: [react(), tailwind()], server: { proxy }, preview: { proxy } })
