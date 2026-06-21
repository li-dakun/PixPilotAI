import { dialog, ipcMain } from 'electron'
import { IPC } from '@pixpilot/contracts'
import type { SidecarManager } from '../sidecar/manager'

export function register(sidecar: SidecarManager): void {
  ipcMain.handle(IPC.sidecarInfo, () => sidecar.info())

  ipcMain.handle(IPC.pickFolder, async () => {
    const r = await dialog.showOpenDialog({
      title: '选择照片文件夹',
      properties: ['openDirectory']
    })
    return r.canceled ? null : r.filePaths[0]
  })
}
