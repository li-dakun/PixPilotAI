import { AppShell } from "./AppShell";
import { AppStoreContext } from "./store";
import { useAppController } from "./useAppController";

export default function App(): React.JSX.Element {
  const store = useAppController();
  return (
    <AppStoreContext.Provider value={store}>
      <AppShell />
    </AppStoreContext.Provider>
  );
}
