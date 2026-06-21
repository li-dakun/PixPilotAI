import { app, BrowserWindow } from 'electron'
import { pinUserDataForContinuity } from './core/paths'
import { createWindow, setDockIcon } from './core/window'
import { registerIpc } from './ipc'
import { SidecarManager } from './sidecar/manager'

const sidecar = new SidecarManager()

// 早于 whenReady：固定本地库目录（改名不丢数据）
pinUserDataForContinuity()

app.whenReady().then(() => {
  registerIpc(sidecar)
  setDockIcon()
  createWindow()

  sidecar.start().catch((err) => {
    console.error('[engine] 启动失败:', err)
  })

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})

app.on('before-quit', () => {
  sidecar.stop()
})
