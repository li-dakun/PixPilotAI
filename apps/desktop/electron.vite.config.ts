import { resolve } from 'path'
import { defineConfig } from 'electron-vite'
import react from '@vitejs/plugin-react'

// @pixpilot/contracts 以源码别名形式被三端引用，免去单独构建步骤。
const repoRoot = resolve(__dirname, '../..')
const alias = {
  '@pixpilot/contracts': resolve(repoRoot, 'packages/contracts/src/index.ts')
}

export default defineConfig({
  main: { resolve: { alias } },
  preload: { resolve: { alias } },
  renderer: {
    resolve: { alias },
    plugins: [react()],
    server: {
      // 允许 Vite 读取 monorepo 根下的共享包源码
      fs: { allow: [repoRoot] }
    }
  }
})
