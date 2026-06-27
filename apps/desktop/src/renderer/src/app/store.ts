import { createContext, useContext } from "react";
import type { useAppController } from "./useAppController";

// store 类型由控制器返回值自动推导，避免手写上百个字段。
export type AppStore = ReturnType<typeof useAppController>;

export const AppStoreContext = createContext<AppStore | null>(null);

export function useAppStore(): AppStore {
  const v = useContext(AppStoreContext);
  if (!v) throw new Error("useAppStore 必须在 AppStoreContext.Provider 内使用");
  return v;
}
